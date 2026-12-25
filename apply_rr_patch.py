from pathlib import Path

p = Path("app/services/signal_processing.py")
s = p.read_text(encoding="utf-8")

# 1. Add respiratory frequency band.
if "RESP_BAND = (0.10, 0.50)" not in s:
    s = s.replace(
        "HR_BAND = (0.7, 3.5)",
        "HR_BAND = (0.7, 3.5)\nRESP_BAND = (0.10, 0.50)"
    )

# 2. Add independent respiratory estimator.
anchor = "def _max_false_run_seconds(valid: np.ndarray, dt: float) -> float:"
rr_function = '''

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

'''
if "def _estimate_rr(" not in s:
    if anchor not in s:
        raise RuntimeError("Could not locate RR insertion point.")
    s = s.replace(anchor, rr_function + "\n" + anchor)

# 3. Add RR candidates to each ROI.
old = '''        window_candidates = []
        for roi in ROIS:'''
new = '''        window_candidates = []
        window_rr_candidates = []
        for roi in ROIS:'''
if old not in s:
    raise RuntimeError("Could not locate window candidate initialization.")
s = s.replace(old, new, 1)

old = '''            waveforms = {
                "GREEN": green_method(resampled, fs),'''
new = '''            respiration_result = _estimate_rr(resampled, fs)

            if respiration_result.get("rr_bpm") is not None:
                window_rr_candidates.append(respiration_result["rr_bpm"])

            waveforms = {
                "GREEN": green_method(resampled, fs),'''
if old not in s:
    raise RuntimeError("Could not locate waveform processing block.")
s = s.replace(old, new, 1)

old = '''                "methods": method_results,
                "method_consensus": consensus,
            }'''
new = '''                "methods": method_results,
                "method_consensus": consensus,
                "respiration": respiration_result,
            }'''
if old not in s:
    raise RuntimeError("Could not locate ROI result block.")
s = s.replace(old, new, 1)

# 4. Add RR consensus for each window.
old = '''        window_results.append(window_obj)

    accepted = [w["experimental_hr_candidate_bpm"]'''
new = '''        if len(window_rr_candidates) >= 2:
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

    accepted = [w["experimental_hr_candidate_bpm"]'''
if old not in s:
    raise RuntimeError("Could not locate window result append block.")
s = s.replace(old, new, 1)

# 5. Add overall RR result.
old = '''    result: dict[str, Any] = {
        "status": overall_status,'''
new = '''    accepted_rr = [
        w["experimental_rr_candidate_bpm"]
        for w in window_results
        if w.get("experimental_rr_candidate_bpm") is not None
    ]
    overall_rr = (
        round(float(np.median(accepted_rr)), 1)
        if accepted_rr else None
    )

    result: dict[str, Any] = {
        "status": overall_status,'''
if old not in s:
    raise RuntimeError("Could not locate final result dictionary.")
s = s.replace(old, new, 1)

old = '''        "experimental_hr_candidate_bpm": overall_candidate,
        "window_candidate_median_bpm": overall_candidate,'''
new = '''        "experimental_hr_candidate_bpm": overall_candidate,
        "experimental_rr_candidate_bpm": overall_rr,
        "accepted_rr_window_count": len(accepted_rr),
        "rr_window_candidate_spread_bpm": (
            round(float(np.max(accepted_rr) - np.min(accepted_rr)), 2)
            if len(accepted_rr) > 1
            else (0.0 if accepted_rr else None)
        ),
        "window_candidate_median_bpm": overall_candidate,'''
if old not in s:
    raise RuntimeError("Could not locate final HR result fields.")
s = s.replace(old, new, 1)

# Update pipeline description and interpretation.
s = s.replace(
    '"Butterworth cardiac bandpass", "Welch spectral diagnostics",',
    '"Butterworth cardiac bandpass", "separate raw-RGB respiratory modulation branch", "Welch spectral diagnostics",'
)
s = s.replace(
    'Experimental rPPG candidates only. No synchronized reference measurement or subject-independent validation has been applied. Do not use for medical decisions.',
    'Experimental HR and respiratory-rate candidates only. No synchronized reference measurement or subject-independent validation has been applied. Do not use for medical decisions.'
)

p.write_text(s, encoding="utf-8")
print("RR implementation added successfully.")
