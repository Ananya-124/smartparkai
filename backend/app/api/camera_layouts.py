"""Administrator-maintained fixed-camera parking bay layouts."""
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1 import require
from app.db import models as m
from app.db.session import get_db
from app.schemas.camera_layouts import (
    CameraParkingLayoutActive,
    CameraParkingLayoutRead,
    CameraParkingLayoutReplace,
    ParkingBayInput,
)
from app.services.ai.parking_spaces.geometry import validate_polygon

router = APIRouter(prefix="/api/v1/cameras/{camera_id}/parking-layout", tags=["camera parking layouts"])
DB = Depends(get_db)
MAX_REFERENCE_BYTES = 8 * 1024 * 1024
MAX_REFERENCE_PIXELS = 32_000_000
MAX_ASPECT_RATIO_DELTA = 0.02


def aspect_ratio_compatible(reference_width: int, reference_height: int, width: int, height: int) -> bool:
    """Normalized coordinates are safe only while the camera aspect is stable."""
    if min(reference_width, reference_height, width, height) <= 0:
        return False
    old_ratio, new_ratio = reference_width / reference_height, width / height
    return abs(new_ratio - old_ratio) / old_ratio <= MAX_ASPECT_RATIO_DELTA


def camera_layout(db: Session, camera_id: int):
    require(db, m.Camera, camera_id)
    return db.scalar(select(m.CameraParkingLayout).where(m.CameraParkingLayout.camera_id == camera_id))


def serialized(layout):
    return {
        "layout_id": layout.id,
        "camera_id": layout.camera_id,
        "reference_width": layout.reference_width,
        "reference_height": layout.reference_height,
        "active": layout.active,
        "has_reference_frame": layout.reference_frame is not None,
        "created_at": layout.created_at,
        "updated_at": layout.updated_at,
        "bays": [{"bay_id": bay.bay_id, "polygon": bay.polygon,
                  "created_at": bay.created_at, "updated_at": bay.updated_at}
                 for bay in sorted(layout.bays, key=lambda item: item.bay_id)],
    }


@router.get("", response_model=CameraParkingLayoutRead)
def get_layout(camera_id: int, db: Session = DB):
    layout = camera_layout(db, camera_id)
    if layout is None:
        raise HTTPException(404, "Camera parking layout not found.")
    return serialized(layout)


