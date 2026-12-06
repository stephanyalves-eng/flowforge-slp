# Standard Power BI layout: SIGNAL & STRUCTURE | Synthetic Decision Lab

Adopted 2026-11-22 from the approved SDL Risk report (project 01) as the default layout for the next projects (ADR-015). Everything below was built and opened in Power BI Desktop for SDL Risk; the other projects have not used it yet, so the first reuse may find gaps. Record them in `docs/backlog.md`.

## Contents of this template

| Path | What it is |
|---|---|
| `generators/` | Snapshot of the SDL Risk generators: `build_chrome.py` (header, navigation, Home), `build_pages.py` (pages from a spec), `build_theme.py` (theme from tokens), `build_cover.py` (cover blend), `build_tmdl.py` (writes the PBIP). Project-specific text is listed below. |
| `reference/pages.example.yaml` | The SDL Risk page spec: the frame, slicer, KPI and chart rows with real coordinates. |
| `reference/DESIGN_QA_CHECKLIST.md` | The design QA list used for SDL Risk. |
| `assets/brand/sa-monogram-c2-forest.svg` | Official monogram, used unmodified. |
| `assets/brand/` (cover) | Not included: each project adds its own cover picture as it advances. |

Per rule 11 the code is a copy, not a shared package. Promote it to `packages/` when a second project has used it and the differences are known.

## Canvas and frame (1280 x 720, 16:9)

Page vertical alignment is **Top** (otherwise Desktop leaves a gap above the title band). The page background is Warm Ivory; the area around the page (wallpaper / outspace) is Deep Forest.

| Band | y | Height | Content |
|---|---|---|---|
| Title band | 0 | 56 | One full-width text box, Deep Forest fill, page title centered (Newsreader 18 pt, ivory); monogram (20,4,48x48), "Name / SIGNAL & STRUCTURE" wordmark, Home button (1136,12,124x32) on top |
| Navigation | 58 | 30 | Tab row (20 + i x 168, width 160) with the current page highlighted, data-status chip (860,58,400x30) |
| Slicers | 100 | 58 | Dropdown slicers, 240 wide, 12 px gaps (height 58 so "All" is not cut) |
| KPI row | 164 | 78 | Five cards, 238 wide, 12 px gaps |
| Primary charts | 252 | 204 | Two charts |
| Secondary row | 468 | 216 | Three visuals |
| Footer | 692 | 24 | Synthetic-data notice |

Margins 20 px left and right, 12 px between visuals. Cards: Ivory 2 fill, 1 px Stone border, radius 6, no shadow.

## Pages

1. **Home** (opens first): label chip, hero title and text, cover image on the right (`[640,48,640,328]`, sits under the band), four capability icons, "Navigate the solution" with one card per page (rich text box + icon + transparent ghost button), a data / coverage / model strip.
2. Four to five analysis pages using the frame above, plus an optional hidden drill-through detail page, reached from a table row (its nav entry opens the page whose tables drill through).
3. **Methodology & Definitions** page.

## Rules that carry over

- Colors only from `docs/design-system/tokens.json` (rule 7). Band data colors in order: forest 700, sage 500, ochre (`dv-cat-4`), error 600. Color is never the only encoding.
- Fonts: Newsreader titles, IBM Plex Sans interface, IBM Plex Mono labels; a Segoe UI theme is the fallback for viewers without them.
- Titles on text boxes and chrome visuals are switched off explicitly (the theme turns titles on for every visual).
- Tables: alternating Ivory 2 and Sage 100 rows, Deep Forest headers, horizontal lines only.
- Every visual has alt text; Tab order follows reading order (title, logo, wordmark, Home, navigation, status, slicers, KPIs, charts).
- Synthetic data notice on every page; "risk bands are model outputs, not regulatory findings" style wording adapted to the domain (rule 6).
- No decoration without function: no gradients, shadows or extra icons on cards.

## Desktop behaviours to remember

- A PBIP holds no data: after opening, **Refresh now** (twice if a banner says tables are incomplete) or every visual shows (Blank).
- Ctrl+click follows links in edit mode; the Tab order list runs highest `tabOrder` first.
- Desktop, not hand-written JSON, is the source of truth for formats (button states, images, drill-through, slicer sync).
- Apply-external-changes needs `compatibilityLevel: 1606` in the scratch `database.tmdl`.

## What to change for a new project

Replace in `generators/` and the page spec (search for these):

- Project name, page ids/titles/questions in `pages.yaml`; "SDL RISK | PROJECT 01" label; hero title and text; capability labels and Home card texts and descriptions (`build_chrome.py`, `home_page()` and `NAV`).
- Cover image: add the project's picture under `assets/brand/`, set `HERO_SRC` / `HERO_RES`, run `build_cover.py` to blend its edge into the page background.
- Model/data names in `pages.yaml` (tables, columns, measures) and the footer text.
- Paths and names in `build_tmdl.py` (report name, data root) and the theme name in `build_theme.py`.

Then run the generators, open the report in Desktop, Refresh, and go through `reference/DESIGN_QA_CHECKLIST.md`.
