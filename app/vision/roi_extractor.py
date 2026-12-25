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
    valid: bool = False
    clipped_pixel_fraction: Optional[float] = None

    def to_dict(self):
        return asdict(self)


class FaceROIExtractor:
    """
    FaceMesh-guided facial candidate-skin masks.

    The face oval constrains each region. Eye and mouth polygons are removed,
    then the masks are eroded to reduce boundary contamination. This is still
    an engineering rPPG preprocessing stage, not a clinically validated skin
    segmentation model.
    """

    FACE_OVAL = [
        10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288,
        397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136,
        172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109
    ]
    LEFT_EYE = [33, 160, 158, 133, 153, 144]
    RIGHT_EYE = [362, 385, 387, 263, 373, 380]
    MOUTH = [
        61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291,
        308, 324, 318, 402, 317, 14, 87, 178, 88, 95, 78
    ]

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
    def _landmark_points(landmarks, indices, width, height):
        points = []
        for index in indices:
            point = landmarks[index]
            x = int(np.clip(round(point.x * width), 0, width - 1))
            y = int(np.clip(round(point.y * height), 0, height - 1))
            points.append([x, y])
        return np.asarray(points, dtype=np.int32)

    @staticmethod
    def _fill_polygon(mask, points, value):
        if len(points) >= 3:
            cv2.fillPoly(mask, [points], value)

    @staticmethod
    def _stats(frame_bgr: np.ndarray, mask: np.ndarray) -> ROIStats:
        pixels = frame_bgr[mask > 0]
        count = int(len(pixels))
        if count < 80:
            return ROIStats(pixel_count=count)

        pixels = pixels.astype(np.float32)
        b, g, r = pixels[:, 0], pixels[:, 1], pixels[:, 2]
        clipped = np.any((pixels <= 3) | (pixels >= 252), axis=1)

        return ROIStats(
            r_mean=float(np.mean(r)),
            g_mean=float(np.mean(g)),
            b_mean=float(np.mean(b)),
            r_median=float(np.median(r)),
            g_median=float(np.median(g)),
            b_median=float(np.median(b)),
            pixel_count=count,
            valid=True,
            clipped_pixel_fraction=float(np.mean(clipped)),
        )

    def process(self, frame_bgr: np.ndarray) -> dict:
        height, width = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        result = self._mesh.process(rgb)

        output = {
            "face_detected": False,
            "forehead": ROIStats().to_dict(),
            "left_cheek": ROIStats().to_dict(),
            "right_cheek": ROIStats().to_dict(),
            "frame_brightness": float(
                np.mean(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY))
            ),
            "frame_width": width,
            "frame_height": height,
            "face_center_x_norm": None,
            "face_center_y_norm": None,
            "face_width_norm": None,
            "face_height_norm": None,
        }

        if not result.multi_face_landmarks:
            return output

        landmarks = result.multi_face_landmarks[0].landmark
        xs = np.asarray([point.x for point in landmarks], dtype=np.float32)
        ys = np.asarray([point.y for point in landmarks], dtype=np.float32)

        x_min = float(np.clip(np.min(xs), 0.0, 1.0))
        x_max = float(np.clip(np.max(xs), 0.0, 1.0))
        y_min = float(np.clip(np.min(ys), 0.0, 1.0))
        y_max = float(np.clip(np.max(ys), 0.0, 1.0))
        face_width = x_max - x_min
        face_height = y_max - y_min

        if face_width <= 0 or face_height <= 0:
            return output

        face_mask = np.zeros((height, width), dtype=np.uint8)
        oval = self._landmark_points(
            landmarks, self.FACE_OVAL, width, height
        )
        self._fill_polygon(face_mask, oval, 255)

        exclusion_mask = np.zeros_like(face_mask)
        for indices in (self.LEFT_EYE, self.RIGHT_EYE, self.MOUTH):
            polygon = self._landmark_points(
                landmarks, indices, width, height
            )
            self._fill_polygon(exclusion_mask, polygon, 255)

        # Region rectangles are clipped to the actual FaceMesh face oval.
        # Coordinates are relative to the detected face bounding box.
        regions = {
            "forehead": (0.25, 0.10, 0.75, 0.38),
            "left_cheek": (0.10, 0.48, 0.43, 0.73),
            "right_cheek": (0.57, 0.48, 0.90, 0.73),
        }

        output["face_detected"] = True
        output["face_center_x_norm"] = float((x_min + x_max) / 2.0)
        output["face_center_y_norm"] = float((y_min + y_max) / 2.0)
        output["face_width_norm"] = float(face_width)
        output["face_height_norm"] = float(face_height)

        for name, (rx1, ry1, rx2, ry2) in regions.items():
            x1 = int(np.clip((x_min + rx1 * face_width) * width, 0, width))
            y1 = int(np.clip((y_min + ry1 * face_height) * height, 0, height))
            x2 = int(np.clip((x_min + rx2 * face_width) * width, 0, width))
            y2 = int(np.clip((y_min + ry2 * face_height) * height, 0, height))

            region_mask = np.zeros_like(face_mask)
            if x2 > x1 and y2 > y1:
                region_mask[y1:y2, x1:x2] = 255

            region_mask = cv2.bitwise_and(region_mask, face_mask)
            region_mask[exclusion_mask > 0] = 0

            # Erode boundaries to reduce mixed pixels around ROI edges.
            kernel = np.ones((3, 3), dtype=np.uint8)
            region_mask = cv2.erode(region_mask, kernel, iterations=1)

            output[name] = self._stats(frame_bgr, region_mask).to_dict()

        return output
