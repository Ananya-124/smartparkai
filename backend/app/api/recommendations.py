from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.v1 import require
from app.db import models as m
from app.db.base import utc_now
from app.db.session import get_db
from app.schemas import recommendations as s
from app.services import parking_recommendations as service

router = APIRouter(prefix="/api/v1/recommendations", tags=["parking recommendations"])
DB = Annotated[Session, Depends(get_db)]
TextFilter = Annotated[str | None, Query(min_length=1, max_length=50)]
RANKING = ("Eligible public facilities first, then preferred facility, confirmed compatible "
           "available slots descending, observed occupancy ascending, and newest observation.")

def visible_facility(db, facility_id):
    facility = require(db, m.Facility, facility_id)
    if facility.access_type in ("private", "permit_required"):
        raise HTTPException(404, "Facility is unavailable for public recommendations.")
    return facility


def evaluate_all(db, preferences):
    if preferences.preferred_facility_id:
        visible_facility(db, preferences.preferred_facility_id)
    facilities = db.scalars(select(m.Facility).where(m.Facility.access_type.in_(["public", "unknown"])))
    now = utc_now()
    try:
        age = service.freshness_minutes()
        from datetime import timedelta
        items = [service.evaluate_facility(db, f, preferences, now, timedelta(minutes=age)) for f in facilities]
    except ValueError:
        raise HTTPException(503, "Recommendation configuration or data is unavailable.") from None
    return {"items": service.rank(items, preferences.preferred_facility_id),
            "freshness_minutes": age, "ranking": RANKING}


@router.get("", response_model=s.Recommendations)
def list_recommendations(db: DB, vehicle_type: TextFilter = None,
                         preferred_facility_id: Annotated[int | None, Query(gt=0)] = None,
                         accessibility_required: bool = False, parking_category: TextFilter = None):
    if any(value is not None and not value.strip() for value in (vehicle_type, parking_category)):
        raise HTTPException(422, "Preference text cannot be blank.")
    preferences = s.Preferences(vehicle_type=vehicle_type, preferred_facility_id=preferred_facility_id,
                                accessibility_required=accessibility_required, parking_category=parking_category)
    return evaluate_all(db, preferences)


@router.post("/evaluate", response_model=s.Recommendations)
def evaluate_recommendations(payload: s.Preferences, db: DB):
    return evaluate_all(db, payload)


@router.get("/{facility_id}", response_model=s.Recommendation)
def facility_recommendation(facility_id: int, db: DB):
    facility = visible_facility(db, facility_id)
    try:
        return service.evaluate_facility(db, facility, s.Preferences(), utc_now())
    except ValueError:
        raise HTTPException(503, "Recommendation configuration or data is unavailable.") from None
