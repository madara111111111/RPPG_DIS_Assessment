# Sprint 1.6 - Windowed signal conditioning and baseline

## What changed

- Replaced whole-recording-only HR analysis with overlapping 15-second windows and a 5-second hop.
- Enforced per-window ROI coverage and maximum contiguous missing-data duration. Long missing runs are rejected instead of interpolated across.
- Added rolling RGB baseline normalization, linear detrending, and a zero-phase Butterworth cardiac bandpass.
- Corrected the POS projection so it uses the POS plane basis instead of reusing the CHROM basis.
- Added Welch spectral diagnostics, interpolated peak frequency, peak-to-median power, and band SNR.
- Added per-window face-motion and frame-brightness diagnostics.
- Added ROI-level method agreement and cross-ROI agreement guardrails. The guardrails are engineering heuristics, not clinical criteria.
- Added `signal_windows.csv` and `denoised_signals.csv` outputs for auditability.

## Baseline fixed from the user's Sprint 1.5 recordings

The source values and old pipeline candidates are captured in `baseline/sprint1_5_baseline.json`.

### Webcam

- 2,330 frames over 77.418 seconds.
- Median timestamp rate: 30.303 FPS; effective sampling rate: 30.083 FPS.
- Timestamp jitter CV: 0.084; no gaps above the 250 ms capture threshold.
- Face detection: 93.00%.
- Old pipeline generated nine experimental candidates with a 36.57 BPM cross-method/ROI spread.
- New Sprint 1.6 replay: 13 windows, but zero windows met the combined ROI/method consensus guardrails.

### Uploaded video

- 460 frames over 30.592 seconds.
- Median timestamp rate: 15.617 FPS; effective sampling rate: 15.004 FPS.
- Timestamp jitter CV: 0.0922; no large timestamp gaps.
- Face detection: 86.52%.
- Old pipeline rejected all ROIs for coverage, producing no HR candidates.
- New Sprint 1.6 replay: four 15-second windows, zero combined ROI/method consensus windows. Early windows were rejected for ROI coverage or contiguous missing-data gaps.

## Interpretation

Capture timing has improved on the webcam. The remaining bottleneck is physiological signal quality and algorithm/ROI disagreement, not raw frame delivery. The new pipeline is intentionally conservative and may return no candidate. That is preferable to presenting an unsupported number.

The synthetic regression test contains a known 1.2 Hz pulse (72 BPM) plus low-frequency illumination drift. The pipeline recovers the synthetic reference within 3 BPM. This verifies code behavior on controlled synthetic data only. It does not validate performance on a person or establish clinical accuracy.

## Noise conditioning implemented

1. Rolling RGB baseline normalization to suppress slow illumination drift.
2. Linear detrending.
3. GREEN, CHROM, and corrected POS projections.
4. Zero-phase Butterworth cardiac bandpass (0.7-3.5 Hz).
5. Window-level ROI coverage and long-gap rejection.
6. Motion and brightness diagnostics.

Motion is currently detected and reported, not adaptively subtracted from the pulse waveform. Do not describe this release as complete motion-artifact cancellation. The next motion-correction design should be tested against synchronized reference PPG/ECG before enabling automatic subtraction.

## Run

```powershell
Set-Location "D:\rPPG_assessment_DIS"
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -v
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Each new analysis should produce:

- `quality_report.json`
- `signal_analysis.json`
- `signal_windows.csv`
- `denoised_signals.csv`
- `rgb_traces.csv`
- `rgb_traces.png`
- `summary.json`

## Non-negotiable limitations

- HR values remain experimental candidates, not medical measurements.
- No RR or BP estimator is included.
- No accuracy claim can be made without synchronized reference measurements and subject-independent validation.
- Do not expose this prototype publicly or use it for diagnosis, triage, or treatment decisions.
