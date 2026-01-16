from __future__ import annotations

import json
import os
import threading
from typing import Any, Dict, List

import requests
from kivy.uix.screenmanager import Screen
from kivy.properties import ListProperty, StringProperty, BooleanProperty
from kivy.app import App
from kivy.clock import Clock

from app.core.routes import Routes

API_BASE = "https://api.rootive.kr"


class HomeScreen(Screen):
    plants = ListProperty([])
    display_name = StringProperty("")
    _initialized = BooleanProperty(False)

    def _plants_json_path(self) -> str:
        app = App.get_running_app()
        base_dir = os.path.join(app.user_data_dir, "data")
        os.makedirs(base_dir, exist_ok=True)
        return os.path.join(base_dir, "plants.json")

    def load_plants(self) -> None:
        path = self._plants_json_path()
        if not os.path.exists(path):
            self.plants = []
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.plants = data if isinstance(data, list) else []
        except Exception:
            self.plants = []

    def save_plants(self) -> None:
        path = self._plants_json_path()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.plants, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        user = getattr(app, "user_info", {}) or {}

        self.display_name = (
            user.get("nickname")
            or user.get("username")
            or user.get("id")
            or ""
        )

        if not self._initialized:
            self._initialized = True
            self.load_plants()

        self.fetch_plants()

    def set_plants(self, items: List[Dict[str, Any]]) -> None:
        self.plants = items
        self.save_plants()

    def add_plant(self, item: dict) -> None:
        self.plants = self.plants + [item]
        self.save_plants()

    def on_add_pressed(self):
        self.manager.current = Routes.ADD_PLANT

    def fetch_plants(self) -> None:
        threading.Thread(target=self._fetch_plants, daemon=True).start()

    def _fetch_plants(self) -> None:
        app = App.get_running_app()
        token = getattr(app, "auth_token", "") or ""
        if not token:
            return

        try:
            r = requests.get(
                f"{API_BASE}/plants",
                headers={"Authorization": f"Bearer {token}"},
                timeout=8,
            )
            data = r.json()
        except Exception:
            return

        if r.status_code != 200 or not data.get("ok"):
            return

        server_plants = data.get("plants", [])
        if not isinstance(server_plants, list):
            return

        items = [self._to_rv_item(p) for p in server_plants]
        items = [x for x in items if x is not None]

        Clock.schedule_once(lambda dt: self.set_plants(items), 0)

    def _to_rv_item(self, p: Dict[str, Any]) -> Dict[str, Any] | None:
        plant_id = str(p.get("id") or "").strip()
        if not plant_id:
            return None

        name = p.get("name")
        species = p.get("species")
        img = p.get("photo_path") or p.get("img") or ""
        health = p.get("health")
        growth = p.get("growth")

        try:
            health_v = float(health) if health is not None else 0.0
        except Exception:
            health_v = 0.0

        try:
            growth_v = float(growth) if growth is not None else 0.0
        except Exception:
            growth_v = 0.0

        return {
            "plant_id": plant_id,
            "name": str(name or ""),
            "species": str(species or ""),
            "img": str(img or ""),
            "health": health_v,
            "growth": growth_v,
        }
