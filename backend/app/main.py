import cv2
import asyncio
import json
import base64
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .api import detection, alerts, security, system, people, db_viewer, auth
from .dependencies import detector, engine
from .core.config import settings
from .services.notifier import notifier
from .core.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    from .core.database import get_face_registry
    init_db()
    from .api.auth import init_users_table
    init_users_table()
    face_data = get_face_registry()
    if face_data:
        detector.face_engine.load_known_faces(face_data)
    print(f"X-Guardian Ready — {len(face_data)} face(s) loaded.")
    yield


app = FastAPI(title=settings.PROJECT_NAME, version=settings.VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(detection.router, prefix="/api/v1/detection", tags=["Detection"])
app.include_router(alerts.router,    prefix="/api/v1/alerts",    tags=["Alerts"])
app.include_router(security.router,  prefix="/api/v1/security",  tags=["Security Layers"])
app.include_router(system.router,    prefix="/api/v1/system",    tags=["System Status"])
app.include_router(people.router,    prefix="/api/v1/people",    tags=["People Registry"])
app.include_router(db_viewer.router, prefix="/api/v1/db",        tags=["Database Viewer"])
app.include_router(auth.router,     prefix="/api/v1/auth",     tags=["Authentication"])


@app.get("/")
async def root():
    return {"message": "X-Guardian API is live", "version": settings.VERSION}


@app.websocket("/ws/events")
async def websocket_endpoint(websocket: WebSocket, access_key: str = None):
    if settings.ENABLE_SYSTEM_LOCKDOWN:
        if access_key != settings.SYSTEM_ACCESS_KEY:
            await websocket.accept()
            await websocket.send_text(json.dumps({
                "error": "ACCESS_DENIED", "msg": "Invalid System Access Key"
            }))
            await websocket.close(code=1008)
            return

    await websocket.accept()
    print("Dashboard connected")
    try:
        while True:
            try:
                frame, detections = await asyncio.to_thread(detector.get_frame)

                if frame is not None:
                    events = engine.process_detections(
                        detections, 
                        camera_stable=detector.is_camera_stable, 
                        camera_shake_level=detector.camera_shake_level
                    )

                    for event in events:
                        if event["severity"] == "HIGH":
                            asyncio.create_task(notifier.send_alert(event))

                    _, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
                    jpg_as_text = base64.b64encode(buffer).decode("utf-8")

                    payload = {
                        "image": jpg_as_text,
                        "events": events,
                        "health": engine.get_health_stats(detector.current_latency),
                        "camera_source": detector.get_current_source(),
                        "detections": detections,
                        "camera_stable": detector.is_camera_stable,
                        "camera_shake_level": round(detector.camera_shake_level, 2),
                        "enable_eis": getattr(detector, "enable_eis", False),
                    }
                    await websocket.send_text(json.dumps(payload))
                else:
                    await websocket.send_text(json.dumps({
                        "error": "CAMERA_OFFLINE",
                        "health": engine.get_health_stats(0),
                        "camera_source": detector.get_current_source(),
                        "enable_eis": getattr(detector, "enable_eis", False),
                    }))
                    await asyncio.sleep(1)

            except WebSocketDisconnect:
                raise
            except Exception as e:
                print(f"WebSocket Loop Error: {e}")
                # Prevent infinite loop on closed websocket connections
                err_str = str(e).lower()
                if "closed" in err_str or "close" in err_str or "disconnect" in err_str or "send" in err_str:
                    print("WebSocket connection terminated, stopping endpoint loop.")
                    break
                await asyncio.sleep(1)

            await asyncio.sleep(0.05)

    except WebSocketDisconnect:
        print("Dashboard disconnected")
