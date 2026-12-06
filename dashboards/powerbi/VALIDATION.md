# Validation: expected values

Python reference computed from `dashboards/exports/ff-slp-002` (study S3-K3 in focus, 30 replications). With no slicer selected, each measure in Power BI Desktop must show the value below. The DAX was run in Power BI Desktop against the generated model (2026-12-06) and the Focus and transit-time measures below matched these values; after any rebuild, refresh the report and compare again.

| Measure | Expected |
|---|---|
| Focus Cost per Day | 463.2219 |
| Focus Saving % | 0.3456 |
| Focus Investment | 134,800.0000 |
| Focus Department Cost | 109,800.0000 |
| Focus Project Cost | 25,000.0000 |
| Focus Saving per Year | 58,700.1354 |
| Focus Payback Years | 2.2964 |
| Focus Relocated Departments | 3.0000 |
| Focus Relocated Area m2 | 580.0000 |
| Focus Throughput | 842.4333 |
| Focus Lead Time h | 27.0977 |
| Focus Queue Time h | 20.9580 |
| Focus Transit Time min | 11.8420 |
| Focus Transporter Utilization | 0.1746 |
| Focus Empty Distance m | 6,651.3325 |
| Focus Loaded m | 7,225.1075 |
| Focus Empty m Est | 9,250.6977 |
| Flow Edges | 13.0000 |
| Flow Units | 7,810.0000 |
| Avg Routed Distance m | 18.4223 |
| Baseline Cost per Day | 707.8058 |

Transit time (S3-K3 selected in the Scenario slicer, paired against S0; values in minutes per batch):

| Measure | Expected |
|---|---|
| Transit Time min Mean | 11.8420 |
| Transit Time Diff vs S0 min | -0.8235 |
| Transit Time Diff CI Low min | -0.8405 |
| Transit Time Diff CI High min | -0.8064 |
| Transit Time Diff Significant | Interval excludes 0 |
