"""Sample unique local recordings into an unlabeled vehicle-box review set."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cv2


BACKEND = Path(__file__).resolve().parents[2]
DEFAULT_RECORDINGS = BACKEND / "recording_storage"
DEFAULT_OUTPUT = BACKEND / "training_data" / "vehicle_detection" / "unlabeled_frames"
VIDEO_SUFFIXES = {".mp4", ".avi", ".mov"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract(recordings: Path, output: Path, interval: float) -> dict:
    if interval <= 0:
        raise ValueError("Sampling interval must be positive.")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Output folder is not empty: {output}")
    output.mkdir(parents=True, exist_ok=True)

    sources: dict[str, Path] = {}
    duplicates = []
    for path in sorted(p for p in recordings.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_SUFFIXES):
        digest = sha256(path)
        if digest in sources:
            duplicates.append({"duplicate_recording": path.relative_to(BACKEND).as_posix(),
                               "same_content_as": sources[digest].relative_to(BACKEND).as_posix(),
                               "sha256": digest})
        else:
            sources[digest] = path

    manifest = {"status": "unlabeled_review_frames", "sampling_interval_seconds": interval,
                "labels": ["car", "motorcycle", "bus", "truck"], "unique_recordings": [],
                "duplicate_files_skipped": duplicates, "image_count": 0}
    for digest, path in sources.items():
        capture = cv2.VideoCapture(str(path))
        if not capture.isOpened():
            raise ValueError(f"Could not open recording: {path.name}")
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if fps <= 0 or total_frames <= 0:
            capture.release()
            raise ValueError(f"Recording has invalid timing metadata: {path.name}")
        next_sample = 0.0
        frame_index = 0
        frames = []
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            timestamp = frame_index / fps
            if timestamp + 1e-9 >= next_sample:
                name = f"{digest[:12]}_f{frame_index:06d}.jpg"
                target = output / name
                if not cv2.imwrite(str(target), frame):
                    capture.release()
                    raise OSError(f"Could not write sampled image: {name}")
                frames.append({"image": name, "frame_index": frame_index,
                               "time_seconds": round(timestamp, 6)})
                next_sample = timestamp + interval
            frame_index += 1
        capture.release()
        manifest["unique_recordings"].append({
            "recording_group": digest[:12],
            "source": path.relative_to(BACKEND).as_posix(),
            "sha256": digest,
            "bytes": path.stat().st_size,
            "fps": fps,
            "source_frame_count": total_frames,
            "width": width,
            "height": height,
            "frames": frames,
        })
        manifest["image_count"] += len(frames)

    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", type=Path, default=DEFAULT_RECORDINGS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--interval", type=float, default=1.0, help="Seconds between sampled frames.")
    args = parser.parse_args()
    result = extract(args.recordings.resolve(), args.output.resolve(), args.interval)
    print(json.dumps({"status": result["status"], "unique_recordings": len(result["unique_recordings"]),
                      "duplicate_files_skipped": len(result["duplicate_files_skipped"]),
                      "images": result["image_count"], "output": str(args.output.resolve())}, indent=2))


if __name__ == "__main__":
    main()
