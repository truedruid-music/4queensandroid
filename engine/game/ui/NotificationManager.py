import game_assets
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.clock import Clock
from kivy.animation import Animation
from kivy.metrics import dp
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from PastelColors import PastelColorRGBA

class NotificationWidget(BoxLayout):
    def __init__(self, message, card_list=None, color=(1,1,1,1), width=300, **kwargs):
        super().__init__(orientation="vertical", size_hint=(None, None), **kwargs)
        self.width = dp(width)
        self.padding = dp(8)
        self.spacing = dp(6)
        self.size = (self.width, dp(10))  # height will be updated after children added

        self.background_color = color

        with self.canvas.before:
            Color(*color)  # use the notification's color or a darker accent
            self._accent = Rectangle(pos=(self.x, self.y), size=(dp(6), self.height))

        self.bind(pos=lambda inst, val: setattr(inst._accent, "pos", (val[0], val[1])))
        self.bind(size=lambda inst, val: setattr(inst._accent, "size", (dp(6), val[1])))

        # message label
        lbl = Label(
            text=message, 
            size_hint=(1, None), 
            halign="center", 
            valign="top",
            font_name=game_assets.font_path("Neuton-Regular.ttf"),
            font_size=20,
            color=PastelColorRGBA.MELON.value)
        lbl.bind(size=lambda inst, sz: setattr(inst, "text_size", (sz[0], None)))
        lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", val[1]))
        self.add_widget(lbl)

        # optional card list (small labels)
        if card_list:
            for c in card_list:
                name = getattr(c, "name", str(c))
                cl = Label(
                    text=name, 
                    size_hint=(1, None), 
                    height=dp(20), 
                    halign="center", 
                    valign="middle"
                    )
                cl.bind(size=lambda inst, sz: setattr(inst, "text_size", (sz[0], None)))
                self.add_widget(cl)

        # dismiss button row
        btn = Button(
            text="Dismiss", 
            size_hint=(1, None), 
            height=dp(28),
            font_name=game_assets.font_path("Neuton-SC-Bold.ttf"),
            font_size=24,
            color=(30,30,30,1)
            )
        btn.bind(on_release=lambda *a: self.dispatch("on_request_dismiss"))
        self.add_widget(btn)

        # update height to match children
        self.bind(minimum_height=self._update_height)
        self._update_height()

        # DEBUG BACKGROUND (temporary)
        with self.canvas.before:
            Color(0.855, 0.847, 1.000, 0.7)  # semi-transparent red
            self._debug_rect = Rectangle(pos=self.pos, size=self.size)

        # keep rectangle synced with widget
        self.bind(pos=lambda inst, val: setattr(inst._debug_rect, "pos", val))
        self.bind(size=lambda inst, val: setattr(inst._debug_rect, "size", val))

        # custom event for manager to listen to
        self.register_event_type("on_request_dismiss")

    """
    def _update_height(self, *a):
        total = sum(child.height + (child.spacing_y if hasattr(child, "spacing_y") else 0) for child in self.children)
        # add padding
        self.height = total + self.padding[1] * 2 if isinstance(self.padding, (list, tuple)) else total + self.padding * 2
    """
    def _update_height(self, *a):
        total = 0
        for child in reversed(self.children):  # children are stacked; sum heights
            total += child.height
        # add padding (assume padding is a number)
        pad = self.padding if isinstance(self.padding, (int, float)) else (self.padding[1] if len(self.padding) > 1 else 0)
        self.height = total + pad * 2 + (len(self.children)-1) * self.spacing


    def on_request_dismiss(self, *args):
        pass

