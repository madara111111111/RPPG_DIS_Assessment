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
from app.services.signal_processing import analyze_rgb_traces

CHANNELS = ("r_mean", "g_mean", "b_mean")
ROIS = ("forehead", "left_cheek", "right_cheek")


def _flatten(timestamp, sequence, stats):
    row = {
        "timestamp_seconds": float(timestamp),
        "sequence_number": int(sequence),
        "face_detected": bool(stats["face_detected"]),
        "frame_brightness": stats["frame_brightness"],
        "frame_width": stats["frame_width"],
        "frame_height": stats["frame_height"],
        "face_center_x_norm": stats.get("face_center_x_norm"),
        "face_center_y_norm": stats.get("face_center_y_norm"),
        "face_width_norm": stats.get("face_width_norm"),
        "face_height_norm": stats.get("face_height_norm"),
    }
    for roi in ROIS:
        for key, value in stats[roi].items():
            row[f"{roi}_{key}"] = value
    return row



def _boolean_runs(values, timestamps):
    runs = []
    start = None
    for i, value in enumerate(values):
        if not bool(value) and start is None:
            start = i
        if start is not None and (bool(value) or i == len(values) - 1):
            end = i - 1 if bool(value) else i
            runs.append({
                "start_seconds": round(float(timestamps[start]), 3),
                "end_seconds": round(float(timestamps[end]), 3),
                "frame_count": int(end - start + 1),
                "duration_seconds": round(float(timestamps[end] - timestamps[start]), 3) if end > start else 0.0,
            })
            start = None
    return runs


def _window_diagnostics(df, window_seconds=5.0):
    if df.empty:
        return []
    t = pd.to_numeric(df["timestamp_seconds"], errors="coerce").to_numpy(float)
    if not np.all(np.isfinite(t)):
        return []
    windows = []
    start = float(t[0])
    while start < float(t[-1]):
        end = start + window_seconds
        mask = (t >= start) & (t < end)
        if np.any(mask):
            part = df.loc[mask]
            roi_coverage = {}
            for roi in ROIS:
                col = f"{roi}_valid"
                roi_coverage[roi] = round(float(part[col].fillna(False).astype(bool).mean()), 3) if col in part else 0.0
            windows.append({
                "start_seconds": round(start, 2),
                "end_seconds": round(min(end, float(t[-1])), 2),
                "samples": int(len(part)),
                "face_detection_fraction": round(float(part["face_detected"].astype(bool).mean()), 3),
                "roi_valid_fractions": roi_coverage,
                "capture_window_pass": bool(min(roi_coverage.values(), default=0.0) >= 0.90),
            })
        start = end
    return windows


