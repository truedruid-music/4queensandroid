"""
heroine_gifting_popup.py — Reusable gifting popups for the Tamagachi system.

Phase D: Two flows —
  1. Gift-first (from Inventory): pick a gift → pick a heroine → confirm
  2. Heroine-first (from Card Collection): pick a heroine → see meter → pick a gift

Provides:
  • HeroinePicker — modal showing owned heroines with vibe match indicators
  • HeroineDetailPopup — shows large card art with live preview, holo controls,
    FA/Alt Art toggles, affection meter, rewards track, gift button
"""

import os
from kivy.clock import Clock
from kivy.uix.modalview import ModalView
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.popup import Popup
from kivy.graphics import Color, RoundedRectangle

import game_assets

from card_economy import (
    load_inventory, get_inventory_count, remove_inventory_item,
    add_heroine_affection, get_heroine_affection, claim_affection_reward,
    heroine_maxed,
)
from gifts_data import (
    calculate_affection, is_vibe_match, get_gift_or_fallback, get_gift_by_id,
    get_heroine_vibe, get_vibe_display_name,
    AFFECTION_THRESHOLDS, get_unclaimed_rewards, get_reward_label_for_threshold,
)
import xml.etree.ElementTree as ET


# ---------------------------------------------------------------------------
# Collection loader
# ---------------------------------------------------------------------------

def _get_all_heroines():
    """Return list of (card_number, name) for ALL heroines (1-35)."""
    heroine_names = _load_heroine_names()
    all_heroines = [(cn, heroine_names.get(cn, f"Card {cn:03d}")) for cn in range(1, 36)]
    return all_heroines


def _load_heroine_names():
    """Load heroine card names from card_db.xml (cards 1-35)."""
    names = {}
    try:
        root = ET.fromstring(game_assets.card_db_bytes())
        for card in root.findall("card"):
            try:
                cn = int(card.findtext("card_number", "0"))
                if 1 <= cn <= 35:
                    names[cn] = (card.findtext("name", f"Card {cn:03d}") or "").strip()
            except (ValueError, TypeError):
                pass
    except Exception:
        pass
    return names


# ---------------------------------------------------------------------------
# Helper: draw rounded rect on any widget
# ---------------------------------------------------------------------------

def _draw_bg(inst, color):
    """Draw a rounded background on a widget's canvas.before."""
    try:
        inst.canvas.before.clear()
        with inst.canvas.before:
            Color(*color)
            RoundedRectangle(pos=inst.pos, size=inst.size, radius=[8, 8, 8, 8])
    except Exception:
        pass


# ---------------------------------------------------------------------------
# HeroinePicker — pick a heroine to gift (gift-first flow)
# ---------------------------------------------------------------------------

