from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from app.db import models as m
from app.services.ai.parking_spaces.store import SpaceStore
from app.api.camera_layouts import aspect_ratio_compatible
import app.services.ai.parking_spaces.store as store_module


POLYGON = [[0.1, 0.1], [0.45, 0.1], [0.45, 0.4], [0.1, 0.4]]
SELF_INTERSECTING = [[0.1, 0.1], [0.45, 0.4], [0.1, 0.4], [0.45, 0.1]]


def camera_id(client, suffix="A"):
    facility = client.post("/api/v1/facilities", json={"name": f"Layout {suffix}", "address": "Test"}).json()
    return client.post("/api/v1/cameras", json={
        "facility_id": facility["id"], "name": f"Camera {suffix}", "camera_type": "fixed",
    }).json()["id"]


def reference_bytes(width=100, height=80):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    ok, encoded = cv2.imencode(".png", np.zeros((height, width, 3), dtype=np.uint8))
    assert ok
    return encoded.tobytes()


def upload_reference(client, camera, width=100, height=80, replace=False):
    suffix = "?replace_layout=true" if replace else ""
    return client.put(f"/api/v1/cameras/{camera}/parking-layout/reference-frame{suffix}",
                      content=reference_bytes(width, height), headers={"Content-Type": "image/png"})


def bay(bay_id=None, polygon=None):
    return {"bay_id": bay_id or str(uuid4()), "polygon": polygon or POLYGON}


def test_layout_create_retrieve_and_persist_across_sessions(client, db_session):
    camera = camera_id(client)
    uploaded = upload_reference(client, camera)
    assert uploaded.status_code == 200, uploaded.text
    ref = uploaded.json()
    body = {"reference_width": 100, "reference_height": 80, "active": True,
            "bays": [bay(), bay(polygon=[[.5,.1],[.9,.1],[.9,.4],[.5,.4]])]}
    response = client.put(f"/api/v1/cameras/{camera}/parking-layout", json=body)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["layout_id"] == ref["layout_id"]
    assert saved["camera_id"] == camera and saved["active"] is True
    assert len(saved["bays"]) == 2
    assert client.get(f"/api/v1/cameras/{camera}/parking-layout").json() == saved
    assert client.get(f"/api/v1/cameras/{camera}/parking-layout/reference-frame").headers["content-type"] == "image/jpeg"
    with db_session.begin():
        row = db_session.scalar(select(m.CameraParkingLayout).where(m.CameraParkingLayout.camera_id == camera))
        assert row is not None and len(row.bays) == 2 and row.reference_frame


def test_layout_bay_update_delete_and_camera_isolation(client):
    first, second = camera_id(client, "A"), camera_id(client, "B")
    upload_reference(client, first)
    upload_reference(client, second)
    bay_id = str(uuid4())
    response = client.put(f"/api/v1/cameras/{first}/parking-layout", json={
        "reference_width": 100, "reference_height": 80, "active": True, "bays": [bay(bay_id)],
    })
    assert response.status_code == 200
    updated = client.put(f"/api/v1/cameras/{first}/parking-layout/bays/{bay_id}",
                         json=bay(bay_id, [[.1,.1],[.5,.1],[.5,.45],[.1,.45]]))
    assert updated.status_code == 200
    assert updated.json()["bays"][0]["polygon"][1] == [.5, .1]
    assert client.get(f"/api/v1/cameras/{second}/parking-layout").json()["bays"] == []
    assert client.put(f"/api/v1/cameras/{second}/parking-layout/bays/{bay_id}",
                      json=bay(bay_id, POLYGON)).status_code == 404
    assert client.delete(f"/api/v1/cameras/{first}/parking-layout/bays/{bay_id}").status_code == 204
    empty = client.get(f"/api/v1/cameras/{first}/parking-layout").json()
    assert empty["bays"] == [] and empty["active"] is False


@pytest.mark.parametrize("polygon", [
    [[.1, .1], [.1, .1], [.4, .4]], SELF_INTERSECTING,
    [[-.1, .1], [.4, .1], [.4, .4]], [[.1, .1], [1.1, .1], [.4, .4]],
])
def test_layout_rejects_invalid_polygons(client, polygon):
    camera = camera_id(client)
    upload_reference(client, camera)
    response = client.put(f"/api/v1/cameras/{camera}/parking-layout", json={
        "reference_width": 100, "reference_height": 80, "active": False, "bays": [bay(polygon=polygon)],
    })
    assert response.status_code == 422


def test_layout_requires_reference_frame_and_handles_aspect_change_explicitly(client):
    camera = camera_id(client)
    bay_id = str(uuid4())
    assert client.put(f"/api/v1/cameras/{camera}/parking-layout", json={
        "reference_width": 100, "reference_height": 80, "active": False, "bays": [bay(bay_id)],
    }).status_code == 409
    upload_reference(client, camera)
    assert client.put(f"/api/v1/cameras/{camera}/parking-layout", json={
        "reference_width": 100, "reference_height": 80, "active": True, "bays": [bay(bay_id)],
    }).status_code == 200
    assert upload_reference(client, camera, 80, 100).status_code == 409
    unchanged = client.get(f"/api/v1/cameras/{camera}/parking-layout").json()
    assert unchanged["reference_width"] == 100 and unchanged["bays"][0]["bay_id"] == bay_id
    reset = upload_reference(client, camera, 80, 100, replace=True)
    assert reset.status_code == 200
    cleared = reset.json()
    assert cleared["active"] is False and cleared["bays"] == []
    assert (cleared["reference_width"], cleared["reference_height"]) == (80, 100)


def test_layout_does_not_seed_or_overwrite_ai_detection_store(client, db_session, monkeypatch):
    camera = camera_id(client)
    upload_reference(client, camera)
    configured_id = str(uuid4())
    client.put(f"/api/v1/cameras/{camera}/parking-layout", json={
        "reference_width": 100, "reference_height": 80, "active": True, "bays": [bay(configured_id)],
    })
    monkeypatch.setattr(store_module, "session_factory", lambda: sessionmaker(bind=db_session.get_bind()))
    assert SpaceStore().known(camera) == {}
    assert db_session.scalar(select(m.DetectedParkingSpace).where(m.DetectedParkingSpace.id == configured_id)) is None


def test_resolution_compatibility_is_explicit():
    assert aspect_ratio_compatible(1280, 720, 1920, 1080)
    assert not aspect_ratio_compatible(1280, 720, 720, 1280)
    assert not aspect_ratio_compatible(0, 720, 1280, 720)