def build_quality_report(rows):
    """Capture/ROI diagnostics only. This is not a physiological signal score."""
    if not rows:
        return {
            "capture_integrity": "failed",
            "reason": "No frames were recorded.",
            "signal_quality_claim": False,
        }

    df = pd.DataFrame(rows)
    timestamps = pd.to_numeric(
        df["timestamp_seconds"], errors="coerce"
    ).to_numpy(dtype=float)
    finite = np.isfinite(timestamps)
    timestamps = timestamps[finite]

    intervals = np.diff(timestamps) if len(timestamps) > 1 else np.array([])
    positive_intervals = intervals[intervals > 0]
    median_interval = (
        float(np.median(positive_intervals))
        if len(positive_intervals) else None
    )
    duplicate_or_reversed = int(np.sum(intervals <= 0)) if len(intervals) else 0

    if median_interval:
        gap_threshold = max(0.25, 2.5 * median_interval)
        large_gaps = intervals[intervals > gap_threshold]
        median_fps = 1.0 / median_interval
        gap_count = int(len(large_gaps))
        max_gap = float(np.max(intervals)) if len(intervals) else 0.0
    else:
        gap_threshold = None
        median_fps = None
        gap_count = 0
        max_gap = None

    face_rate = float(df["face_detected"].astype(bool).mean())
    roi_metrics = {}

    for roi in ROIS:
        valid_col = f"{roi}_valid"
        count_col = f"{roi}_pixel_count"
        valid = (
            df[valid_col].fillna(False).astype(bool)
            if valid_col in df else pd.Series(False, index=df.index)
        )
        counts = pd.to_numeric(df[count_col], errors="coerce").fillna(0)
        valid_counts = counts[valid]

        roi_metrics[roi] = {
            "valid_frame_fraction": float(valid.mean()),
            "median_pixel_count": (
                float(valid_counts.median()) if len(valid_counts) else 0.0
            ),
            "pixel_count_coefficient_of_variation": (
                float(valid_counts.std(ddof=0) / valid_counts.mean())
                if len(valid_counts) > 1 and valid_counts.mean() > 0 else None
            ),
        }

    brightness = pd.to_numeric(
        df["frame_brightness"], errors="coerce"
    ).dropna()

    duration = (
        float(timestamps[-1] - timestamps[0])
        if len(timestamps) > 1 else 0.0
    )
    all_roi_valid = [
        metrics["valid_frame_fraction"] for metrics in roi_metrics.values()
    ]
    min_roi_valid_fraction = min(all_roi_valid) if all_roi_valid else 0.0

    timestamp_order_ok = duplicate_or_reversed == 0
    gaps_ok = gap_count == 0
    roi_capture_ok = min_roi_valid_fraction >= 0.90
    duration_ok = duration >= 30.0

    capture_integrity_pass = (
        timestamp_order_ok and gaps_ok and roi_capture_ok
    )

    return {
        "capture_integrity": (
            "pass" if capture_integrity_pass else "review_required"
        ),
        "signal_quality_claim": False,
        "notice": (
            "These are capture and ROI diagnostics, not HR, RR, BP, "
            "clinical measurements, or validated rPPG signal quality."
        ),
        "frames": int(len(df)),
        "duration_seconds": duration,
        "timestamp_diagnostics": {
            "strictly_increasing": timestamp_order_ok,
            "duplicate_or_reversed_intervals": duplicate_or_reversed,
            "median_interval_seconds": median_interval,
            "median_timestamp_fps": median_fps,
            "large_gap_threshold_seconds": gap_threshold,
            "large_gap_count": gap_count,
            "maximum_interval_seconds": max_gap,
        },
        "face_detection_rate": face_rate,
        "face_loss_runs": _boolean_runs(df["face_detected"].astype(bool).to_numpy(), pd.to_numeric(df["timestamp_seconds"], errors="coerce").to_numpy(float)),
        "window_diagnostics_5s": _window_diagnostics(df),
        "face_geometry_diagnostics": {
            key: {
                "standard_deviation": float(pd.to_numeric(df[key], errors="coerce").dropna().std(ddof=0))
                if key in df and pd.to_numeric(df[key], errors="coerce").dropna().size > 1 else None
            }
            for key in ("face_center_x_norm", "face_center_y_norm", "face_width_norm", "face_height_norm")
        },
        "roi_diagnostics": roi_metrics,
        "frame_brightness": {
            "mean": float(brightness.mean()) if len(brightness) else None,
            "standard_deviation": (
                float(brightness.std(ddof=0)) if len(brightness) else None
            ),
        },
        "checks": {
            "timestamps_strictly_increasing": timestamp_order_ok,
            "no_large_timestamp_gaps": gaps_ok,
            "all_roi_valid_fractions_at_least_90_percent": roi_capture_ok,
            "recording_at_least_30_seconds": duration_ok,
        },
        "capture_window_eligible_for_experimental_processing": (
            capture_integrity_pass and duration_ok
        ),
        "physiological_signal_processing_ready": False,
    }


