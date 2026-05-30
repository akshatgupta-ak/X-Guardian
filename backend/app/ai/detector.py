import cv2
import time
import numpy as np
import threading
from typing import Union
from ultralytics import YOLO
from ..core.config import settings
from .face_recognizer import FaceRecognizer


class VisionDetector:
    def __init__(self):
        self.lock = threading.Lock()
        self.model = YOLO(settings.MODEL_PATH)
        self.face_engine = FaceRecognizer()
        self.cap = None
        self.is_running = True
        self.camera_active = False
        # Runtime-mutable camera source (supports int index or URL string)
        self._current_source: Union[int, str] = settings.CAMERA_SOURCE
        self._init_camera(self._current_source)
        self.current_latency = 0
        self.frame_count = 0
        self.last_detections = []

        # Stability tracking attributes
        self.prev_gray = None
        self.motion_history = []
        self.is_camera_stable = True
        self.camera_shake_level = 0.0
        self.simulate_shake = False
        self.enable_eis = False
        self.accumulated_dx = 0.0
        self.accumulated_dy = 0.0

        # ── FIX: track whether a switch is in progress so get_frame
        #    doesn't reset camera_active during the warmup period.
        self._switching = False

    # ------------------------------------------------------------------
    # Camera management
    # ------------------------------------------------------------------
    def _init_camera(self, source: Union[int, str]):
        """Initialize or re-initialize the camera from a given source."""
        try:
            if self.cap:
                self.cap.release()

            # cv2.VideoCapture accepts both int and string sources
            self.cap = cv2.VideoCapture(source)

            if self.cap.isOpened():
                self._current_source = source
                self.camera_active = True
                # ── FIX: Some cameras (IP cams, USB cams) need a few
                #    frames to warm up before cap.read() returns a valid
                #    frame.  Drain 3 frames silently so the first real
                #    frame returned to the WebSocket is valid.
                for _ in range(3):
                    self.cap.read()
                print(f"Camera initialized: {source}")
            else:
                self.camera_active = False
                print(f"Failed to open camera: {source}")
        except Exception as e:
            self.camera_active = False
            print(f"Camera init error: {e}")

    def switch_camera(self, source: Union[int, str]) -> dict:
        """
        Switch to a different camera source at runtime.
        source can be:
          - int  : webcam index (0 = built-in, 1 = USB, …)
          - str  : RTSP/HTTP/DroidCam URL
        Returns a status dict.

        FIX: _switching flag prevents get_frame from resetting
        camera_active to False during the warmup window right after
        _init_camera completes (cameras need a moment before read()
        returns valid frames reliably).
        """
        with self.lock:
            # Try to convert numeric strings like "0", "1" to int
            if isinstance(source, str) and source.strip().lstrip("-").isdigit():
                source = int(source.strip())

            old_source = self._current_source
            self._switching = True
            try:
                self._init_camera(source)
            finally:
                self._switching = False

            if self.camera_active:
                settings.CAMERA_SOURCE = source          # keep config in sync
                # Reset optical-flow state for the new camera stream
                self.prev_gray = None
                self.motion_history = []
                return {"status": "ok", "source": str(source)}
            else:
                # Failed — try to recover the old source
                self._switching = True
                try:
                    self._init_camera(old_source)
                finally:
                    self._switching = False
                return {
                    "status": "error",
                    "message": f"Could not open source: {source}",
                    "current_source": str(self._current_source),
                }

    def get_current_source(self) -> str:
        return str(self._current_source)

    # ------------------------------------------------------------------
    # Frame grabbing & inference
    # ------------------------------------------------------------------
    def get_frame(self):
        with self.lock:
            if not self.camera_active or self.cap is None:
                # ── FIX: Don't attempt re-init while a switch is already
                #    in progress (switch_camera also holds self.lock, so
                #    this branch is only reached after a true offline event,
                #    not during a deliberate switch).
                if not self._switching:
                    self._init_camera(self._current_source)
                if not self.camera_active:
                    return None, []

            success, frame = self.cap.read()
            if not success:
                # ── FIX: Only mark camera offline when NOT in the middle
                #    of a switch (first frame after _init_camera often fails).
                if not self._switching:
                    print("Camera read failure. Attempting reset…")
                    self.camera_active = False
                return None, []

        # Artificially shake and blur the frame if simulated shake is active
        if getattr(self, "simulate_shake", False):
            import random
            dx = random.randint(-15, 15)
            dy = random.randint(-15, 15)
            M = np.float32([[1, 0, dx], [0, 1, dy]])
            frame = cv2.warpAffine(frame, M, (frame.shape[1], frame.shape[0]))

            blur_size = random.choice([7, 9, 11])
            kernel = np.zeros((blur_size, blur_size))
            kernel[int((blur_size - 1) / 2), :] = np.ones(blur_size)
            kernel = kernel / blur_size
            frame = cv2.filter2D(frame, -1, kernel)

        # Apply Electronic Image Stabilization (EIS) if active
        if getattr(self, "enable_eis", False):
            try:
                # Compute translation between previous stabilized frame and current frame
                small_frame = cv2.resize(frame, (320, 240))
                gray = cv2.cvtColor(small_frame, cv2.COLOR_BGR2GRAY)
                
                tx, ty = 0.0, 0.0
                if self.prev_gray is not None:
                    pts = cv2.goodFeaturesToTrack(self.prev_gray, maxCorners=40, qualityLevel=0.03, minDistance=8)
                    if pts is not None and len(pts) > 0:
                        next_pts, status, _ = cv2.calcOpticalFlowPyrLK(self.prev_gray, gray, pts, None)
                        if next_pts is not None and status is not None:
                            good_prev = pts[status == 1]
                            good_next = next_pts[status == 1]
                            if len(good_prev) > 0:
                                diff = good_next - good_prev
                                # Scale optical flow translation back to original frame size
                                scale_x = frame.shape[1] / 320.0
                                scale_y = frame.shape[0] / 240.0
                                tx = float(np.mean(diff[:, 0])) * scale_x
                                ty = float(np.mean(diff[:, 1])) * scale_y
                
                # Dampening decay factor (allows natural slow panning, but removes rapid vibrations)
                dampening = 0.85
                self.accumulated_dx = self.accumulated_dx * dampening + tx
                self.accumulated_dy = self.accumulated_dy * dampening + ty
                
                # Warp the frame to counteract accumulated displacement
                M_eis = np.float32([[1, 0, -self.accumulated_dx], [0, 1, -self.accumulated_dy]])
                frame = cv2.warpAffine(frame, M_eis, (frame.shape[1], frame.shape[0]))
                
                # Apply premium unsharp masking to sharpen any remaining motion blur
                gaussian = cv2.GaussianBlur(frame, (0, 0), 3)
                frame = cv2.addWeighted(frame, 1.6, gaussian, -0.6, 0)
            except Exception as e:
                print(f"EIS Stabilization Error: {e}")

        # Calculate camera stability
        try:
            self._calculate_camera_stability(frame)
        except Exception as e:
            print(f"Stability calculation error: {e}")

        self.frame_count += 1
        start_time = time.time()

        # OPTIMIZATION: run AI only on every 2nd frame (saves ~50 % CPU)
        if self.frame_count % 2 == 0:
            try:
                inference_frame = cv2.resize(frame, (640, 480))
                results = self.model(
                    inference_frame,
                    conf=settings.CONFIDENCE_THRESHOLD,
                    verbose=False,
                )

                detections = []
                person_detected = False

                for r in results:
                    for box in r.boxes:
                        x1, y1, x2, y2 = box.xyxy[0].tolist()
                        # Scale back to original frame size
                        x1 = x1 * (frame.shape[1] / 640)
                        x2 = x2 * (frame.shape[1] / 640)
                        y1 = y1 * (frame.shape[0] / 480)
                        y2 = y2 * (frame.shape[0] / 480)

                        label = self.model.names[int(box.cls[0])]
                        detections.append({
                            "label": label,
                            "confidence": float(box.conf[0]),
                            "box": [x1, y1, x2, y2],
                        })
                        if label == "person":
                            person_detected = True

                # Face recognition
                if person_detected:
                    face_results = []
                    if self.is_camera_stable:
                        try:
                            face_results = self.face_engine.recognize_faces(frame)
                        except Exception as e:
                            print(f"Face Recognition Error: {e}")

                    # Spatial matching of recognized faces with YOLO person detections
                    for det in detections:
                        if det["label"] == "person":
                            best_face = None
                            best_overlap = 0.0
                            px1, py1, px2, py2 = det["box"]

                            for (name, status), (ftop, fright, fbottom, fleft) in face_results:
                                ix1 = max(px1, fleft)
                                iy1 = max(py1, ftop)
                                ix2 = min(px2, fright)
                                iy2 = min(py2, fbottom)

                                inter_w = max(0.0, ix2 - ix1)
                                inter_h = max(0.0, iy2 - iy1)
                                inter_area = inter_w * inter_h

                                if inter_area > best_overlap:
                                    best_overlap = inter_area
                                    best_face = (name, status, (ftop, fright, fbottom, fleft))

                            if best_face:
                                name, status, (ftop, fright, fbottom, fleft) = best_face
                                det["label"] = name
                                det["person_info"] = {
                                    "name": name,
                                    "status": status,
                                    "threat_level": 1.0 if status == "CRIMINAL" else 0.0
                                }
                                # Draw recognized face details
                                color = (0, 255, 0) if status == "KNOWN" else ((0, 0, 255) if status == "CRIMINAL" else (0, 165, 255))
                                cv2.rectangle(frame, (fleft, ftop), (fright, fbottom), color, 2)
                                status_display = f"Face: {name}"
                                cv2.putText(
                                    frame, status_display, (fleft, ftop - 5),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1,
                                )
                            else:
                                # Unidentified/unregistered person fallback
                                if not self.is_camera_stable:
                                    det["label"] = "Unknown"
                                    det["person_info"] = {
                                        "name": "Unknown (Unstable Feed)",
                                        "status": "UNKNOWN",
                                        "threat_level": 0.1
                                    }
                                else:
                                    det["label"] = "Unknown"
                                    det["person_info"] = {
                                        "name": "Unknown",
                                        "status": "UNKNOWN",
                                        "threat_level": 0.1
                                    }

                self.last_detections = detections
            except Exception as e:
                print(f"Inference Engine Error: {e}")
        else:
            detections = self.last_detections

        # Draw YOLO boxes
        for det in detections:
            x1, y1, x2, y2 = map(int, det["box"])
            color = (0, 255, 0)
            label_text = det["label"]

            person_info = det.get("person_info")
            if person_info:
                status = person_info.get("status")
                name = person_info.get("name")
                if status == "CRIMINAL":
                    color = (0, 0, 255)
                    label_text = f"[CRIMINAL] {name}"
                elif status == "KNOWN":
                    color = (0, 255, 0)
                    label_text = f"[KNOWN] {name}"
                elif status == "UNKNOWN":
                    color = (0, 165, 255)
                    label_text = f"[UNKNOWN] {name}"
            elif label_text == "person":
                color = (0, 165, 255)
                label_text = "[UNKNOWN] Person"

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(
                frame, label_text, (x1, y1 - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2,
            )

        # Draw unstable feed warning indicator
        if not self.is_camera_stable:
            warning_text = f"UNSTABLE FEED (SHAKE: {self.camera_shake_level:.1f}px)"
            cv2.putText(
                frame, warning_text, (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2,
            )
            cv2.rectangle(frame, (0, 0), (frame.shape[1], frame.shape[0]), (0, 0, 255), 8)

        display_frame = cv2.resize(frame, (800, 450))
        self.current_latency = int((time.time() - start_time) * 1000)
        return display_frame, detections

    def _calculate_camera_stability(self, frame) -> float:
        """
        Calculate camera stability using sparse optical flow (Lucas-Kanade).
        Returns a float representing average frame-to-frame pixel motion.
        """
        small_frame = cv2.resize(frame, (320, 240))
        gray = cv2.cvtColor(small_frame, cv2.COLOR_BGR2GRAY)

        if self.prev_gray is None:
            self.prev_gray = gray
            return 0.0

        pts = cv2.goodFeaturesToTrack(self.prev_gray, maxCorners=40, qualityLevel=0.03, minDistance=8)

        motion = 0.0
        if pts is not None and len(pts) > 0:
            next_pts, status, _ = cv2.calcOpticalFlowPyrLK(self.prev_gray, gray, pts, None)
            if next_pts is not None and status is not None:
                good_prev = pts[status == 1]
                good_next = next_pts[status == 1]
                if len(good_prev) > 0:
                    distances = np.linalg.norm(good_next - good_prev, axis=1)
                    motion = float(np.mean(distances))

        self.prev_gray = gray
        self.motion_history.append(motion)
        if len(self.motion_history) > 10:
            self.motion_history.pop(0)

        self.camera_shake_level = float(np.mean(self.motion_history))
        self.is_camera_stable = self.camera_shake_level < 3.0
        return self.camera_shake_level

    def __del__(self):
        if hasattr(self, "cap") and self.cap:
            self.cap.release()
