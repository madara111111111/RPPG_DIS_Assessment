from pathlib import Path
import json
import uuid
import shutil

import cv2
import numpy as np
from fastapi.middleware.cors import CORSMiddleware
from fastapi import (
    FastAPI, UploadFile, File, HTTPException, WebSocket, WebSocketDisconnect
)
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, UPLOAD_DIR, RESULTS_DIR, TARGET_FPS
from app.services.video_processor import process_video, _flatten, save_outputs
from app.vision.roi_extractor import FaceROIExtractor

app = FastAPI(title="Facial Health Monitor - Sprint 1.6", version="0.4.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_origin_regex=r"https://[a-zA-Z0-9-]+\.vercel\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

ALLOWED_SUFFIXES = {".mp4", ".mov", ".m4v", ".avi", ".webm"}


@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE_DIR / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "sprint": "1.6",
        "target_fps": TARGET_FPS
    }



@app.post("/api/v1/upload")
def upload_video(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()

    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(400, "Unsupported video extension.")

    temp_path = UPLOAD_DIR / f"{uuid.uuid4()}{suffix}"

    try:
        with temp_path.open("wb") as dest:
            shutil.copyfileobj(file.file, dest)

        return process_video(temp_path, source_type="upload")

    except ValueError as exc:
        raise HTTPException(422, str(exc))

    except Exception as exc:
        raise HTTPException(
            500,
            f"Video processing failed: {type(exc).__name__}: {exc}"
        )

    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)
        file.file.close()



@app.get("/api/v1/results/{analysis_id}/summary")
def get_summary(analysis_id: str):
    try:
        uuid.UUID(analysis_id)
    except ValueError:
        raise HTTPException(400, "Invalid analysis ID.")

    path = RESULTS_DIR / analysis_id / "summary.json"
    if not path.exists():
        raise HTTPException(404, "Analysis not found.")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/v1/results/{analysis_id}/{filename}")
def get_output(analysis_id: str, filename: str):
    try:
        uuid.UUID(analysis_id)
    except ValueError:
        raise HTTPException(400, "Invalid analysis ID.")

    allowed = {
        "rgb_traces.csv", "rgb_traces.png",
        "quality_report.json", "signal_analysis.json", "signal_windows.csv",
        "denoised_signals.csv", "summary.json",
    }
    if filename not in allowed:
        raise HTTPException(400, "Unsupported output.")

    path = RESULTS_DIR / analysis_id / filename
    if not path.exists():
        raise HTTPException(404, "Output not found.")
    return FileResponse(path)


@app.websocket("/api/v1/live/{session_id}")
async def live_stream(websocket: WebSocket, session_id: str):
    try:
        uuid.UUID(session_id)
    except ValueError:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    extractor = FaceROIExtractor()
    rows = []
    expected_sequence = 0
    last_timestamp = None
    started_at = None

    try:
        while True:
            metadata_text = await websocket.receive_text()
            metadata = json.loads(metadata_text)
            jpeg_bytes = await websocket.receive_bytes()

            timestamp = float(metadata["timestamp_seconds"])
            sequence = int(metadata["sequence_number"])

            if not np.isfinite(timestamp) or timestamp < 0 or sequence < 0:
                await websocket.send_json({"type": "error", "message": "Invalid timestamp or sequence number."})
                continue
            if sequence != expected_sequence:
                await websocket.send_json({
                    "type": "error",
                    "message": f"Sequence discontinuity: expected {expected_sequence}, received {sequence}.",
                    "expected_sequence": expected_sequence,
                })
                expected_sequence = sequence
            if last_timestamp is not None and timestamp <= last_timestamp:
                await websocket.send_json({"type": "error", "message": "Non-increasing source timestamp. Frame rejected."})
                continue

            encoded = np.frombuffer(jpeg_bytes, dtype=np.uint8)
            frame = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
            if frame is None:
                await websocket.send_json({"type": "error", "message": "Invalid JPEG frame"})
                continue

            stats = extractor.process(frame)
            rows.append(_flatten(timestamp, sequence, stats))
            expected_sequence = sequence + 1
            last_timestamp = timestamp
            if started_at is None:
                started_at = timestamp

            intervals = np.diff([row["timestamp_seconds"] for row in rows])
            median_dt = float(np.median(intervals)) if len(intervals) else None
            elapsed = float(last_timestamp - started_at) if started_at is not None else 0.0
            processing_fps = (len(rows) - 1) / elapsed if elapsed > 0 else None
            await websocket.send_json({
                "type": "ack",
                "sequence_number": sequence,
                "frames_processed": len(rows),
                "face_detection_rate_so_far": sum(bool(row["face_detected"]) for row in rows) / len(rows),
                "source_timestamp_fps": (1.0 / median_dt) if median_dt and median_dt > 0 else None,
                "processing_fps": processing_fps,
                "last_interval_seconds": float(intervals[-1]) if len(intervals) else None,
            })

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
        except Exception:
            pass
    finally:
        extractor.close()
        if rows:
            try:
                save_outputs(rows, session_id, "webcam", None, TARGET_FPS, len(rows))
            except Exception as exc:
                print(f"Could not save live session {session_id}: {exc}")

