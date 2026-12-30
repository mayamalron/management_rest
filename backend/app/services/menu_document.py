"""Turns the menu listings into the document that is previewed and printed."""

import base64
import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup
from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager

from app.core.config import get_settings
from app.models import MenuListing, MenuSettings, PageFormat, Wine, WineColor

# Section order until the restaurant changes it.
COLOR_ORDER = [
    WineColor.white,
    WineColor.sparkling,
    WineColor.rose,
    WineColor.orange,
    WineColor.red,
    WineColor.dessert,
    WineColor.fortified,
]
# New sections this long or longer get country headings.
COUNTRY_HEADINGS_FROM = 9

SIZE_NAMES = {187: "רבע בקבוק", 375: "חצי בקבוק", 1500: "מגנום", 3000: "דאבל מגנום"}


@dataclass(frozen=True)
class Row:
    parts: list[str]
    bottle: str
    glass: str | None


@dataclass(frozen=True)
class Group:
    country: str | None
    wines: list[Row]


@dataclass(frozen=True)
class Section:
    name: str
    groups: list[Group]


@dataclass(frozen=True)
class Menu:
    title: str
    sections: list[Section]

    @property
    def wine_count(self) -> int:
        return sum(len(g.wines) for s in self.sections for g in s.groups)


@dataclass(frozen=True)
class ArrangedSection:
    """A section with all its wines, sold out or not, in menu order."""

    name: str
    by_country: bool
    wines: list[Wine]


def get_menu_settings(db: Session) -> MenuSettings:
    """The restaurant's settings, or unsaved defaults."""
    found = db.scalar(select(MenuSettings))
    return found or MenuSettings(
        title=MenuSettings.title.default.arg,
        page_format=PageFormat.booklet_a5,
        width_mm=None,
        height_mm=None,
        sections=[],
    )


def country_groups(wines: Sequence[Wine]) -> list[tuple[str | None, list[Wine]]]:
    """By country, in order of first appearance. Wines without a country come first."""
    groups: dict[str | None, list[Wine]] = {None: []}
    for w in wines:
        groups.setdefault(w.country, []).append(w)
    return [(c, ws) for c, ws in groups.items() if ws]


def arranged_sections(db: Session, settings: MenuSettings) -> list[ArrangedSection]:
    stmt = (
        select(Wine)
        .join(Wine.listing)
        .options(contains_eager(Wine.listing))
        .where(Wine.archived_at.is_(None), MenuListing.is_active)
        .order_by(MenuListing.display_order, Wine.producer, Wine.name, Wine.id)
    )
    by_name: dict[str, list[Wine]] = {}
    for w in db.scalars(stmt):
        by_name.setdefault(w.listing.section, []).append(w)

    saved = {s["name"]: (i, s["by_country"]) for i, s in enumerate(settings.sections)}

    def position(name: str) -> tuple[int, int, str]:
        if name in saved:
            return (0, saved[name][0], name)
        return (1, min(COLOR_ORDER.index(w.color) for w in by_name[name]), name)

    result = []
    for name in sorted(by_name, key=position):
        wines = by_name[name]
        by_country = saved[name][1] if name in saved else len(wines) >= COUNTRY_HEADINGS_FROM
        if by_country:
            wines = [w for _, group in country_groups(wines) for w in group]
        result.append(ArrangedSection(name, by_country, wines))
    return result


def _typography(text: str) -> str:
    """Hebrew geresh and gershayim instead of straight or curly quotes."""
    text = re.sub(r"(?<=[א-ת])['’‘`´]", "׳", text)
    return re.sub(r'(?<=[א-ת])["”“](?=[א-ת])', "״", text)


def format_price(price: Decimal) -> str:
    """As printed on the menu: no currency sign, and decimals only if there are any."""
    return f"{price:.0f}" if price == price.to_integral_value() else f"{price:.2f}"


def _row(w: Wine, by_country: bool) -> Row:
    parts = [f"{w.name} {w.vintage}" if w.vintage else w.name, w.producer]
    if w.bottle_size_ml != 750:
        parts.append(SIZE_NAMES.get(w.bottle_size_ml, f'{w.bottle_size_ml} מ"ל'))
    for value in (w.grapes, w.region):
        parts += [p.strip() for p in (value or "").split(",") if p.strip()]
    if not w.region and not by_country and w.country:
        parts.append(w.country)
    listing = w.listing
    return Row(
        parts=[_typography(p) for p in parts],
        bottle=format_price(listing.bottle_price),
        glass=format_price(listing.glass_price) if listing.glass_price is not None else None,
    )


