from pydantic import BaseModel
from typing import Optional

class ProcessSummary(BaseModel):
    analysis_id: str
    source_type: str
    source_fps: Optional[float]
    target_fps: float
    sampled_frames: int
    face_detected_frames: int
    face_detection_rate: float
    effective_sampling_fps: Optional[float]
    csv_url: str
    plot_url: str
    status: str