@router.get("/reference-frame")
def get_reference_frame(camera_id: int, db: Session = DB):
    layout = camera_layout(db, camera_id)
    if layout is None or layout.reference_frame is None:
        raise HTTPException(404, "Camera layout reference frame not found.")
    return Response(layout.reference_frame, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.put("/reference-frame", response_model=CameraParkingLayoutRead)
async def save_reference_frame(camera_id: int, request: Request, db: Session = DB,
                               replace_layout: bool = False):
    """Save a clean still for the editor; a changed aspect ratio requires explicit reset."""
    require(db, m.Camera, camera_id)
    content_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
    if content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(415, "Upload a JPEG, PNG or WebP reference frame.")
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_REFERENCE_BYTES:
            raise HTTPException(413, "Reference image exceeds 8 MiB.")
    if not raw or len(raw) > MAX_REFERENCE_BYTES:
        raise HTTPException(413 if raw else 422, "Reference image is empty or exceeds 8 MiB.")
    try:
        import cv2
        import numpy as np
        image = cv2.imdecode(np.frombuffer(bytes(raw), dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError
        height, width = image.shape[:2]
        if width > 16384 or height > 16384 or width * height > MAX_REFERENCE_PIXELS:
            raise HTTPException(422, "Reference image dimensions exceed the supported limit.")
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            raise ValueError
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Reference frame could not be decoded.") from None

    layout = db.scalar(select(m.CameraParkingLayout).where(m.CameraParkingLayout.camera_id == camera_id))
    if layout is None:
        layout = m.CameraParkingLayout(id=str(uuid4()), camera_id=camera_id,
                                       reference_width=width, reference_height=height,
                                       active=False, reference_frame=encoded.tobytes())
        db.add(layout)
    else:
        has_bays = bool(layout.bays)
        aspect_changed = not aspect_ratio_compatible(layout.reference_width, layout.reference_height, width, height)
        if has_bays and aspect_changed and not replace_layout:
            raise HTTPException(409, "Camera aspect ratio changed. Explicitly replace the layout before saving this frame.")
        if replace_layout and aspect_changed:
            layout.bays.clear()
            layout.active = False
        layout.reference_width = width
        layout.reference_height = height
        layout.reference_frame = encoded.tobytes()
    db.commit()
    db.refresh(layout)
    return serialized(layout)


@router.put("", response_model=CameraParkingLayoutRead)
def replace_layout(camera_id: int, payload: CameraParkingLayoutReplace, db: Session = DB):
    layout = camera_layout(db, camera_id)
    if layout is None:
        raise HTTPException(409, "Upload a reference frame before saving the camera layout.")
    if (layout.reference_width, layout.reference_height) != (payload.reference_width, payload.reference_height):
        raise HTTPException(409, "Layout dimensions must match the saved reference frame. Upload a new frame explicitly first.")
    if payload.active and layout.reference_frame is None:
        raise HTTPException(409, "An active layout requires a saved reference frame.")
    wanted = {str(item.bay_id): item for item in payload.bays}
    existing = {item.bay_id: item for item in layout.bays}
    conflicts = db.scalars(select(m.CameraParkingBay).where(
        m.CameraParkingBay.bay_id.in_(set(wanted) - set(existing)))).all() if set(wanted) - set(existing) else []
    if conflicts:
        raise HTTPException(409, "A bay ID is already assigned to another camera layout.")
    try:
        for bay_id in set(existing) - set(wanted):
            db.delete(existing[bay_id])
        for bay_id, item in wanted.items():
            bay = existing.get(bay_id)
            if bay is None:
                bay = m.CameraParkingBay(bay_id=bay_id, layout_id=layout.id, polygon=[])
                db.add(bay)
            bay.polygon = [list(point) for point in validate_polygon(item.polygon)]
        layout.active = payload.active
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Layout update conflicted with another camera layout change.") from None
    db.refresh(layout)
    return serialized(layout)


@router.put("/bays/{bay_id}", response_model=CameraParkingLayoutRead)
def update_bay(camera_id: int, bay_id: str, payload: ParkingBayInput, db: Session = DB):
    if bay_id != str(payload.bay_id):
        raise HTTPException(422, "The bay ID in the URL and request must match.")
    layout = camera_layout(db, camera_id)
    if layout is None:
        raise HTTPException(404, "Camera parking layout not found.")
    bay = db.scalar(select(m.CameraParkingBay).where(
        m.CameraParkingBay.layout_id == layout.id, m.CameraParkingBay.bay_id == bay_id))
    if bay is None:
        raise HTTPException(404, "Parking bay not found for this camera.")
    bay.polygon = [list(point) for point in validate_polygon(payload.polygon)]
    db.commit()
    db.refresh(layout)
    return serialized(layout)


@router.delete("/bays/{bay_id}", status_code=204)
def delete_bay(camera_id: int, bay_id: str, db: Session = DB):
    layout = camera_layout(db, camera_id)
    if layout is None:
        raise HTTPException(404, "Camera parking layout not found.")
    bay = db.scalar(select(m.CameraParkingBay).where(
        m.CameraParkingBay.layout_id == layout.id, m.CameraParkingBay.bay_id == bay_id))
    if bay is None:
        raise HTTPException(404, "Parking bay not found for this camera.")
    db.delete(bay)
    if len(layout.bays) <= 1:
        layout.active = False
    db.commit()
    return Response(status_code=204)


@router.patch("", response_model=CameraParkingLayoutRead)
def set_layout_active(camera_id: int, payload: CameraParkingLayoutActive, db: Session = DB):
    layout = camera_layout(db, camera_id)
    if layout is None:
        raise HTTPException(404, "Camera parking layout not found.")
    if payload.active and (layout.reference_frame is None or not layout.bays):
        raise HTTPException(409, "Save a reference frame and at least one bay before activating the layout.")
    layout.active = payload.active
    db.commit()
    db.refresh(layout)
    return serialized(layout)
