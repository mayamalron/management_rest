# Menu design reference

Measured from the restaurant's printed wine menu of 01/12/2026 (A5 booklet, exported from Adobe InDesign).

## Page
- A5 portrait (419.528 × 595.276 pt). The file is in fold order: last page, cover, first inside page, and so on.
- Double rule at the top and the bottom of every page: 3 pt, a 2 pt gap, 1 pt. The thick one is on top in both.
  It starts 22.35 pt from the page edge, with 28.35 pt side margins.
- Cover: the BOB logo (85 pt wide) in the middle, "תפריט היין" (12 pt) under it.
- One ink, `#004538`, on white.

## Type
- Simpler **Bold** for everything, on a 16 pt line grid.
- Section heading 18 pt, one empty line before and after. Country heading 14 pt, one empty line before.
- Wine row 10 pt: `name. producer. grapes. region.` and the price right after it, no ₪ and no decimals.
- Rosé and orange have no country headings.

## Rules added for automatic layout
- A heading always stays with its wines, and a wine is never left alone. A country that continues on the
  next page repeats its heading with "(המשך)".
- A booklet is filled up with empty pages to a multiple of 4.
- Text shrinks by up to 10%, only if that saves pages.
- Not in the printed menu: glass price (`כוס 45 / 180`), vintage after the name, and bottle size if it isn't 750 ml.

## Fonts
Simpler is licensed and this repository is public, so its file is not here. Put the Bold file
(`.woff2`, `.otf` or `.ttf`, with "Simpler" and "Bold" in its name) in `fonts/` and it is used at once;
git ignores it. Until then the menu uses Heebo Bold (open licence, included).

## Food menu (same house style)
Seen in the printed food menu; useful for the later kitchen module.
- A5 portrait, Simpler Bold, same green. The logo sits on the top double rule, at the left.
- Rows: `dish. ingredient. ingredient. price`, with the price right after the text.
- Happy hour is printed at the bottom: 18:00-19:00, 30% off all food and wine. Sales (phase 5) and
  margins (phase 6) must therefore use the price actually charged, not the menu price.