class NotificationManager(FloatLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (1, 1)
# All Y values are now *fractions* of window height (0.0–1.0)
# X anchor stays symbolic: "left", "right", "center"

        self.zones = {
            "used":   (0.99,   0.35),   #99% across the screen, 35% up from bottom
            "deck":   (0.30,  0.35),   # 35% up from bottom
            "hand":   (0.60, 0.35),   # 15% up from bottom
            "center": (0.60, 0.65),   # middle of screen
        }
        self.zone_colors = {
            "used":   (0.95, 0.85, 0.90, 1),  # soft pink
            "deck":   (0.85, 0.95, 0.90, 1),  # mint
            "hand":   (0.90, 0.90, 0.98, 1),  # lavender
            "center": (0.98, 0.98, 0.90, 1),  # cream
        }
        self.zone_lists = {k: [] for k in self.zones.keys()}
        self.max_per_zone = 2
        self.spacing = dp(8)
        self.default_color = (0.95, 0.95, 0.95, 0.95)
        self.slide_enabled = True

    def _get_window_size(self):
        """Return a safe window size even when the widget is detached during screen transitions."""
        parent_window = self.get_parent_window()
        if parent_window is not None and getattr(parent_window, "size", None):
            return parent_window.size
        return Window.size

    def show(self, zone, message, card_list=None, color=None, width=300, auto_dismiss=4.0):

        #print("NotificationManager.show called", zone, message)
        #print("manager parent:", self.parent, "window:", self.get_parent_window())
        #print("current children:", [type(c).__name__ for c in self.children])

        if not self.get_parent_window():
            print("Warning: NotificationManager has no parent window yet")

        if zone not in self.zones:
            zone = "center"
        lst = self.zone_lists[zone]
        # enforce max per zone
        if len(lst) >= self.max_per_zone:
            # remove oldest
            oldest = lst.pop(0)
            self.remove_widget(oldest)

        # Normalize card_list into a proper list or None
        if card_list is None:
            card_list = []
        elif not isinstance(card_list, list):
            card_list = [card_list]

        color = color or self.zone_colors.get(zone, self.default_color)
        widget = NotificationWidget(message, card_list=card_list, color=color, width=width)
        widget.bind(on_request_dismiss=lambda *a: self._dismiss(widget, zone))
        self.add_widget(widget)
        #print("widget pos after add:", widget.pos, "size:", widget.size)

        #print("zone:", zone)
        #print("zone_x:", self._zone_x(zone, widget.width))
        #print("zone_y:", self._zone_y_base(zone))

        lst.append(widget)
        self._reposition_zone(zone)

        # optional slide-in
        if self.slide_enabled:
            widget.x = -widget.width
            anim = Animation(x=widget.x + self._zone_x(zone, widget.width), d=0.25, t="out_quad")
            anim.start(widget)
        else:
            widget.pos = (self._zone_x(zone, widget.width), self._zone_y_base(zone))

        # schedule auto-dismiss
        if auto_dismiss:
            Clock.schedule_once(lambda dt: self._dismiss(widget, zone), auto_dismiss)

    def _dismiss(self, widget, zone):
        if widget not in self.zone_lists.get(zone, []):
            return
        # optional slide-out then remove
        if self.slide_enabled:
            anim = Animation(x=-widget.width, d=0.25, t="in_quad")
            anim.bind(on_complete=lambda *a: self._remove_widget(widget, zone))
            anim.start(widget)
        else:
            self._remove_widget(widget, zone)

    def _remove_widget(self, widget, zone):
        try:
            self.zone_lists[zone].remove(widget)
        except Exception:
            pass
        try:
            self.remove_widget(widget)
        except Exception:
            pass
        self._reposition_zone(zone)

    def _reposition_zone(self, zone):
        # stack from bottom upward
        lst = self.zone_lists[zone]
        x = self._zone_x(zone, lst[0].width if lst else 300)
        y_base = self._zone_y_base(zone)
        y = y_base
        for w in lst:
            w.pos = (x, y)
            y += w.height + self.spacing

    def _zone_x(self, zone, widget_width):
        x_hint, _ = self.zones[zone]
        win_w, _ = self._get_window_size()
        margin = dp(20)

        # If x_hint is numeric → treat as percentage
        if isinstance(x_hint, (int, float)):
            return win_w * x_hint - widget_width / 2

        # Otherwise treat as anchor
        if x_hint == "left":
            return margin
        if x_hint == "right":
            return win_w - widget_width - margin
        if x_hint == "center":
            return (win_w - widget_width) / 2

        # fallback
        return margin

    def _zone_y_base(self, zone):
        _, y_hint = self.zones[zone]
        _, win_h = self._get_window_size()
        return win_h * y_hint