class HeroinePicker(ModalView):
    """Modal showing owned heroines. Used when gifting from Inventory."""

    def __init__(self, gift_id, gift_name, on_complete=None, **kwargs):
        kwargs.setdefault("size_hint", (0.88, 0.88))
        kwargs.setdefault("background_color", (0.08, 0.06, 0.16, 0.97))
        super().__init__(**kwargs)
        self._gift_id = gift_id
        self._gift_name = gift_name
        self._on_complete = on_complete

        root = BoxLayout(orientation="vertical", padding=16, spacing=10)

        # Title
        root.add_widget(Label(
            text=f"Give '{gift_name}' to...",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="26sp",
            color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=44,
            halign="center", valign="middle",
        ))

        # Scrollable heroine grid
        heroines = _get_all_heroines()
        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False, bar_width=6)
        grid = GridLayout(cols=3, spacing=8, padding=[4, 2], size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))

        gift = get_gift_or_fallback(gift_id)
        for cn, name in heroines:
            aff = get_heroine_affection(cn)
            progress = aff.get("progress", 0)
            vibe_match = is_vibe_match(gift_id, cn)
            maxed = heroine_maxed(cn)

            cell = self._build_heroine_cell(cn, name, progress, vibe_match, maxed)
            grid.add_widget(cell)

        scroll.add_widget(grid)
        root.add_widget(scroll)

        # Cancel
        cancel = Button(
            text="Cancel",
            font_size="18sp",
            size_hint=(1, None), height=48,
            background_normal="",
            background_color=(0.30, 0.28, 0.35, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )
        cancel.bind(on_release=self.dismiss)
        root.add_widget(cancel)

        self.add_widget(root)

    def _build_heroine_cell(self, cn, name, progress, vibe_match, maxed):
        cell = BoxLayout(orientation="vertical", size_hint_y=None, height=230,
                         spacing=4, padding=[6, 4])

        img_path = game_assets.card_art_path(f"card_{cn:03d}.png")
        if not os.path.exists(img_path):
            img_path = game_assets.card_art_path("cardback_default.png")
        cell.add_widget(Image(
            source=img_path,
            size_hint=(1, 0.80),
            allow_stretch=True, keep_ratio=True,
        ))

        cell.add_widget(Label(
            text=name,
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="16sp",
            color=(1, 1, 1, 0.85),
            size_hint=(1, None), height=24,
            halign="center", valign="middle",
            shorten=True, shorten_from="right",
        ))

        info_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=22, spacing=3)
        bar_bg = Label(
            text=f"{progress}%",
            font_size="12sp",
            color=(0.4, 0.4, 0.4, 1) if maxed else (0.9, 0.9, 0.9, 1),
            size_hint=(0.50, 1),
            halign="center", valign="middle",
        )
        info_row.add_widget(bar_bg)

        if maxed:
            vibe_label = Label(text="MAX", font_size="13sp", color=(0.95, 0.85, 0.25, 1),
                               size_hint=(0.25, 1), halign="center", valign="middle")
        elif vibe_match:
            pct = calculate_affection(self._gift_id, cn)
            vibe_label = Label(text=f"+{pct}%", font_size="13sp", color=(0.35, 0.85, 0.35, 1),
                               size_hint=(0.25, 1), halign="center", valign="middle")
        else:
            pct = calculate_affection(self._gift_id, cn)
            vibe_label = Label(text=f"+{pct}%", font_size="13sp", color=(0.55, 0.50, 0.60, 1),
                               size_hint=(0.25, 1), halign="center", valign="middle")
        info_row.add_widget(vibe_label)

        if maxed:
            btn = Button(text="MAX", font_size="14sp", size_hint=(0.25, 1),
                         background_normal="", background_color=(0.30, 0.28, 0.25, 0.70),
                         color=(0.80, 0.75, 0.70, 1), disabled=True)
        else:
            btn = Button(text="Give", font_size="14sp", size_hint=(0.25, 1),
                         background_normal="", background_color=(0.45, 0.30, 0.60, 0.90),
                         color=(1, 1, 1, 1))
            btn.bind(on_release=lambda _, c=cn: self._confirm_gift(c))
        info_row.add_widget(btn)

        cell.add_widget(info_row)
        return cell

    def _confirm_gift(self, card_number):
        gift = get_gift_or_fallback(self._gift_id)
        pct = calculate_affection(self._gift_id, card_number)
        vibe_text = ""
        if is_vibe_match(self._gift_id, card_number):
            vibe_text = " (Vibe match! 2x bonus)"
        name = _load_heroine_names().get(card_number, f"Card {card_number:03d}")

        content = BoxLayout(orientation="vertical", padding=14, spacing=10)
        content.add_widget(Label(
            text=f"Give '{self._gift_name}' to {name}?",
            font_name=game_assets.font_path("Neuton-Bold.ttf"), font_size="18sp",
            color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=30, halign="center", valign="middle",
        ))
        content.add_widget(Label(
            text=f"Affection gain: +{pct}%{vibe_text}",
            font_size="14sp", color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=24, halign="center", valign="middle",
        ))

        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=40, spacing=8)
        confirm = Button(text="Confirm", font_size="15sp", background_normal="",
                         background_color=(0.28, 0.52, 0.28, 0.90), color=(1, 1, 1, 1))
        cancel = Button(text="Cancel", font_size="15sp", background_normal="",
                        background_color=(0.35, 0.30, 0.38, 0.90), color=(0.85, 0.80, 0.90, 1))
        btn_row.add_widget(confirm)
        btn_row.add_widget(cancel)
        content.add_widget(btn_row)

        popup = Popup(title="", content=content, size_hint=(0.45, 0.28),
                      background_color=(0.08, 0.06, 0.16, 0.97), auto_dismiss=False)

        def do_gift(btn):
            popup.dismiss()
            _, success = remove_inventory_item(self._gift_id, 1)
            if not success:
                return
            new_progress = add_heroine_affection(card_number, pct)
            self._show_gift_result(card_number, name, pct, new_progress)
            self.dismiss()

        confirm.bind(on_release=do_gift)
        cancel.bind(on_release=lambda _: popup.dismiss())
        popup.open()

    def _show_gift_result(self, card_number, name, pct, new_progress):
        aff = get_heroine_affection(card_number)
        unclaimed = get_unclaimed_rewards(new_progress, aff.get("rewards_claimed", set()))

        content = BoxLayout(orientation="vertical", padding=14, spacing=8)
        content.add_widget(Label(
            text=f"Gave '{self._gift_name}' to {name}!",
            font_name=game_assets.font_path("Neuton-Bold.ttf"), font_size="16sp",
            color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=28, halign="center", valign="middle",
        ))
        content.add_widget(Label(
            text=f"+{pct}% affection -> {new_progress}% total",
            font_size="14sp", color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=22, halign="center", valign="middle",
        ))

        if unclaimed:
            content.add_widget(Label(
                text="\nRewards available to claim!", font_size="13sp",
                color=(0.95, 0.85, 0.25, 1),
                size_hint=(1, None), height=22, halign="center", valign="middle",
            ))
            for t in unclaimed:
                claim_btn = Button(
                    text=f"Claim: {t['label']} ({t['pct']}%)", font_size="13sp",
                    size_hint=(1, None), height=36, background_normal="",
                    background_color=(0.25, 0.42, 0.62, 0.90), color=(1, 1, 1, 1),
                )

                def _on_claim(_btn, btn=claim_btn, tp=t['pct'], label=t['label']):
                    if not self._claim_reward(card_number, tp):
                        return
                    # Grey out so the popup reflects that this reward was taken.
                    btn.disabled = True
                    btn.text = f"Claimed: {label}"
                    btn.background_color = (0.22, 0.20, 0.28, 0.90)
                    btn.color = (0.55, 0.50, 0.60, 1)
                    if self._on_complete:
                        self._on_complete()

                claim_btn.bind(on_release=_on_claim)
                content.add_widget(claim_btn)

        close = Button(text="Done", font_size="15sp", size_hint=(1, None), height=38,
                       background_normal="", background_color=(0.35, 0.30, 0.38, 0.90),
                       color=(0.85, 0.80, 0.90, 1))
        content.add_widget(close)

        popup = Popup(title="", content=content, size_hint=(0.45, 0.40),
                      background_color=(0.08, 0.06, 0.16, 0.97), auto_dismiss=False)
        close.bind(on_release=popup.dismiss)
        popup.open()

        if self._on_complete:
            self._on_complete()

    @staticmethod
    def _claim_reward(card_number, threshold_pct):
        success = claim_affection_reward(card_number, threshold_pct)
        if success:
            label = get_reward_label_for_threshold(threshold_pct)
            print(f"[Gifting] Claimed {label} for heroine {card_number}")
        return success


