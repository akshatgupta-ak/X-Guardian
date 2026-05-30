import asyncio
from typing import Union
from fastapi import APIRouter, Body
from ..models.schemas import HealthStats
from ..core.config import settings
from ..dependencies import detector

router = APIRouter()


@router.get("/status")
async def get_detection_status():
    """Returns the current status of the AI detector."""
    return {
        "model": settings.MODEL_PATH,
        "confidence_threshold": settings.CONFIDENCE_THRESHOLD,
        "camera_source": detector.get_current_source(),
        "camera_active": detector.camera_active,
        "status": "active",
    }


@router.post("/switch-camera")
async def switch_camera(source: Union[int, str] = Body(..., embed=True)):
    """
    Switch the live camera source at runtime — no restart needed.

    Accepted values for `source`:
      - "0" or "1"  → built-in / USB webcam index
      - "http://192.168.x.x:4747/video"  → DroidCam (Android/iOS app)
      - "rtsp://user:pass@192.168.x.x:554/stream"  → IP / CCTV camera
      - Any valid OpenCV-compatible URL

    How to use DroidCam on your phone:
      1. Install the DroidCam app (Android / iOS).
      2. Connect your phone and PC to the same Wi-Fi.
      3. Open the app — it shows an IP + port (e.g. 192.168.1.5:4747).
      4. POST  { "source": "http://192.168.1.5:4747/video" }  to this endpoint.

    FIX: detector.switch_camera() is a blocking call (acquires threading.Lock +
    opens cv2.VideoCapture). Running it directly in an async endpoint blocks the
    entire asyncio event loop and freezes all WebSocket frames during the switch.
    Solution: run it in a thread pool via asyncio.to_thread().
    """
    result = await asyncio.to_thread(detector.switch_camera, source)
    return result
