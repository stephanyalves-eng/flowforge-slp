# Brand assets

SA Design System 2.0, used by the Streamlit app and the Power BI report.

- `tokens.json`: colours, fonts and spacing. `flowforge.ui.theme.load_theme` reads it and the tests
  check WCAG AA contrast (4.5:1) for text and muted text.
- `sa-monogram-c2-forest.svg`: monogram used in the app header and Power BI pages (unmodified).
- Optional `home-hero.jpg` or `home-hero.png`: picture shown on the app Home page.

`.streamlit/config.toml` repeats the palette because Streamlit reads it before Python runs. Two
sidebar colours there (`#EFEBE1`, `#0A4D34`) are derived tints, not tokens.
