"""
Face Recognizer — OpenCV LBPH backend
Replaces the dlib/face_recognition library which does NOT support Python 3.14.
Uses cv2.face.LBPHFaceRecognizer (pre-built, no C++ compilation needed).
"""
import cv2
import numpy as np
import os


class FaceRecognizer:
    def __init__(self):
        # LBPH = Local Binary Patterns Histogram — fast, works offline, no dlib needed
        # Increased confidence threshold to 115.0 to handle real-world lighting changes
        self.recognizer = cv2.face.LBPHFaceRecognizer_create(
            radius=1, neighbors=8, grid_x=8, grid_y=8, threshold=115.0
        )
        self.face_detector = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        self.label_map: dict[int, tuple[str, str]] = {}   # int id → (name, status)
        self.is_loaded = False

    # ------------------------------------------------------------------
    def load_known_faces(self, registry_data):
        """
        Train the LBPH recognizer from the database registry.
        registry_data: list of (name, status, threat_level, photo_path) tuples
                       OR (name, photo_path) tuples — both are handled.
        """
        faces, labels = [], []
        self.label_map = {}

        for idx, row in enumerate(registry_data):
            # Support both 2-column and 4-column registry rows
            name       = row[0]
            status     = row[1] if len(row) > 2 else "UNKNOWN"
            photo_path = row[-1]          # last column is always the path

            if not photo_path or not os.path.exists(photo_path):
                print(f"Face Engine: Skipping {name} — photo not found at {photo_path}")
                continue

            img = cv2.imread(photo_path, cv2.IMREAD_GRAYSCALE)
            if img is None:
                print(f"Face Engine: Could not read image for {name}")
                continue

            detected = self.face_detector.detectMultiScale(
                img, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30)
            )

            if len(detected) == 0:
                # Fallback to more lenient settings before giving up
                detected = self.face_detector.detectMultiScale(
                    img, scaleFactor=1.05, minNeighbors=3, minSize=(20, 20)
                )

            if len(detected) == 0:
                # No face detected in the photo — use the whole image resized
                face_img = cv2.resize(img, (128, 128))
                print(f"Face Engine: WARNING - No face found for {name}, using full image fallback.")
            else:
                x, y, w, h = detected[0]
                face_img = cv2.resize(img[y:y+h, x:x+w], (128, 128))

            faces.append(face_img)
            labels.append(idx)
            self.label_map[idx] = (name, status)
            print(f"Face Engine: Loaded signature for {name} (using {'cropped face' if len(detected) > 0 else 'full image'})")

        if faces:
            self.recognizer.train(faces, np.array(labels))
            self.is_loaded = True
            print(f"Face Engine: Trained on {len(faces)} face(s).")
        else:
            print("Face Engine: No valid faces found — recognition disabled.")

    # ------------------------------------------------------------------
    def recognize_faces(self, frame):
        """
        Detect and identify faces in a BGR frame.
        Returns: list of ((name, status), (top, right, bottom, left))
        """
        if not self.is_loaded:
            return []

        # Convert original full-size frame to gray for high-quality cropping
        full_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Work on a 0.75-size gray copy for fast and highly accurate face detection
        scale = 0.75
        small = cv2.resize(full_gray, (0, 0), fx=scale, fy=scale)

        detected = self.face_detector.detectMultiScale(
            small, scaleFactor=1.1, minNeighbors=5, minSize=(22, 22)
        )

        results = []
        for (x, y, w, h) in detected:
            # Scale coordinates back to original frame size
            X, Y, W, H = int(x / scale), int(y / scale), int(w / scale), int(h / scale)

            # Ensure coordinates are safely within image boundaries before cropping
            Y1 = max(0, Y)
            Y2 = min(full_gray.shape[0], Y + H)
            X1 = max(0, X)
            X2 = min(full_gray.shape[1], X + W)

            # Crop high-resolution face ROI to match training crop quality
            face_roi = cv2.resize(full_gray[Y1:Y2, X1:X2], (128, 128))

            try:
                label_id, confidence = self.recognizer.predict(face_roi)
                # Lower confidence = better match in LBPH; threshold is set in constructor
                name_info = self.label_map.get(label_id, ("Unknown", "UNKNOWN"))
                print(f"Face Engine: Match candidate label_id={label_id} ({name_info[0]}), confidence={confidence:.2f}")
            except Exception as e:
                print(f"Face Engine: Prediction error: {e}")
                name_info = ("Unknown", "UNKNOWN")

            # Coordinates for YOLO overlap matching and front-end drawing
            top, right, bottom, left = Y, X + W, Y + H, X
            results.append((name_info, (top, right, bottom, left)))

        return results
