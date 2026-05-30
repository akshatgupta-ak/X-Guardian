"""
People Registry API — Fixed photo serving, capture, CORS
"""
import os, base64, cv2 as _cv2
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from ..core.database import (
    add_person, get_all_persons, delete_person,
    get_face_registry, FACES_DIR
)
from ..dependencies import detector

router = APIRouter()


class PersonRegistration(BaseModel):
    name: str
    status: str = "KNOWN"
    threat_level: float = 0.0
    photo_base64: str


# ── REGISTER ──────────────────────────────────────────────
@router.post("/register")
async def register_person(data: PersonRegistration):
    name = data.name.strip()
    if not name:
        raise HTTPException(400, "Name cannot be empty")

    try:
        img_bytes = base64.b64decode(data.photo_base64)
        safe_name = "".join(c if c.isalnum() else "_" for c in name)
        os.makedirs(FACES_DIR, exist_ok=True)
        photo_path = os.path.join(FACES_DIR, f"{safe_name}.jpg")
        with open(photo_path, "wb") as f:
            f.write(img_bytes)
    except Exception as e:
        raise HTTPException(400, f"Invalid photo: {e}")

    person_id = add_person(name, data.status, data.threat_level, photo_path)

    face_data = get_face_registry()
    detector.face_engine.load_known_faces(face_data)

    return {"status":"registered","id":person_id,"name":name,"total_registered":len(face_data)}


# ── LIST ──────────────────────────────────────────────────
@router.get("/list")
async def list_persons():
    persons = get_all_persons()
    known    = sum(1 for r in persons if r["status"] == "KNOWN")
    criminal = sum(1 for r in persons if r["status"] == "CRIMINAL")
    return {
        "total":    len(persons),
        "known":    known,
        "criminal": criminal,
        "persons": [
            {
                "id":           r["id"],
                "name":         r["name"],
                "status":       r["status"],
                "threat_level": r["threat_level"],
                "has_photo":    bool(r["photo_path"] and os.path.exists(r["photo_path"])),
                "added_on":     r["added_on"] or ""
            }
            for r in persons
        ]
    }


# ── PHOTO SERVING — Fixed with proper CORS & cache headers ─
@router.get("/photo/{person_id}")
async def get_photo(person_id: int):
    persons = get_all_persons()
    for r in persons:
        if r["id"] == person_id:
            path = r["photo_path"]
            if path and os.path.exists(path):
                return FileResponse(
                    path,
                    media_type="image/jpeg",
                    headers={
                        "Cache-Control": "no-cache, no-store, must-revalidate",
                        "Access-Control-Allow-Origin": "*",
                    }
                )
    raise HTTPException(404, "Photo not found")


# ── CAPTURE FRAME — Fixed race condition ───────────────────
@router.get("/capture-frame")
async def capture_frame():
    """
    Returns the latest camera frame as base64 JPEG.
    Fixed: reads frame directly from cap to avoid race with detector loop.
    """
    if not detector.camera_active or detector.cap is None:
        raise HTTPException(503, "Camera offline")
    try:
        # Read a fresh frame directly with thread-safety
        with detector.lock:
            success, frame = detector.cap.read()
        if not success or frame is None:
            raise HTTPException(503, "Could not read frame")

        # Resize for register page preview (saves bandwidth)
        h, w = frame.shape[:2]
        if w > 640:
            scale = 640 / w
            frame = _cv2.resize(frame, (640, int(h * scale)))

        _, buf = _cv2.imencode(".jpg", frame, [int(_cv2.IMWRITE_JPEG_QUALITY), 85])
        b64    = base64.b64encode(buf).decode("utf-8")
        return Response(
            content=b64,
            media_type="text/plain",
            headers={"Access-Control-Allow-Origin": "*"}
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


# ── DELETE ─────────────────────────────────────────────────
@router.delete("/{person_id}")
async def remove_person(person_id: int):
    delete_person(person_id)
    face_data = get_face_registry()
    if face_data:
        detector.face_engine.load_known_faces(face_data)
    return {"status":"deleted","id":person_id}


# ── RELOAD FACE ENGINE ─────────────────────────────────────
@router.post("/reload")
async def reload_engine():
    face_data = get_face_registry()
    detector.face_engine.load_known_faces(face_data)
    return {"status":"reloaded","total_faces":len(face_data)}
