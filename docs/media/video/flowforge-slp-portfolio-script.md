# FlowForge SLP portfolio video: narration script

Video: `flowforge-slp-portfolio.mp4` (1920x1080, 30 fps, H.264 High + AAC, 69.5 s).
Narration: ElevenLabs voice "Stephany's clone" (`eleven_multilingual_v2`, speed 1.12), one
continuous take per scene; subtitles placed with the take's character timestamps.
Subtitles: `flowforge-slp-portfolio.en.srt` and `.en.vtt`. Thumbnail: `flowforge-slp-portfolio-thumbnail.png`.
Source of truth for the spoken text: `source/narration.json` (one scene = one take, one cue = one subtitle).
Render instructions: `source/README.md`.

All data is synthetic (dataset FF-SLP-002, seed 20261122) and all prices are fictitious. The video
says so on every screen ("Synthetic data" chip), in the narration and on the end card. No result
is presented as a realized saving.

## Script

| # | Scene | Narration | On screen |
|---|---|---|---|
| 01 | Problem | Every day, a factory moves material between departments, and every trip costs money. | Baseline plan S0 from the Plant Overview page |
| 02 | Problem | So which departments should move, and would the move pay back? | Question as headline |
| 03 | Plant | FlowForge SLP studies that question on a synthetic plant. | Plant Overview KPIs |
| 04 | Plant | It has ten departments, six products and forty-seven material flows. | 10 / 6 / 47 / 3 vehicles; corridor highlighted |
| 05 | Method | Systematic layout planning turns the flows into a from-to matrix. | Card 1: From-To heatmap (SLP Analysis) |
| 06 | Method | CRAFT and a CP-SAT model search for lower handling cost. | Card 2: cost per scenario (Layout Optimizer) |
| 07 | Method | A SimPy simulation tests every layout over thirty replications. | Card 3: confidence intervals (Simulation Lab) |
| 08 | App | The Streamlit app runs the full study and compares eight scenarios. | Layout Optimizer: table, then frontier with S3-K3 star and bar highlighted |
| 09 | Findings | The global optimum cuts planned handling cost by forty-eight percent, but moves seven departments. | Bar chart from `scenarios.csv`, S2 highlighted |
| 10 | Findings | Moving only three cuts it by thirty-five percent. | S3-K3 highlighted in bronze |
| 11 | Findings | At fictitious prices, that pays back in about two point three years. | Payback 2.3 years, investment 134,800 |
| 12 | Simulation | Simulated lead time stays near twenty-seven hours in every layout, because queues dominate. | Offered load chart, D05 and D06 above capacity |
| 13 | Simulation | Transit time per batch falls by less than a minute. | −0.82 min, paired 95% interval excludes zero |
| 14 | Close | FlowForge SLP. Signal and Structure. | End card with the SA monogram |
| 15 | Close | All data in this project is synthetic. | Links and the synthetic-data statement |

About 145 words.

## Evidence for each figure

The build script reads these values from the committed study and stops if a spoken figure no
longer matches (`check_narration` in `source/build_video.py`).

| Figure | Value in the study | File |
|---|---|---|
| 10 departments, 6 products, 47 flows | 10, 6 and 47 rows | `data/synthetic/FF-SLP-002/*.csv` |
| 3 shared vehicles | 3 resources of type transporter | `resources.csv` |
| 8 scenarios | S0, S1, S2, S3-K1/K2/K3/K5/K6 | `data/processed/study/scenarios.csv` |
| 30 replications | `simulation.replications = 30` | `study_meta.json` |
| Global optimum −48%, 7 moves | S2 relative 0.5200, 7 relocated, status OPTIMAL | `scenarios.csv` |
| Three moves −35% | S3-K3 relative 0.6544 (−34.6%), 3 relocated | `scenarios.csv` |
| Proven optimum per budget (on-screen method card) | every S3 point has status OPTIMAL (claim: proven optimal for the integer-scaled model) | `scenarios.csv` |
| Payback about 2.3 years | 2.296 years, investment 134,800, fictitious prices, undiscounted | `financials.csv` |
| Lead time near 27 h in every layout | 27.10 to 27.11 h, overlapping 95% intervals | `simulation_summary.csv` |
| Two overloaded departments | offered load D05 1.28, D06 1.11 | `offered_load.csv` |
| Transit time per batch, under a minute | S3-K3 vs S0: −0.82 min, paired interval excludes zero | `simulation_paired.csv` |

Note: `docs/case-study.md` says "13 material flows", while the dataset has 47 flow records
(product-level). The video uses 47, matching the dataset, the app and `docs/media/posts.md`.
