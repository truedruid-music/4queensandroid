"""World Preview screen - Opal Continent map with 7 region previews.

Regions use RelativeLayout containers (NOT FloatLayout) so child widgets with
pos=(0,0) render relative to the container's position, not the screen origin.
All region config lives in world_preview_layout.py.
"""
import os
from kivy.uix.screenmanager import Screen
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.relativelayout import RelativeLayout
from kivy.uix.label import Label
from game.ui.menu_button import SfxButton as Button
from kivy.uix.image import Image
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle

from card_economy import is_region_unlocked, get_region_progress
from game.ui.layouts.world_preview_layout import WORLD_PREVIEW_LAYOUT


class WorldPreviewScreen(Screen):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._build_ui()

    def _build_ui(self):
        cfg = WORLD_PREVIEW_LAYOUT
        sq = cfg["region"]
        root = FloatLayout()

        # Background
        bg = cfg["background"]
        bg_src = bg["source"]
        if not os.path.exists(bg_src):
            bg_src = bg["fallback"]
        with root.canvas.before:
            Color(1, 1, 1, 1)
            self._bg_rect = Rectangle(source=bg_src, size=root.size, pos=root.pos)
        root.bind(size=self._update_bg, pos=self._update_bg)

        # Title
        t = cfg["title"]
        title = Label(text="Opal Continent", font_name=t["font_name"], font_size=t["font_size"],
                      color=t["color"], pos_hint=t["pos_hint"], size_hint=t["size_hint"],
                      halign=t["halign"])
        title.bind(size=title.setter("text_size"))
        root.add_widget(title)

        # Back button
        b = cfg["back_button"]
        back_btn = Button(text="Back", size_hint=b["size_hint"], pos_hint=b["pos_hint"],
                          font_name=b["font_name"], font_size=b["font_size"],
                          background_color=b["bg_color"], color=b["text_color"])
        back_btn.bind(on_release=self.go_back)
        root.add_widget(back_btn)

        # 7 region previews — driven entirely by layout config
        self._refs = {}
        regions = cfg["regions"]
        for region_id, rdef in regions.items():
            container, refs = self._make_region(
                region_id=region_id,
                preview=rdef["preview_path"],
                name=rdef["display_name"],
                pos_hint=rdef["pos_hint"],
                theme=rdef["theme_color"],
            )
            root.add_widget(container)
            self._refs[region_id] = refs

        self.add_widget(root)
        self._refresh_all()

    def _make_region(self, region_id, preview, name, pos_hint, theme):
        """Create one region preview. CRITICAL: RelativeLayout so children
        with pos=(0,0) render relative to the container, not screen origin."""
        cfg = WORLD_PREVIEW_LAYOUT
        sq = cfg["region"]
        size_hint_x = sq["size_hint_x"]

        unlocked = is_region_unlocked(region_id)
        defeated, total = get_region_progress(region_id)
        complete = (total > 0 and defeated >= total)

        # RelativeLayout — children's (0,0) is the container's own origin
        # size_hint_x proportional to root; bind height=width for square
        container = RelativeLayout(size_hint=(size_hint_x, None), pos_hint=pos_hint)
        container.bind(width=lambda inst, v: setattr(inst, 'height', v))

        # Preview image — size_hint=(1,1) fills the container
        opacity = 1.0 if unlocked else sq["locked_opacity"]
        if os.path.exists(preview):
            img = Image(source=preview, size_hint=(1, 1),
                        pos=(0, 0), allow_stretch=True, keep_ratio=False, opacity=opacity)
        else:
            img = Image(size_hint=(1, 1), pos=(0, 0), opacity=opacity)
            def _draw_fallback_rect(inst, _v):
                inst.canvas.before.clear()
                with inst.canvas.before:
                    Color(*theme[:3], 0.85)
                    Rectangle(size=inst.size, pos=(0, 0))
            img.bind(size=_draw_fallback_rect)
            Clock.schedule_once(lambda dt: _draw_fallback_rect(img, None))
        container.add_widget(img)

        # Name label — convert literal \n to actual newlines
        display_name = name
        if isinstance(display_name, str) and "\\n" in display_name:
            display_name = display_name.replace("\\n", "\n")
        name_lbl = Label(text=display_name, font_name=sq["font_name"], font_size=sq["name_font_size"],
                         color=sq["name_color"], bold=True, size_hint=(1, None), height=36,
                         halign="center", valign="middle")
        name_lbl.bind(size=name_lbl.setter("text_size"))
        # Position name label relative to container size
        def _pos_name_lbl(*_args):
            name_lbl.pos = (4, container.height - name_lbl.height - 4)
        container.bind(size=_pos_name_lbl, pos=_pos_name_lbl)
        Clock.schedule_once(lambda dt: _pos_name_lbl())
        container.add_widget(name_lbl)

        # Progress label — fixed offset from bottom-left in RelativeLayout
        prog_lbl = Label(text=f"{defeated}/{total}", font_name=sq["font_name"],
                         font_size=sq["progress_font_size"], color=sq["progress_color"],
                         size_hint=(1, None), height=24, pos=(4, 4),
                         halign="center", valign="middle")
        container.add_widget(prog_lbl)

        # Click button — fills container for tap detection
        click_btn = Button(size_hint=(1, 1), pos=(0, 0),
                           background_normal="", background_color=(0, 0, 0, 0), text="",
                           disabled=not unlocked)
        click_btn.bind(on_release=lambda _inst, rid=region_id: self._enter_region(rid))
        container.add_widget(click_btn)

        refs = {"image": img, "progress": prog_lbl, "button": click_btn}
        return container, refs

    def _refresh_all(self):
        sq = WORLD_PREVIEW_LAYOUT["region"]
        for region_id, refs in self._refs.items():
            unlocked = is_region_unlocked(region_id)
            defeated, total = get_region_progress(region_id)
            complete = (total > 0 and defeated >= total)
            opacity = 1.0 if unlocked else sq["locked_opacity"]
            refs["image"].opacity = opacity
            refs["progress"].text = f"{defeated}/{total}"
            refs["button"].disabled = not unlocked

    def on_enter(self, *_args):
        self._refresh_all()
        # Force background rect to follow the now-properly-sized root
        if hasattr(self, "_bg_rect") and self.children:
            self._update_bg(self.children[0])

    def _update_bg(self, instance, *_args):
        self._bg_rect.size = instance.size
        self._bg_rect.pos = instance.pos

    def _enter_region(self, region_id):
        if not self.manager:
            return
        find_screen = self.manager.get_screen("find_opponent")
        if hasattr(find_screen, "set_region_id"):
            find_screen.set_region_id(region_id)
        self.manager.current = "find_opponent"

    def go_back(self, _instance):
        if self.manager:
            self.manager.current = "single_player_menu"