# ---------------------------------------------------------------------------
# HeroineDetailPopup — card detail modal with all controls
# ---------------------------------------------------------------------------

class HeroineDetailPopup(ModalView):
    """Pop-up showing card details: art preview, holo, FA/Alt Art, affection.

    Used from Card Collection — clicking a card image opens this.
    Supports live preview: toggling FA/Alt Art updates the image immediately.
    """

    def __init__(self, card_number, heroine_name, owned_count=0,
                 on_refresh=None, go_holo_cb=None, **kwargs):
        kwargs.setdefault("size_hint", (0.50, 0.90))
        kwargs.setdefault("background_color", (0.08, 0.06, 0.16, 0.97))
        super().__init__(**kwargs)
        self._cn = card_number
        self._name = heroine_name
        self._owned_count = owned_count
        self._on_refresh = on_refresh
        self._go_holo_cb = go_holo_cb  # called to navigate to holo maker

        # Holo state
        self._holo_widget = None
        self._holo_clock = None
        self._card_img = None
        self._card_img_container = None

        root = BoxLayout(orientation="vertical", padding=14, spacing=6)
        self._build_content(root)
        self.add_widget(root)

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def _build_content(self, root):
        root.clear_widgets()

        # Clean up previous holo
        self._cleanup_holo()

        is_heroine = 1 <= self._cn <= 35

        # ---- Title: "Card 18 - Clara, Radiant Sovereign" ----
        title_text = f"Card {self._cn} - {self._name}"
        if self._owned_count == 0:
            title_text += "  (Unowned)"
        root.add_widget(Label(
            text=title_text,
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="18sp",
            color=(0.92, 0.88, 0.78, 1) if self._owned_count > 0 else (0.85, 0.50, 0.40, 1),
            size_hint=(1, None), height=28,
            halign="center", valign="middle",
        ))

        # ---- Card art with holo overlay ----
        from game.ui.collection_helper import resolve_card_art_path
        base_pic = game_assets.card_art_path(f"card_{self._cn:03d}.png")
        art_path = resolve_card_art_path(self._cn, base_pic)
        if not os.path.exists(art_path):
            art_path = game_assets.card_art_path("cardback_default.png")

        img_container = AnchorLayout(size_hint=(1, 0.55), anchor_x='center', anchor_y='center')
        self._card_img_container = img_container

        self._card_img = Image(
            source=art_path,
            size_hint=(None, None),
            allow_stretch=True, keep_ratio=True,
        )
        # Size the image to fit the AnchorLayout
        img_container.bind(size=lambda inst, size: setattr(self._card_img, 'size', size))
        img_container.add_widget(self._card_img)
        root.add_widget(img_container)

        # Deferred holo init
        self._schedule_holo_init()

        # ---- Art Style toggles ----
        self._build_art_toggles(root, is_heroine)

        # ---- Holo controls ----
        self._build_holo_controls(root)

        # ---- Affection section (heroines only) ----
        if is_heroine:
            self._build_affection_section(root)
        else:
            # Non-heroine: spacer + close
            root.add_widget(BoxLayout(size_hint=(1, 0.1)))

        # ---- Close ----
        close = Button(
            text="Close",
            font_size="16sp",
            size_hint=(1, None), height=42,
            background_normal="",
            background_color=(0.35, 0.30, 0.38, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )
        close.bind(on_release=self.dismiss)
        root.add_widget(close)

    # ------------------------------------------------------------------
    # Art style toggles
    # ------------------------------------------------------------------

    def _build_art_toggles(self, root, is_heroine):
        """Add FA and Alt Art toggle buttons if unlocked."""
        if not is_heroine:
            return

        from game.ui.collection_helper import (
            is_full_art_enabled, is_alt_art_enabled,
            is_secret_art_unlocked_for_card,
        )

        aff = get_heroine_affection(self._cn)
        full_art_unlocked = 100 in aff.get("rewards_claimed", set())
        secret_unlocked, _ = is_secret_art_unlocked_for_card(self._cn)
        # Also show toggles if already enabled (user may have turned it on previously
        # via a different path and needs to be able to turn it off)
        full_art_already_on = is_full_art_enabled(self._cn)
        alt_art_already_on = is_alt_art_enabled(self._cn)

        if not full_art_unlocked and not secret_unlocked and not full_art_already_on and not alt_art_already_on:
            return

        section_label = Label(
            text="Art Style",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="14sp",
            color=(0.75, 0.70, 0.80, 1),
            size_hint=(1, None), height=22,
            halign="center", valign="middle",
        )
        root.add_widget(section_label)

        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=30, spacing=6)

        if full_art_unlocked or full_art_already_on:
            fa_on = is_full_art_enabled(self._cn)
            fa_btn = Button(
                text="FA: On" if fa_on else "FA: Off",
                font_size="13sp",
                background_normal="",
                background_color=(0.25, 0.65, 0.25, 0.85) if fa_on else (0.45, 0.30, 0.60, 0.85),
                color=(1, 1, 1, 1),
            )
            fa_btn.bind(on_release=lambda _: self._toggle_full_art())
            btn_row.add_widget(fa_btn)
            self._fa_btn = fa_btn

        if secret_unlocked or alt_art_already_on:
            aa_on = is_alt_art_enabled(self._cn)
            aa_btn = Button(
                text="Alt Art: On" if aa_on else "Alt Art: Off",
                font_size="13sp",
                background_normal="",
                background_color=(0.20, 0.60, 0.75, 0.85) if aa_on else (0.35, 0.35, 0.55, 0.85),
                color=(1, 1, 1, 1),
            )
            aa_btn.bind(on_release=lambda _: self._toggle_alt_art())
            btn_row.add_widget(aa_btn)
            self._aa_btn = aa_btn

        root.add_widget(btn_row)

    def _toggle_full_art(self):
        from game.ui.collection_helper import is_full_art_enabled, set_full_art_enabled
        current = is_full_art_enabled(self._cn)
        set_full_art_enabled(self._cn, not current)
        self._refresh_art_preview()
        # Update button text
        new_state = not current
        if hasattr(self, '_fa_btn'):
            self._fa_btn.text = "FA: On" if new_state else "FA: Off"
            self._fa_btn.background_color = (0.25, 0.65, 0.25, 0.85) if new_state else (0.45, 0.30, 0.60, 0.85)
        if self._on_refresh:
            self._on_refresh()

    def _toggle_alt_art(self):
        from game.ui.collection_helper import is_alt_art_enabled, set_alt_art_enabled
        current = is_alt_art_enabled(self._cn)
        set_alt_art_enabled(self._cn, not current)
        self._refresh_art_preview()
        new_state = not current
        if hasattr(self, '_aa_btn'):
            self._aa_btn.text = "Alt Art: On" if new_state else "Alt Art: Off"
            self._aa_btn.background_color = (0.20, 0.60, 0.75, 0.85) if new_state else (0.35, 0.35, 0.55, 0.85)
        if self._on_refresh:
            self._on_refresh()

    def _refresh_art_preview(self):
        """Reload the card image to reflect art toggle changes."""
        if self._card_img is None:
            return
        from game.ui.collection_helper import resolve_card_art_path
        base_pic = game_assets.card_art_path(f"card_{self._cn:03d}.png")
        new_path = resolve_card_art_path(self._cn, base_pic)
        if os.path.exists(new_path):
            self._card_img.source = new_path
            self._card_img.reload()

    # ------------------------------------------------------------------
    # Holo controls
    # ------------------------------------------------------------------

    def _build_holo_controls(self, root):
        """Add holo make/edit/toggle buttons."""
        from HoloCardWidget import get_holo_config

        section_label = Label(
            text="Holo",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="14sp",
            color=(0.75, 0.70, 0.80, 1),
            size_hint=(1, None), height=22,
            halign="center", valign="middle",
        )
        root.add_widget(section_label)

        holo_cfg = get_holo_config(self._cn)

        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=30, spacing=6)

        if holo_cfg is None:
            make_btn = Button(
                text="Make Holo",
                font_size="13sp",
                background_normal="",
                background_color=(0.6, 0.3, 0.7, 0.85),
                color=(1, 1, 1, 1),
            )
            make_btn.bind(on_release=self._go_make_holo)
            btn_row.add_widget(make_btn)
        else:
            edit_btn = Button(
                text="Edit Holo",
                font_size="13sp",
                background_normal="",
                background_color=(0.6, 0.3, 0.7, 0.85),
                color=(1, 1, 1, 1),
            )
            edit_btn.bind(on_release=self._go_make_holo)
            btn_row.add_widget(edit_btn)

            enabled = holo_cfg.get("enabled", False)
            toggle_btn = Button(
                text="On" if not enabled else "Off",
                font_size="13sp",
                background_normal="",
                background_color=(0.25, 0.65, 0.25, 0.85) if not enabled else (0.7, 0.25, 0.25, 0.85),
                color=(1, 1, 1, 1),
            )
            toggle_btn.bind(on_release=lambda _: self._toggle_holo(holo_cfg))
            btn_row.add_widget(toggle_btn)
            self._holo_toggle_btn = toggle_btn

        root.add_widget(btn_row)

    def _go_make_holo(self, *_):
        """Navigate to Holo Maker for this card."""
        self.dismiss()
        if self._go_holo_cb:
            self._go_holo_cb(self._cn)

    def _toggle_holo(self, holo_cfg):
        """Toggle holo on/off for this card."""
        import io
        try:
            data = game_assets.read_collection_xml()
            if data is None:
                return
            root_el = ET.fromstring(data)
            for node in root_el.findall("card"):
                if node.get("card_number") == str(self._cn):
                    cur = node.get("holo_enabled", "false").lower() == "true"
                    node.set("holo_enabled", "false" if cur else "true")
                    tree = ET.ElementTree(root_el)
                    buf = io.BytesIO()
                    tree.write(buf, encoding="utf-8", xml_declaration=True)
                    game_assets.write_collection_xml(buf.getvalue())
                    # Update button
                    new_enabled = not cur
                    if hasattr(self, '_holo_toggle_btn'):
                        self._holo_toggle_btn.text = "Off" if new_enabled else "On"
                        self._holo_toggle_btn.background_color = (
                            (0.7, 0.25, 0.25, 0.85) if new_enabled else (0.25, 0.65, 0.25, 0.85)
                        )
                    # Re-init holo overlay
                    self._cleanup_holo()
                    if new_enabled:
                        self._schedule_holo_init()
                    if self._on_refresh:
                        self._on_refresh()
                    break
        except Exception as e:
            print(f"[HeroineDetailPopup] Failed to toggle holo: {e}")

    # ------------------------------------------------------------------
    # Holo lifecycle (deferred init, clock)
    # ------------------------------------------------------------------

    def _schedule_holo_init(self):
        """Deferred holo init — retries until card image texture loads."""
        from HoloCardWidget import get_holo_config, HoloCardWidget

        cfg = get_holo_config(self._cn)
        if cfg is None or not cfg.get("enabled", False):
            return
        if self._card_img_container is None or self._card_img is None:
            return

        holo = HoloCardWidget(
            card_number=self._cn,
            card_size=(1, 1),
        )
        self._card_img_container.add_widget(holo)
        self._holo_widget = holo

        _MAX_RETRIES = 20

        def _try_init(_holo, _img, dt, retries=0):
            nw, nh = _img.norm_image_size
            if nw > 0 and nh > 0:
                _holo._card_size = (nw, nh)
                _holo.size = (nw, nh)
                _holo.pos = (_img.center_x - nw / 2, _img.center_y - nh / 2)
                _holo.load_and_start(start_clock=False)
                self._holo_clock = Clock.schedule_interval(self._tick_holo, 1 / 60.0)
            elif retries < _MAX_RETRIES:
                Clock.schedule_once(
                    lambda dt, h=_holo, ci=_img, r=retries + 1: _try_init(h, ci, dt, r), 0.05)

        Clock.schedule_once(lambda dt: _try_init(holo, self._card_img, dt), 0)

    def _tick_holo(self, dt):
        if self._holo_widget:
            self._holo_widget._tick(dt)

    def _cleanup_holo(self):
        if self._holo_clock:
            self._holo_clock.cancel()
            self._holo_clock = None
        if self._holo_widget:
            self._holo_widget.cleanup()
            if self._holo_widget.parent:
                self._holo_widget.parent.remove_widget(self._holo_widget)
            self._holo_widget = None

    # ------------------------------------------------------------------
    # Affection section (existing, heroines only)
    # ------------------------------------------------------------------

    def _build_affection_section(self, root):
        aff = get_heroine_affection(self._cn)
        progress = aff.get("progress", 0)
        claimed = aff.get("rewards_claimed", set())
        maxed = progress >= 100
        vibe = get_heroine_vibe(self._cn)

        # Vibe line
        root.add_widget(Label(
            text=f"Vibe: {get_vibe_display_name(vibe)}",
            font_size="13sp",
            color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=20,
            halign="center", valign="middle",
        ))

        # Progress
        pct_text = "MAX AFFECTION" if maxed else f"Affection: {progress}%"
        root.add_widget(Label(
            text=pct_text,
            font_size="14sp",
            color=(0.95, 0.85, 0.25, 1) if maxed else (0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=22,
            halign="center", valign="middle",
        ))

        # Progress bar
        bar = FloatLayout(size_hint=(1, None), height=12)
        with bar.canvas.before:
            Color(0.18, 0.16, 0.24, 1)
            RoundedRectangle(pos=bar.pos, size=bar.size, radius=[6, 6, 6, 6])
        bar.bind(
            pos=lambda i, v: self._redraw_bar(i, progress),
            size=lambda i, v: self._redraw_bar(i, progress),
        )
        root.add_widget(bar)
        self._bar_widget = bar

        # Rewards track
        root.add_widget(Label(
            text="Rewards",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="13sp",
            color=(0.75, 0.70, 0.80, 1),
            size_hint=(1, None), height=20,
            halign="center", valign="middle",
        ))

        rewards_box = BoxLayout(orientation="horizontal", size_hint=(1, None), height=52, spacing=6)
        for threshold in AFFECTION_THRESHOLDS:
            tp = threshold["pct"]
            reached = progress >= tp
            is_claimed = tp in claimed

            reward_cell = BoxLayout(orientation="vertical", size_hint=(0.33, 1), spacing=2)
            background_color = self._reward_color(reached, is_claimed)
            reward_cell.bind(
                pos=lambda i, v, c=background_color: _draw_bg(i, c),
                size=lambda i, v, c=background_color: _draw_bg(i, c),
            )

            reward_cell.add_widget(Label(
                text=f"{tp}%",
                font_name=game_assets.font_path("Neuton-Bold.ttf"),
                font_size="11sp",
                color=(0.95, 0.85, 0.25, 1) if reached and not is_claimed else (0.55, 0.50, 0.60, 1),
                size_hint=(1, None), height=16,
                halign="center", valign="middle",
            ))
            reward_cell.add_widget(Label(
                text=threshold["label"],
                font_size="9sp",
                color=(0.85, 0.80, 0.90, 1) if reached else (0.45, 0.42, 0.50, 1),
                size_hint=(1, None), height=26,
                halign="center", valign="middle",
                text_size=(90, None),
            ))
            if is_claimed:
                reward_cell.add_widget(Label(
                    text="[OK] Claimed",
                    font_size="8sp",
                    color=(0.35, 0.75, 0.35, 1),
                    size_hint=(1, None), height=12,
                    halign="center", valign="middle",
                ))
            rewards_box.add_widget(reward_cell)
        root.add_widget(rewards_box)

        # Action buttons
        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=36, spacing=6)

        unclaimed = get_unclaimed_rewards(progress, claimed)
        if unclaimed:
            for t in unclaimed:
                claim_btn = Button(
                    text=f"Claim {t['label']}",
                    font_size="13sp",
                    background_normal="",
                    background_color=(0.25, 0.42, 0.62, 0.90),
                    color=(1, 1, 1, 1),
                )
                claim_btn.bind(on_release=lambda _, tp=t['pct']: self._do_claim(tp))
                btn_row.add_widget(claim_btn)
                break

        if not maxed:
            give_btn = Button(
                text="Give Gift",
                font_size="14sp",
                background_normal="",
                background_color=(0.45, 0.30, 0.60, 0.90),
                color=(1, 1, 1, 1),
            )
            give_btn.bind(on_release=self._open_gift_picker)
            btn_row.add_widget(give_btn)
        elif not unclaimed:
            btn_row.add_widget(Label(
                text="MAX AFFECTION",
                font_size="12sp",
                color=(0.95, 0.85, 0.25, 1),
                size_hint=(1, 1),
                halign="center", valign="middle",
            ))

        root.add_widget(btn_row)

    @staticmethod
    def _reward_color(reached, claimed):
        if claimed:
            return (0.15, 0.30, 0.15, 0.85)
        elif reached:
            return (0.25, 0.28, 0.15, 0.85)
        return (0.12, 0.10, 0.18, 0.85)

    def _redraw_bar(self, bar, progress):
        bar.canvas.before.clear()
        with bar.canvas.before:
            Color(0.18, 0.16, 0.24, 1)
            RoundedRectangle(pos=bar.pos, size=bar.size, radius=[6, 6, 6, 6])
            if progress > 0:
                fill_w = bar.width * (progress / 100.0)
                if fill_w > 0:
                    Color(0.45, 0.35, 0.65, 0.85)
                    RoundedRectangle(pos=bar.pos, size=(fill_w, bar.height), radius=[6, 6, 6, 6])

    def _do_claim(self, threshold_pct):
        success = claim_affection_reward(self._cn, threshold_pct)
        if success:
            self._build_content(self.children[0])
            if self._on_refresh:
                self._on_refresh()

    def _open_gift_picker(self, *_):
        inventory = load_inventory()
        gifts = {}
        for item_id, qty in inventory.items():
            if qty > 0 and item_id.startswith("gift_"):
                gifts[item_id] = qty

        if not gifts:
            self._show_message("No Gifts", "You don't have any gifts. Win tournaments to earn them!")
            return

        content = BoxLayout(orientation="vertical", padding=14, spacing=6)
        content.add_widget(Label(
            text=f"Pick a gift for {self._name}",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="16sp",
            color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=28,
            halign="center", valign="middle",
        ))

        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False, bar_width=6)
        scroll_content = BoxLayout(orientation="vertical", size_hint_y=None, spacing=4, padding=[2, 0])
        scroll_content.bind(minimum_height=scroll_content.setter("height"))

        for item_id, qty in sorted(gifts.items()):
            gift = get_gift_or_fallback(item_id)
            if not gift:
                continue
            pct = calculate_affection(item_id, self._cn)
            vibe_match = is_vibe_match(item_id, self._cn)
            vibe_str = " (VIBE MATCH 2x!)" if vibe_match else ""

            btn = Button(
                text=f"{gift['name']} (T{gift['tier']})  -  +{pct}%{vibe_str}   [x{qty}]",
                font_size="14sp",
                size_hint=(1, None), height=40,
                background_normal="",
                background_color=(0.25, 0.22, 0.35, 0.88),
                color=(0.35, 0.85, 0.35, 1) if vibe_match else (0.85, 0.80, 0.90, 1),
                halign="left", valign="middle",
            )
            btn.bind(on_release=lambda _, iid=item_id, p=pct, q=qty: self._do_gift_from_detail(iid, p))
            scroll_content.add_widget(btn)

        scroll.add_widget(scroll_content)
        content.add_widget(scroll)

        cancel = Button(
            text="Cancel",
            font_size="15sp",
            size_hint=(1, None), height=38,
            background_normal="",
            background_color=(0.35, 0.30, 0.38, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )
        content.add_widget(cancel)

        popup = Popup(
            title="", content=content, size_hint=(0.55, 0.50),
            background_color=(0.08, 0.06, 0.16, 0.97), auto_dismiss=False,
        )
        cancel.bind(on_release=popup.dismiss)
        self._gift_picker_popup = popup
        popup.open()

    def _do_gift_from_detail(self, item_id, pct):
        if hasattr(self, '_gift_picker_popup') and self._gift_picker_popup:
            self._gift_picker_popup.dismiss()
            self._gift_picker_popup = None
        _, success = remove_inventory_item(item_id, 1)
        if not success:
            return
        new_progress = add_heroine_affection(self._cn, pct)
        self._build_content(self.children[0])

        gift = get_gift_or_fallback(item_id)
        self._show_message(
            "Gift Given!",
            f"+{pct}% affection for {self._name}\nNew total: {new_progress}%"
        )
        if self._on_refresh:
            self._on_refresh()

    def _show_message(self, title, message):
        content = BoxLayout(orientation="vertical", padding=14, spacing=8)
        content.add_widget(Label(text=message, halign="center"))
        btn = Button(text="OK", size_hint=(1, None), height=36)
        popup = Popup(title=title, content=content, size_hint=(0.4, 0.22))
        btn.bind(on_release=popup.dismiss)
        content.add_widget(btn)
        popup.open()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_dismiss(self):
        """Clean up holo clock when popup closes."""
        self._cleanup_holo()
        return super().on_dismiss()
