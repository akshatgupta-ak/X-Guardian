from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import json
from backend.vision import VisionEngine
from backend.logic import AdaptiveSecurityLayer

app = FastAPI(title="X-Guardian API")

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Vision Engine and Adaptive Layer
vision = VisionEngine()
adaptive = AdaptiveSecurityLayer()

@app.on_event("startup")
async def startup_event():
    # Start vision engine on startup (default camera)
    vision.start(0)

@app.on_event("shutdown")
async def shutdown_event():
    vision.stop()

@app.get("/video_feed")
async def video_feed():
    def generate():
        while True:
            frame = vision.get_frame()
            if frame:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
            else:
                continue
    return StreamingResponse(generate(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            detections = vision.get_detections()
            # Process through adaptive layer
            events = adaptive.analyze(detections)
            
            await websocket.send_json({
                "image": "",
                "events": events,
                "health": {
                    "l1_threshold": 0.5,
                    "l3_sensitivity": 0.6,
                    "adaptation_mode": "STABLE",
                    "breach_count": 0,
                    "cpu_usage": 20,
                    "ram_usage": 40,
                    "ai_latency": 15
                }
})
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        print("Client disconnected")
    except Exception as e:
        print(f"Error: {e}")

@app.get("/api/v1/alerts/history")
async def get_history():
    return {
        "logs": [
            "System initialized",
            "Camera connected"
        ]
    }

@app.post("/api/v1/security/feedback")
async def security_feedback(data: dict):
    feedback_type = data.get("type", "")

    adaptive.update_rules(feedback_type)

    return {
        "message": "Feedback received"
    }
@app.get("/status")
async def get_status():
    return {"status": "running", "engine": "X-Guardian v1.0"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
