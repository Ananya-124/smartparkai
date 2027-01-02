from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.v1 import require
from app.db.models import Facility
from app.db.base import utc_now
from app.db.session import get_db
from app.schemas import analytics as s
from app.services import parking_analytics as service
from app.services.pklot_demo_reference import demo_summary

router = APIRouter(prefix="/api/v1", tags=["parking analytics"])
DB = Annotated[Session, Depends(get_db)]
Date = Annotated[AwareDatetime | None, Query()]
Period = Literal["hour", "day", "week"]


@router.get("/demo/pklot-sunny-reference")
def pklot_demo_reference_summary():
    return demo_summary()


def window(start, end, days=30):
    now = utc_now()
    end = min(end.astimezone(timezone.utc), now) if end else now
    start = start.astimezone(timezone.utc) if start else end - timedelta(days=days)
    if start >= end or end - start > timedelta(days=366):
        raise HTTPException(422, "Date range must be positive and at most 366 days.")
    return start, end


def read(db, facility_id, start, end):
    try:
        return service.observations(db, facility_id, start, end)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


def snapshot(o):
    return {"at": o.at, "available": o.available, "occupied": o.occupied, "uncertain": o.uncertain,
            "percentage": o.percentage, "source": o.source}


def peak(items):
    groups = {}
    for o in items:
        if o.percentage is not None:
            groups.setdefault(o.at.hour, []).append(o)
    candidates = []
    for hour, values in groups.items():
        days = len({o.at.date() for o in values})
        if days >= 3 and len(values) >= 3:
            candidates.append(dict(hour_utc=hour, percentage=100 * sum(o.occupied for o in values) /
                sum(o.confirmed for o in values), observations=len(values), days=days))
    return max(candidates, key=lambda p: p["percentage"]) if candidates else None


def summary(db, facility, start, end):
    items = read(db, facility.id, start, end)
    return dict(facility_id=facility.id, facility_name=facility.name,
        capacity=service.facility_capacity(db, facility.id), source=items[0].source if items else None,
        observation_count=len(items), latest=snapshot(items[-1]) if items else None,
        daily=service.aggregate(items, "day"), weekly=service.aggregate(items, "week"),
        peak=peak(items), start=start, end=end)


@router.get("/analytics/overview", response_model=s.AnalyticsOverview)
def overview(db: DB, start: Date = None, end: Date = None):
    start, end = window(start, end)
    facilities = db.scalars(select(Facility).order_by(Facility.id))
    return {"facilities": [summary(db, f, start, end) for f in facilities]}


@router.get("/analytics/facilities/{facility_id}", response_model=s.FacilityAnalytics)
def facility_analytics(facility_id: int, db: DB, start: Date = None, end: Date = None):
    facility = require(db, Facility, facility_id)
    start, end = window(start, end)
    return summary(db, facility, start, end)


@router.get("/analytics/facilities/{facility_id}/history", response_model=s.History)
def history(facility_id: int, db: DB, start: Date = None, end: Date = None, period: Period = "hour"):
    require(db, Facility, facility_id)
    start, end = window(start, end)
    return dict(facility_id=facility_id, period=period,
                points=service.aggregate(read(db, facility_id, start, end), period))


@router.get("/predictions/facilities/{facility_id}", response_model=s.Forecast)
def prediction(facility_id: int, db: DB, horizon: Literal[30, 60, 120] | None = None):
    require(db, Facility, facility_id)
    now = utc_now()
    items = read(db, facility_id, now - timedelta(days=90), now)
    capacity = service.facility_capacity(db, facility_id)
    result = service.forecast(items, capacity, now, (horizon,) if horizon else service.HORIZONS)
    return {**result, "facility_id": facility_id, "capacity": capacity,
            "source": items[0].source if items else None, "history": service.aggregate(items, "hour")}


@router.get("/predictions/facilities/{facility_id}/evaluation", response_model=s.Evaluation)
def evaluation(facility_id: int, db: DB, start: Date = None, end: Date = None):
    require(db, Facility, facility_id)
    start, end = window(start, end, 90)
    items = read(db, facility_id, start, end)
    return {**service.evaluate(items, service.facility_capacity(db, facility_id)), "facility_id": facility_id}
