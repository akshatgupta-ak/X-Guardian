from fastapi import APIRouter
from ..dependencies import engine, detector

router = APIRouter()

@router.get("/health")
async def get_system_health():
    """
    Returns the current health of the system including 
    CPU, RAM, AI Latency, and active security layer status.
    """
    return engine.get_health_stats(detector.current_latency)
