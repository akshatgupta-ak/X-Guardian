import os
from typing import Union

# Resolve model path relative to this file's location, so it works on any machine
_BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))

class Settings:
    PROJECT_NAME: str = "X-Guardian"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # AI Settings
    # MODEL_PATH is resolved relative to the project root — no hardcoded Windows paths
    MODEL_PATH: str = os.path.join(_BASE_DIR, "yolov8n.pt")
    CONFIDENCE_THRESHOLD: float = 0.5

    # CAMERA_SOURCE accepts:
    #   int → local webcam index  (0 = default, 1 = external USB)
    #   str → IP/RTSP/HTTP URL   e.g. "rtsp://192.168.1.10:554/stream"
    #         or DroidCam URL    e.g. "http://192.168.1.5:4747/video"
    CAMERA_SOURCE: Union[int, str] = 0

    # Adaptive Logic Settings
    COOLDOWN_PERSON: int = 10
    COOLDOWN_OBJECT: int = 30
    NIGHT_MODE_START: int = 22  # 10 PM
    NIGHT_MODE_END: int = 6     # 6 AM

    # Notification Settings
    ENABLE_NOTIFICATIONS: bool = True
    ALERT_WEBHOOK_URL: str = ""

    # Email (SMTP)
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASS: str = ""
    NOTIFY_EMAIL: str = ""

    # Twilio (SMS & WhatsApp)
    TWILIO_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""
    WHATSAPP_NUMBER: str = ""
    RECIPIENT_PHONE: str = ""

    ENABLE_SYSTEM_LOCKDOWN: bool = True
    SYSTEM_ACCESS_KEY: str = "X-GUARDIAN-2026"

settings = Settings()
