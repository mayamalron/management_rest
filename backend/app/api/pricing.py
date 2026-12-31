"""Pricing help. Not for staff: it shows costs."""

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ai import errors as ai_errors
from app.ai.client import PricingAI, get_pricing_ai
from app.ai.errors import AIError
from app.api.deps import menu_editor
from app.core.db import get_db
from app.core.timeutil import today_local
from app.models import PriceSuggestion, PricingSettings, User, Wine, WineCost
from app.schemas.pricing import (
    CostIn,
    PricingOverview,
    PricingSettingsIO,
    SuggestIn,
    WinePricingDetails,
)
from app.services import pricing as service

router = APIRouter(prefix="/pricing", tags=["pricing"])


def _wine(db: Session, wine_id: uuid.UUID) -> Wine:
    wine = db.scalar(select(Wine).where(Wine.id == wine_id, Wine.archived_at.is_(None)))
    if wine is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")
    return wine


def _details(db: Session, wine_id: uuid.UUID, ai: PricingAI | None) -> WinePricingDetails:
    found = service.details(db, wine_id, ai is not None)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")
    return found


@router.get("", response_model=PricingOverview)
def get_overview(
    db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> PricingOverview:
    return service.overview(db)


@router.put("/settings", response_model=PricingSettingsIO)
def save_settings(
    body: PricingSettingsIO, db: Session = Depends(get_db), user: User = Depends(menu_editor)
) -> PricingSettingsIO:
    values = body.model_dump()
    db.execute(
        insert(PricingSettings)
        .values(id=uuid.uuid4(), restaurant_id=user.restaurant_id, **values)
        .on_conflict_do_update(index_elements=["restaurant_id"], set_=values)
    )
    db.commit()
    return body


@router.get("/wines/{wine_id}", response_model=WinePricingDetails)
def get_wine(
    wine_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
    ai: PricingAI | None = Depends(get_pricing_ai),
) -> WinePricingDetails:
    return _details(db, wine_id, ai)


@router.post(
    "/wines/{wine_id}/costs",
    response_model=WinePricingDetails,
    status_code=status.HTTP_201_CREATED,
)
def add_cost(
    wine_id: uuid.UUID,
    body: CostIn,
    db: Session = Depends(get_db),
    user: User = Depends(menu_editor),
    ai: PricingAI | None = Depends(get_pricing_ai),
) -> WinePricingDetails:
    """A cost entered by hand, for wines without an invoice. Earlier costs are kept."""
    wine = _wine(db, wine_id)
    db.add(
        WineCost(
            restaurant_id=user.restaurant_id,
            wine_id=wine.id,
            unit_cost=body.unit_cost,
            cost_date=today_local(),
        )
    )
    db.commit()
    return _details(db, wine_id, ai)


@router.post("/wines/{wine_id}/suggest", response_model=WinePricingDetails)
def suggest_price(
    wine_id: uuid.UUID,
    body: SuggestIn,
    db: Session = Depends(get_db),
    user: User = Depends(menu_editor),
    ai: PricingAI | None = Depends(get_pricing_ai),
) -> WinePricingDetails:
    """The AI chooses one of the computed prices and explains it. Changes no price."""
    wine = _wine(db, wine_id)
    settings = service.get_pricing_settings(db)
    figures = getattr(service.wine_figures(db, settings, wine_id)[0], body.unit.value)
    options = service.price_options(figures, settings)
    if not any(o.kind != "keep" for o in options) and figures.cost is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="pricing_no_data")
    if ai is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="pricing_ai_not_configured")
    facts = service.suggestion_facts(db, wine, body.unit, figures, options)
    restaurant_id, user_id = user.restaurant_id, user.id
    db.commit()  # don't hold a database connection while the AI thinks
    try:
        reply = ai.advise_price(json.dumps(facts, ensure_ascii=False))
        price = service.check_advice(reply.output, facts)
    except AIError as e:
        code = "pricing_ai_bad_output" if e.code == ai_errors.BAD_OUTPUT else e.code
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=code) from e
    db.add(
        PriceSuggestion(
            restaurant_id=restaurant_id,
            wine_id=wine_id,
            unit=body.unit,
            price=price,
            explanation=reply.output.explanation.strip(),
            facts=facts,
            raw=reply.raw,
            created_by_id=user_id,
        )
    )
    db.commit()
    return _details(db, wine_id, ai)
