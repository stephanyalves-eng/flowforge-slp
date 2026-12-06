# Olist Supplier Lens: design and QA checklist

SDL standard checklist (`reference/DESIGN_QA_CHECKLIST.md`), run on the Olist report.

- **Checked:** 2026-12-01, in Power BI Desktop (Microsoft Store edition), by Claude: on-screen inspection of all seven pages at 1280 x 720 and DAX queries through the modeling MCP.
- **Ticked items** were checked on the real report. Unticked items were not checked, or are not met.
- **Screenshots** are in [screenshots/](screenshots).

## Data and measures
- [x] Every KPI on the six base pages equals the Python reference computed from `dashboard/data`; see [VALIDATION.md](VALIDATION.md).
- [x] A full refresh from `DataRoot` loads all 13 tables (6 CSV tables, Date, 6 weight parameters).
- [x] Score Weights: with the default weights the score equals the pipeline score for every seller, and the KPIs show 60 priority sellers, 100% kept and a tier C cut of 33.4. With 60/10/10/10/5/5 the page shows 56, 82% and 28.0, as in Python.
- [x] Top-N tables rank before their visual filter only through measures that are blank outside the filter (Material HHI, Priority Spend), so no rows are lost.
- [ ] The weight sliders start on the default value, but the filter pane reads "is (All)": the measures fall back to the default weight, so every figure is right; only the filter card shows it.
- [ ] Every slicer combination was not operated on screen.

## Brand and layout (Stephany Alves Design System)
- [x] The palette comes only from `tokens.json` (same theme generator as P1 and P4).
- [x] Pages are Ivory, cards are paper with a hairline border, the header band is Deep Forest, the Home cover is the author's illustration with the three stages named on its strip.
- [x] Fonts are IBM Plex Sans in the visuals, Newsreader in the titles, IBM Plex Mono in the weight inputs. No emoji.
- [x] Nothing is clipped or overlapping at 1280 x 720 after the on-screen fixes: shorter Home card texts and taller cards, weight sliders on one panel with room for the handle, narrower measure names in the concentration table, priority table without the state column, Score Weights table widened.
- [x] Bar and column charts carry direct data labels; the dispatch line chart does not start at zero because the change is the point.
- [x] The old seller-versus-logistics table was replaced by a 100% stacked bar (customer outcome by seller dispatch status) with the two remaining figures in a note.
- [x] Chart titles that contain commas are quoted in the page spec (one title had been cut at its comma).
- [ ] Contrast was not recomputed; the theme is the P1 theme with the same tokens.

## Navigation
- [x] Home is first; the navigation tabs mark the current page.
- [x] A Home card (Action Matrix) and the Home button were followed with Ctrl+click in Desktop.
- [ ] Every card and tab was not clicked; tab order and keyboard use were not checked.

## Content and honesty
- [x] The status line and the footer state the source and period on every page.
- [x] The Methodology page states the framing, definitions, default weights, the what-if page and the limitations (customer on-time approximation, order-level figures carried from notebook 03).
- [x] The Scorecard and Action Matrix pages keep the pipeline's default weights, so they match the notebooks and the published numbers.

## Accessibility and performance
- [ ] Alt text is in every generated visual but was not read back in Desktop.
- [ ] Performance Analyzer was not run. Every page, Score Weights included, rendered in a few seconds after a slider change.
