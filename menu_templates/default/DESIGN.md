# Menu design reference

Measured from the restaurant's current printed menu (PDF exported from Adobe InDesign).
The phase 3 template should reproduce this design.

## Page
- 296 × 210 mm landscape (839.055 × 595.276 pt), two columns, right column first (RTL). Made to fold in half.
- Page 1 is the cover: "תפריט היין הקצר" (11 pt), upside down in the middle of the right half; the left half is blank.
- Page 2 is the list. Right column: whites. Left column: sparkling, rosé, orange, red.
- Each column has a double rule at the top and the bottom: one 3 pt line and one 1 pt line, 4 pt apart, the thick one on top. Each rule is about 361 pt wide.

## Color
- One ink for text and rules: RGB 0 / 0.27 / 0.22, about `#004538`. White background.

## Type
- Font: **Simpler**, Regular and Bold.
- Section heading (לבנים, אדום…): Bold 14 pt.
- Country heading (whites and reds only): Bold 11 pt.
- Wine row: Regular 11 pt on 11 pt leading, tracking 0 to 0.09 em.

## Row format
`-name. producer. grapes. region.` with the price at the far left of the column, no ₪ sign and no decimals.
Sparkling, rosé and orange have no country headings, so the country ends the row.
Order within a section is the printed order (`display_order`), not alphabetical.

## Font files
The PDF embeds only a subset of Simpler, so it can't supply the font. Add licensed Regular and Bold
files (WOFF2 or OTF) before phase 3. This repository is public: don't commit the font files here
unless the license allows it.

## Food menu (same house style)
Seen in the printed food menu; useful for the logo and for the later kitchen module.
- A5 portrait, 148 × 210 mm. Simpler Bold, same green.
- The BOB logo sits on the top double rule, at the left. The logo is needed as a vector file (SVG).
- Rows: `dish. ingredient. ingredient. price`, with the price right after the text.
- Happy hour is printed at the bottom: 18:00-19:00, 30% off all food and wine. Sales (phase 5) and
  margins (phase 6) must therefore use the price actually charged, not the menu price.
