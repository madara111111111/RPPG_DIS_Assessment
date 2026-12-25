from pathlib import Path
import json
import uuid
import cv2
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from app.config import RESULTS_DIR, TARGET_FPS
from app.vision.roi_extractor import FaceROIExtractor

CHANNELS = ("r_mean", "g_mean", "b_mean")

def _flatten(timestamp, sequence, stats):
    row = {
        "timestamp_seconds": float(timestamp),
        "sequence_number": int(sequence),
        "face_detected": bool(stats["face_detected"]),
        "frame_brightness": stats["frame_brightness"],
        "frame_width": stats["frame_width"],
        "frame_height": stats["frame_height"],
    }
    for roi in ("forehead", "left_cheek", "right_cheek"):
        for key, value in stats[roi].items():
            row[f"{roi}_{key}"] = value
    return row

def save_outputs(rows, analysis_id, source_type, source_fps, target_fps, total_frames):
    out_dir = RESULTS_DIR / analysis_id
    out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    csv_path = out_dir / "rgb_traces.csv"
    df.to_csv(csv_path, index=False)

    fig, axes = plt.subplots(3, 1, figsize=(14, 9), sharex=True)
    for ax, roi in zip(axes, ("forehead", "left_cheek", "right_cheek")):
        for channel in CHANNELS:
            col = f"{roi}_{channel}"
            if col in df:
                ax.plot(df["timestamp_seconds"], df[col], label=channel.replace("_mean", "").upper(), linewidth=0.8)
        ax.set_title(roi.replace("_", " ").title())
        ax.set_ylabel("Pixel intensity")
        ax.grid(True, alpha=0.25)
        ax.legend(loc="upper right")
    axes[-1].set_xlabel("Timestamp (seconds)")
    fig.suptitle("Facial ROI RGB traces — engineering diagnostics only")
    fig.tight_layout()
    plot_path = out_dir / "rgb_traces.png"
    fig.savefig(plot_path, dpi=140)
    plt.close(fig)

    face_frames = sum(1 for r in rows if r["face_detected"])
    timestamps = [r["timestamp_seconds"] for r in rows]
    elapsed = (max(timestamps) - min(timestamps)) if len(timestamps) > 1 else 0.0
    effective_fps = ((len(rows) - 1) / elapsed) if elapsed > 0 else None
    summary = {
        "analysis_id": analysis_id,
        "source_type": source_type,
        "source_fps": source_fps,
        "target_fps": target_fps,
        "sampled_frames": len(rows),
        "decoded_frames": total_frames,
        "face_detected_frames": face_frames,
        "face_detection_rate": face_frames / len(rows) if rows else 0.0,
        "effective_sampling_fps": effective_fps,
        "duration_seconds": elapsed,
        "outputs": ["rgb_traces.csv", "rgb_traces.png"],
        "notice": "RGB pixel traces are not HR, RR, BP or clinical measurements."
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary

def process_video(video_path: Path, source_type: str = "upload", target_fps: float = TARGET_FPS):
    analysis_id = str(uuid.uuid4())
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError("Could not open video. Check file format and codec.")

    source_fps = cap.get(cv2.CAP_PROP_FPS)
    if not source_fps or not np.isfinite(source_fps) or source_fps <= 0:
        source_fps = None

    extractor = FaceROIExtractor()
    rows, decoded = [], 0
    next_sample_time = 0.0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            decoded += 1
            pos_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
            timestamp = (pos_ms / 1000.0) if pos_ms and pos_ms > 0 else (
                (decoded - 1) / source_fps if source_fps else None
            )
            if timestamp is None:
                continue
            # Sample at or below target FPS. Never duplicate frames to fabricate samples.
            if timestamp + 1e-6 < next_sample_time:
                continue
            next_sample_time = timestamp + 1.0 / target_fps
            stats = extractor.process(frame)
            rows.append(_flatten(timestamp, decoded - 1, stats))
    finally:
        extractor.close()
        cap.release()

    if not rows:
        raise ValueError("No usable frames were decoded from the video.")
    summary = save_outputs(rows, analysis_id, source_type, source_fps, target_fps, decoded)
    return summary
