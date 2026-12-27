"""Compare four EV dispatch rules on a synthetic apartment transformer."""
from dataclasses import dataclass
from itertools import product
from pathlib import Path
import csv
import json

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csr_matrix, vstack

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DT = .25
SLOTS = 96
START_HOUR = 16
ETA = .92
RATING_KW = 100
THERMAL_RISE_C = 55
TAU_H = 3.1
A = np.exp(-DT / TAU_H)
CEILING_C = 100
FIXED_EV_KW = 46
MODEL_MAX_KW = 160
METER_ERROR_KW = 8
FAIR_BUDGET_KWH = .25
SEED = 3373
START_TEMPS = {"cool": 60, "warm": 95}
POLICIES = ("immediate", "fixed", "rolling", "fair")
MISSING = np.array([5,6,7,8,9,10,19,20,21,54,55])
EARLY = {2: 3, 5: 4, 8: 4, 13: 6}


@dataclass(frozen=True)
class Driver:
    name: str
    arrival: int
    deadline: int
    initial_kWh: float
    target_kWh: float
    rate_kW: float

    @property
    def request(self):
        return self.target_kWh - self.initial_kWh


def input_profiles():
    rng = np.random.default_rng(SEED)
    clock = (START_HOUR + DT*np.arange(SLOTS)) % 24
    nominal = (46 + 33*np.exp(-((clock-18.65)/3.45)**2)
               + 18*np.exp(-((clock-7.1)/2.15)**2))
    hours = DT*np.arange(SLOTS)
    actual = nominal + np.clip(3.4*np.sin(3.1*hours) + 2.5*np.cos(1.62*hours)
                               + rng.normal(0,1.4,SLOTS),-METER_ERROR_KW,METER_ERROR_KW)
    ambient = 29.2 + 3.4*np.cos((clock-16)*np.pi/12)
    arrival = [0,0,1,1,2,3,4,4,5,6,7,8,9,10,12,13,15,17,18,19]
    deadline = [14,15,16,15,17,18,19,22,22,24,53,55,59,58,63,60,62,66,69,70]
    request = [16,18,19,19,21,22,19,24,24,26,28,25,32,28,30,23,26,24,33,25]
    rate = [7.2,7.2,7.2,9.6,7.2,9.6,7.2,9.6,9.6,11,7.2,9.6,11,7.2,11,7.2,9.6,11,9.6,7.2]
    initial = rng.integers(12,32,len(arrival))
    drivers = [
        Driver(f"EV{idx+1:02}",a,d,float(e),float(e+r),p)
        for idx,(a,d,e,r,p) in enumerate(zip(arrival,deadline,initial,request,rate,strict=True))
    ]
    assert all(d.request <= ETA*DT*(d.deadline-d.arrival)*d.rate_kW for d in drivers)
    return drivers, nominal, actual, ambient


def thermal_next(temp, ambient, load):
    """Update the synthetic hot-spot proxy under constant load in a slot."""
    return A*temp + (1-A)*(ambient+THERMAL_RISE_C*(load/RATING_KW)**2)


def matrix(rows, n):
    r, c, data = [], [], []
    for idx, row in enumerate(rows):
        for col, value in row.items():
            r.append(idx)
            c.append(col)
            data.append(value)
    return coo_matrix((data,(r,c)),shape=(len(rows),n)).tocsr()


