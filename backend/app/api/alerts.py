from fastapi import APIRouter
from typing import List
import os

router = APIRouter()

LOG_FILE = "logs/incidents.log"

@router.get("/history")
async def get_alert_history():
    """Fetches the last 50 entries from the security audit log."""
    if not os.path.exists(LOG_FILE):
        return {"logs": []}
    
    with open(LOG_FILE, "r") as f:
        lines = f.readlines()
        return {"logs": [line.strip() for line in lines[-50:]]}

@router.post("/trigger-test")
async def trigger_test_alert():
    """Manually triggers a test alert for system validation."""
    from ..services.notifier import notifier
    test_event = {
        "event": "Test Alert",
        "details": "Manual system test triggered by user",
        "severity": "MEDIUM"
    }
    await notifier.send_alert(test_event)
    return {"status": "Test alert sent"}
