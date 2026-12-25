import numpy as np

from app.services.signal_processing import (
    analyze_rgb_traces, chrom_method, green_method, pos_method,
)


def _synthetic_rows(duration=40.0, fs=15.0, include_all_rois=True):
    t = np.arange(0.0, duration, 1.0 / fs)
    pulse = 0.012 * np.sin(2 * np.pi * 1.2 * t)
    illumination = 0.035 * np.sin(2 * np.pi * 0.07 * t)
    rows = []
    rois = ("forehead", "left_cheek", "right_cheek") if include_all_rois else ("forehead",)
    for i, ts in enumerate(t):
        row = {
            "timestamp_seconds": float(ts),
            "face_detected": True,
            "frame_brightness": float(125 + 4 * np.sin(2 * np.pi * 0.07 * ts)),
            "face_center_x_norm": float(0.5 + 0.001 * np.sin(ts)),
            "face_center_y_norm": float(0.5 + 0.001 * np.cos(ts)),
        }
        for roi in rois:
            row[f"{roi}_valid"] = True
            row[f"{roi}_r_mean"] = float(120 * (1 + illumination[i] + 0.60 * pulse[i]))
            row[f"{roi}_g_mean"] = float(110 * (1 + illumination[i] + 1.00 * pulse[i]))
            row[f"{roi}_b_mean"] = float(100 * (1 + illumination[i] + 0.90 * pulse[i]))
        rows.append(row)
    return rows


def test_rppg_methods_return_finite_waveforms():
    fs = 15.0
    t = np.arange(0, 35, 1 / fs)
    pulse = 0.01 * np.sin(2 * np.pi * 1.2 * t)
    rgb = np.column_stack([
        120 * (1 + pulse),
        110 * (1 + 0.8 * pulse),
        100 * (1 - 0.3 * pulse),
    ])
    for waveform in (
        green_method(rgb, fs),
        chrom_method(rgb, fs),
        pos_method(rgb, fs),
    ):
        assert waveform.shape == (len(t),)
        assert np.all(np.isfinite(waveform))


def test_pos_projection_is_not_the_chrom_projection():
    fs = 30.0
    t = np.arange(0, 20, 1 / fs)
    pulse = 0.01 * np.sin(2 * np.pi * 1.2 * t)
    drift = 0.04 * np.sin(2 * np.pi * 0.08 * t)
    rgb = np.column_stack([
        120 * (1 + drift + 0.8 * pulse),
        110 * (1 + drift + pulse),
        100 * (1 + drift - 0.5 * pulse),
    ])
    chrom = chrom_method(rgb, fs)
    pos = pos_method(rgb, fs)
    assert not np.allclose(chrom, pos)
    assert np.corrcoef(chrom, pos)[0, 1] < 0.99


def test_analysis_rejects_short_recording():
    rows = _synthetic_rows(duration=8.0)
    result = analyze_rgb_traces(rows)
    assert result["status"] == "insufficient_duration"


def test_analysis_rejects_large_timestamp_gap():
    rows = _synthetic_rows(duration=40.0)
    for row in rows[len(rows) // 2:]:
        row["timestamp_seconds"] += 1.0
    result = analyze_rgb_traces(rows)
    assert result["status"] == "rejected"


def test_windowed_pipeline_recovers_synthetic_reference_frequency():
    result = analyze_rgb_traces(_synthetic_rows(), return_artifacts=True)
    assert result["accepted_window_count"] >= 1
    assert abs(result["experimental_hr_candidate_bpm"] - 72.0) <= 3.0


def test_windowed_pipeline_reports_noise_conditioning_and_windows():
    result = analyze_rgb_traces(_synthetic_rows(), return_artifacts=True)
    assert result["window_count"] >= 5
    assert result["pipeline"]["stages"]
    assert "signal_windows_rows" in result["_artifacts"]
    assert "denoised_signal_rows" in result["_artifacts"]
    assert result["median_sampling_fps"] >= 14.9


def test_long_invalid_roi_run_is_rejected_not_interpolated():
    rows = _synthetic_rows(duration=40.0)
    for row in rows[100:125]:
        row["forehead_valid"] = False
    result = analyze_rgb_traces(rows)
    forehead_windows = [
        w["rois"].get("forehead", {})
        for w in result["windows"]
        if "forehead" in w.get("rois", {})
    ]
    assert any(item.get("status") == "rejected_roi_quality" for item in forehead_windows)


def test_rr_estimator_recovers_synthetic_respiratory_frequency():
    from app.services.signal_processing import _estimate_rr

    fs = 15.0
    duration = 60.0
    t = np.arange(0, duration, 1 / fs)

    breathing_hz = 0.25  # 15 breaths per minute
    respiratory = 0.025 * np.sin(2 * np.pi * breathing_hz * t)
    cardiac = 0.004 * np.sin(2 * np.pi * 1.2 * t)

    rgb = np.column_stack([
        120 * (1 + respiratory + cardiac),
        110 * (1 + respiratory + 0.8 * cardiac),
        100 * (1 + respiratory + 0.6 * cardiac),
    ])

    result = _estimate_rr(rgb, fs)

    assert result["rr_bpm"] is not None
    assert abs(result["rr_bpm"] - 15.0) <= 1.5
