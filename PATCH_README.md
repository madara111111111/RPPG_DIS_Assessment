# Sprint 1.5 integrated patch

This overlay updates the existing FastAPI project in place.

Included:
- Timestamp-driven webcam sampling using requestVideoFrameCallback (with RAF fallback)
- One in-flight frame at a time, explicit server ACK for every processed frame
- Client counters for captured/sent/acknowledged/skipped frames
- Face geometry and face-loss-run diagnostics
- Per-ROI quality and 5-second window diagnostics
- Experimental GREEN, CHROM and POS extraction with FFT HR-band diagnostics
- Conservative rejection of short, low-rate, jittery, gappy or low-coverage recordings
- JSON output: signal_analysis.json

Important:
- The live diagnostic profile is 15 FPS, not a claim that 15 FPS is the final product target.
- No RR or BP values are produced.
- HR candidates are experimental and are not medical measurements.
- The capture eligibility thresholds are engineering guardrails, not validated clinical criteria.
- Keep the app bound to localhost. Do not expose this prototype publicly.
