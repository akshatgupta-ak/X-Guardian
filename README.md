<<<<<<< HEAD
# X-Guardian — AI Security Surveillance System

**Stack:** Python · FastAPI · YOLOv8 · OpenCV LBPH · SQLite3 · WebSocket · Vanilla JS

---

## Quick Start

### 1. Install dependencies
```bash
cd backend
pip install -r requirements.txt
```

### 2. Set up the database (run once)
```bash
cd backend
python init_db.py
```
Default login: **admin / admin123** — change after first login.

### 3. Start the server
```bash
cd backend
python run.py
```

### 4. Open the dashboard
- Login page: `frontend/login.html`
- Or open directly: `frontend/index.html`

---

## Camera Switching Guide

### From the Dashboard UI
1. Click **📷 CAMERA** in the top nav bar.
2. Choose a preset (PC Webcam, USB Cam, Cam 2) **or** type a custom URL.
3. Click **⟳ Switch Camera** — the `CAM:X` label updates on success.

### Camera Source Formats

| Source | Format to enter |
|--------|----------------|
| Built-in laptop webcam | `0` |
| USB webcam | `1` (or `2`, `3`…) |
| DroidCam (Android/iPhone) | `http://192.168.1.X:4747/video` |
| IP Webcam (Android) | `http://192.168.1.X:8080/video` |
| RTSP / CCTV camera | `rtsp://user:pass@192.168.1.X:554/stream` |

### Using Your Phone as a Camera (DroidCam)
1. Install **DroidCam** (Android/iOS) — free on Play Store / App Store.
2. Connect phone and PC to the **same Wi-Fi**.
3. Open DroidCam — note the IP and port shown (e.g. `192.168.1.5 : 4747`).
4. In the camera panel, enter: `http://192.168.1.5:4747/video` → Switch.

### Change Default Camera (Permanent)
Edit `backend/app/core/config.py`:
```python
CAMERA_SOURCE: Union[int, str] = 0      # built-in
CAMERA_SOURCE: Union[int, str] = 1      # USB webcam
CAMERA_SOURCE: Union[int, str] = "http://192.168.1.5:4747/video"   # DroidCam
```

---

## Database

| Table | Purpose |
|-------|---------|
| `registry` | Face-registered persons |
| `incidents` | AI-triggered security alerts |
| `detections` | Raw YOLO detection log |
| `camera_sessions` | Camera switch/start/stop history |
| `system_config` | Runtime settings |
| `access_log` | Dashboard access history |
| `alerts_sent` | Email/SMS/webhook delivery log |
| `users` | Admin and user accounts |

**Location:** `backend/logs/x_guardian.db`
**Reset:** `cd backend && python init_db.py`

---

## Bugs Fixed in This Version

| # | File | Issue | Fix |
|---|------|-------|-----|
| 1 | `app/api/detection.py` | `switch_camera()` blocked asyncio event loop → froze all WebSocket frames during switch | Wrapped with `await asyncio.to_thread()` |
| 2 | `app/ai/detector.py` | First frame after switch showed "Camera Offline" (camera warmup issue) | Added 3-frame drain + `_switching` guard flag + optical-flow reset |
| 3 | `backend/init_db.py` | No standalone DB creation script; fresh installs had no database | New `init_db.py` script creates all tables, views, and default admin |

---

## Project Structure

```
X-Guardian/
├── backend/
│   ├── init_db.py              ← Run once to create the database
│   ├── run.py                  ← Start the server
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py             ← FastAPI app + WebSocket
│   │   ├── ai/
│   │   │   ├── detector.py     ← YOLOv8 + face recognition + camera control
│   │   │   └── face_recognizer.py
│   │   ├── api/
│   │   │   ├── detection.py    ← Camera switch endpoint
│   │   │   ├── auth.py         ← Login / JWT
│   │   │   ├── people.py       ← Face registry CRUD
│   │   │   └── ...
│   │   └── core/
│   │       ├── database.py     ← SQLite CRUD layer
│   │       ├── schema.sql      ← Table definitions
│   │       └── engine.py       ← MASE adaptive security engine
│   ├── data/faces/             ← Face photos for recognition
│   └── logs/
│       └── x_guardian.db      ← SQLite database
├── frontend/
│   ├── login.html
│   ├── index.html              ← Main dashboard (live feed)
│   ├── admin.html
│   ├── database.html
│   ├── user-panel.html
│   ├── register.html
│   ├── app.js
│   └── style.css
└── yolov8n.pt                  ← YOLOv8 nano model weights
```
=======
# X-Guardian
AI-powered security surveillance system designed to enhance monitoring and threat detection. It uses YOLOv8 object detection, face recognition, real-time video analysis, and instant alerts to identify suspicious activities. Built with FastAPI, OpenCV, SQLite, and WebSockets, it provides a smart, scalable, and efficient security management solution.
>>>>>>> 1207a6d48650bd3074323975fc5347c5933d79a0
