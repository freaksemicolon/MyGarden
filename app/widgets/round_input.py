from kivy.uix.boxlayout import BoxLayout
from kivy.properties import StringProperty, BooleanProperty

class RoundInput(BoxLayout):
    text = StringProperty("")
    hint_text = StringProperty("")
    password = BooleanProperty(False)
