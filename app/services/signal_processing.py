"""Windowed, noise-conditioned rPPG research pipeline.

This module produces experimental signal diagnostics and HR candidates only.
It does not produce validated HR, RR, BP, or clinical measurements.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, detrend, find_peaks, sosfiltfilt, welch

ROIS = ("forehead", "left_cheek", "right_cheek")
CHANNELS = ("r_mean", "g_mean", "b_mean")
FS_MIN = 8.0
HR_BAND = (0.7, 3.5)
RESP_BAND = (0.10, 0.50)
MIN_DURATION = 30.0
WINDOW_SECONDS = 15.0
WINDOW_HOP_SECONDS = 5.0
MIN_WINDOW_COVERAGE = 0.90
MAX_INTERPOLATED_GAP_SECONDS = 0.20


def _as_bool(values: pd.Series) -> np.ndarray:
    if values.dtype == object:
        return values.fillna(False).astype(str).str.lower().isin(("true", "1", "yes")).to_numpy()
    return values.fillna(False).astype(bool).to_numpy()


def _normalize_channels(rgb: np.ndarray, fs: float) -> np.ndarray:
    """Remove slow channel baselines while preserving pulse-band variation."""
    x = np.asarray(rgb, dtype=float)
    baseline_size = max(5, int(round(1.6 * fs)))
    if baseline_size % 2 == 0:
        baseline_size += 1
    baseline = uniform_filter1d(x, size=baseline_size, axis=0, mode="nearest")
    normalized = x / np.maximum(baseline, 1e-6) - 1.0
    return detrend(normalized, axis=0, type="linear")


def green_method(rgb: np.ndarray, fs: float | None = None) -> np.ndarray:
    x = np.asarray(rgb, dtype=float)
    if fs is None:
        fs = 30.0
    return _normalize_channels(x, fs)[:, 1]


def _overlap_add_projection(rgb: np.ndarray, fs: float, method: str) -> np.ndarray:
    x = _normalize_channels(rgb, fs)
    win = max(16, int(round(1.6 * fs)))
    hop = max(1, win // 2)
    out = np.zeros(len(x), dtype=float)
    weights = np.zeros(len(x), dtype=float)

    for start in range(0, len(x), hop):
        end = min(len(x), start + win)
        if end - start < max(12, int(1.0 * fs)):
            continue
        segment = x[start:end]
        if method == "CHROM":
            # de Haan & Jeanne chrominance projection.
            x_ch = 3.0 * segment[:, 0] - 2.0 * segment[:, 1]
            y_ch = 1.5 * segment[:, 0] + segment[:, 1] - 1.5 * segment[:, 2]
            alpha = np.std(x_ch) / (np.std(y_ch) + 1e-8)
            pulse = x_ch - alpha * y_ch
        elif method == "POS":
            # Plane-Orthogonal-to-Skin projection. This is intentionally
            # distinct from CHROM; the previous prototype used the same basis.
            s1 = segment[:, 1] - segment[:, 2]
            s2 = -2.0 * segment[:, 0] + segment[:, 1] + segment[:, 2]
            alpha = np.std(s1) / (np.std(s2) + 1e-8)
            pulse = s1 + alpha * s2
        else:
            raise ValueError(f"Unsupported projection method: {method}")

        pulse = detrend(pulse, type="constant")
        taper = np.hanning(len(pulse))
        out[start:end] += pulse * taper
        weights[start:end] += taper

    valid = weights > 1e-8
    out[valid] /= weights[valid]
    out[~valid] = 0.0
    return out


def chrom_method(rgb: np.ndarray, fs: float) -> np.ndarray:
    return _overlap_add_projection(rgb, fs, "CHROM")


def pos_method(rgb: np.ndarray, fs: float) -> np.ndarray:
    return _overlap_add_projection(rgb, fs, "POS")


def _bandpass(signal: np.ndarray, fs: float) -> np.ndarray:
    x = np.asarray(signal, dtype=float)
    nyquist = fs / 2.0
    high = min(HR_BAND[1], nyquist * 0.90)
    low = HR_BAND[0]
    if high <= low or len(x) < max(24, int(fs * 3)):
        return np.zeros_like(x)
    sos = butter(3, (low, high), btype="bandpass", fs=fs, output="sos")
    try:
        return sosfiltfilt(sos, x)
    except ValueError:
        return np.zeros_like(x)


def _parabolic_peak(freqs: np.ndarray, power: np.ndarray, index: int) -> float:
    if index <= 0 or index >= len(power) - 1:
        return float(freqs[index])
    left, center, right = np.log(np.maximum(power[index - 1:index + 2], 1e-18))
    denom = left - 2.0 * center + right
    if abs(denom) < 1e-12:
        return float(freqs[index])
    offset = 0.5 * (left - right) / denom
    offset = float(np.clip(offset, -1.0, 1.0))
    return float(freqs[index] + offset * (freqs[1] - freqs[0]))


def _estimate_hr(signal: np.ndarray, fs: float) -> dict[str, Any]:
    filtered = _bandpass(signal, fs)
    if len(filtered) < int(fs * 10) or not np.all(np.isfinite(filtered)) or np.std(filtered) < 1e-7:
        return {"status": "insufficient_signal", "hr_bpm": None,
                "peak_frequency_hz": None, "spectral_concentration": None,
                "peak_to_median_power": None, "band_snr_db": None}

    nperseg = min(len(filtered), max(128, int(round(fs * WINDOW_SECONDS))))
    freqs, power = welch(filtered, fs=fs, window="hann", nperseg=nperseg,
                         noverlap=nperseg // 2, nfft=max(2048, 2 ** int(np.ceil(np.log2(nperseg * 4)))))
    band = (freqs >= HR_BAND[0]) & (freqs <= min(HR_BAND[1], fs / 2.0))
    if np.count_nonzero(band) < 3:
        return {"status": "insufficient_frequency_resolution", "hr_bpm": None,
                "peak_frequency_hz": None, "spectral_concentration": None,
                "peak_to_median_power": None, "band_snr_db": None}

    band_freqs = freqs[band]
    band_power = power[band]
    idx = int(np.argmax(band_power))
    peak_power = float(band_power[idx])
    total_power = float(np.sum(band_power)) + 1e-18
    concentration = peak_power / total_power
    median_power = float(np.median(band_power)) + 1e-18
    peak_frequency = _parabolic_peak(band_freqs, band_power, idx)

    peak_mask = np.abs(band_freqs - peak_frequency) <= 0.10
    local_power = float(np.sum(band_power[peak_mask]))
    noise_power = float(np.sum(band_power[~peak_mask])) + 1e-18
    snr_db = 10.0 * np.log10((local_power + 1e-18) / noise_power)

    return {
        "status": "experimental_candidate",
        "hr_bpm": round(float(peak_frequency * 60.0), 1),
        "peak_frequency_hz": round(float(peak_frequency), 4),
        "spectral_concentration": round(float(concentration), 4),
        "peak_to_median_power": round(float(peak_power / median_power), 2),
        "band_snr_db": round(float(snr_db), 2),
        "diagnostic_note": "Engineering signal diagnostics only; not validated confidence or clinical accuracy.",
    }




def _estimate_rr(rgb: np.ndarray, fs: float) -> dict[str, Any]:
    """Experimental respiratory modulation estimate from raw ROI RGB."""
    x = np.asarray(rgb, dtype=float)

    empty = {
        "status": "insufficient_signal",
        "rr_bpm": None,
        "peak_frequency_hz": None,
        "spectral_concentration": None,
    }

    if (
        x.ndim != 2 or x.shape[1] != 3
        or len(x) < int(fs * 25)
        or not np.all(np.isfinite(x))
        or fs <= 2.0 * RESP_BAND[1]
    ):
        return empty

    # Relative channel intensities retain slow respiratory modulation.
    channel_means = np.maximum(np.mean(x, axis=0), 1e-6)
    relative = x / channel_means - 1.0
    respiratory_signal = np.mean(relative, axis=1)
    respiratory_signal = detrend(respiratory_signal, type="linear")

    low, high = RESP_BAND
    try:
        sos = butter(2, (low, high), btype="bandpass", fs=fs, output="sos")
        filtered = sosfiltfilt(sos, respiratory_signal)
    except ValueError:
        return empty

    if not np.all(np.isfinite(filtered)) or np.std(filtered) < 1e-6:
        return empty

    nperseg = len(filtered)
    freqs, power = welch(
        filtered,
        fs=fs,
        window="hann",
        nperseg=nperseg,
        noverlap=nperseg // 2,
        nfft=max(4096, 2 ** int(np.ceil(np.log2(nperseg * 4)))),
    )

    band = (freqs >= low) & (freqs <= high)
    if np.count_nonzero(band) < 3:
        return {
            **empty,
            "status": "insufficient_frequency_resolution",
        }

    band_freqs = freqs[band]
    band_power = power[band]
    idx = int(np.argmax(band_power))
    peak_frequency = _parabolic_peak(band_freqs, band_power, idx)

    concentration = float(
        band_power[idx] / (np.sum(band_power) + 1e-18)
    )

    return {
        "status": "experimental_candidate",
        "rr_bpm": round(float(peak_frequency * 60.0), 1),
        "peak_frequency_hz": round(float(peak_frequency), 4),
        "spectral_concentration": round(concentration, 4),
        "diagnostic_note": (
            "Experimental respiratory modulation candidate; "
            "not validated against a respiratory reference."
        ),
    }


def _max_false_run_seconds(valid: np.ndarray, dt: float) -> float:
    longest = current = 0
    for is_valid in valid:
        if is_valid:
            longest = max(longest, current)
            current = 0
        else:
            current += 1
    longest = max(longest, current)
    return float(longest * dt)


def _window_motion_diagnostics(part: pd.DataFrame) -> dict[str, Any]:
    x_col, y_col = "face_center_x_norm", "face_center_y_norm"
    if x_col not in part or y_col not in part:
        return {"median_center_step_norm": None, "p95_center_step_norm": None}
    xy = part[[x_col, y_col]].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    xy = xy[np.all(np.isfinite(xy), axis=1)]
    if len(xy) < 3:
        return {"median_center_step_norm": None, "p95_center_step_norm": None}
    steps = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    return {
        "median_center_step_norm": round(float(np.median(steps)), 5),
        "p95_center_step_norm": round(float(np.quantile(steps, 0.95)), 5),
    }


def _window_illumination_diagnostics(part: pd.DataFrame) -> dict[str, Any]:
    values = pd.to_numeric(part.get("frame_brightness", pd.Series(dtype=float)), errors="coerce").dropna().to_numpy(float)
    if len(values) < 3 or abs(float(np.mean(values))) < 1e-8:
        return {"brightness_cv": None, "max_relative_step": None}
    cv = float(np.std(values) / abs(np.mean(values)))
    steps = np.abs(np.diff(values)) / max(abs(float(np.mean(values))), 1e-8)
    return {
        "brightness_cv": round(cv, 5),
        "max_relative_step": round(float(np.max(steps)), 5),
    }


def _resample_roi(part: pd.DataFrame, t: np.ndarray, valid: np.ndarray,
                  raw: np.ndarray, dt: float) -> tuple[np.ndarray | None, dict[str, Any]]:
    coverage = float(np.mean(valid)) if len(valid) else 0.0
    max_missing = _max_false_run_seconds(valid, dt)
    diagnostics = {
        "valid_fraction": round(coverage, 4),
        "longest_invalid_run_seconds": round(max_missing, 4),
    }
    if coverage < MIN_WINDOW_COVERAGE:
        diagnostics["rejection_reason"] = "roi_coverage_below_threshold"
        return None, diagnostics
    if max_missing > MAX_INTERPOLATED_GAP_SECONDS:
        diagnostics["rejection_reason"] = "contiguous_missing_roi_gap_too_long"
        return None, diagnostics
    good = valid & np.all(np.isfinite(raw), axis=1)
    if np.mean(good) < MIN_WINDOW_COVERAGE:
        diagnostics["rejection_reason"] = "nonfinite_rgb_coverage_below_threshold"
        return None, diagnostics
    target_t = np.arange(t[0], t[-1] + 0.25 * dt, dt)
    resampled = np.column_stack([np.interp(target_t, t[good], raw[good, channel]) for channel in range(3)])
    diagnostics["resampled_samples"] = int(len(resampled))
    return resampled, diagnostics


def _candidate_consensus(methods: dict[str, dict[str, Any]]) -> dict[str, Any]:
    candidates = [float(item["hr_bpm"]) for item in methods.values() if item.get("hr_bpm") is not None]
    if not candidates:
        return {"status": "no_candidate", "candidate_hr_bpm": None, "spread_bpm": None, "candidate_count": 0}
    spread = float(np.max(candidates) - np.min(candidates)) if len(candidates) > 1 else 0.0
    return {
        "status": "candidate_agreement" if len(candidates) >= 2 and spread <= 15.0 else "method_disagreement",
        "candidate_hr_bpm": round(float(np.median(candidates)), 1) if len(candidates) >= 2 and spread <= 15.0 else None,
        "spread_bpm": round(spread, 2),
        "candidate_count": len(candidates),
        "agreement_guardrail_bpm": 15.0,
        "guardrail_note": "Exploratory engineering threshold, not a clinically validated acceptance criterion.",
    }


def analyze_rgb_traces(rows: list[dict], return_artifacts: bool = False) -> dict[str, Any]:
    if len(rows) < 2:
        return {"status": "insufficient_data", "reason": "Too few samples.", "rois": {}, "windows": []}
    df = pd.DataFrame(rows)
    if "timestamp_seconds" not in df:
        return {"status": "rejected", "reason": "Missing timestamp_seconds.", "rois": {}, "windows": []}
    t_all = pd.to_numeric(df["timestamp_seconds"], errors="coerce").to_numpy(float)
    finite_t = np.isfinite(t_all)
    df = df.loc[finite_t].reset_index(drop=True)
    t = t_all[finite_t]
    if len(t) < 2 or np.any(np.diff(t) <= 0):
        return {"status": "rejected", "reason": "Timestamps are not strictly increasing.", "rois": {}, "windows": []}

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
        "pipeline": {
            "window_seconds": WINDOW_SECONDS,
            "hop_seconds": WINDOW_HOP_SECONDS,
            "minimum_roi_coverage": MIN_WINDOW_COVERAGE,
            "maximum_interpolated_gap_seconds": MAX_INTERPOLATED_GAP_SECONDS,
            "stages": ["ROI validity gating", "short-gap-only resampling", "rolling RGB baseline normalization", "linear detrending", "GREEN/CHROM/POS projection", "Butterworth cardiac bandpass", "separate raw-RGB respiratory modulation branch", "Welch spectral diagnostics", "window and ROI agreement analysis"],
        },
    }
    if duration < MIN_DURATION:
        return {"status": "insufficient_duration", "reason": "At least 30 seconds are required for experimental HR analysis.", **common, "rois": {}, "windows": []}
    if fs < FS_MIN:
        return {"status": "rejected", "reason": f"Sampling rate below {FS_MIN:.1f} Hz.", **common, "rois": {}, "windows": []}
    if jitter > 0.20 or max_gap_ratio > 2.5:
        return {"status": "rejected", "reason": "Timestamp jitter or gaps exceed engineering guardrails. Missing time is not fabricated.", **common, "rois": {}, "windows": []}

    window_results: list[dict[str, Any]] = []
    window_csv_rows: list[dict[str, Any]] = []
    denoised_rows: list[dict[str, Any]] = []
    start_times = np.arange(float(t[0]), float(t[-1]) - WINDOW_SECONDS + 1e-9, WINDOW_HOP_SECONDS)

    for window_start in start_times:
        window_end = window_start + WINDOW_SECONDS
        mask = (t >= window_start) & (t < window_end)
        if np.count_nonzero(mask) < int(fs * WINDOW_SECONDS * 0.75):
            continue
        part = df.loc[mask].reset_index(drop=True)
        tw = t[mask]
        local_intervals = np.diff(tw)
        local_gap_ratio = float(np.max(local_intervals) / median_dt) if len(local_intervals) else float("inf")
        window_obj: dict[str, Any] = {
            "start_seconds": round(float(window_start), 3),
            "end_seconds": round(float(window_end), 3),
            "samples": int(len(part)),
            "timestamp_max_gap_ratio": round(local_gap_ratio, 3),
            "motion_diagnostics": _window_motion_diagnostics(part),
            "illumination_diagnostics": _window_illumination_diagnostics(part),
            "rois": {},
        }
        if local_gap_ratio > 2.5:
            window_obj["status"] = "rejected_timestamp_gap"
            window_results.append(window_obj)
            continue

        window_candidates = []
        window_rr_candidates = []
        for roi in ROIS:
            valid_col = f"{roi}_valid"
            if valid_col not in part:
                window_obj["rois"][roi] = {"status": "missing_validity_column", "methods": {}}
                continue
            valid = _as_bool(part[valid_col])
            channel_cols = [f"{roi}_{channel}" for channel in CHANNELS]
            if not all(column in part for column in channel_cols):
                window_obj["rois"][roi] = {"status": "missing_rgb_channels", "methods": {}}
                continue
            raw = part[channel_cols].apply(pd.to_numeric, errors="coerce").to_numpy(float)
            resampled, roi_diag = _resample_roi(part, tw, valid, raw, median_dt)
            if resampled is None:
                window_obj["rois"][roi] = {"status": "rejected_roi_quality", "methods": {}, **roi_diag}
                continue

            respiration_result = _estimate_rr(resampled, fs)

            if respiration_result.get("rr_bpm") is not None:
                window_rr_candidates.append(respiration_result["rr_bpm"])

            waveforms = {
                "GREEN": green_method(resampled, fs),
                "CHROM": chrom_method(resampled, fs),
                "POS": pos_method(resampled, fs),
            }
            method_results = {}
            for method_name, waveform in waveforms.items():
                filtered = _bandpass(waveform, fs)
                method_results[method_name] = _estimate_hr(waveform, fs)
                if return_artifacts:
                    for sample_index, sample_value in enumerate(filtered):
                        denoised_rows.append({
                            "window_start_seconds": round(float(window_start), 3),
                            "timestamp_seconds": round(float(tw[0] + sample_index * median_dt), 6),
                            "roi": roi,
                            "method": method_name,
                            "filtered_pulse_signal": float(sample_value),
                        })
                window_csv_rows.append({
                    "window_start_seconds": round(float(window_start), 3),
                    "window_end_seconds": round(float(window_end), 3),
                    "roi": roi,
                    "method": method_name,
                    "status": method_results[method_name].get("status"),
                    "hr_candidate_bpm": method_results[method_name].get("hr_bpm"),
                    "spectral_concentration": method_results[method_name].get("spectral_concentration"),
                    "peak_to_median_power": method_results[method_name].get("peak_to_median_power"),
                    "band_snr_db": method_results[method_name].get("band_snr_db"),
                    "roi_valid_fraction": roi_diag["valid_fraction"],
                    "longest_invalid_run_seconds": roi_diag["longest_invalid_run_seconds"],
                })

            consensus = _candidate_consensus(method_results)
            window_obj["rois"][roi] = {
                "status": "analyzed",
                **roi_diag,
                "methods": method_results,
                "method_consensus": consensus,
                "respiration": respiration_result,
            }
            if consensus.get("candidate_hr_bpm") is not None:
                window_candidates.append(consensus["candidate_hr_bpm"])

        if len(window_candidates) >= 2:
            spread = float(max(window_candidates) - min(window_candidates))
            if spread <= 15.0:
                window_obj["status"] = "experimental_window_consensus"
                window_obj["experimental_hr_candidate_bpm"] = round(float(np.median(window_candidates)), 1)
                window_obj["roi_candidate_spread_bpm"] = round(spread, 2)
            else:
                window_obj["status"] = "roi_disagreement"
                window_obj["experimental_hr_candidate_bpm"] = None
                window_obj["roi_candidate_spread_bpm"] = round(spread, 2)
        else:
            window_obj["status"] = "insufficient_roi_consensus"
            window_obj["experimental_hr_candidate_bpm"] = None
            window_obj["roi_candidate_spread_bpm"] = None
        if len(window_rr_candidates) >= 2:
            rr_spread = max(window_rr_candidates) - min(window_rr_candidates)
            if rr_spread <= 6.0:
                window_obj["experimental_rr_candidate_bpm"] = round(
                    float(np.median(window_rr_candidates)), 1
                )
                window_obj["rr_roi_spread_bpm"] = round(float(rr_spread), 2)
                window_obj["rr_status"] = "experimental_roi_consensus"
            else:
                window_obj["experimental_rr_candidate_bpm"] = None
                window_obj["rr_roi_spread_bpm"] = round(float(rr_spread), 2)
                window_obj["rr_status"] = "roi_disagreement"
        else:
            window_obj["experimental_rr_candidate_bpm"] = None
            window_obj["rr_roi_spread_bpm"] = None
            window_obj["rr_status"] = "insufficient_roi_consensus"

        window_results.append(window_obj)

    accepted = [w["experimental_hr_candidate_bpm"] for w in window_results if w.get("experimental_hr_candidate_bpm") is not None]
    analyzed_rois = {roi: {"windows_analyzed": sum(1 for w in window_results if w.get("rois", {}).get(roi, {}).get("status") == "analyzed"),
                           "windows_rejected": sum(1 for w in window_results if w.get("rois", {}).get(roi, {}).get("status") == "rejected_roi_quality")}
                     for roi in ROIS}
    if accepted:
        overall_status = "experimental_windowed_candidates_available"
        overall_candidate = round(float(np.median(accepted)), 1)
    else:
        overall_status = "no_usable_window_consensus"
        overall_candidate = None

    accepted_rr = [
        w["experimental_rr_candidate_bpm"]
        for w in window_results
        if w.get("experimental_rr_candidate_bpm") is not None
    ]
    overall_rr = (
        round(float(np.median(accepted_rr)), 1)
        if accepted_rr else None
    )

    result: dict[str, Any] = {
        "status": overall_status,
        **common,
        "window_count": len(window_results),
        "accepted_window_count": len(accepted),
        "experimental_hr_candidate_bpm": overall_candidate,
        "experimental_rr_candidate_bpm": overall_rr,
        "accepted_rr_window_count": len(accepted_rr),
        "rr_window_candidate_spread_bpm": (
            round(float(np.max(accepted_rr) - np.min(accepted_rr)), 2)
            if len(accepted_rr) > 1
            else (0.0 if accepted_rr else None)
        ),
        "window_candidate_median_bpm": overall_candidate,
        "window_candidate_spread_bpm": round(float(np.max(accepted) - np.min(accepted)), 2) if len(accepted) > 1 else (0.0 if accepted else None),
        "roi_summary": analyzed_rois,
        "windows": window_results,
        "interpretation": "Experimental HR and respiratory-rate candidates only. No synchronized reference measurement or subject-independent validation has been applied. Do not use for medical decisions.",
    }
    if return_artifacts:
        result["_artifacts"] = {
            "signal_windows_rows": window_csv_rows,
            "denoised_signal_rows": denoised_rows,
        }
    return result
