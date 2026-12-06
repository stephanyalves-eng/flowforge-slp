# FlowForge SLP Power BI report

The PBIP project is generated from specifications; do not edit the generated files by hand.
`pbip/` is git-ignored. Layout rules: `LAYOUT_STANDARD.md` (1280 x 720, SA Design System 2.0).

Sources: `model/model_spec.yaml` (tables, columns, relationships), `dax/measures.dax`,
`report/pages.yaml` (Home + 6 pages), `build_chrome.py` (page frame and Home).

Build, from the repository root:

```powershell
py -3.12 -m uv run --python 3.12 python scripts/export_dashboard.py --out dashboards/exports/ff-slp-002
py -3.12 -m uv run --python 3.12 python dashboards/powerbi/build_theme.py
py -3.12 -m uv run --python 3.12 python dashboards/powerbi/build_powerquery.py
py -3.12 -m uv run --python 3.12 python dashboards/powerbi/build_tmdl.py --data-root "$PWD\dashboards\exports\ff-slp-002"
py -3.12 -m uv run --python 3.12 python dashboards/powerbi/check_report.py
```

Open `pbip/FlowForgeSLP.pbip` in Power BI Desktop. The `DataRoot` parameter points to the export folder.

Home picture: save the image as `assets/flowforge-hero-source.png`, run `build_cover.py`, then rebuild.
Without it the Home page shows a Deep Forest panel.

Status: structure and measures are checked statically (`check_report.py`). The DAX was not run in Power BI
Desktop here; `VALIDATION.md` lists the expected values to compare after opening the report.
