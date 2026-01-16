from __future__ import annotations

import threading
from typing import Any, Dict

import requests
from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty, NumericProperty
from kivy.clock import Clock
from kivy.app import App

from app.core.routes import Routes

API_BASE = "https://api.rootive.kr"


class PlantDetailScreen(Screen):
    plant_id = StringProperty("")
    plant_name = StringProperty("")
    species = StringProperty("")
    status = StringProperty("")
    img = StringProperty("")

    health = NumericProperty(0.0)
    growth = NumericProperty(0.0)

    analysis_reply = StringProperty("")
    loading_text = StringProperty("")

    def go_back(self):
        self.manager.current = Routes.HOME

    def set_data(self, plant: Dict[str, Any]):
        self.plant_id = str(plant.get("id") or plant.get("plant_id") or "")
        self.plant_name = str(plant.get("name") or "")
        self.species = str(plant.get("species") or "")
        self.status = str(plant.get("status") or "")
        self.img = str(plant.get("photo_url") or plant.get("img") or "")

        try:
            self.health = float(plant.get("health")) if plant.get("health") is not None else 0.0
        except Exception:
            self.health = 0.0

        try:
            self.growth = float(plant.get("growth")) if plant.get("growth") is not None else 0.0
        except Exception:
            self.growth = 0.0

        self.analysis_reply = str(plant.get("analysis_reply") or "")

    def on_pre_enter(self, *args):
        self.loading_text = ""
        if self.plant_id:
            self.fetch_detail()

    def fetch_detail(self):
        threading.Thread(target=self._fetch_detail, daemon=True).start()

    def _fetch_detail(self):
        app = App.get_running_app()
        token = getattr(app, "auth_token", "") or ""
        if not token or not self.plant_id:
            return

        try:
            r = requests.get(
                f"{API_BASE}/plants/{self.plant_id}",
                headers={"Authorization": f"Bearer {token}"},
                timeout=10,
            )
            data = r.json()
        except Exception:
            return

        if r.status_code != 200 or not data.get("ok"):
            return

        plant = data.get("plant") or {}
        Clock.schedule_once(lambda dt, p=plant: self.set_data(p), 0)

    def on_analyze_pressed(self):
        if not self.plant_id:
            return
        self.loading_text = "분석 중..."
        threading.Thread(target=self._analyze_worker, daemon=True).start()

    def _analyze_worker(self):
        app = App.get_running_app()
        token = getattr(app, "auth_token", "") or ""
        if not token or not self.plant_id:
            Clock.schedule_once(lambda dt, m="": self._set_loading(m), 0)
            return

        try:
            r = requests.post(
                f"{API_BASE}/plants/{self.plant_id}/analyze",
                headers={"Authorization": f"Bearer {token}"},
                json={},
                timeout=30,
            )
            data = r.json()
        except Exception as e:
            msg = f"분석 실패: {e}"
            Clock.schedule_once(lambda dt, m=msg: self._set_loading(m), 0)
            return

        if r.status_code != 200 or not data.get("ok"):
            err = data.get("error") or f"HTTP {r.status_code}"
            msg = f"분석 실패: {err}"
            Clock.schedule_once(lambda dt, m=msg: self._set_loading(m), 0)
            return

        plant = data.get("plant") or {}

        def _apply(_dt, p=plant):
            self.set_data(p)
            self.loading_text = ""

        Clock.schedule_once(_apply, 0)

    def _set_loading(self, msg: str):
        self.loading_text = msg