def save_outputs(rows, analysis_id, source_type, source_fps, target_fps, total_frames):
    out_dir = RESULTS_DIR / analysis_id
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(rows)
    csv_path = out_dir / "rgb_traces.csv"
    df.to_csv(csv_path, index=False)

    fig, axes = plt.subplots(3, 1, figsize=(14, 9), sharex=True)
    for ax, roi in zip(axes, ROIS):
        for channel in CHANNELS:
            col = f"{roi}_{channel}"
            if col in df:
                ax.plot(
                    df["timestamp_seconds"], df[col],
                    label=channel.replace("_mean", "").upper(),
                    linewidth=0.8,
                )
        ax.set_title(roi.replace("_", " ").title())
        ax.set_ylabel("Pixel intensity")
        ax.grid(True, alpha=0.25)
        ax.legend(loc="upper right")

    axes[-1].set_xlabel("Timestamp (seconds)")
    fig.suptitle("Facial ROI RGB traces - engineering diagnostics only")
    fig.tight_layout()
    fig.savefig(out_dir / "rgb_traces.png", dpi=140)
    plt.close(fig)

    face_frames = sum(1 for row in rows if row["face_detected"])
    timestamps = [row["timestamp_seconds"] for row in rows]
    elapsed = (
        max(timestamps) - min(timestamps) if len(timestamps) > 1 else 0.0
    )
    effective_fps = (
        (len(rows) - 1) / elapsed if elapsed > 0 else None
    )

    quality_report = build_quality_report(rows)
    signal_analysis = analyze_rgb_traces(rows, return_artifacts=True)
    artifacts = signal_analysis.pop("_artifacts", {})
    (out_dir / "signal_analysis.json").write_text(json.dumps(signal_analysis, indent=2), encoding="utf-8")
    pd.DataFrame(artifacts.get("signal_windows_rows", [])).to_csv(out_dir / "signal_windows.csv", index=False)
    pd.DataFrame(artifacts.get("denoised_signal_rows", [])).to_csv(out_dir / "denoised_signals.csv", index=False)
    (out_dir / "quality_report.json").write_text(
        json.dumps(quality_report, indent=2), encoding="utf-8"
    )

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
        "outputs": [
            "rgb_traces.csv", "rgb_traces.png", "quality_report.json", "signal_analysis.json", "signal_windows.csv", "denoised_signals.csv"
        ],
        "capture_integrity": quality_report["capture_integrity"],
        "signal_analysis_status": signal_analysis.get("status"),
        "physiological_signal_processing_ready": (
            quality_report["physiological_signal_processing_ready"]
        ),
        "notice": (
            "RGB pixel traces and capture diagnostics are not HR, RR, BP "
            "or clinical measurements."
        ),
    }

    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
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
    previous_timestamp = None

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            decoded += 1
            pos_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
            candidate = (
                pos_ms / 1000.0
                if pos_ms is not None and np.isfinite(pos_ms) and pos_ms >= 0
                else None
            )

            # Use container timestamps when they are strictly increasing.
            # Fall back to frame-index timing only when source FPS is known.
            if (
                candidate is not None
                and (previous_timestamp is None or candidate > previous_timestamp)
            ):
                timestamp = candidate
            elif source_fps:
                timestamp = (decoded - 1) / source_fps
                if previous_timestamp is not None and timestamp <= previous_timestamp:
                    timestamp = previous_timestamp + (1.0 / source_fps)
            else:
                # Do not invent timing when neither a valid timestamp nor FPS exists.
                continue

            previous_timestamp = timestamp

            if timestamp + 1e-6 < next_sample_time:
                continue

            next_sample_time = timestamp + 1.0 / target_fps
            stats = extractor.process(frame)
            rows.append(_flatten(timestamp, decoded - 1, stats))

    finally:
        extractor.close()
        cap.release()

    if not rows:
        raise ValueError("No usable frames with valid timestamps were decoded.")

    return save_outputs(
        rows, analysis_id, source_type, source_fps, target_fps, decoded
    )
