"""Draws the made-up sample invoices of this folder."""

import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
CSS = """
body { font: 14px sans-serif; margin: 40px; color: #222; background: #fff }
table { width: 100%; border-collapse: collapse; margin: 24px 0 }
td, th { border: 1px solid #888; padding: 7px; text-align: start }
.sum { width: 45%; margin-inline-start: auto }
"""


def page(direction: str, head: str, columns: list[str], rows: list[list], sums: list[list]) -> str:
    def tr(cells, tag="td"):
        return "<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>"

    return (
        f"<meta charset=utf-8><style>{CSS}</style><body dir={direction}>{head}"
        f"<table>{tr(columns, 'th')}{''.join(map(tr, rows))}</table>"
        f"<table class=sum>{''.join(map(tr, sums))}</table>"
    )


HEBREW = page(
    "rtl",
    "<h2>יבואני הדוגמה בע״מ</h2><p>ח.פ. 000000000</p>"
    "<h3>חשבונית מס 10234</h3><p>תאריך: 14/12/2026</p><p>לכבוד: מסעדה לדוגמה</p>",
    ["#", "תיאור", "כמות", "מחיר ליח׳", "סה״כ"],
    [
        [1, "לה קולאן דומיין דה פוטייר 2023", 12, "62.00", "744.00"],
        [2, "<bdi>Château Exemple Rouge 2021</bdi>", 6, "85.50", "513.00"],
        [3, "בראנקו רזרבה קינטה דה סאייש", 6, "58.00", "348.00"],
        [4, "דמי הובלה", 1, "60.00", "60.00"],
    ],
    [
        ["סה״כ לפני מע״מ", "1,665.00"],
        ["מע״מ 18%", "299.70"],
        ["סה״כ לתשלום", "₪1,964.70"],
    ],
)
PHOTO = page(
    "ltr",
    "<h2>Vino Esempio Ltd</h2><h3>Tax Invoice 77-018</h3><p>Date: 20.12.2026</p>",
    ["Description", "Qty", "Price incl. VAT", "Total"],
    [
        ["Venturini Soave Classico DOC 750ml", 6, "70.80", "424.80"],
        ["Barolo Esempio 2019 Magnum 1.5L", 2, "354.00", "708.00"],
        ["Discount 5%", "", "", "-56.64"],
    ],
    [["Before VAT", "912.00"], ["VAT 18%", "164.16"], ["Total", "1,076.16"]],
)

if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        tab = browser.new_page(viewport={"width": 800, "height": 700}, device_scale_factor=1.5)
        tab.set_content(HEBREW)
        tab.pdf(path=HERE / "invoice_hebrew.pdf", format="A4")
        tab.set_content(PHOTO)
        shot = Image.open(io.BytesIO(tab.screenshot())).convert("RGB")
        browser.close()
    photo = shot.rotate(2.5, expand=True, fillcolor=(120, 105, 90), resample=Image.BICUBIC)
    photo.save(HERE / "invoice_photo.jpg", quality=70)
