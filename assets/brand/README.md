# Brand assets (integration placeholder)

The SA personal brand design tokens are **not in this repository**, so the app and the Power BI
guide use a neutral, colour-blind-safe palette (Okabe-Ito) instead of an invented brand palette.

To integrate the brand, add `assets/brand/tokens.json` and the app picks it up automatically
(`flowforge.ui.theme.load_theme`). Expected shape (all keys optional; missing keys keep the
neutral defaults):

```json
{
  "name": "SA",
  "colors": {
    "primary": "#RRGGBB",
    "accent": "#RRGGBB",
    "background": "#RRGGBB",
    "text": "#RRGGBB",
    "categorical": ["#RRGGBB", "#RRGGBB"]
  },
  "font_family": "Font Name"
}
```

Please provide the brand files (tokens, logo, fonts) so they can be wired in; contrast ratios are
checked by the tests (WCAG AA, 4.5:1 for text).
