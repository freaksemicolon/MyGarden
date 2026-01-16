from __future__ import annotations

from kivy.core.window import Window
Window.size = (360, 640)

import threading

import requests
from kivy.app import App
from kivy.lang import Builder
from kivy.uix.screenmanager import ScreenManager, NoTransition
from kivy.clock import Clock

from app.widgets.round_input import RoundInput
from app.core.routes import Routes

from app.screens.loading_page import LoadingScreen
from app.screens.home import HomeScreen
from app.screens.login import LoginScreen
from app.screens.add_plant import AddPlantScreen
from app.screens.plant_detail import PlantDetailScreen

API_BASE = "https://api.rootive.kr"


class MyKivyApp(App):
    auth_token = ""
    user_info = {}

    def build(self):
        Builder.load_file("kv/widgets.kv")
        Builder.load_file("kv/app.kv")
        Builder.load_file("kv/loading_page.kv")
        Builder.load_file("kv/login.kv")
        Builder.load_file("kv/home.kv")
        Builder.load_file("kv/add_plants.kv")
        Builder.load_file("kv/plants_detail.kv")

        sm = ScreenManager(transition=NoTransition())

        sm.add_widget(LoadingScreen(name=Routes.LOADING))
        sm.add_widget(HomeScreen(name=Routes.HOME))
        sm.add_widget(LoginScreen(name=Routes.LOGIN))
        sm.add_widget(AddPlantScreen(name=Routes.ADD_PLANT))
        sm.add_widget(PlantDetailScreen(name=Routes.PLANT_DETAIL))

        sm.current = Routes.LOADING
        return sm

    def on_open_detail(self, plant_id: str):
        plant_id = (plant_id or "").strip()
        if not plant_id:
            return
        threading.Thread(
            target=self._fetch_detail_and_open,
            args=(plant_id,),
            daemon=True
        ).start()

    def _fetch_detail_and_open(self, plant_id: str):
        token = (getattr(self, "auth_token", "") or "").strip()
        if not token:
            return

        try:
            r = requests.get(
                f"{API_BASE}/plants/{plant_id}",
                headers={"Authorization": f"Bearer {token}"},
                timeout=8
            )
            data = r.json()
        except Exception as e:
            print("detail request failed:", e)
            return

        if r.status_code != 200 or not data.get("ok"):
            print("detail error:", data.get("error"), r.status_code)
            return

        plant = data.get("plant") or {}
        if not isinstance(plant, dict):
            return

        def _go(_dt):
            sm = self.root
            detail = sm.get_screen(Routes.PLANT_DETAIL)
            if hasattr(detail, "set_data"):
                detail.set_data(plant)
            sm.current = Routes.PLANT_DETAIL

        Clock.schedule_once(_go, 0)
