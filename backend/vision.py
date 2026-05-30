import cv2
import threading
import time
from ultralytics import YOLO

class VisionEngine:
    def __init__(self, model_path="yolov8n.pt"):
        self.model = YOLO(model_path)
        self.cap = None
        self.is_running = False
        self.latest_frame = None
        self.detections = []
        self.lock = threading.Lock()

    def start(self, source=0):
        self.cap = cv2.VideoCapture(source)
        self.is_running = True
        threading.Thread(target=self._update, daemon=True).start()

    def stop(self):
        self.is_running = False
        if self.cap:
            self.cap.release()

    def _update(self):
        while self.is_running:
            success, frame = self.cap.read()
            if not success:
                continue

            # Run inference
            results = self.model(frame, verbose=False)[0]
            
            # Process results
            current_detections = []
            for box in results.boxes:
                cls = int(box.cls[0])
                label = self.model.names[cls]
                conf = float(box.conf[0])
                coords = box.xyxy[0].tolist() # [x1, y1, x2, y2]
                
                if conf > 0.4: # Sensitivity threshold
                    current_detections.append({
                        "label": label,
                        "confidence": conf,
                        "box": coords
                    })
                    
                    # Draw on frame for the stream
                    x1, y1, x2, y2 = map(int, coords)
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                    cv2.putText(frame, f"{label} {conf:.2f}", (x1, y1 - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

            with self.lock:
                self.latest_frame = frame
                self.detections = current_detections
            
            time.sleep(0.01) # Cap FPS slightly for stability

    def get_frame(self):
        with self.lock:
            if self.latest_frame is None:
                return None
            _, buffer = cv2.imencode('.jpg', self.latest_frame)
            return buffer.tobytes()

    def get_detections(self):
        with self.lock:
            return self.detections
