"""Exact-source PKLot ground-truth reference for the Sunny demo clip only."""

from functools import lru_cache
import hashlib
import json
from pathlib import Path
from datetime import datetime


BACKEND = Path(__file__).resolve().parents[2]
REFERENCE_FILE = BACKEND / "demo_data" / "pklot_sunny_demo_reference.json"
COLORS = {"available": (70, 205, 70), "occupied": (45, 55, 235), "unknown": (0, 210, 255)}


@lru_cache(maxsize=1)
def _reference_data() -> dict:
    return json.loads(REFERENCE_FILE.read_text(encoding="utf-8"))


def video_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def get_reference(path: Path, frame_number: int) -> dict:
    frames = matching_reference_frames(path)
    if frames is None:
        return {"available": False, "reason": "video_mismatch"}
    frame = frames.get(frame_number)
    if frame is None:
        return {"available": False, "reason": "frame_mismatch"}
    return {
        "available": True,
        "label": "PKLot Ground-Truth Reference",
        "source_image": frame["source_image"],
        "source_label_file": frame["source_label_file"],
        "perceptual_hash_distance": frame["perceptual_hash_distance"],
        "mean_absolute_pixel_error_rgb": frame["mean_absolute_pixel_error_rgb"],
        "total_spaces": frame["total_spaces"],
        "known_spaces": frame["known_spaces"],
        "available_spaces": frame["available"],
        "occupied_spaces": frame["occupied"],
        "unknown_spaces": frame["unknown"],
        "spaces": frame["spaces"],
    }


def matching_reference_frames(path: Path) -> dict[int, dict] | None:
    """Return exact, frame-indexed references only for the verified demo video."""
    stat = path.stat()
    return _matching_reference_frames(str(path.resolve()), stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=32)
def _matching_reference_frames(path: str, size: int, modified_ns: int) -> dict[int, dict] | None:
    # Uploaded sources are immutable; stat metadata keeps checksum work out of
    # repeated chart polling while still invalidating the cache on replacement.
    path = Path(path)
    data = _reference_data()
    if video_sha256(path) != data["video_sha256"]:
        return None
    return {int(item["frame_number"]): item for item in data["frames"]}


def demo_summary() -> dict:
    """Return actual PKLot labels as explicitly historical demo context."""
    data = _reference_data()
    frames = []
    for frame in data["frames"]:
        filename = Path(frame["source_image"]).stem
        capture_time = datetime.strptime(filename, "%Y-%m-%d_%H_%M_%S")
        frames.append({
            "frame_number": frame["frame_number"],
            "source_capture_time": capture_time.isoformat(sep=" "),
            "source_image": frame["source_image"],
            "total_spaces": frame["total_spaces"],
            "known_spaces": frame["known_spaces"],
            "available": frame["available"],
            "occupied": frame["occupied"],
            "unknown": frame["unknown"],
        })
    ordered = sorted(frames, key=lambda item: item["source_capture_time"])
    count = len(frames)
    latest = ordered[-1]
    return {
        "label": "PKLot historical demo reference",
        "source_site": data["source_site"],
        "weather": data["weather"],
        "capture_date": data["capture_date"],
        "frame_count": count,
        "average_available_per_frame": round(sum(item["available"] for item in frames) / count, 1),
        "average_occupied_per_frame": round(sum(item["occupied"] for item in frames) / count, 1),
        "average_unknown_per_frame": round(sum(item["unknown"] for item in frames) / count, 1),
        "frames": ordered,
        "latest_reference": latest,
        "recommendation_status": "historical_reference_only",
        "recommendation_note": "This 2012 PKLot reference is not current availability. It is not eligible for live parking recommendations.",
    }


def render_reference_image(path: Path, frame_number: int, reference: dict) -> bytes:
    import cv2
    import numpy as np

    capture = cv2.VideoCapture(str(path))
    try:
        capture.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
        ok, frame = capture.read()
    finally:
        capture.release()
    if not ok or frame is None:
        raise ValueError("Could not decode the matched reference frame.")

    height, width = frame.shape[:2]
    overlay = frame.copy()
    polygons = []
    for space in reference["spaces"]:
        polygon = np.asarray(
            [(round(x * (width - 1)), round(y * (height - 1))) for x, y in space["polygon"]],
            dtype=np.int32,
        )
        polygons.append((polygon, space["status"]))
        cv2.fillPoly(overlay, [polygon], COLORS[space["status"]])
    image = cv2.addWeighted(overlay, 0.22, frame, 0.78, 0)
    for polygon, status in polygons:
        cv2.polylines(image, [polygon], True, COLORS[status], max(1, width // 1000), cv2.LINE_AA)

    heading = (f"PKLot Ground-Truth Reference | known {reference['known_spaces']} "
               f"available {reference['available_spaces']} occupied {reference['occupied_spaces']} "
               f"unknown {reference['unknown_spaces']}")
    cv2.rectangle(image, (0, 0), (width, 34), (20, 20, 20), thickness=-1)
    cv2.putText(image, heading, (10, 23), cv2.FONT_HERSHEY_SIMPLEX,
                max(0.45, width / 2400), (255, 255, 255), 1, cv2.LINE_AA)
    ok, encoded = cv2.imencode(".jpg", image)
    if not ok:
        raise ValueError("Could not encode the PKLot reference image.")
    return encoded.tobytes()
