from dataclasses import dataclass, asdict
from typing import Optional
import cv2
import mediapipe as mp
import numpy as np

@dataclass
class ROIStats:
    r_mean: Optional[float] = None
    g_mean: Optional[float] = None
    b_mean: Optional[float] = None
    r_median: Optional[float] = None
    g_median: Optional[float] = None
    b_median: Optional[float] = None
    pixel_count: int = 0

    def to_dict(self):
        return asdict(self)

class FaceROIExtractor:
    """Initial geometry-based ROI extractor. One instance per processing stream."""

    def __init__(self, min_detection_confidence: float = 0.6):
        self._mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=1,
            refine_landmarks=False,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=0.6,
        )

    def close(self):
        self._mesh.close()

    @staticmethod
    def _stats(frame_bgr: np.ndarray, box) -> ROIStats:
        h, w = frame_bgr.shape[:2]
        x1, y1, x2, y2 = box
        x1, x2 = max(0, min(w, x1)), max(0, min(w, x2))
        y1, y2 = max(0, min(h, y1)), max(0, min(h, y2))
        if x2 <= x1 or y2 <= y1:
            return ROIStats()
        crop = frame_bgr[y1:y2, x1:x2]
        if crop.size == 0:
            return ROIStats()
        # OpenCV uses BGR; export channel values in RGB order.
        pixels = crop.reshape(-1, 3).astype(np.float32)
        b, g, r = pixels[:, 0], pixels[:, 1], pixels[:, 2]
        return ROIStats(
            r_mean=float(np.mean(r)), g_mean=float(np.mean(g)), b_mean=float(np.mean(b)),
            r_median=float(np.median(r)), g_median=float(np.median(g)), b_median=float(np.median(b)),
            pixel_count=int(len(pixels)),
        )

    def process(self, frame_bgr: np.ndarray) -> dict:
        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        result = self._mesh.process(rgb)
        output = {
            "face_detected": False,
            "forehead": ROIStats().to_dict(),
            "left_cheek": ROIStats().to_dict(),
            "right_cheek": ROIStats().to_dict(),
            "frame_brightness": float(np.mean(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY))),
            "frame_width": w,
            "frame_height": h,
        }
        if not result.multi_face_landmarks:
            return output

        landmarks = result.multi_face_landmarks[0].landmark
        xs = [p.x for p in landmarks]
        ys = [p.y for p in landmarks]
        x_min, x_max = max(0.0, min(xs)), min(1.0, max(xs))
        y_min, y_max = max(0.0, min(ys)), min(1.0, max(ys))
        fw, fh = x_max - x_min, y_max - y_min
        if fw <= 0 or fh <= 0:
            return output

        # Coarse boxes relative to the detected face bounding box.
        # These are engineering ROIs only; skin segmentation/mask refinement is a later task.
        boxes = {
            "forehead": (
                int((x_min + 0.28 * fw) * w), int((y_min + 0.10 * fh) * h),
                int((x_min + 0.72 * fw) * w), int((y_min + 0.32 * fh) * h),
            ),
            "left_cheek": (
                int((x_min + 0.12 * fw) * w), int((y_min + 0.52 * fh) * h),
                int((x_min + 0.42 * fw) * w), int((y_min + 0.75 * fh) * h),
            ),
            "right_cheek": (
                int((x_min + 0.58 * fw) * w), int((y_min + 0.52 * fh) * h),
                int((x_min + 0.88 * fw) * w), int((y_min + 0.75 * fh) * h),
            ),
        }
        output["face_detected"] = True
        for name, box in boxes.items():
            output[name] = self._stats(frame_bgr, box).to_dict()
        return output