def rolling_plan(drivers, active, slot, remaining, measured_temp, base_forecast, ambient, fair):
    """Plan only for presently connected drivers and return the first slot."""
    horizon = max(drivers[i].deadline for i in active)-slot
    variables = [(i,t) for i in active for t in range(drivers[i].deadline-slot)]
    n_power = len(variables)
    rise = n_power
    temperature = rise+horizon
    worst = temperature+horizon
    n = worst + int(fair)
    by_driver = {i: [] for i in active}
    by_time = [[] for _ in range(horizon)]
    for index,(i,t) in enumerate(variables):
        by_driver[i].append(index)
        by_time[t].append(index)

    rows, limits = [], []
    for i in active:
        energy = {j: DT*ETA for j in by_driver[i]}
        rows.append(energy)
        limits.append(remaining[i])
        if fair:
            deficit = {j: -v for j,v in energy.items()}
            deficit[worst] = -1
            rows.append(deficit)
            limits.append(-remaining[i])

    # Secants form an upper envelope of the loss curve on the modeled planning domain.
    for t, indices in enumerate(by_time):
        total = {j: 1 for j in indices}
        rows.append(total)
        limits.append(MODEL_MAX_KW-base_forecast[t])
        for x0 in range(0,MODEL_MAX_KW,10):
            x1 = x0+10
            slope = THERMAL_RISE_C*(x0+x1)/RATING_KW**2
            intercept = -THERMAL_RISE_C*x0*x1/RATING_KW**2
            segment = {j:slope for j in indices}
            segment[rise+t] = -1
            rows.append(segment)
            limits.append(-slope*base_forecast[t]-intercept)

    dynamics = []
    rhs = (1-A)*ambient[:horizon].copy()
    rhs[0] += A*measured_temp
    for t in range(horizon):
        row = {temperature+t: 1, rise+t: -(1-A)}
        if t:
            row[temperature+t-1] = -A
        dynamics.append(row)

    bounds = [(0,drivers[i].rate_kW) for i,_ in variables]
    bounds += [(0,None)]*horizon + [(None,CEILING_C)]*horizon
    if fair:
        bounds += [(0,None)]
    constraint = matrix(rows,n)
    equality = matrix(dynamics,n)

    # Battery-side kWh dominate the small time/deadline preference.
    energy = np.zeros(n)
    energy[:n_power] = DT*ETA
    time_weight = np.array([t/max(1,horizon) for _,t in variables])
    priority = np.array([(drivers[i].deadline-slot)/horizon for i,_ in variables])
    score = -energy.copy()
    if not fair:
        score[:n_power] += DT*ETA*(.006*time_weight+.002*priority)
    first = linprog(score,A_ub=constraint,b_ub=limits,A_eq=equality,b_eq=rhs,
                    bounds=bounds,method="highs")
    if not first.success:
        # The tested inputs make the base-load-only plan feasible. Fail explicitly on model changes.
        raise RuntimeError(f"Slot {slot}, thermal dispatch: {first.message}")
    plan = first.x

    if fair:
        fair_constraints = vstack((constraint,csr_matrix(-energy[None,:])),format="csr")
        fair_limits = np.r_[limits,-max(0,energy@plan-FAIR_BUDGET_KWH)]
        objective = np.zeros(n)
        objective[worst] = 1
        # Prefer using more of the available energy earlier when worst deficit is tied.
        objective[:n_power] = DT*ETA*(-.009+.006*time_weight+.001*priority)
        second = linprog(objective,A_ub=fair_constraints,b_ub=fair_limits,A_eq=equality,
                         b_eq=rhs,bounds=bounds,method="highs")
        if not second.success:
            raise RuntimeError(f"Slot {slot}, fairness dispatch: {second.message}")
        plan = second.x

    charge = np.zeros(len(drivers))
    for j,(i,t) in enumerate(variables):
        if t == 0:
            charge[i] = max(0,plan[j])
    return charge


def evaluate(drivers,nominal,base,ambient,initial,policy,early=False,missing=False):
    actual_departure = np.array([d.deadline-(EARLY.get(i,0) if early else 0)
                                 for i,d in enumerate(drivers)])
    observed = np.ones(SLOTS,dtype=bool)
    if missing:
        observed[MISSING] = False
    charge = np.zeros((SLOTS,len(drivers)))
    required = np.array([d.request for d in drivers])
    rate = np.array([d.rate_kW for d in drivers])
    remaining = required.copy()
    temp = np.empty(SLOTS+1)
    temp[0] = initial
    planning_load = np.full(SLOTS,np.nan)
    for slot in range(SLOTS):
        active = [i for i,d in enumerate(drivers)
                  if d.arrival <= slot < actual_departure[i] and remaining[i] > 1e-7]
        if policy in ("immediate","fixed"):
            available = float("inf") if policy=="immediate" else FIXED_EV_KW
            for i in sorted(active,key=lambda i:(drivers[i].deadline,i)):
                p = min(rate[i],remaining[i]/(DT*ETA),available)
                charge[slot,i] = p
                available -= p
        elif policy in ("rolling","fair"):
            forecast = nominal[slot:].copy()+METER_ERROR_KW
            if observed[slot]:
                forecast[0] = base[slot]
            planning_load[slot] = forecast[0]
            if active:
                charge[slot] = rolling_plan(drivers,active,slot,remaining,temp[slot],
                                            forecast,ambient[slot:],policy=="fair")
        else:
            raise ValueError(f"Unknown policy {policy}")
        remaining -= DT*ETA*charge[slot]
        temp[slot+1] = thermal_next(temp[slot],ambient[slot],base[slot]+charge[slot].sum())
    assert np.all(charge >= -1e-7) and np.all(charge <= rate+1e-6)
    assert all(np.max(np.r_[charge[:d.arrival,i],charge[actual_departure[i]:,i],0]) < 1e-7
               for i,d in enumerate(drivers))
    assert np.min(remaining) >= -1e-6
    assert abs(required.sum()-remaining.sum()-DT*ETA*charge.sum()) < 1e-6
    if policy in ("rolling","fair"):
        assert np.max(temp) < CEILING_C+1e-5
    return dict(power=charge,temp=temp,remaining=np.maximum(remaining,0),
                actual_departure=actual_departure,observed=observed,planning_load=planning_load)


