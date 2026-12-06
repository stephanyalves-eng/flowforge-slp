# Bottleneck and S4 (demand sensitivity) report: FF-SLP-002

> **SYNTHETIC data.** Variability, transport and calendar parameters are unvalidated placeholders; added machines are HYPOTHETICAL what-if copies (resource ids `WHATIF-*`), not data. Source: `scripts/run_bottleneck_s4.py` (30 replications, common random numbers, 95% t-intervals, run on 2026-12-06). Full tables: `data/processed/bottleneck_s4/report.md`.

## A. Where is the bottleneck?
Base calendar (2 x 8 h), as-is data, S0 layout:

| Dept | Offered load | Simulated utilization | Mean queue wait per step |
|---|---:|---:|---:|
| D05 | 1.28 | 0.954 | **36.2 h** |
| D06 | 1.11 | 0.944 | **6.6 h** |
| D04 | 0.65 | 0.641 | 0.47 h |
| all others | 0.24 to 0.52 | 0.20 to 0.52 | <= 0.26 h |

**D05 is the bottleneck, D06 the second.** Almost all of the waiting happens in front of these two. Simulated utilization stays below 1 because of downtime and because demand is not fully served (about 848 of 1001 units/day).

### What if capacity matched demand? (hypothetical +1 machine at D05, +2 at D06; offered load 0.64 and 0.74)

| Metric (base calendar) | As-is S0 | With extra machines S0 |
|---|---:|---:|
| Throughput, units/day | 847.8 [840, 855] | 988.9 [975, 1003] |
| Lead time, h | 28.7 | 7.5 |
| Queue time, h | 22.6 | 1.3 |
| Batches still in system at end | 97 | 14 |

With the bottleneck relieved the layout effect is still small: S2 vs S0 changes throughput by +0.17 units/day (CI [-0.03, 0.37], includes 0) and lead time by -0.020 h (about 1.2 min of 7.5 h; CI excludes 0). It still cuts loaded distance by about 33% (6520 to 4396 m/day) and handling cost by about 32% (709 to 479 per day). So relieving D05/D06 is worth far more than the layout for flow metrics, and the layout gain is almost entirely a handling-cost gain. This conclusion rests on placeholder times and on what-if capacity; it is not a recommendation to buy machines.

## B. S4: demand sensitivity (Phase 3 objective, weights as before)
Demand and flows are scaled together; the optimization is re-run for each factor and the nominal S2 layout (relocate D05, D08, D09) is cross-evaluated.

| Demand factor | Re-optimized layout | Regret of nominal S2 (Z) |
|---:|---|---:|
| 0.5 | baseline (no moves) | 0.285 |
| 0.6 | baseline (no moves) | 0.114 |
| 0.7 to 1.5 | relocate D05, D08, D09 (= nominal S2) | 0 |

- Under the placeholder weights, the S2 layout is optimal for every demand from **x0.7 to x1.5** (the largest range tested). Below about x0.65 the relocation cost is not repaid within the 240-day horizon and the baseline wins. The exact threshold lies between 0.6 and 0.7 and depends on the placeholder relocation cost and horizon.
- Re-optimizing never changed the layout inside that range, so the S2 conclusion is robust to +/-30% demand in this model but not to changes in the relocation cost, horizon or weights (see the Phase 3 weight sensitivity).
- Z is normalized per factor, so it is not comparable across factors; handling cost per day is (baseline 566 / 708 / 849 per day at x0.8 / 1 / 1.2; S2 381 / 476 / 571).

### Simulated effect of demand (S0, S2, and the re-optimized layout S4R, which equals S2 here)
Base calendar (2 x 8 h): throughput saturates near 860 units/day for demand x1.1 and x1.2 (D05 is the limit), while lead time grows from 14.0 h (x0.8) to 28.7 h (x1) and 45.2 h (x1.2) and the backlog from 28 to 97 to 205 batches. At x0.8 the maximum offered load is still 1.03.

3-shift calendar: demand x0.8 and x1 are served (throughput 802 and 994 units/day, lead time 7.5 h and 9.4 h); x1.2 reaches offered load 1.03, throughput 1151 units/day and lead time 16.2 h with a growing backlog.

In every demand case the paired differences between layouts stay as in Phase 4: distance and handling cost fall by about 30%; throughput does not change; lead time changes by 0.02 h.

## Not covered
Validation against real data; sensitivity of the layout to changes in weights, relocation cost or horizon at the same time as demand; non-uniform demand shifts (for example one product family only); demand variability within a replication.
