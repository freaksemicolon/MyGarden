from __future__ import annotations

import os
import time
import secrets
import uuid
from typing import Any, Dict, Optional

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS


def create_app() -> Flask:
    app = Flask(__name__)
    CORS(app)

    app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_CONTENT_LENGTH", str(20 * 1024 * 1024)))

    USERS: Dict[str, Dict[str, str]] = {
        "test": {"password": "1234", "nickname": "테스트유저"}
    }

    SESSIONS: Dict[str, Dict[str, Any]] = {}
    SESSION_TTL_SEC = int(os.getenv("SESSION_TTL_SEC", "86400"))

    PLANTS: Dict[str, Dict[str, Any]] = {}

    UPLOAD_DIR = os.getenv("UPLOAD_DIR", os.path.join(os.path.dirname(__file__), "uploads"))
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    def now() -> float:
        return time.time()

    def json_error(status: int, message: str):
        return jsonify(ok=False, error=message), status

    def issue_token() -> str:
        return secrets.token_urlsafe(32)

    def get_bearer_token() -> Optional[str]:
        auth = request.headers.get("Authorization") or ""
        if auth.startswith("Bearer "):
            token = auth.split(" ", 1)[1].strip()
            return token or None
        return None

    def cleanup_expired_sessions() -> None:
        t = now()
        expired = [
            tok for tok, s in SESSIONS.items()
            if (t - float(s.get("issued_at", 0.0))) > SESSION_TTL_SEC
        ]
        for tok in expired:
            SESSIONS.pop(tok, None)

    def require_session() -> Dict[str, Any] | tuple:
        cleanup_expired_sessions()
        token = get_bearer_token()
        if not token:
            return json_error(401, "missing token")
        sess = SESSIONS.get(token)
        if not sess:
            return json_error(401, "unauthorized")
        if (now() - float(sess.get("issued_at", 0.0))) > SESSION_TTL_SEC:
            SESSIONS.pop(token, None)
            return json_error(401, "session expired")
        return sess

    def public_photo_url(filename: str) -> str:
        base = (request.host_url or "").rstrip("/")
        return f"{base}/uploads/{filename}"

    def save_upload_file(file_storage) -> dict:
        original = (file_storage.filename or "").strip()
        ext = os.path.splitext(original)[1].lower()
        if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
            ext = ".jpg"
        filename = f"plant_{uuid.uuid4().hex}{ext}"
        abs_path = os.path.join(UPLOAD_DIR, filename)
        file_storage.save(abs_path)
        return {"filename": filename, "abs_path": abs_path, "url": public_photo_url(filename)}

    def analyze_image_bytes(image_bytes: bytes) -> Dict[str, Any]:
        try:
            import io
            import numpy as np
            from PIL import Image

            img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            arr = (np.asarray(img, dtype=np.float32) / 255.0)

            r = arr[..., 0]
            g = arr[..., 1]
            b = arr[..., 2]

            green_strength = float(np.mean(g - 0.5 * (r + b)))
            gi_raw = 0.5 + green_strength
            growth_index = float(np.clip(gi_raw, 0.0, 1.0))

            brightness = float(np.mean((r + g + b) / 3.0))
            conf = 0.7
            if brightness < 0.1 or brightness > 0.9:
                conf = 0.4

            growth = growth_index * 100.0
            health = (0.6 * growth_index + 0.4 * conf) * 100.0

            if health >= 75:
                status = "좋음"
            elif health >= 45:
                status = "보통"
            else:
                status = "주의"

            tip = []
            if brightness < 0.2:
                tip.append("사진이 너무 어두워서 정확도가 낮아. 밝은 곳에서 다시 찍어줘.")
            if growth_index < 0.45:
                tip.append("잎 색이 연하거나 초록 비중이 낮아 보여. 물/빛 밸런스 확인해봐.")
            if growth_index >= 0.65:
                tip.append("초록 비중이 높아 보여. 상태가 꽤 좋아 보여!")
            if not tip:
                tip.append("현재 사진 기준으로는 무난해 보여. 과습/직사광만 조심!")

            reply = (
                f"사진 기반 간단 분석 결과야.\n"
                f"- 건강 점수: {health:.1f}\n"
                f"- 생장 지표: {growth:.1f}\n"
                f"- 상태: {status}\n\n"
                f"추천:\n- " + "\n- ".join(tip)
            )

            return {
                "health": float(health),
                "growth": float(growth),
                "status": status,
                "reply": reply,
                "plant_info": {
                    "plant_type": "generic",
                    "vision_meta": {
                        "growth_index_from_image": float(growth_index),
                        "confidence": float(conf),
                        "brightness": float(brightness),
                        "green_strength": float(green_strength),
                    },
                },
            }
        except Exception as e:
            return {
                "health": 0.0,
                "growth": 0.0,
                "status": "분석 실패",
                "reply": f"분석에 실패했어: {e}",
                "plant_info": {"error": str(e)},
            }

    @app.get("/uploads/<path:filename>")
    def uploads(filename: str):
        return send_from_directory(UPLOAD_DIR, filename)

    @app.get("/health")
    def health():
        return jsonify(ok=True)

    @app.post("/login")
    def login():
        data = request.get_json(silent=True) or {}
        username = str(data.get("username") or "").strip()
        password = str(data.get("password") or "").strip()

        if not username or not password:
            return json_error(400, "missing fields")

        user = USERS.get(username)
        if not user or user.get("password") != password:
            return json_error(401, "invalid credentials")

        token = issue_token()
        SESSIONS[token] = {"username": username, "issued_at": now()}

        return jsonify(
            ok=True,
            token=token,
            user={"username": username, "nickname": user.get("nickname", "")},
        )

    @app.get("/plants")
    def list_plants():
        sess = require_session()
        if isinstance(sess, tuple):
            return sess

        username = str(sess.get("username") or "")
        items = [p for p in PLANTS.values() if p.get("owner") == username]
        items.sort(key=lambda x: float(x.get("created_at", 0.0)), reverse=True)
        return jsonify(ok=True, plants=items)

    @app.post("/plants")
    def create_plant():
        sess = require_session()
        if isinstance(sess, tuple):
            return sess

        username = str(sess.get("username") or "")

        name = ""
        species = ""
        status = ""

        photo_url = ""
        photo_filename = ""
        photo_abs_path = ""

        if request.content_type and "multipart/form-data" in request.content_type:
            name = str(request.form.get("name") or "").strip()
            species = str(request.form.get("species") or "").strip()
            status = str(request.form.get("status") or "").strip()

            file = request.files.get("image")
            if file:
                saved = save_upload_file(file)
                photo_filename = saved["filename"]
                photo_abs_path = saved["abs_path"]
                photo_url = saved["url"]
        else:
            data = request.get_json(silent=True) or {}
            name = str(data.get("name") or "").strip()
            species = str(data.get("species") or "").strip()
            status = str(data.get("status") or "").strip()
            photo_url = str(data.get("photo_url") or "").strip()

        if not name:
            return json_error(400, "missing name")

        plant_id = "p_" + uuid.uuid4().hex[:12]
        plant = {
            "id": plant_id,
            "owner": username,
            "name": name,
            "species": species,
            "status": status or "정상",
            "photo_url": photo_url,
            "photo_filename": photo_filename,
            "photo_abs_path": photo_abs_path,
            "created_at": now(),
            "health": 0.0,
            "growth": 0.0,
            "analysis_reply": "",
            "plant_info": None,
        }
        PLANTS[plant_id] = plant
        return jsonify(ok=True, plant=plant)

    @app.get("/plants/<plant_id>")
    def get_plant_detail(plant_id: str):
        sess = require_session()
        if isinstance(sess, tuple):
            return sess

        username = str(sess.get("username") or "")
        plant = PLANTS.get(plant_id)
        if not plant:
            return json_error(404, "plant not found")
        if plant.get("owner") != username:
            return json_error(403, "forbidden")

        return jsonify(ok=True, plant=plant)

    @app.post("/plants/<plant_id>/analyze")
    def analyze_plant(plant_id: str):
        sess = require_session()
        if isinstance(sess, tuple):
            return sess

        username = str(sess.get("username") or "")
        plant = PLANTS.get(plant_id)
        if not plant:
            return json_error(404, "plant not found")
        if plant.get("owner") != username:
            return json_error(403, "forbidden")

        abs_path = str(plant.get("photo_abs_path") or "").strip()
        if not abs_path or not os.path.exists(abs_path):
            return json_error(400, "image not uploaded to server")

        user_message = ""
        if request.content_type and request.content_type.startswith("application/json"):
            body = request.get_json(silent=True) or {}
            user_message = str(body.get("user_message") or "")

        try:
            with open(abs_path, "rb") as f:
                image_bytes = f.read()
        except Exception as e:
            return json_error(500, f"read image failed: {e}")

        result = analyze_image_bytes(image_bytes)
        reply = str(result.get("reply") or "")
        status = str(result.get("status") or plant.get("status") or "정상")

        if user_message.strip():
            reply = reply + "\n\n추가 질문:\n" + user_message.strip()

        plant["health"] = float(result.get("health") or 0.0)
        plant["growth"] = float(result.get("growth") or 0.0)
        plant["status"] = status
        plant["analysis_reply"] = reply
        plant["plant_info"] = result.get("plant_info")
        plant["analyzed_at"] = now()
        PLANTS[plant_id] = plant

        return jsonify(ok=True, plant=plant, result={"reply": reply, "plant_info": plant["plant_info"]})

    return app


if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "5000"))
    debug = (os.getenv("DEBUG", "true").lower() == "true")
    create_app().run(host=host, port=port, debug=debug)
