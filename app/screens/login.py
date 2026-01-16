from __future__ import annotations

import threading
import requests

from kivy.uix.screenmanager import Screen
from kivy.clock import Clock
from kivy.app import App

from app.core.routes import Routes

API_BASE = "https://api.rootive.kr"


class LoginScreen(Screen):
    def on_pre_enter(self, *args):
        if "status_label" in self.ids:
            self.ids.status_label.text = ""

    def on_login_pressed(self):
        username = (self.ids.username.text or "").strip() if "username" in self.ids else ""
        password = (self.ids.password.text or "").strip() if "password" in self.ids else ""

        if not username or not password:
            self._set_status("아이디/비밀번호를 입력해줘")
            return

        threading.Thread(
            target=self._login_request,
            args=(username, password),
            daemon=True
        ).start()

    def _login_request(self, username: str, password: str):
        try:
            r = requests.post(
                f"{API_BASE}/login",
                json={"username": username, "password": password},
                timeout=8
            )
            data = r.json()
        except Exception as e:
            Clock.schedule_once(lambda dt: self._set_status(f"연결 실패: {e}"), 0)
            return

        if r.status_code == 200 and data.get("ok"):
            token = str(data.get("token") or "")
            user = data.get("user", {}) or {}

            app = App.get_running_app()
            app.auth_token = token
            app.user_info = user

            Clock.schedule_once(lambda dt: self._go_home(), 0)
            return

        err = data.get("error") or f"HTTP {r.status_code}"
        Clock.schedule_once(lambda dt: self._set_status(f"login fail: {err}"), 0)

    def _go_home(self):
        self.manager.current = Routes.HOME

    def _set_status(self, msg: str):
        if "status_label" in self.ids:
            self.ids.status_label.text = msg
        else:
            print(msg)
