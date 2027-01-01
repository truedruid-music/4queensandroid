"""4Queens for Android: the app entry point.

    python app/main.py                 # run it
    KIVY_NO_ARGS=1 python app/main.py --shot home   # screenshot to app/_shot.png

Portrait, menu first.
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from kivy.config import Config  # noqa: E402
from kivy.metrics import Metrics  # noqa: E402

# Window.size is in dp on Windows (it reports pixels back), so ask for a phone
# in dp and let the desktop clamp the height to its screen.
WIDTH_DP, HEIGHT_DP = 412, 916
if "ANDROID_ARGUMENT" not in os.environ:
    # Config sizes are in dp, so this gives a phone-shaped window of exactly
    # WIDTH_DP x HEIGHT_DP dp. Kivy scales it by the desktop density (1.75).
    Config.set("graphics", "width", str(WIDTH_DP))
    Config.set("graphics", "height", str(HEIGHT_DP))
Config.set("graphics", "resizable", "1")
if "--shot" not in sys.argv:
    Config.set("input", "mouse", "mouse,multitouch_on_demand")

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.uix.screenmanager import FadeTransition, ScreenManager  # noqa: E402
from kivy.uix.textinput import TextInput  # noqa: E402

from app import audio, data, fonts, storage, theme  # noqa: E402
from app.match import MatchScreen  # noqa: E402
from app.screens import (  # noqa: E402
    CardbacksScreen, CardGlossaryScreen, CardsScreen, CraftingScreen, CupScreen, DeckBuilderScreen, DecksScreen,
    HeroinesScreen, HoloMakerScreen, HomeScreen, MixerScreen, MultiplayerScreen, MusicScreen,
    PlayModesScreen, PlayScreen, QuestsScreen, SettingsScreen, StoreScreen, TitleScreen,
    TriviaHubScreen, TriviaPuzzleScreen, TutorialScreen,
)


class QueensApp(App):
    title = "4Queens"

    def __init__(self, shot: str | None = None, **kwargs):
        super().__init__(**kwargs)
        self.shot = shot

    def build(self):
        Window.clearcolor = theme.BG
        # Lift the screen so a focused text field stays above the Android
        # soft keyboard. Without this the keyboard covers the field.
        Window.softinput_mode = "below_target"
        # Android sends its back button (and a desktop sends Escape) as key 27.
        Window.bind(on_key_down=self._on_key_down)
        fonts.register()
        Clock.schedule_once(lambda *_: self._resize(), 0.2)
        storage.ensure_profile()
        # Music under everything, at the saved volume.
        try:
            audio.audio.configure(storage.read_settings())
            audio.audio.set_playlist(data.music_playlist())
            audio.audio.start_music()
        except Exception as exc:
            print(f"[app] no audio: {exc}")

        # A quick fade between menus: sleek, but short enough for a phone.
        self.manager = ScreenManager(transition=FadeTransition(duration=0.12))
        for name, factory in (
            ("title", TitleScreen),
            ("home", HomeScreen),
            ("multiplayer", MultiplayerScreen),
            ("play_modes", PlayModesScreen),
            ("play", PlayScreen),
            ("settings", SettingsScreen),
            ("music", MusicScreen),
            ("cards", CardsScreen),
            ("glossary", CardGlossaryScreen),
            ("decks", DecksScreen),
            ("deckbuilder", DeckBuilderScreen),
            ("quests", QuestsScreen),
            ("store", StoreScreen),
            ("mixer", MixerScreen),
            ("cardbacks", CardbacksScreen),
            ("heroines", HeroinesScreen),
            ("crafting", CraftingScreen),
            ("holo_maker", HoloMakerScreen),
            ("cup", CupScreen),
            ("trivia_hub", TriviaHubScreen),
            ("trivia_puzzle", TriviaPuzzleScreen),
            ("tutorial", TutorialScreen),
            ("match", MatchScreen),
        ):
            self.manager.add_widget(factory(name=name, nav=self.go))

        self.manager.current = "title"
        if self.shot:
            match_shots = ("match", "sheet", "result", "after", "prompt", "answered",
                           "journey")
            if self.shot in match_shots:
                self.manager.current = "match"
            else:
                self.manager.current = self.shot if self.shot in self.manager.screen_names else "home"
            sheets = {"card": "cards", "heroine": "heroines", "deck": "decks",
                      "pack": "store"}
            if self.shot in sheets:
                self.manager.current = sheets[self.shot]
                Clock.schedule_once(
                    lambda *_: self.manager.current_screen.demo_open(), 1.6)
            if self.shot in ("mixer", "mixer_pick"):
                self.manager.current = "mixer"
                if self.shot == "mixer_pick":
                    Clock.schedule_once(
                        lambda *_: self.manager.current_screen.demo_draft(), 0.6)
            if self.shot == "cup":
                self.manager.current = "cup"
            if self.shot == "holo":
                self.manager.current = "holo_maker"
            if self.shot == "gift":
                self.manager.current = "heroines"
                Clock.schedule_once(self._shot_gift, 1.6)
            if self.shot in ("deckbuilder", "deckedit"):
                self.manager.current = "deckbuilder"
                deck = data.decks()[0] if self.shot == "deckedit" else None
                Clock.schedule_once(
                    lambda *_: self.manager.get_screen("deckbuilder").prepare(deck), 0.6)
            if self.shot == "play2":
                # Step 2 of Play: the deck is already chosen.
                self.manager.current = "play"
                Clock.schedule_once(
                    lambda *_: self.manager.get_screen("play").prepare(data.decks()[0]),
                    0.6)
            if self.shot in match_shots:
                self._shot_match()
                if self.shot in ("sheet", "result", "after", "prompt", "answered",
                                 "journey"):
                    Clock.schedule_once(self._shot_variant, 3.2)
                if self.shot == "journey":
                    # The Journey exists only after the deal, so this waits.
                    Clock.schedule_once(self._shot_journey, 5.0)
            delay = (7.2 if self.shot in ("answered", "journey")
                     else (4.8 if self.shot in match_shots else 2.4))
            Clock.schedule_once(self._save_shot, delay)
        return self.manager

    def _shot_match(self) -> None:
        """Give the screenshot a real match to draw."""
        decks = data.decks()
        opponents = data.opponents()
        if not decks or not opponents:
            return
        screen = self.manager.get_screen("match")
        # A shot does not wait for the rival's turn to play out.
        screen.pace_ai = False
        screen.prepare(decks[0]["id"], opponents[0])

    def _shot_journey(self, _dt):
        """Open the Journey sheet on a dealt match: sealed until it unlocks."""
        from app.match.view import JourneySheet

        screen = self.manager.get_screen("match")
        if screen.match is None:
            return
        sheet = JourneySheet(on_close=lambda: None)
        sheet.show(screen.match.journey())
        sheet.pos = screen.pos
        sheet.size = screen.size
        screen.add_widget(sheet)

    def _shot_gift(self, _dt):
        """Heroines, with one heroine's gift list open."""
        screen = self.manager.get_screen("heroines")
        screen.demo_open()
        rows = data.heroines()
        if rows:
            screen._open_gifts(rows[0])

    def _shot_variant(self, _dt):
        """Put the sheet or the result panel on screen for the shot."""
        screen = self.manager.get_screen("match")
        if screen.match is None:
            return
        if self.shot == "sheet":
            actions = screen.match.actions()
            card = next((c for c in actions["hand"] if c["playable"]), None)
            if card is None and actions["hand"]:
                card = actions["hand"][0]
            if card:
                screen._open_card(card)
        elif self.shot == "after":
            # Play one card through the same path a tap uses, then repaint.
            actions = screen.match.actions()
            card = next((c for c in actions["hand"] if c["playable"]), None)
            if card:
                screen._use_card(card)
                print(f"[app] played {card['name']}")
        elif self.shot == "answered":
            if screen._prompt.parent is not None:
                screen._prompt.answer_first()
        elif self.shot == "journey":
            # The deal asks about the hand first. Answer it, then shoot.
            if screen._prompt.parent is not None:
                screen._prompt.answer_first()
        elif self.shot == "prompt":
            if screen._prompt.parent is not None:
                return  # a real question is already up
            screen._show_prompt(
                "choice",
                {"message": "Leaf-made Circlet: choose the mana colour to gain.",
                 "options": ["WHITE", "BLACK", "BLUE", "GREEN", "PINK"]},
                lambda value: None,
            )
        else:
            screen.match.context.victory_winner = "USER"
            screen.refresh()

    def _resize(self) -> None:
        if "ANDROID_ARGUMENT" in os.environ:
            return  # the phone sets its own window
        print(f"[app] window {tuple(int(v) for v in Window.size)} density {Metrics.density}")

    def go(self, name: str, **params) -> None:
        if not name or name not in self.manager.screen_names:
            return
        screen = self.manager.get_screen(name)
        if params and hasattr(screen, "prepare"):
            screen.prepare(**params)
        self.manager.current = name

    def _on_key_down(self, window, key, scancode, codepoint, modifiers):
        """The back key goes back one step. It never closes the app at once."""
        if key != 27:
            return False
        self.handle_back()
        return True

    def _focused_text_field(self):
        """The text field with focus on the open screen, if there is one."""
        screen = self.manager.current_screen if self.manager else None
        if screen is None:
            return None
        pending = [screen]
        while pending:
            widget = pending.pop()
            if isinstance(widget, TextInput) and widget.focus:
                return widget
            pending.extend(widget.children)
        return None

    def handle_back(self) -> None:
        """Close the keyboard first, then let the screen go back one step."""
        manager = getattr(self, "manager", None)
        if manager is None:
            return
        field = self._focused_text_field()
        if field is not None:
            # Unfocusing a TextInput releases the keyboard and hides it.
            field.focus = False
            return
        screen = manager.current_screen
        if screen is None:
            return
        handler = getattr(screen, "on_back_pressed", None)
        if handler is not None:
            handler()
        elif manager.current != "home":
            self.go("home")

    def _save_shot(self, _dt):
        target = os.path.join(ROOT, "app", "_shot.png")
        # Window.screenshot() crops to the physical size and misses the DPI
        # scale; the widget export renders the screen at its own size.
        self.manager.current_screen.export_to_png(target)
        print(f"[app] wrote {target}")
        Clock.schedule_once(lambda *_: self.stop(), 0.2)


def _parse_shot(argv: list[str]) -> str | None:
    if "--shot" in argv:
        index = argv.index("--shot")
        if index + 1 < len(argv):
            return argv[index + 1]
        return "home"
    return None


if __name__ == "__main__":
    QueensApp(shot=_parse_shot(sys.argv)).run()