def build_menu(db: Session, settings: MenuSettings) -> Menu:
    """What gets printed: wines on the menu that are not sold out."""
    sections = []
    for s in arranged_sections(db, settings):
        wines = [w for w in s.wines if not w.listing.sold_out]
        if not wines:
            continue
        groups = country_groups(wines) if s.by_country else [(None, wines)]
        sections.append(
            Section(
                _typography(s.name),
                [
                    Group(c and _typography(c), [_row(w, s.by_country) for w in ws])
                    for c, ws in groups
                ],
            )
        )
    return Menu(title=_typography(settings.title), sections=sections)


# --- HTML -------------------------------------------------------------------------------

# Page size and whether pages are folded into a booklet.
_A5 = (148, 210)
_FOLDED = {PageFormat.booklet_a5, PageFormat.booklet_a4}


def _page_size(s: MenuSettings) -> tuple[float, float]:
    if s.page_format == PageFormat.a4:
        return (210, 297)
    if s.page_format == PageFormat.booklet_a4:
        return (148.5, 210)  # half of a landscape A4
    if s.page_format == PageFormat.custom:
        return (s.width_mm, s.height_mm)
    return _A5


# Raise when the design changes, so PDFs in the old design show as out of date.
DESIGN_VERSION = 2


def menu_hash(menu: Menu, settings: MenuSettings) -> str:
    content = [DESIGN_VERSION, asdict(menu), settings.page_format, _page_size(settings)]
    return hashlib.sha256(json.dumps(content, ensure_ascii=False).encode()).hexdigest()


FONT_FORMATS = {".woff2": "woff2", ".woff": "woff", ".otf": "opentype", ".ttf": "truetype"}


def _font_face(family: str, weight: int, path: Path) -> str:
    data = base64.b64encode(path.read_bytes()).decode()
    fmt = FONT_FORMATS[path.suffix.lower()]
    return (
        f'@font-face {{ font-family: "{family}"; font-weight: {weight}; '
        f'src: url("data:font/{path.suffix[1:].lower()};base64,{data}") format("{fmt}"); }}'
    )


def _font_css(folder: Path) -> str:
    """Heebo is in the repo; Simpler is licensed and used only if its files were added."""
    faces = [
        _font_face(
            f"Menu Heebo {script}", weight, folder / f"heebo-{script.lower()}-{weight}-normal.woff2"
        )
        for script in ("Hebrew", "Latin")
        for weight in (400, 700)
    ]
    for weight, style in ((400, "regular"), (700, "bold")):
        for path in sorted(folder.iterdir()):
            name = path.stem.lower()
            if (
                path.suffix.lower() in FONT_FORMATS
                and "simpler" in name
                and style in name
                and not any(x in name for x in ("semi", "mono"))
            ):
                faces.append(_font_face("Simpler", weight, path))
                break
    return "\n".join(faces)


def render_html(menu: Menu, settings: MenuSettings, *, preview: bool) -> str:
    """One self-contained page. A preview shows the pages in reading order, not fold order."""
    folder = Path(get_settings().menu_templates_dir) / "default"
    env = Environment(
        loader=FileSystemLoader(folder),
        autoescape=select_autoescape(["html", "html.j2"], default=True),
        undefined=StrictUndefined,
        trim_blocks=True,
    )
    width, height = _page_size(settings)
    folded = settings.page_format in _FOLDED
    imposition = "reading"
    if folded and not preview:
        imposition = "spreads" if settings.page_format == PageFormat.booklet_a4 else "fold"
    logo = folder / "assets" / "logo.svg"
    # Only files from the template folder are marked safe; menu text is always escaped.
    return env.get_template("template.html.j2").render(
        menu=menu,
        page={
            "width_mm": width,
            "height_mm": height,
            "scale": round(min(width / _A5[0], height / _A5[1]), 4),
        },
        sheet={
            "width_mm": width * (2 if imposition == "spreads" else 1),
            "height_mm": height,
        },
        imposition=imposition,
        folded=folded,
        font_css=Markup(_font_css(folder / "fonts")),
        css=Markup((folder / "style.css").read_text(encoding="utf-8")),
        script=Markup((folder / "paginate.js").read_text(encoding="utf-8")),
        logo=Markup(logo.read_text(encoding="utf-8")) if logo.exists() else None,
    )
