from pathlib import Path

from app.services import pklot_demo_reference as reference


def test_pklot_demo_asset_has_verified_ground_truth_per_frame():
    data = reference._reference_data()

    assert data["demo_key"] == "PKLot_Sunny_Demo.mp4"
    assert len(data["frames"]) == 10
    assert all(item["perceptual_hash_distance"] == 0 for item in data["frames"])
    assert all(item["total_spaces"] == 100 for item in data["frames"])
    assert sum(item["available"] for item in data["frames"]) == 256
    assert sum(item["occupied"] for item in data["frames"]) == 736
    assert sum(item["unknown"] for item in data["frames"]) == 8
    assert all(item["total_spaces"] == item["available"] + item["occupied"] + item["unknown"]
               for item in data["frames"])


def test_demo_summary_reports_actual_reference_statistics_and_historical_recommendation_limit():
    summary = reference.demo_summary()

    assert summary["frame_count"] == 10
    assert summary["average_available_per_frame"] == 25.6
    assert summary["average_occupied_per_frame"] == 73.6
    assert summary["average_unknown_per_frame"] == 0.8
    assert summary["latest_reference"]["source_capture_time"] == "2012-09-11 18:18:05"
    assert summary["recommendation_status"] == "historical_reference_only"
    assert "not current availability" in summary["recommendation_note"]


def test_reference_is_gated_by_exact_video_and_frame(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"demo video identity")
    data = reference._reference_data()
    reference._matching_reference_frames.cache_clear()
    monkeypatch.setattr(reference, "video_sha256", lambda _: data["video_sha256"])

    result = reference.get_reference(source, 7)
    assert result["available"] is True
    assert result["label"] == "PKLot Ground-Truth Reference"
    assert result["total_spaces"] == 100
    assert result["available_spaces"] == 24
    assert result["occupied_spaces"] == 75
    assert result["unknown_spaces"] == 1

    assert reference.get_reference(source, 10) == {"available": False, "reason": "frame_mismatch"}
    reference._matching_reference_frames.cache_clear()
    monkeypatch.setattr(reference, "video_sha256", lambda _: "different")
    assert reference.get_reference(source, 7) == {"available": False, "reason": "video_mismatch"}


def test_reference_image_renders_real_ground_truth_on_matching_video_frame(monkeypatch, tmp_path):
    import cv2
    import numpy as np

    source = tmp_path / "one-frame.avi"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"MJPG"), 1, (100, 80))
    if not writer.isOpened():
        return
    writer.write(np.zeros((80, 100, 3), dtype=np.uint8))
    writer.release()
    result = {"available_spaces": 1, "occupied_spaces": 0, "unknown_spaces": 0,
              "known_spaces": 1, "spaces": [
                  {"status": "available", "polygon": [[.1, .1], [.8, .1], [.8, .8], [.1, .8]]}
              ]}

    encoded = reference.render_reference_image(source, 0, result)
    image = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert image.shape == (80, 100, 3)
    assert image[45, 30, 1] > image[45, 30, 2]
