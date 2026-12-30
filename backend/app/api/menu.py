"""The printed menu: layout, order, preview, and the PDFs that were produced."""

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload

from app.api.deps import current_user, menu_editor
from app.core.db import get_db
from app.core.storage import Storage, get_storage
from app.core.timeutil import format_date_he
from app.models import GeneratedMenu, MenuListing, MenuSettings, User
from app.pdf.render import RenderError, render_pdf
from app.schemas.menu import (
    ArrangedSectionOut,
    ArrangedWine,
    GeneratedMenuOut,
    MenuOrderIn,
    MenuOut,
    MenuSettingsIn,
    MenuSettingsOut,
)
from app.services.menu_document import (
    arranged_sections,
    build_menu,
    get_menu_settings,
    menu_hash,
    render_html,
)

router = APIRouter(prefix="/menu", tags=["menu"])

HISTORY_LENGTH = 50
# The preview is shown in a sandboxed frame and needs nothing from the network.
PREVIEW_CSP = (
    "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; "
    "style-src 'unsafe-inline'; font-src data:"
)


def _generated_out(m: GeneratedMenu) -> GeneratedMenuOut:
    return GeneratedMenuOut(
        id=m.id,
        created_at=m.created_at,
        created_by=(m.created_by.full_name or m.created_by.email) if m.created_by else None,
        page_format=m.page_format,
        page_count=m.page_count,
        wine_count=m.wine_count,
    )


def _settings_for_update(db: Session, user: User) -> MenuSettings:
    """The settings row, locked. Created if missing, also when two requests race."""
    db.execute(
        insert(MenuSettings)
        .values(id=uuid.uuid4(), restaurant_id=user.restaurant_id, sections=[])
        .on_conflict_do_nothing(index_elements=["restaurant_id"])
    )
    return db.scalars(select(MenuSettings).with_for_update()).one()


@router.get("", response_model=MenuOut)
def get_menu(db: Session = Depends(get_db), _user: User = Depends(current_user)) -> MenuOut:
    settings = get_menu_settings(db)
    history = db.scalars(
        select(GeneratedMenu)
        .options(joinedload(GeneratedMenu.created_by))
        .order_by(GeneratedMenu.created_at.desc())
        .limit(HISTORY_LENGTH)
    ).all()
    current = menu_hash(build_menu(db, settings), settings)
    return MenuOut(
        settings=MenuSettingsOut.model_validate(settings),
        sections=[
            ArrangedSectionOut(
                name=s.name,
                by_country=s.by_country,
                wines=[
                    ArrangedWine(
                        listing_id=w.listing.id,
                        producer=w.producer,
                        name=w.name,
                        vintage=w.vintage,
                        country=w.country,
                        sold_out=w.listing.sold_out,
                    )
                    for w in s.wines
                ],
            )
            for s in arranged_sections(db, settings)
        ],
        history=[_generated_out(m) for m in history],
        up_to_date=bool(history) and history[0].content_hash == current,
    )


@router.put("/settings", response_model=MenuSettingsOut)
def update_settings(
    body: MenuSettingsIn, db: Session = Depends(get_db), user: User = Depends(menu_editor)
) -> MenuSettings:
    settings = _settings_for_update(db, user)
    for field, value in body.model_dump().items():
        setattr(settings, field, value)
    db.commit()
    return settings


@router.put("/order", status_code=status.HTTP_204_NO_CONTENT)
def update_order(
    body: MenuOrderIn, db: Session = Depends(get_db), user: User = Depends(menu_editor)
) -> None:
    """Order of sections and of the wines in them. 409 if the menu changed in the meantime."""
    settings = _settings_for_update(db, user)
    ids = [i for s in body.sections for i in s.listing_ids]
    listings = {
        m.id: m
        for m in db.scalars(select(MenuListing).where(MenuListing.id.in_(ids)).with_for_update())
    }
    current = {w.listing.id: s.name for s in arranged_sections(db, settings) for w in s.wines}
    if current != {i: s.name for s in body.sections for i in s.listing_ids}:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="menu_changed")
    for section in body.sections:
        for position, listing_id in enumerate(section.listing_ids, start=1):
            listings[listing_id].display_order = position * 10
    settings.sections = [{"name": s.name, "by_country": s.by_country} for s in body.sections]
    db.commit()


@router.get("/preview", response_class=HTMLResponse)
def preview(db: Session = Depends(get_db), _user: User = Depends(current_user)) -> HTMLResponse:
    settings = get_menu_settings(db)
    html = render_html(build_menu(db, settings), settings, preview=True)
    return HTMLResponse(
        html, headers={"Content-Security-Policy": PREVIEW_CSP, "Cache-Control": "no-store"}
    )


@router.post("/pdfs", response_model=GeneratedMenuOut, status_code=status.HTTP_201_CREATED)
def generate(
    db: Session = Depends(get_db),
    user: User = Depends(menu_editor),
    storage: Storage = Depends(get_storage),
) -> GeneratedMenuOut:
    settings = get_menu_settings(db)
    menu = build_menu(db, settings)
    if not menu.wine_count:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="menu_empty")
    try:
        pdf = render_pdf(render_html(menu, settings, preview=False))
    except RenderError:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, detail="menu_render_failed"
        ) from None
    generated = GeneratedMenu(
        id=uuid.uuid4(),
        restaurant_id=user.restaurant_id,
        page_format=settings.page_format,
        page_count=pdf.page_count,
        wine_count=menu.wine_count,
        content_hash=menu_hash(menu, settings),
        created_by_id=user.id,
    )
    generated.file_key = f"menus/{user.restaurant_id}/{generated.id}.pdf"
    storage.save(generated.file_key, pdf.data)
    db.add(generated)
    db.commit()
    return _generated_out(generated)


@router.get("/pdfs/{menu_id}/file")
def download(
    menu_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(current_user),
    storage: Storage = Depends(get_storage),
) -> Response:
    generated = db.get(GeneratedMenu, menu_id)  # scoped to the restaurant
    try:
        data = storage.read(generated.file_key) if generated else None
    except FileNotFoundError:
        data = None
    if generated is None or data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="menu_file_not_found")
    date = format_date_he(generated.created_at).replace("/", "-")
    name = quote(f"תפריט יין {date}.pdf")
    return Response(
        data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename=\"menu-{date}.pdf\"; filename*=UTF-8''{name}",
            "Cache-Control": "private, no-store",
        },
    )
