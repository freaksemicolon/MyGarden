from __future__ import annotations

import os
import json
import shutil
import time
import threading

import requests
from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty
from kivy.clock import Clock
from kivy.app import App

from app.core.routes import Routes

API_BASE = "https://api.rootive.kr"


class AddPlantScreen(Screen):
    photo_path = StringProperty("")

    def on_pre_enter(self, *args):
        Clock.schedule_once(self._reset_ui, 0)

    def _reset_ui(self, _dt):
        self.photo_path = ""
        self.ids.stepper.current = "step_camera"
        self.ids.step_title.text = "사진 찍기"
        self.ids.species.text = ""
        self.ids.nickname.text = ""
        self.ids.status.text = ""

    def go_back(self):
        self.manager.current = Routes.HOME

    def _plants_json_path(self) -> str:
        app = App.get_running_app()
        base_dir = os.path.join(app.user_data_dir, "data")
        os.makedirs(base_dir, exist_ok=True)
        return os.path.join(base_dir, "plants.json")

    def _load_plants(self) -> list:
        path = self._plants_json_path()
        if not os.path.exists(path):
            return []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_plants(self, plants: list) -> None:
        path = self._plants_json_path()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(plants, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _save_image_to_app(self, src_path: str) -> str:
        app = App.get_running_app()
        base_dir = os.path.join(app.user_data_dir, "plants")
        os.makedirs(base_dir, exist_ok=True)

        ext = os.path.splitext(src_path)[1].lower()
        if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
            ext = ".jpg"

        filename = f"plant_{int(time.time() * 1000)}{ext}"
        dst_path = os.path.join(base_dir, filename)

        shutil.copy(src_path, dst_path)
        return dst_path

    def pick_photo(self):
        from plyer import filechooser

        selection = filechooser.open_file(
            title="식물 사진 선택",
            filters=[("Image files", "*.png;*.jpg;*.jpeg;*.webp")]
        )

        if selection:
            saved_path = self._save_image_to_app(selection[0])
            self.photo_path = saved_path
            self.ids.stepper.current = "step_info"
            self.ids.step_title.text = "정보 입력"

    def submit(self):
        nickname = self.ids.nickname.text.strip()
        species = self.ids.species.text.strip()

        if not nickname or not species:
            self.ids.status.text = "식물명과 별명을 모두 입력!"
            return
        if not self.photo_path or not os.path.exists(self.photo_path):
            self.ids.status.text = "사진을 먼저 선택해줘!"
            return

        self.ids.status.text = "서버에 업로드 중..."
        threading.Thread(
            target=self._submit_worker,
            args=(nickname, species, self.photo_path),
            daemon=True
        ).start()

    def _mime_from_path(self, path: str) -> str:
        ext = os.path.splitext(path)[1].lower()
        if ext in [".jpg", ".jpeg"]:
            return "image/jpeg"
        if ext == ".png":
            return "image/png"
        if ext == ".webp":
            return "image/webp"
        return "application/octet-stream"

    def _submit_worker(self, nickname: str, species: str, image_path: str):
        app = App.get_running_app()
        token = getattr(app, "auth_token", "") or ""
        if not token:
            Clock.schedule_once(lambda dt: self._set_status("로그인이 필요해"), 0)
            return

        try:
            mime = self._mime_from_path(image_path)
            with open(image_path, "rb") as f:
                files = {"image": (os.path.basename(image_path), f, mime)}
                form = {"name": nickname, "species": species, "status": "정상"}

                r = requests.post(
                    f"{API_BASE}/plants",
                    headers={"Authorization": f"Bearer {token}"},
                    files=files,
                    data=form,
                    timeout=30,
                )
                resp = r.json()
        except Exception as e:
            Clock.schedule_once(lambda dt: self._set_status(f"업로드 실패: {e}"), 0)
            return

        if r.status_code != 200 or not resp.get("ok"):
            err = resp.get("error") or f"HTTP {r.status_code}"
            Clock.schedule_once(lambda dt: self._set_status(f"저장 실패: {err}"), 0)
            return

        plant = resp.get("plant") or {}
        plant_id = str(plant.get("id") or "")
        photo_url = str(plant.get("photo_url") or "").strip()

        new_item = {
            "plant_id": plant_id,
            "name": str(plant.get("name") or nickname),
            "species": str(plant.get("species") or species),
            "img": photo_url if photo_url else image_path,
            "health": float(plant.get("health") or 0.0),
            "growth": float(plant.get("growth") or 0.0),
            "status": str(plant.get("status") or "정상"),
        }

        plants = self._load_plants()
        plants.append(new_item)
        self._save_plants(plants)

        def _go(_dt):
            home = self.manager.get_screen(Routes.HOME)
            home.plants = plants
            if hasattr(home, "fetch_plants"):
                home.fetch_plants()
            self.manager.current = Routes.HOME

        Clock.schedule_once(_go, 0)

    def _set_status(self, msg: str):
        if "status" in self.ids:
            self.ids.status.text = msg
        else:
            print(msg)
