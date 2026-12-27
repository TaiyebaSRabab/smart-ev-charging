# Smart EV charging

[Engineering report](EV_Charging_Study_Revised.pdf) · [Interactive demo](EV_Charging_Dashboard.html) · [Simulation results](data/)

Download the HTML file and open it locally to use the interactive demo.

A smart EV charging scheduler for a synthetic apartment building and 20 electric cars. Compare uncontrolled charging, a 46 kW aggregate EV cap, 15-minute thermal-aware rolling dispatch, and the same rolling controller with a fairness objective.

![Feeder load and transformer temperature under four charging strategies](figures/daily_load_temperature.png)

## What changed for the same 20 cars?

On the simulated 95 °C day without disruptions, rolling control with fairness delivered **96.3% of the requested 482 kWh**. Immediate charging met every request but exceeded the model's 100 °C limit.

| Metric | Baseline | Rolling with fairness | Change |
|---|---:|---:|---:|
| Peak feeder power | Immediate, 186.62 kW | 138.14 kW | 26.0% lower |
| Interval ends above 100 °C | Immediate, 28 | 0 | 28 fewer |
| Largest individual deficit | Rolling, 10.15 kWh | 2.56 kWh | 74.7% lower |
| Drivers below target | Rolling, 3 | 9 | 6 more |

Both rolling schedules missed about 18.03 kWh. Fairness spread the shortage among more drivers. All percentages use unrounded data.

**Counterexample.** Choose Cool and Both disruptions in the dashboard. The fairness objective increased the largest shortfall from 5.21 to 6.34 kWh (+21.5%) despite reducing total unmet energy. The optimizer only knows planned departures until cars actually disconnect.

The study includes 32 matched runs, 640 driver outcomes and 3,072 quarter-hour intervals. All results are synthetic. The thermal ceiling is a study assumption.

## Open the results

- Start with `EV_Charging_Study_Revised.pdf`. It contains the daily schedule, policy comparison, and per-driver fairness results.
- Open `EV_Charging_Dashboard.html` in a browser for an offline heatmap, feeder load and temperature traces, and individual outcomes. Use the selectors to switch among all 32 runs.
- Use `data/scenario_summary.csv` for the high-level comparison, `data/driver_outcomes.csv` for departures and unmet battery energy, and `data/quarter_hour_schedules.csv` for the 3,072 interval rows. Input apartment load and weather are in `data/apartment_inputs.csv`. The 20 synthetic vehicles are individually identified by their arrival, initial battery energy, target and AC charger limit in the outcomes CSV.
- Page 4 compares feeder peaks, fleet deficits and individual shortfalls across disruptions. The figures folder contains PNGs and editable SVGs.

## Run from source

Run these commands from the extracted directory with Python 3.10 or newer.

```sh
python -m pip install -r requirements.txt
python scheduler.py
python verify_results.py
python plot_results.py
python create_dashboard.py
python create_report.py
```

## Dispatch experiment

A common 24-hour profile starts at 16:00. The 20 cars request 482 kWh of battery energy in total. Charger limits range from 7.2 to 11 kW and AC-to-battery efficiency is 92%. Each simulated car can vary its AC draw continuously between zero and its charger limit. All runs share arrivals, requested energy, starting battery energy, synthetic apartment demand and weather. The input generator uses the fixed seed 3373.

- **Immediate.** All present vehicles charge at full rate until their targets are met. The baseline has no coordinated EV cap.
- **Fixed cap.** Earliest declared departure gets first allocation under a 46 kW shared EV cap. The policy is independent of transformer temperature and the apartment meter.
- **Rolling.** A SciPy HiGHS linear program maximizes planned energy with a small preference for earlier dispatch and nearer deadlines. It updates every 15 minutes and applies the first interval of each new plan.
- **Rolling + fairness.** A second optimization pass minimizes the largest predicted individual deficit, with a small tie-breaking preference for earlier charging. Each solve may sacrifice up to 0.25 kWh from the energy-only solution for vehicles currently connected. This allowance is per solve, and does not bound the final-day difference between policies. Under surprise departures, fairness outcomes may deviate from the projected plan.

The first-order thermal model moves a synthetic hot-spot proxy toward ambient plus 55 °C multiplied by the square of feeder kW over 100 kW. Its time constant is 3.1 h and the study ceiling is 100 °C. A 60 °C start and a 95 °C start are compared with identical exogenous conditions. The optimizer uses the maximum of piecewise-linear secants at 10 kW spacing to upper-bound the quadratic rise over its 0–160 kW planning range. The replay evaluates the original quadratic. Temperature is updated exactly for the first-order model with constant interval inputs. The CSV hours above the ceiling counts interval ends above 100 °C and multiplies by 0.25 h.

Thermal-aware policies use current modeled transformer temperature and current apartment demand when available. Future apartment demand is the synthetic baseline plus an 8 kW guard. The same guard replaces a missing current reading. Actual apartment demand is constructed to stay within ±8 kW of the baseline. The ambient curve is available to the controller. The model assumes the synthetic forecast-error bound and thermal proxy hold. Physical deployments require independent model, instrument, and equipment validation.

Cars outside the current connected set are absent from the plan. Early departures are discovered when the vehicle disconnects. In the early-departure scenario, EV03, EV06, EV09 and EV14 depart 45–90 minutes early. The missing-reading scenario hides 11 apartment readings, including a 90-minute block. The combined scenario applies both changes. Metrics are peak modeled temperature, total missed battery energy, biggest individual miss and number below target. All results are simulated. The simplified transformer model excludes top-oil and winding states as separate variables, discrete charger settings, kVA and phase imbalance, hardware protection and sensor errors.

