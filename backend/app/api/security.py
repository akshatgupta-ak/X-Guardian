from fastapi import APIRouter, Body
from ..models.schemas import FeedbackRequest
from ..dependencies import engine, detector
from ..core.config import settings

router = APIRouter()

@router.post("/feedback")
async def process_security_feedback(feedback: FeedbackRequest):
    """
    Handles user feedback (True Positive / False Positive / Simulated Shake) 
    to adapt the AI security layers in real-time.
    """
    if feedback.type == "TOGGLE_SHAKE":
        detector.simulate_shake = not detector.simulate_shake
        # Reset stability history so it responds immediately
        detector.motion_history = []
        detector.prev_gray = None
        detector.is_camera_stable = True
        return {"status": "Simulated shake toggled", "type": feedback.type, "simulate_shake": detector.simulate_shake}
        
    if feedback.type == "TOGGLE_EIS":
        detector.enable_eis = not detector.enable_eis
        # Reset EIS translation offsets and history
        detector.accumulated_dx = 0.0
        detector.accumulated_dy = 0.0
        detector.motion_history = []
        detector.prev_gray = None
        return {
            "status": "EIS Stabilizer toggled",
            "type": feedback.type,
            "enable_eis": detector.enable_eis
        }

    engine.apply_feedback(feedback.type)
    return {"status": "Feedback processed", "type": feedback.type}

@router.get("/config")
async def get_security_config():
    """Returns current active security layer configurations."""
    return {
        "lockdown_enabled": settings.ENABLE_SYSTEM_LOCKDOWN,
        "notifications": settings.ENABLE_NOTIFICATIONS,
        "adaptation_mode": "ACTIVE" if engine.adaptation_active else "STABLE"
    }
