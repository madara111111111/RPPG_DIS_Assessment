# Facial Health Monitor — Sprint 1

Sprint 1 implements video ingestion, face tracking, coarse facial ROI extraction, timestamped RGB traces, CSV export, and waveform plots.

## Requirements
- Windows 10/11 x64
- Python 3.11 x64 (recommended for this dependency set)
- Webcam for live capture
- NVIDIA GPU is not required for Sprint 1. OpenCV + MediaPipe processing here runs on CPU.

## Setup (PowerShell)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000

If PowerShell blocks activation, use:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Features
- Upload video: `/api/v1/upload`
- Live webcam: browser sends JPEG frames over WebSocket `/api/v1/live/{session_id}`
- Health check: `/health`
- API docs: `/docs`
- CSV and PNG outputs are saved under `results/<analysis_id>/`.

## Important processing notes
- Source timestamps are retained. Frames are sampled at no more than the configured target FPS; frames are never duplicated to fake 30 FPS.
- A source video below 30 FPS remains below 30 effective samples per second.
- ROI extraction is an initial geometry-based prototype, not a clinically validated skin segmentation method.
- RGB values are camera pixel statistics, not blood pressure or heart-rate measurements.
- No HR, RR, BP, diagnosis, or clinical interpretation is produced in Sprint 1.
- Uploaded source videos are removed after processing. Live frames are not persisted; only extracted RGB traces and diagnostics are saved.
- Live webcam streaming is local to the browser and local FastAPI server. Do not expose this prototype to the public internet.

## Outputs
- `rgb_traces.csv`: one row per sampled frame, timestamp, ROI RGB statistics, face status and quality diagnostics.
- `rgb_traces.png`: time-series plots for R/G/B in each ROI.
- `summary.json`: processing metadata and counts.

## Troubleshooting
- Confirm Python is 3.11 x64: `python --version`.
- Confirm imports: `python -c "import cv2, mediapipe, numpy, fastapi; print('imports OK')"`
- If MediaPipe fails to install, verify you are using 64-bit CPython 3.11 and recreate the virtual environment.
- If camera access fails, close other apps using the webcam and allow camera access in Windows Privacy settings.
