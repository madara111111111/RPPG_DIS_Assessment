
import numpy as np

from app.services.signal_processing import (
    green_method, chrom_method, pos_method, analyze_rgb_traces
)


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
        green_method(rgb),
        chrom_method(rgb, fs),
        pos_method(rgb, fs),
    ):
        assert waveform.shape == (len(t),)
        assert np.all(np.isfinite(waveform))


def test_analysis_rejects_short_recording():
    rows = []
    for i in range(100):
        rows.append({
            "timestamp_seconds": i / 15,
            "forehead_valid": True,
            "forehead_r_mean": 120.0,
            "forehead_g_mean": 110.0,
            "forehead_b_mean": 100.0,
        })
    result = analyze_rgb_traces(rows)
    assert result["status"] == "insufficient_duration"


def test_analysis_rejects_large_timestamp_gap():
    rows = []
    for i in range(500):
        t = i / 15
        if i >= 250:
            t += 1.0
        row = {"timestamp_seconds": t}
        for roi in ("forehead", "left_cheek", "right_cheek"):
            row[f"{roi}_valid"] = True
            row[f"{roi}_r_mean"] = 120.0
            row[f"{roi}_g_mean"] = 110.0
            row[f"{roi}_b_mean"] = 100.0
        rows.append(row)
    result = analyze_rgb_traces(rows)
    assert result["status"] == "rejected"
