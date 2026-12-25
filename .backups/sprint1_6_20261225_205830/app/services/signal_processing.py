
"""Experimental rPPG signal extraction and HR candidate analysis.

Outputs are engineering research estimates, not validated physiological or clinical
measurements. No BP or RR estimates are produced by this module.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ROIS = ("forehead", "left_cheek", "right_cheek")
CHANNELS = ("r_mean", "g_mean", "b_mean")
FS_MIN = 8.0
HR_BAND = (0.7, 3.5)
MIN_DURATION = 30.0


def _bandpass_fft(signal: np.ndarray, fs: float, low: float, high: float) -> np.ndarray:
    x = np.asarray(signal, dtype=float)
    x = x - np.mean(x)
    spectrum = np.fft.rfft(x)
    frequencies = np.fft.rfftfreq(len(x), d=1.0 / fs)
    spectrum[(frequencies < low) | (frequencies > high)] = 0
    filtered = np.fft.irfft(spectrum, n=len(x))
    return filtered


def _normalize_channels(rgb: np.ndarray) -> np.ndarray:
    x = np.asarray(rgb, dtype=float)
    means = np.mean(x, axis=0)
    means[means == 0] = 1.0
    return x / means - 1.0


def green_method(rgb: np.ndarray) -> np.ndarray:
    return _normalize_channels(rgb)[:, 1]


def chrom_method(rgb: np.ndarray, fs: float) -> np.ndarray:
    x = _normalize_channels(rgb)
    win = max(8, int(round(1.6 * fs)))
    out = np.zeros(len(x), dtype=float)
    weights = np.zeros(len(x), dtype=float)
    for start in range(0, len(x), max(1, win // 2)):
        end = min(len(x), start + win)
        if end - start < max(8, int(fs)):
            continue
        segment = x[start:end]
        X = 3.0 * segment[:, 0] - 2.0 * segment[:, 1]
        Y = 1.5 * segment[:, 0] + segment[:, 1] - 1.5 * segment[:, 2]
        alpha = np.std(X) / (np.std(Y) + 1e-8)
        pulse = X - alpha * Y
        pulse -= np.mean(pulse)
        taper = np.hanning(len(pulse))
        out[start:end] += pulse * taper
        weights[start:end] += taper
    valid = weights > 1e-8
    out[valid] /= weights[valid]
    return out


def pos_method(rgb: np.ndarray, fs: float) -> np.ndarray:
    x = _normalize_channels(rgb)
    win = max(8, int(round(1.6 * fs)))
    out = np.zeros(len(x), dtype=float)
    weights = np.zeros(len(x), dtype=float)
    for start in range(0, len(x), max(1, win // 2)):
        end = min(len(x), start + win)
        if end - start < max(8, int(fs)):
            continue
        segment = x[start:end]
        X = 3.0 * segment[:, 0] - 2.0 * segment[:, 1]
        Y = 1.5 * segment[:, 0] + segment[:, 1] - 1.5 * segment[:, 2]
        alpha = np.std(X) / (np.std(Y) + 1e-8)
        pulse = X + alpha * Y
        pulse -= np.mean(pulse)
        taper = np.hanning(len(pulse))
        out[start:end] += pulse * taper
        weights[start:end] += taper
    valid = weights > 1e-8
    out[valid] /= weights[valid]
    return out


def _estimate_hr(signal: np.ndarray, fs: float) -> dict:
    filtered = _bandpass_fft(signal, fs, *HR_BAND)
    if len(filtered) < int(fs * 10) or np.std(filtered) < 1e-7:
        return {"status": "insufficient_signal", "hr_bpm": None,
                "spectral_concentration": None, "peak_frequency_hz": None}
    window = np.hanning(len(filtered))
    power = np.abs(np.fft.rfft(filtered * window)) ** 2
    freqs = np.fft.rfftfreq(len(filtered), d=1.0 / fs)
    band = (freqs >= HR_BAND[0]) & (freqs <= HR_BAND[1])
    if not np.any(band):
        return {"status": "insufficient_signal", "hr_bpm": None,
                "spectral_concentration": None, "peak_frequency_hz": None}
    band_power = power[band]
    band_freqs = freqs[band]
    idx = int(np.argmax(band_power))
    peak_power = float(band_power[idx])
    total = float(np.sum(band_power)) + 1e-12
    concentration = peak_power / total
    # Peak dominance relative to the median spectrum is a diagnostic, not calibrated confidence.
    prominence = peak_power / (float(np.median(band_power)) + 1e-12)
    hr = float(band_freqs[idx] * 60.0)
    return {
        "status": "experimental_candidate",
        "hr_bpm": round(hr, 1),
        "peak_frequency_hz": round(float(band_freqs[idx]), 4),
        "spectral_concentration": round(concentration, 4),
        "peak_to_median_power": round(prominence, 2),
        "diagnostic_note": "Spectral diagnostics are not validated confidence or clinical accuracy.",
    }


def analyze_rgb_traces(rows: list[dict]) -> dict:
    if len(rows) < 2:
        return {"status": "insufficient_data", "reason": "Too few samples.", "rois": {}}
    df = pd.DataFrame(rows)
    t = pd.to_numeric(df["timestamp_seconds"], errors="coerce").to_numpy(float)
    finite_t = np.isfinite(t)
    df = df.loc[finite_t].reset_index(drop=True)
    t = t[finite_t]
    if len(t) < 2 or np.any(np.diff(t) <= 0):
        return {"status": "rejected", "reason": "Timestamps are not strictly increasing.", "rois": {}}
    intervals = np.diff(t)
    median_dt = float(np.median(intervals))
    fs = 1.0 / median_dt if median_dt > 0 else 0.0
    duration = float(t[-1] - t[0])
    jitter = float(np.std(intervals) / median_dt) if median_dt else float("inf")
    max_gap_ratio = float(np.max(intervals) / median_dt) if median_dt else float("inf")
    common = {
        "duration_seconds": round(duration, 3),
        "median_sampling_fps": round(fs, 3),
        "interval_jitter_cv": round(jitter, 4),
        "maximum_interval_ratio": round(max_gap_ratio, 3),
    }
    if duration < MIN_DURATION:
        return {"status": "insufficient_duration", "reason": "At least 30 seconds are required for this experimental HR pipeline.", **common, "rois": {}}
    if fs < FS_MIN:
        return {"status": "rejected", "reason": f"Sampling rate below {FS_MIN:.1f} Hz.", **common, "rois": {}}
    if jitter > 0.20 or max_gap_ratio > 2.5:
        return {"status": "rejected", "reason": "Timestamp jitter or gaps exceed the current engineering guardrails. Resampling would hide capture problems.", **common, "rois": {}}

    uniform_t = np.arange(t[0], t[-1], median_dt)
    results = {}
    for roi in ROIS:
        valid_col = f"{roi}_valid"
        valid = df[valid_col].fillna(False).astype(bool).to_numpy() if valid_col in df else np.zeros(len(df), dtype=bool)
        valid_fraction = float(np.mean(valid))
        if valid_fraction < 0.90:
            results[roi] = {"status": "rejected_roi_coverage", "valid_fraction": round(valid_fraction, 4), "methods": {}}
            continue
        channel_cols = [f"{roi}_{c}" for c in CHANNELS]
        if not all(c in df for c in channel_cols):
            results[roi] = {"status": "missing_channels", "valid_fraction": round(valid_fraction, 4), "methods": {}}
            continue
        raw = df[channel_cols].apply(pd.to_numeric, errors="coerce").to_numpy(float)
        row_ok = valid & np.all(np.isfinite(raw), axis=1)
        if np.mean(row_ok) < 0.90:
            results[roi] = {"status": "rejected_nonfinite_channels", "valid_fraction": round(float(np.mean(row_ok)), 4), "methods": {}}
            continue
        # Interpolate only isolated/missing ROI observations after enforcing >=90% coverage.
        interpolated = np.column_stack([
            np.interp(uniform_t, t[row_ok], raw[row_ok, ch]) for ch in range(3)
        ])
        methods = {
            "GREEN": green_method(interpolated),
            "CHROM": chrom_method(interpolated, fs),
            "POS": pos_method(interpolated, fs),
        }
        method_results = {}
        for name, waveform in methods.items():
            estimate = _estimate_hr(waveform, fs)
            method_results[name] = estimate
        results[roi] = {
            "status": "analyzed",
            "valid_fraction": round(float(np.mean(row_ok)), 4),
            "methods": method_results,
        }

    candidates = []
    for roi_result in results.values():
        for method_result in roi_result.get("methods", {}).values():
            if method_result.get("hr_bpm") is not None:
                candidates.append(method_result["hr_bpm"])
    agreement = None
    if len(candidates) >= 2:
        agreement = round(float(np.std(candidates)), 2)
    return {
        "status": "experimental_analysis_complete" if candidates else "no_usable_hr_candidate",
        **common,
        "rois": results,
        "cross_method_roi_candidate_count": len(candidates),
        "candidate_spread_bpm": agreement,
        "interpretation": "Do not treat candidate HR as a medical measurement. Validate against synchronized reference ECG/PPG and subject-independent test data before making accuracy claims.",
    }
