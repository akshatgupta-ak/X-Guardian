"""API endpoints for the database viewer dashboard."""
from fastapi import APIRouter
from ..core.database import (
    get_dashboard_stats, get_all_persons, get_incidents,
    get_top_detections, get_camera_sessions, get_all_config,
    get_access_log, get_alerts_sent, get_today_summary,
    set_config, resolve_incident, cleanup_old_detections
)

router = APIRouter()

@router.get("/stats")
def dashboard_stats():
    return get_dashboard_stats()

@router.get("/today")
def today_summary():
    return get_today_summary()

@router.get("/incidents")
def list_incidents(limit: int = 100, severity: str = None):
    return {"incidents": get_incidents(limit, severity)}

@router.get("/detections/top")
def top_detections():
    return {"detections": get_top_detections()}

@router.get("/sessions")
def camera_sessions():
    return {"sessions": get_camera_sessions()}

@router.get("/config")
def system_config():
    return {"config": get_all_config()}

@router.post("/config/{key}")
def update_config(key: str, value: str):
    set_config(key, value)
    return {"status": "updated", "key": key, "value": value}

@router.get("/access-log")
def access_log():
    return {"logs": get_access_log()}

@router.get("/alerts-sent")
def alerts_sent():
    return {"alerts": get_alerts_sent()}

@router.post("/incidents/{incident_id}/resolve")
def resolve(incident_id: int):
    resolve_incident(incident_id)
    return {"status": "resolved", "id": incident_id}

@router.delete("/cleanup")
def cleanup(days: int = 30):
    cleanup_old_detections(days)
    return {"status": "cleaned", "older_than_days": days}
