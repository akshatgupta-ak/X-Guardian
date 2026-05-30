from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

class Detection(BaseModel):
    label: str
    confidence: float
    box: List[int]  # [x1, y1, x2, y2]

class SecurityEvent(BaseModel):
    event: str
    severity: str
    details: str
    timestamp: datetime = datetime.now()

class HealthStats(BaseModel):
    latency: float
    fps: float
    security_layer: int

class FeedbackRequest(BaseModel):
    type: str  # e.g., "false_positive", "true_positive"
