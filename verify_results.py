"""Check energy, thermal replay and matched information across saved runs."""
from collections import defaultdict
import csv
from itertools import product

import numpy as np

from scheduler import (DATA, DT, ETA, CEILING_C, FIXED_EV_KW, METER_ERROR_KW, POLICIES,
                       START_TEMPS, EARLY, thermal_next, input_profiles, label)


def read(file):
    with (DATA/file).open(newline="") as f:
        groups=defaultdict(list)
        for row in csv.DictReader(f):
            groups[(row["start"],row["case"],row["policy"])].append(row)
    return groups


def main():
    drivers,nominal,base,ambient=input_profiles()
    runs=read("quarter_hour_schedules.csv")
    outcomes=read("driver_outcomes.csv")
    summary=read("scenario_summary.csv")
    assert len(runs)==len(outcomes)==len(summary)==32
    for start,case,policy in product(START_TEMPS,("nominal","early","missing","combined"),POLICIES):
        key=(start,case,policy)
        group=runs[key]
        by_driver=outcomes[key]
        assert len(group)==96 and len(by_driver)==20
        P=np.asarray([[float(r[d.name]) for d in drivers] for r in group])
        recorded_total=np.asarray([float(r["meter_total_kW"]) for r in group])
        temp0=np.asarray([float(r["start_C"]) for r in group])
        temp1=np.asarray([float(r["end_C"]) for r in group])
        assert np.allclose(recorded_total,base+P.sum(axis=1))
        assert np.allclose(temp1,thermal_next(temp0,ambient,recorded_total))
        assert np.allclose(temp0[1:],temp1[:-1])
        assert temp0[0]==START_TEMPS[start]
        assert np.array_equal([float(r["apartment_kW"]) for r in group],base)
        assert np.array_equal([float(r["ambient_C"]) for r in group],ambient)
        assert np.allclose([float(r["delivered_kWh"]) for r in by_driver],DT*ETA*P.sum(axis=0))
        miss=np.array([float(r["unmet_kWh"]) for r in by_driver])
        assert abs(miss.sum()-float(summary[key][0]["unmet_kWh"]))<1e-8
        assert abs(miss.max()-float(summary[key][0]["worst_kWh"]))<1e-8
        for i,d in enumerate(drivers):
            actual=d.deadline-(EARLY.get(i,0) if case in ("early","combined") else 0)
            item=by_driver[i]
            assert item["actual_departure"]==label(actual)
            assert float(item["initial_kWh"])==d.initial_kWh
            assert float(item["target_kWh"])==d.target_kWh
            assert np.all(P[:,i]<=d.rate_kW+1e-7)
            assert np.allclose(P[:d.arrival,i],0) and np.allclose(P[actual:,i],0)
        if policy=="fixed":
            assert np.max(P.sum(axis=1))<=FIXED_EV_KW+1e-7
        if policy in ("rolling","fair"):
            assert np.max(temp1)<=CEILING_C+1e-6
            for i,row in enumerate(group):
                expected=base[i] if int(row["meter_observed"]) else nominal[i]+METER_ERROR_KW
                assert abs(float(row["planning_apartment_kW"])-expected)<1e-7
        if case in ("early","combined"):
            matched="nominal" if case=="early" else "missing"
            first_early=min(drivers[i].deadline-reduction for i,reduction in EARLY.items())
            reference=runs[(start,matched,policy)]
            for i in range(first_early):
                assert all(abs(float(reference[i][d.name])-P[i,j])<1e-7 for j,d in enumerate(drivers))
    print("Verified 32 matched runs, 640 driver outcomes and 3,072 interval balances.")
    print("Early-departure pairs are identical before the first unexpected disconnection.")


if __name__=="__main__":
    main()
