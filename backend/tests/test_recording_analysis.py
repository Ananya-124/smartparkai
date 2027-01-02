import csv
from io import StringIO
from types import SimpleNamespace
from uuid import uuid4

from app.db import models as m
from app.db.recordings import Recording, RecordingFrame
from app.services import recording_analysis as analysis_service
from app.services.recorded_video import RecordingConfig
from app.api import recordings as recording_api


def test_exact_demo_reference_is_preferred_and_recommendation_is_historical(monkeypatch, tmp_path):
    references = {
        0: {"total_spaces": 100, "known_spaces": 99, "available": 23, "occupied": 76, "unknown": 1},
        1: {"total_spaces": 100, "known_spaces": 100, "available": 32, "occupied": 67, "unknown": 1},
    }
    monkeypatch.setattr(analysis_service, "matching_reference_frames", lambda _: references)
    frames = [SimpleNamespace(frame_number=n, video_time_seconds=float(n),
                              spaces=[{"status": "uncertain"}]) for n in range(2)]
    result = analysis_service.recording_analysis(tmp_path / "verified.mp4", frames, "completed")
    assert result["source"] == "pklot_ground_truth_reference"
    assert result["frame_count"] == 2
    assert result["averages_per_frame"]["available"] == 27.5
    assert result["recommendation"]["frame_number"] == 1
    assert result["recommendation"]["status"] == "historical_reference_only"
    assert "not current parking guidance" in result["recommendation"]["message"]


def test_unmatched_video_uses_only_saved_production_ai_results(monkeypatch, tmp_path):
    monkeypatch.setattr(analysis_service, "matching_reference_frames", lambda _: None)
    frames = [SimpleNamespace(frame_number=4, video_time_seconds=4.0, spaces=[
        {"status": "available"}, {"status": "occupied"}, {"status": "uncertain"},
    ])]
    result = analysis_service.recording_analysis(tmp_path / "other.mp4", frames, "completed")
    assert result["source"] == "production_ai"
    assert result["frames"][0] == {
        "frame_number": 4, "video_time_seconds": 4.0, "source": "production_ai",
        "total_spaces": 3, "known_spaces": 2, "available": 1, "occupied": 1,
        "unknown": 1, "occupancy_percentage": 50.0,
    }


def test_analysis_and_downloadable_report_endpoints(client, db_session, monkeypatch, tmp_path):
    facility = m.Facility(name="Analysis report", address="Test")
    db_session.add(facility); db_session.flush()
    recording_id = str(uuid4())
    folder = tmp_path / recording_id
    folder.mkdir()
    (folder / "source.mp4").write_bytes(b"report source fixture")
    row = Recording(id=recording_id, facility_id=facility.id, camera_id=None, filename="sample.mp4",
        extension=".mp4", size_bytes=10, fps=1, frame_count=1, width=100, height=80,
        status="completed", error=None, sampled_frames=1, total_spaces=3, available=1, occupied=1,
        uncertain=1, occupancy_percentage=50)
    db_session.add(row)
    db_session.add(RecordingFrame(recording_id=recording_id, frame_number=4, video_time_seconds=4,
        spaces=[{"space_id": "a", "status": "available"}, {"space_id": "b", "status": "occupied"},
                {"space_id": "c", "status": "uncertain"}]))
    db_session.commit()
    monkeypatch.setattr(recording_api, "recording_config", lambda: RecordingConfig(tmp_path, 1024, 1, 1))
    monkeypatch.setattr(analysis_service, "matching_reference_frames", lambda _: None)

    result = client.get(f"/api/v1/recordings/{recording_id}/analysis")
    assert result.status_code == 200 and result.json()["source"] == "production_ai"
    response = client.get(f"/api/v1/recordings/{recording_id}/analysis-report")
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/csv")
    report = list(csv.DictReader(StringIO(response.text)))
    assert len(report) == 1
    assert report[0]["source"] == "Production AI predictions"
    assert [report[0][key] for key in ("available", "occupied", "unknown")] == ["1", "1", "1"]