def label(slot):
    hour = int(START_HOUR+slot*DT)
    return f"D{hour//24+1} {hour%24:02}:{int(60*(slot*DT%1)):02}"


def csv_out(name, rows):
    with (DATA/name).open("w",newline="") as file:
        writer = csv.DictWriter(file,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def name_for(early,missing):
    return {(False,False):"nominal",(True,False):"early",
            (False,True):"missing",(True,True):"combined"}[(early,missing)]


def main():
    DATA.mkdir(exist_ok=True)
    drivers, nominal, base, ambient = input_profiles()
    summaries, users, intervals = [], [], []
    for (start, initial), early, missing, policy in product(
        START_TEMPS.items(),(False,True),(False,True),POLICIES
    ):
        case = name_for(early,missing)
        common = dict(start=start,case=case,policy=policy)
        trace = evaluate(drivers,nominal,base,ambient,initial,policy,early,missing)
        p,t,short = trace["power"],trace["temp"],trace["remaining"]
        worst_index = int(short.argmax())
        peak = float(t.max())
        summaries.append(dict(**common,initial_C=initial,peak_C=peak,
                              peak_time=label(int(t.argmax())),hours_above_ceiling=DT*int((t[1:]>CEILING_C).sum()),
                              peak_load_kW=float((base+p.sum(axis=1)).max()),
                              unmet_kWh=float(short.sum()),worst_driver=drivers[worst_index].name if short[worst_index]>1e-6 else "",
                              worst_kWh=float(short[worst_index]),short_drivers=int((short>1e-6).sum())))
        for i,driver in enumerate(drivers):
            users.append(dict(**common,driver=driver.name,arrival=label(driver.arrival),
                              declared_departure=label(driver.deadline),
                              actual_departure=label(int(trace["actual_departure"][i])),
                              initial_kWh=driver.initial_kWh,target_kWh=driver.target_kWh,
                              requested_kWh=driver.request,charger_kW=driver.rate_kW,
                              delivered_kWh=float(driver.request-short[i]),unmet_kWh=float(short[i])))
        for slot in range(SLOTS):
            intervals.append(dict(**common,slot=slot,time=label(slot),ambient_C=ambient[slot],
                                  apartment_kW=base[slot],meter_observed=int(trace["observed"][slot]),
                                  planning_apartment_kW=trace["planning_load"][slot] if policy in ("rolling","fair") else "",
                                  ev_total_kW=float(p[slot].sum()),meter_total_kW=float(base[slot]+p[slot].sum()),
                                  start_C=float(t[slot]),end_C=float(t[slot+1]),
                                  **{driver.name:float(p[slot,i]) for i,driver in enumerate(drivers)}))
    csv_out("scenario_summary.csv",summaries)
    csv_out("driver_outcomes.csv",users)
    csv_out("quarter_hour_schedules.csv",intervals)
    csv_out("apartment_inputs.csv",
            [dict(slot=s,time=label(s),nominal_apartment_kW=nominal[s],realized_apartment_kW=base[s],
                  ambient_C=ambient[s],masked_in_missing_case=int(s in MISSING)) for s in range(SLOTS)])
    out=dict(summary=summaries,drivers=len(drivers),policies=POLICIES,cases=8,
             total_requested_kWh=sum(d.request for d in drivers))
    (DATA/"results.json").write_text(json.dumps(out,indent=2)+"\n")
    print(f"{len(summaries)} runs, {len(intervals)} 15-minute dispatch rows and {len(users)} driver outcomes.")


if __name__=="__main__":
    main()
