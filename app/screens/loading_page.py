from kivy.uix.screenmanager import Screen

from kivy.clock import Clock
from app.core.routes import Routes


class LoadingScreen(Screen):
    def on_enter(self):
        Clock.schedule_once(self.go_login, 2)
        
    def go_login(self, dt):
        self.manager.current = Routes.LOGIN