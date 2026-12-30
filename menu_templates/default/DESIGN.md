# Menu design reference

Measured from the restaurant's printed wine menu of 01/12/2026 (A5 booklet, exported from Adobe InDesign).

## Page
- A5 portrait (419.528 × 595.276 pt). The file is in fold order: last page, cover, first inside page, and so on.
- Double rule at the top and the bottom of every page: 3 pt, a 2 pt gap, 1 pt. The thick one is on top in both.
  It starts 22.35 pt from the page edge, with 28.35 pt side margins.
- Cover: the BOB logo (85 pt wide) in the middle, "תפריט היין" (12 pt) under it.
- One ink, `#004538`, on white.

## Type
Taken from the restaurant's short wine menu (same page and ink):
- Section heading Simpler Bold 14 pt, country heading Bold 11 pt, wine row Simpler **Regular** 11 pt, all on an
  11 pt line grid. One empty line before a heading, none after it. (Heebo is larger than Simpler, so rows are set at 10.5 pt.)
- Wine row: `name. producer. grapes. region.` and the price, no ₪ and no decimals. The prices form a column at
  the far (left) edge of the page.
- Rosé and orange have no country headings.

## Rules added for automatic layout
- A heading always stays with its wines, and a wine is never left alone. A country that continues on the
  next page repeats its heading with "(המשך)".
- A folded booklet has a multiple of 4 pages. There are no empty pages: the lines open up (to 22 pt) until the text
  fills the booklet, and a short menu ends its pages earlier.
- Text shrinks by up to 10%, only if that saves pages.
- Not in the printed menu: glass price (`כוס 45 / 180`), vintage after the name, and bottle size if it isn't 750 ml.

## Fonts
Simpler is licensed and this repository is public, so its file is not here. Put the Regular and
Bold files (`.woff2`, `.otf` or `.ttf`, with "Simpler" and the weight in the name) in `fonts/` and they are used at
once; git ignores them. Until then the menu uses Heebo (open licence, included).

## Food menu (same house style)
Seen in the printed food menu; useful for the later kitchen module.
- A5 portrait, Simpler Bold, same green. The logo sits on the top double rule, at the left.
- Rows: `dish. ingredient. ingredient. price`, with the price right after the text.
- Happy hour is printed at the bottom: 18:00-19:00, 30% off all food and wine. Sales (phase 5) and
  margins (phase 6) must therefore use the price actually charged, not the menu price.
