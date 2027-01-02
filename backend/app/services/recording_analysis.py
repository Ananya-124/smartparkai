"""Consistent, recording-scoped analytics for the existing upload workflow."""
from pathlib import Path

from app.services.pklot_demo_reference import matching_reference_frames


def _row(frame_number, seconds, values, source):
    available = int(values.get("available", 0))
    occupied = int(values.get("occupied", 0))
    unknown = int(values.get("unknown", values.get("uncertain", 0)))
    total = int(values.get("total_spaces", values.get("total", available + occupied + unknown)))
    known = int(values.get("known_spaces", available + occupied))
    return {
        "frame_number": int(frame_number),
        "video_time_seconds": float(seconds),
        "source": source,
        "total_spaces": total,
        "known_spaces": known,
        "available": available,
        "occupied": occupied,
        "unknown": unknown,
        "occupancy_percentage": round(100 * occupied / known, 1) if known else None,
    }


def recording_analysis(path: Path, frames, recording_status: str) -> dict:
    """Prefer exact source-frame ground truth for the designated clip; else use saved AI results."""
    references = matching_reference_frames(path)
    reference_rows = []
    if references is not None:
        for frame in frames:
            reference = references.get(frame.frame_number)
            if reference is not None:
                reference_rows.append(_row(frame.frame_number, frame.video_time_seconds, {
                    "total_spaces": reference["total_spaces"],
                    "known_spaces": reference["known_spaces"],
                    "available": reference["available"],
                    "occupied": reference["occupied"],
                    "unknown": reference["unknown"],
                }, "pklot_ground_truth_reference"))
    if reference_rows:
        rows = reference_rows
        source = "pklot_ground_truth_reference"
        source_label = "PKLot Ground-Truth Reference"
        scope_note = "Only uploaded-video frames with exact verified PKLot source-frame matches are included."
    else:
        rows = []
        for frame in frames:
            spaces = frame.spaces or []
            counts = {name: 0 for name in ("available", "occupied", "uncertain")}
            for space in spaces:
                if space.get("status") in counts:
                    counts[space["status"]] += 1
            rows.append(_row(frame.frame_number, frame.video_time_seconds, {
                "total": len(spaces), "available": counts["available"],
                "occupied": counts["occupied"], "uncertain": counts["uncertain"],
            }, "production_ai"))
        source = "production_ai"
        source_label = "Production AI predictions"
        scope_note = "Counts include accepted production AI bay predictions only; zero detections remain zero."

    if rows:
        means = {key: round(sum(row[key] for row in rows) / len(rows), 1)
                 for key in ("total_spaces", "known_spaces", "available", "occupied", "unknown")}
        peak = max(rows, key=lambda row: (row["available"], -row["frame_number"]))
        if peak["available"] > 0:
            if source == "pklot_ground_truth_reference":
                recommendation = {
                    "status": "historical_reference_only",
                    "frame_number": peak["frame_number"],
                    "video_time_seconds": peak["video_time_seconds"],
                    "available": peak["available"],
                    "message": (f"Within this historical clip, the most available bays occur at "
                                f"{peak['video_time_seconds']:.2f}s ({peak['available']} labeled available). "
                                "This is a reference observation, not current parking guidance."),
                }
            else:
                recommendation = {
                    "status": "recording_observation",
                    "frame_number": peak["frame_number"],
                    "video_time_seconds": peak["video_time_seconds"],
                    "available": peak["available"],
                    "message": (f"The selected clip has its highest accepted available-space count at "
                                f"{peak['video_time_seconds']:.2f}s ({peak['available']} detected). "
                                "This is a recording-only model observation, not a live recommendation."),
                }
        else:
            recommendation = {"status": "no_available_spaces_observed", "frame_number": None,
                              "video_time_seconds": None, "available": 0,
                              "message": "No available spaces were observed in the analyzed frames; no parking recommendation can be made."}
    else:
        means = {key: None for key in ("total_spaces", "known_spaces", "available", "occupied", "unknown")}
        recommendation = {"status": "pending", "frame_number": None, "video_time_seconds": None,
                          "available": None, "message": "Analysis statistics will appear after processing saves sampled frames."}

    return {
        "status": recording_status,
        "source": source,
        "source_label": source_label,
        "scope_note": scope_note,
        "frame_count": len(rows),
        "averages_per_frame": means,
        "recommendation": recommendation,
        "frames": rows,
    }
