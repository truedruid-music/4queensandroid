"""
new_deck_wizard.py — the New Deck Wizard modal (spec: new-deck-wizard-spec.md).

A thin Kivy view over :class:`deck_wizard_logic.DeckWizard`: the modal renders
whatever step the logic machine is on and forwards button presses straight
back to it. All rules, gates, clamping, and scoring live in the logic module,
which is Kivy-free and headless-tested.

Opened from the MP deckbuilder (and the MP entry points that route through it)
via :func:`open_new_deck_wizard`.
"""

import copy
import os

from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button as KivyButton
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from game.ui.menu_button import SfxButton as Button
from game.ui.deck_power_icon import attach_power_icon
from game.ui.layouts.new_deck_wizard_layout import (
    NEW_DECK_WIZARD_LAYOUT as CFG,
    MANA_COLOR_RGBA,
    MANA_ICON_SOURCES,
    HEROINE_MANA_ICON,
    ITALIC_FONT,
    TAG_CATEGORY_ORDER,
    TAG_CATEGORY_LABELS,
    TAG_CATEGORY_VALUES,
)


def _mix(rgba, other, t):
    """Blend ``rgba`` toward ``other`` by ``t`` (0..1), preserving alpha."""
    return tuple(a + (b - a) * t for a, b in zip(rgba[:3], other[:3])) + (rgba[3],)


def _hex(rgba):
    """``(r, g, b, a)`` floats -> ``#rrggbb`` for Kivy markup."""
    return "#%02x%02x%02x" % tuple(int(max(0.0, min(1.0, c)) * 255) for c in rgba[:3])


def _paint_bg(widget, rgba, radius):
    """Draw a rounded background behind ``widget`` (canvas.before)."""
    with widget.canvas.before:
        Color(*rgba)
        widget._bg_rect = RoundedRectangle(
            pos=widget.pos, size=widget.size, radius=[radius]
        )
    widget.bind(pos=lambda *_a: setattr(widget._bg_rect, "pos", widget.pos),
                size=lambda *_a: setattr(widget._bg_rect, "size", widget.size))
    return widget


class _CardCell(ButtonBehavior, BoxLayout):
    """Clickable card tile: a bold name over an italic tag (sub) line.

    A plain Button renders a single font for all of its text, so tags could not
    be italicised inside the same control. This tile carries two Labels so the
    tag line can use the italic face while the name stays bold.
    """

    def __init__(self, name, sub="", *, name_font, name_size, name_color,
                 sub_font, sub_size, sub_color, bg, radius=8,
                 halign="center", name_height=None, sub_height=None,
                 cost_widget=None, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", (8, 6))
        kwargs.setdefault("spacing", 0)
        super().__init__(**kwargs)
        _paint_bg(self, bg, radius)

        name_lbl = Label(
            text=str(name or ""), font_name=name_font, font_size=name_size,
            color=name_color, halign=halign, valign="middle",
            size_hint_y=1,
        )
        if name_height is not None:
            # Explicit line box so the text can never be clipped by a
            # proportional split of a short tile.
            name_lbl.size_hint_y = None
            name_lbl.height = name_height
        else:
            name_lbl.size_hint_y = 0.6 if sub else 1
        name_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        self.add_widget(name_lbl)

        # Mana cost row (symbol + "x<count>" per colour) sits between the name and
        # the tag line. It has a fixed height, so the name/sub split the rest.
        if cost_widget is not None:
            self.add_widget(cost_widget)

        if sub:
            sub_lbl = Label(
                text=str(sub), font_name=sub_font, font_size=sub_size,
                color=sub_color, halign=halign, valign="middle",
                size_hint_y=1,
            )
            if sub_height is not None:
                sub_lbl.size_hint_y = None
                sub_lbl.height = sub_height
            else:
                sub_lbl.size_hint_y = 0.4
            sub_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", val))
            self.add_widget(sub_lbl)
from collection_deck import CollectionDeck
import card_tags
import deck_power_loader
import deck_wizard_logic as wiz


# ---------------------------------------------------------------------------
# Opening / context creation
# ---------------------------------------------------------------------------

def open_new_deck_wizard(builder):
    """Create the MP deck context and open the wizard over ``builder``.

    Mirrors ``_create_new_deck_from_popup``: allocates ``max(existing, 2000)+1``
    and the default ``Custom Deck {id}`` name. Returns the modal, or None when
    the session is single-player (the wizard is MP-only).
    """
    if getattr(builder, "is_single_player", True):
        return None

    # Dismiss the Choose Deck popup first so modals never stack.
    popup = getattr(builder, "deck_select_popup", None)
    if popup:
        try:
            popup.dismiss()
        except Exception:
            pass
        builder.deck_select_popup = None

    # The Choose Deck popup normally loads the deck list; since we skip it,
    # make sure the ids used for allocation are current.
    load_decks = getattr(builder, "load_decks", None)
    if callable(load_decks):
        try:
            load_decks()
        except Exception as exc:
            print(f"[NewDeckWizard] load_decks failed: {exc}")

    # Allocate against every saved deck id, including decks the list hides
    # (LEGAL_SETS / mode filter) and ids that still hold match history.
    from collection_deck import allocate_deck_id
    next_id = allocate_deck_id(
        d.get("deck_id")
        for d in getattr(builder, "available_decks", [])
        if builder._deck_matches_mode(d)
    )

    deck = CollectionDeck(is_single_player=False)
    deck.card_db_by_set = getattr(builder, "card_db_by_set", None)
    deck.deck_id = next_id
    deck.deck_name = f"Custom Deck {next_id}"
    builder.current_deck = deck
    builder.original_deck = copy.deepcopy(deck)
    builder._current_deck_is_readonly = False

    for refresh in ("_update_deck_display", "_update_deck_info_label",
                    "_update_mana_preview"):
        method = getattr(builder, refresh, None)
        if callable(method):
            try:
                method()
            except Exception as exc:
                print(f"[NewDeckWizard] {refresh} failed: {exc}")

    # Honour the set gate (LEGAL_SETS): a disabled set's cards cannot be
    # picked by the wizard, and its ids are not valid picks.
    from net.card_db_loader import filter_enabled_sets
    by_set = filter_enabled_sets(getattr(builder, "card_db_by_set", None) or {})
    pool = list(by_set.values()) or list(
        (getattr(builder, "card_db_dictionary", None) or {}).values()
    )
    modal = NewDeckWizard(builder, pool, set(by_set.keys()))
    modal.open()
    return modal


# ---------------------------------------------------------------------------
# The modal
# ---------------------------------------------------------------------------

class NewDeckWizard(ModalView):
    """Step-by-step deck builder. Renders ``deck_wizard_logic.DeckWizard``."""

    def __init__(self, builder, card_pool, valid_card_ids=None, **kwargs):
        kwargs.setdefault("size_hint", CFG["shell"]["size_hint"])
        kwargs.setdefault("auto_dismiss", CFG["shell"]["auto_dismiss"])
        kwargs.setdefault("background_color", CFG["shell"]["background_color"])
        kwargs.setdefault("background", "")
        super().__init__(**kwargs)

        self.builder = builder
        self.logic = wiz.DeckWizard(
            card_pool,
            deck=getattr(builder, "current_deck", None),
            is_single_player=False,
            valid_card_ids=valid_card_ids,
        )
        self.logic.set_deck_power(deck_power_loader.default_power_name())

        self._search = ""
        self._pool_grid = None
        self._pool_cards = []
        # Identities of cards chosen for the active step, so they can stay in
        # the pool and render highlighted instead of vanishing.
        self._selected_ids = set()
        self._detail_popup = None

        self._build_shell()
        self._render()

    # ------------------------------------------------------------------
    # Shell
    # ------------------------------------------------------------------

    def _build_shell(self):
        cfg = CFG["shell"]
        root = BoxLayout(
            orientation="horizontal",
            padding=cfg["padding"],
            spacing=cfg["spacing"],
        )
        main = BoxLayout(orientation="vertical", spacing=cfg["spacing"])
        main.add_widget(self._build_header())
        main.add_widget(self._build_stats_strip())
        main.add_widget(self._divider())

        self._scroll = ScrollView(size_hint=(1, 1))
        self._content = BoxLayout(
            orientation="vertical",
            spacing=cfg["content_spacing"],
            size_hint_y=None,
            padding=cfg["content_padding"],
        )
        self._content.bind(minimum_height=self._content.setter("height"))
        self._scroll.add_widget(self._content)
        main.add_widget(self._scroll)

        main.add_widget(self._divider())
        main.add_widget(self._build_footer())

        root.add_widget(main)
        root.add_widget(self._build_sidebar())
        self.add_widget(root)

    # ------------------------------------------------------------------
    # Selections sidebar (right-hand column)
    # ------------------------------------------------------------------

    _SIDEBAR_GROUPS = (
        ("HEROINE", "Heroines"),
        ("ITEM", "Items"),
        ("ACTION", "Actions"),
        ("EVENT", "Events"),
        ("CHARM", "Charms"),
    )

    def _build_sidebar(self):
        cfg = CFG["sidebar"]
        bar = BoxLayout(
            orientation="vertical", size_hint_x=None, width=cfg["width"],
            spacing=cfg["spacing"], padding=cfg["padding"],
        )
        _paint_bg(bar, cfg["bg"], cfg["radius"])
        title = Label(
            text=cfg["title"], font_name=cfg["title_font_name"],
            font_size=cfg["title_font_size"], color=cfg["title_color"],
            size_hint_y=None, height=cfg["title_height"],
            halign="left", valign="middle",
        )
        title.bind(size=title.setter("text_size"))
        bar.add_widget(title)

        self._sidebar_scroll = ScrollView()
        self._sidebar_list = BoxLayout(
            orientation="vertical", size_hint_y=None,
            spacing=cfg["tile_spacing"],
        )
        self._sidebar_list.bind(
            minimum_height=self._sidebar_list.setter("height"))
        self._sidebar_scroll.add_widget(self._sidebar_list)
        bar.add_widget(self._sidebar_scroll)
        return bar

    def _refresh_sidebar(self):
        """Rebuild the right-hand list of everything chosen so far."""
        if getattr(self, "_sidebar_list", None) is None:
            return
        cfg = CFG["sidebar"]
        self._sidebar_list.clear_widgets()
        cards = list(getattr(self.logic.deck, "cards", None) or [])
        if not cards:
            empty = Label(
                text=cfg["empty_text"], font_name=cfg["empty_font_name"],
                font_size=cfg["empty_font_size"], color=cfg["empty_color"],
                size_hint_y=None, halign="center", valign="middle",
            )
            empty.bind(width=lambda inst, w: setattr(inst, "text_size", (w, None)))
            empty.bind(texture_size=lambda inst, ts: setattr(inst, "height", ts[1]))
            self._sidebar_list.add_widget(empty)
            return

        grouped = {}
        for card in cards:
            grouped.setdefault(wiz.card_type_name(card), []).append(card)
        for key, label in self._SIDEBAR_GROUPS:
            bucket = grouped.get(key)
            if not bucket:
                continue
            total = sum(int(getattr(c, "quantity", 1) or 1) for c in bucket)
            self._sidebar_list.add_widget(
                self._sidebar_group(f"{label} ({total})"))
            for card in sorted(bucket, key=wiz.pool_sort_key):
                self._sidebar_list.add_widget(self._sidebar_tile(card))

    def _sidebar_group(self, text):
        cfg = CFG["sidebar"]
        lbl = Label(
            text=text, font_name=cfg["group_font_name"],
            font_size=cfg["group_font_size"], color=cfg["group_color"],
            size_hint_y=None, height=cfg["group_height"],
            halign="left", valign="middle",
        )
        lbl.bind(size=lbl.setter("text_size"))
        return lbl

    def _sidebar_tile(self, card):
        cfg = CFG["sidebar"]
        selected = wiz.card_identity(card) in self._selected_ids
        quantity = int(getattr(card, "quantity", 1) or 1)
        sub = f"x{quantity}" if quantity > 1 else ""
        text_color = cfg["tile_text_selected"] if selected else cfg["tile_text"]
        tile = _CardCell(
            card.name, sub,
            name_font=cfg["tile_font_name"], name_size=cfg["tile_font_size"],
            name_color=text_color,
            sub_font=ITALIC_FONT, sub_size=cfg["tile_sub_font_size"],
            sub_color=text_color if selected else cfg["tile_sub_color"],
            bg=cfg["tile_bg_selected"] if selected else cfg["tile_bg"],
            radius=cfg["tile_radius"], halign="left",
            padding=cfg["tile_padding"],
            # Single-copy tiles have no quantity line, so let the name centre
            # itself in the full tile instead of leaving a gap below it.
            name_height=cfg["tile_name_height"] if sub else None,
            sub_height=cfg["tile_sub_height"],
            cost_widget=self._mana_cost_row(card, selected=selected),
            size_hint_y=None, height=cfg["tile_height"],
        )
        # Sidebar cards are already in the deck, so their detail view offers a
        # way to take a mis-pick back out (e.g. a card the mana cannot support).
        tile.bind(on_release=lambda *_a: self._open_card_detail(card, removable=True))
        return tile

    def _divider(self):
        w = Widget(size_hint_y=None, height=1)
        with w.canvas.before:
            Color(*CFG["shell"]["divider_color"])
            w._rect = Rectangle(pos=w.pos, size=w.size)
        w.bind(pos=lambda *_a: setattr(w._rect, "pos", w.pos),
               size=lambda *_a: setattr(w._rect, "size", w.size))
        return w

    def _rounded_bg(self, widget, rgba, radius):
        """Draw a rounded background behind ``widget`` (canvas.before)."""
        return _paint_bg(widget, rgba, radius)

    def _accent_bar(self):
        cfg = CFG["shell"]
        bar = Widget(size_hint_x=None, width=cfg["accent_width"])
        return self._rounded_bg(bar, cfg["accent_color"], cfg["accent_radius"])

    def _hrule(self):
        """A 1px horizontal rule that fills its slot, vertically centred."""
        holder = Widget(size_hint_x=1)
        with holder.canvas:
            Color(*CFG["shell"]["rule_color"])
            holder._line = Rectangle(pos=holder.pos, size=(holder.width, 1))

        def _sync(*_a):
            holder._line.pos = (holder.x, holder.center_y)
            holder._line.size = (holder.width, 1)

        holder.bind(pos=_sync, size=_sync)
        return holder

    def _build_stats_strip(self):
        """Type counts + mana sources/needs, using the mana symbol PNGs."""
        hcfg = CFG["header"]
        bar = BoxLayout(
            orientation="horizontal", size_hint_y=None,
            height=hcfg["stats_height"], spacing=hcfg["mana_group_spacing"],
        )
        self._stats_label = Label(
            text="", markup=True, size_hint_x=1,
            font_name=hcfg["stats_font_name"],
            font_size=hcfg["stats_font_size"],
            color=hcfg["stats_label_color"],
            halign="left", valign="middle",
        )
        self._stats_label.bind(size=self._stats_label.setter("text_size"))
        bar.add_widget(self._stats_label)

        caption = Label(
            text=hcfg["mana_caption"], size_hint=(None, 1),
            font_name=hcfg["stats_font_name"],
            font_size=hcfg["stats_font_size"],
            color=hcfg["stats_label_color"],
            halign="left", valign="middle",
        )
        caption.bind(texture_size=lambda inst, ts: setattr(inst, "width", ts[0] + 2))
        bar.add_widget(caption)

        self._mana_count_labels = {}
        mana_row = BoxLayout(
            orientation="horizontal", size_hint_x=None,
            spacing=hcfg["mana_group_spacing"],
        )
        mana_row.bind(minimum_width=mana_row.setter("width"))
        for color in wiz.MANA_COLORS:
            cell = BoxLayout(
                orientation="horizontal", size_hint_x=None,
                spacing=hcfg["mana_icon_spacing"],
            )
            cell.bind(minimum_width=cell.setter("width"))
            path = MANA_ICON_SOURCES.get(color)
            if path and os.path.exists(path):
                # Colours whose glyph would vanish on the dark strip ship a
                # pre-composited chip asset (e.g. BlackMana_Chip.png), so the
                # symbol itself stays a plain Image with no in-line backdrop.
                cell.add_widget(Image(
                    source=path, size_hint=(None, 1),
                    width=hcfg["mana_icon_size"],
                    allow_stretch=True, keep_ratio=True,
                ))
            count = Label(
                text="0/0", size_hint=(None, 1),
                width=hcfg["mana_count_width"],
                font_name=hcfg["mana_count_font_name"],
                font_size=hcfg["mana_count_font_size"],
                color=hcfg["mana_count_color"],
                halign="left", valign="middle",
            )
            # NOTE: do not derive the width from texture_size here. The label
            # constrains text_size to its own size, so its texture width equals
            # its width - feeding that back grows it forever (Kivy "too much
            # iteration" layout loop). A fixed-width slot sized for the widest
            # pair (e.g. 13/13) is stable.
            count.bind(size=count.setter("text_size"))
            cell.add_widget(count)
            self._mana_count_labels[color] = count
            mana_row.add_widget(cell)
        bar.add_widget(mana_row)
        return bar

    def _build_header(self):
        cfg = CFG["shell"]
        head = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=cfg["header_height"],
            padding=cfg["header_padding"],
            spacing=12,
        )
        self._step_label = Label(
            text=cfg["title"],
            font_name=cfg["title_font_name"],
            font_size=cfg["title_font_size"],
            color=cfg["title_color"],
            halign="left", valign="middle", size_hint_x=1,
        )
        self._step_label.bind(size=self._step_label.setter("text_size"))
        head.add_widget(self._step_label)
        head.add_widget(self._build_counter_pill())
        return head

    def _build_counter_pill(self):
        shell = CFG["shell"]
        hcfg = CFG["header"]["counter_pill"]
        # BoxLayout bottom-aligns fixed-height children, so wrap the pill in a
        # vertical container with equal top/bottom padding to centre it.
        pad_v = shell["header_padding"][-1] if len(shell["header_padding"]) > 1 else 0
        usable = shell["header_height"] - 2 * pad_v
        vpad = max(0, (usable - hcfg["height"]) // 2)
        wrap = BoxLayout(
            orientation="vertical", size_hint_x=None,
            width=hcfg["min_width"], padding=(0, vpad),
        )
        box = BoxLayout(
            orientation="horizontal",
            size_hint=(None, None),
            width=hcfg["min_width"],
            height=hcfg["height"],
            padding=hcfg["padding"],
        )
        self._rounded_bg(box, hcfg["bg"], hcfg["radius"])
        self._deck_counter = Label(
            text="", font_name=hcfg["font_name"], font_size=hcfg["font_size"],
            color=hcfg["text"], halign="center", valign="middle",
        )
        self._deck_counter.bind(size=self._deck_counter.setter("text_size"))
        box.add_widget(self._deck_counter)
        wrap.add_widget(box)
        return wrap

    def _build_footer(self):
        cfg = CFG["buttons"]
        bar = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=CFG["shell"]["footer_height"],
            spacing=8,
        )
        self._exit_btn = self._footer_button(cfg["exit_text"], cfg["bg_exit"])
        self._exit_btn.bind(on_release=lambda *_a: self._confirm_exit())
        bar.add_widget(self._exit_btn)

        self._return_btn = self._footer_button(cfg["return_text"], cfg["bg"])
        self._return_btn.bind(on_release=lambda *_a: self._return_with_deck())
        bar.add_widget(self._return_btn)

        bar.add_widget(Label(size_hint_x=1))

        self._back_btn = self._footer_button(cfg["back_text"], cfg["bg"],
                                             cfg["nav_width"])
        self._back_btn.bind(on_release=lambda *_a: self._on_back())
        bar.add_widget(self._back_btn)

        self._next_btn = self._footer_button(cfg["next_text"], cfg["bg_next"],
                                             cfg["nav_width"])
        self._next_btn.bind(on_release=lambda *_a: self._on_next())
        bar.add_widget(self._next_btn)
        return bar

    def _footer_button(self, text, bg, width=None):
        cfg = CFG["buttons"]
        return Button(
            text=text,
            font_name=cfg["font_name"],
            font_size=cfg["font_size"],
            background_color=bg,
            color=cfg["text"],
            size_hint_x=None,
            width=width or cfg["width"],
        )

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def _render(self):
        self._content.clear_widgets()
        self._pool_grid = None
        self._search = ""
        self._selected_ids = set()
        phase = self.logic.phase
        if phase == wiz.PHASE_PREPICK:
            self._render_prepick()
        elif phase == wiz.PHASE_HEROINE:
            self._render_heroine()
        elif phase == wiz.PHASE_ITEMS:
            self._render_items()
        elif phase == wiz.PHASE_TAG_ROUND:
            self._render_tag_round()
        elif phase == wiz.PHASE_FINISH:
            self._render_finish()
        self._refresh_header()
        self._refresh_footer()

    def _refresh_header(self):
        logic = self.logic
        step = logic.phase
        if step == wiz.PHASE_PREPICK:
            title = "Step 0 - Choose a colour or archetype"
        elif step == wiz.PHASE_HEROINE:
            title = f"Step {logic.heroine_index + 1} - Heroine #{logic.heroine_index + 1}"
        elif step == wiz.PHASE_ITEMS:
            title = f"Step 5 - Items  [{logic.item_count()}/{wiz.ITEMS_TARGET}]"
        elif step == wiz.PHASE_TAG_ROUND:
            title = (f"Tag Round {logic.tag_round_number()} - "
                     f"{logic.cards_to_go()} cards to go")
        else:
            title = "Finish - name, power & rules"
        self._step_label.text = title
        self._deck_counter.text = f"Deck  {logic.total_cards()}/{wiz.DECK_SIZE_TARGET}"

        hcfg = CFG["header"]
        label_hex = _hex(hcfg["stats_label_color"])
        value_hex = _hex(hcfg["stats_value_color"])
        abbr = {"HEROINE": "H", "ACTION": "A", "EVENT": "E",
                "ITEM": "I", "CHARM": "C"}
        types = logic.type_counts()
        type_line = "  ".join(
            f"{abbr[key]} {types.get(key, 0)}" for key in abbr
        )
        self._stats_label.text = (
            f"[color={label_hex}]Types[/color]  "
            f"[color={value_hex}]{type_line}[/color]"
        )
        # Mana sources/needs render as symbol PNGs + counts, not letters.
        sources = logic.mana_sources()
        needs = logic.color_needs()
        for color, count_label in self._mana_count_labels.items():
            count_label.text = f"{sources.get(color, 0)}/{needs.get(color, 0)}"
        self._refresh_sidebar()

    def _refresh_footer(self):
        logic = self.logic
        self._back_btn.disabled = logic.phase == wiz.PHASE_PREPICK
        self._apply_enabled(self._back_btn)
        self._return_btn.disabled = logic.total_cards() == 0
        self._apply_enabled(self._return_btn)

        on_finish = logic.phase == wiz.PHASE_FINISH
        if on_finish:
            label = CFG["buttons"]["save_text"]
            enabled = logic.save_ready()
        else:
            label = CFG["buttons"]["finish_text"] if logic.next_label == "Finish" \
                else CFG["buttons"]["next_text"]
            enabled = logic.can_advance()
        self._next_btn.text = label
        self._next_btn.disabled = not enabled
        self._apply_enabled(self._next_btn)

    def _apply_enabled(self, button):
        cfg = CFG["buttons"]
        if button.disabled:
            button.background_color = cfg["bg_disabled"]
            button.color = cfg["text_disabled"]
        else:
            button.background_color = cfg["bg_next"] if button is self._next_btn \
                else cfg["bg"]
            button.color = cfg["text"]

    # ------------------------------------------------------------------
    # Shared widgets
    # ------------------------------------------------------------------

    def _section_label(self, text):
        """Accent bar + bold label + trailing hairline rule."""
        cfg = CFG["section_label"]
        row = BoxLayout(
            orientation="horizontal", size_hint_y=None,
            height=cfg["height"], spacing=cfg["gap"],
        )
        row.add_widget(self._accent_bar())
        lbl = Label(
            text=text, font_name=cfg["font_name"], font_size=cfg["font_size"],
            color=cfg["color"], size_hint=(None, 1),
            halign="left", valign="middle",
        )
        # Size the label to its text so the hairline fills the rest of the row.
        lbl.bind(texture_size=lambda inst, ts: setattr(inst, "width", ts[0] + 4))
        row.add_widget(lbl)
        row.add_widget(self._hrule())
        return row

    def _chip(self, text, active, on_toggle, bg_on=None, italic=False):
        cfg = CFG["chips"]
        bg = (bg_on or cfg["bg_on"]) if active else cfg["bg_off"]
        btn = Button(
            text=text,
            font_name=cfg["italic_font_name"] if italic else cfg["font_name"],
            font_size=cfg["font_size"],
            size_hint_y=None, height=cfg["height"],
            background_color=bg,
            color=cfg["text_on"] if active else cfg["text_off"],
        )
        btn.bind(on_release=lambda *_a: on_toggle())
        return btn

    def _mana_chip(self, color, active, on_toggle):
        """A Step 0 colour chip tinted with that mana's own colour."""
        cfg = CFG["chips"]
        base = MANA_COLOR_RGBA.get(color, cfg["bg_on"])
        if active:
            bg = base
            text_color = cfg["mana_text_on"]
        else:
            bg = _mix(base, CFG["shell"]["background_color"],
                      cfg["mana_off_mix"])
            text_color = cfg["mana_text_off"]
        btn = Button(
            text=color, font_name=cfg["font_name"], font_size=cfg["font_size"],
            size_hint_y=None, height=cfg["height"],
            background_color=bg, color=text_color,
        )
        btn.bind(on_release=lambda *_a: on_toggle())
        return btn

    def _mana_cost_row(self, card, selected=False):
        """Centred row of mana symbols for a card tile (or None).

        Costed cards show each colour's symbol followed by ``x`` and its
        printed cost, e.g. White ``x2``, Black ``x1``. Items instead show the
        mana symbols for the colours they *produce* (read from their text), with
        no count since the colour may be a choice. Zero-cost colours are
        skipped, Heroine (girl) mana is included last, and a card with neither a
        cost nor produced mana yields None so no empty row renders.
        """
        cfg = CFG["card_grid"]
        entries = wiz.mana_preview_entries(card)
        if not entries:
            return None

        row = BoxLayout(orientation="horizontal", size_hint=(None, 1),
                        spacing=cfg["cost_spacing"])
        text_color = (cfg["cost_color_selected"] if selected
                      else cfg["cost_color"])
        for color, amount in entries:
            path = (HEROINE_MANA_ICON if color == "Heroine"
                    else MANA_ICON_SOURCES.get(color))
            if path and os.path.exists(path):
                row.add_widget(Image(
                    source=path, size_hint=(None, 1),
                    width=cfg["cost_icon_size"],
                    allow_stretch=True, keep_ratio=True,
                ))
            if amount is None:
                # Produced mana (Items): symbol only, no count.
                continue
            count = Label(
                text=f"x{amount}", size_hint=(None, 1),
                width=cfg["cost_count_width"],
                font_name=cfg["cost_font_name"],
                font_size=cfg["cost_font_size"],
                color=text_color, halign="left", valign="middle",
            )
            # Fixed width + text_size = size (no texture feedback) is the same
            # layout-loop-safe pattern the stats strip uses.
            count.bind(size=count.setter("text_size"))
            row.add_widget(count)
        row.bind(minimum_width=row.setter("width"))

        # BoxLayout cannot centre a child, so pad the row with two spacers.
        holder = BoxLayout(orientation="horizontal", size_hint_y=None,
                           height=cfg["cost_height"])
        holder.add_widget(Widget())
        holder.add_widget(row)
        holder.add_widget(Widget())
        return holder

    def _card_button(self, card, recommended=False, selected=False, width=None,
                     height=None):
        """Card tile: bold name over an italic tag line. Opens the detail popup."""
        cfg = CFG["card_grid"]
        tags = sorted(t for t in (getattr(card, "tags", None) or frozenset()))
        if selected:
            sub = cfg["selected_marker"]
            sub_color = cfg["hint_selected"]
            bg = cfg["bg_selected"]
            name_color = cfg["text_selected"]
        else:
            sub = ", ".join(tags[:cfg["max_tags"]])
            sub_color = cfg["hint_color"]
            bg = cfg["bg_recommended"] if recommended else cfg["bg"]
            name_color = cfg["text_recommended"] if recommended else cfg["text"]
        cell = _CardCell(
            card.name, sub,
            name_font=cfg["font_name"], name_size=cfg["font_size"],
            name_color=name_color,
            sub_font=cfg["italic_font_name"], sub_size=cfg["hint_font_size"],
            sub_color=sub_color, bg=bg, radius=cfg["radius"],
            cost_widget=self._mana_cost_row(card, selected=selected),
            size_hint_y=None, height=height or cfg["button_height"],
        )
        if width is not None:
            cell.size_hint_x = None
            cell.width = width
        cell.bind(on_release=lambda *_a: self._open_card_detail(card))
        return cell

    def _grid(self, widgets, cols=None):
        cfg = CFG["card_grid"]
        grid = GridLayout(
            cols=cols or cfg["cols"], spacing=cfg["spacing"],
            size_hint_y=None, padding=(0, 4),
        )
        grid.bind(minimum_height=grid.setter("height"))
        for widget in widgets:
            grid.add_widget(widget)
        return grid

    def _search_field(self, on_change):
        cfg = CFG["search"]
        field = TextInput(
            text=self._search, hint_text=cfg["hint"],
            multiline=False, size_hint_y=None, height=cfg["height"],
            font_name=cfg["font_name"], font_size=cfg["font_size"],
            background_color=cfg["bg_color"], foreground_color=cfg["text_color"],
            padding=cfg["padding"],
        )
        try:
            field.hint_text_color = cfg["hint_color"]
        except Exception:
            pass
        field.bind(text=on_change)
        return field

    def _recommended_strip(self, cards):
        rcfg = CFG["recommended"]
        strip = BoxLayout(orientation="vertical", size_hint_y=None, spacing=6)
        # Without this the strip has no height of its own and its children
        # overflow onto the widgets below (label/search/grid overlap).
        strip.bind(minimum_height=strip.setter("height"))
        strip.add_widget(self._section_label(rcfg["label"]))
        scroll = ScrollView(size_hint_y=None, height=rcfg["height"])
        row = BoxLayout(orientation="horizontal", spacing=rcfg["spacing"],
                        size_hint=(None, 1))
        row.bind(minimum_width=row.setter("width"))
        # Heroine steps weight the recommendation score against splashing new
        # mana colours (deck_wizard_logic.heroine_score).
        heroine = self.logic.phase == wiz.PHASE_HEROINE
        for card in self.logic.recommendations(
                cards, limit=rcfg["limit"], heroine=heroine):
            row.add_widget(self._card_button(
                card, recommended=True,
                selected=wiz.card_identity(card) in self._selected_ids,
                width=rcfg["card_width"], height=rcfg["card_height"],
            ))
        scroll.add_widget(row)
        strip.add_widget(scroll)
        return strip

    # ------------------------------------------------------------------
    # Step 0 — pre-pick
    # ------------------------------------------------------------------

    def _render_prepick(self):
        self._content.add_widget(self._section_label("Mana Colour"))
        color_chips = [
            self._mana_chip(
                color, color in self.logic.chosen_colors,
                lambda c=color: self._toggle_color(c),
            )
            for color in wiz.MANA_COLORS
        ]
        self._content.add_widget(self._grid(color_chips, cols=6))

        self._content.add_widget(self._section_label("Archetype"))
        arch_chips = [
            self._chip(
                tag, tag in self.logic.chosen_archetypes,
                lambda t=tag: self._toggle_archetype(t), italic=True,
            )
            for tag in card_tags.PLAYSTYLES
        ]
        self._content.add_widget(self._grid(arch_chips, cols=5))

        if self.logic.prepick_is_empty():
            notice = Label(
                text="No heroines match - loosen your picks",
                font_size=CFG["header"]["font_size"],
                color=CFG["header"]["hint_color"], size_hint_y=None, height=28,
            )
            self._content.add_widget(notice)
            clear = self._chip("Clear pre-pick filters", True, self._clear_prepick)
            clear.size_hint_x = None
            clear.width = 260
            self._content.add_widget(clear)

    def _toggle_color(self, color):
        self.logic.set_color(color, color not in self.logic.chosen_colors)
        self._render()

    def _toggle_archetype(self, tag):
        self.logic.set_archetype(tag, tag not in self.logic.chosen_archetypes)
        self._render()

    def _clear_prepick(self):
        self.logic.clear_prepick()
        self._render()

    # ------------------------------------------------------------------
    # Heroines / Items / tag-round pools
    # ------------------------------------------------------------------

    def _add_pool_section(self, cards, recommended=True):
        if recommended and cards:
            self._content.add_widget(self._recommended_strip(cards))
        self._content.add_widget(
            self._search_field(lambda _i, value: self._on_search(value))
        )
        self._pool_cards = list(cards)
        self._pool_grid = self._grid([])
        self._content.add_widget(self._pool_grid)
        self._render_pool()

    def _on_search(self, value):
        self._search = (value or "").lower()
        self._render_pool()

    def _render_pool(self):
        if self._pool_grid is None:
            return
        self._pool_grid.clear_widgets()
        needle = self._search
        shown = 0
        for card in sorted(self._pool_cards, key=wiz.pool_sort_key):
            if needle and needle not in (card.name or "").lower() \
                    and needle not in (getattr(card, "text", "") or "").lower():
                continue
            self._pool_grid.add_widget(self._card_button(
                card,
                selected=wiz.card_identity(card) in self._selected_ids,
            ))
            shown += 1
        if shown == 0:
            self._pool_grid.add_widget(Label(
                text="No cards match", size_hint_y=None, height=40,
            ))

    # ------------------------------------------------------------------
    # Card detail popup
    # ------------------------------------------------------------------

    def _line(self, text, color, height=26):
        hcfg = CFG["header"]
        lbl = Label(
            text=text, font_name=hcfg["stats_font_name"],
            font_size=hcfg["stats_font_size"], color=color,
            size_hint_y=None, height=height,
            halign="left", valign="middle",
        )
        lbl.bind(size=lbl.setter("text_size"))
        return lbl

    def _card_art(self, card):
        """Resolve card art through the builder when possible, else the path."""
        cfg = CFG["card_detail"]
        picture = getattr(card, "picture", None)
        if not picture:
            return None
        path = None
        resolver = getattr(self.builder, "_resolve_card_art_path", None)
        if callable(resolver):
            try:
                path = resolver(picture)
            except Exception:
                path = None
        if not path or not os.path.exists(path):
            if os.path.exists(str(picture)):
                path = str(picture)
            else:
                return None
        return Image(
            source=path, size_hint=(None, None),
            pos_hint={"center_x": 0.5},
            allow_stretch=True, keep_ratio=True,
        )

    def _detail_label(self, text, font_name, font_size, color):
        """A word-wrapping, height-fitting body label for the detail popup."""
        label = Label(
            text=text or "", font_name=font_name, font_size=font_size,
            color=color, size_hint_y=None, halign="left", valign="top",
        )
        label.bind(width=lambda inst, w: setattr(inst, "text_size", (w, None)))
        label.bind(texture_size=lambda inst, ts: setattr(inst, "height", ts[1]))
        return label

    def _card_detail_body(self, card):
        cfg = CFG["card_detail"]
        body = BoxLayout(orientation="vertical", size_hint_y=None,
                         spacing=8, padding=(2, 2))
        body.bind(minimum_height=body.setter("height"))

        set_id = getattr(card, "set_identifier", "") or "SET1"
        rarity = getattr(card, "rarity", None)
        rarity = getattr(rarity, "name", rarity)
        meta = (f"{wiz.card_type_name(card)}    Set {set_id}"
                f"    Card #{getattr(card, 'card_number', '?')}"
                f"    Rarity {rarity}")
        body.add_widget(self._detail_label(
            meta, cfg["meta_font_name"], cfg["meta_font_size"],
            cfg["meta_color"]))

        costs = []
        for color_name, attr in (("White", "white_cost"), ("Black", "black_cost"),
                                 ("Pink", "pink_cost"), ("Green", "green_cost"),
                                 ("Blue", "blue_cost"), ("Yellow", "yellow_cost"),
                                 ("Girl", "girl_cost")):
            amount = int(getattr(card, attr, 0) or 0)
            if amount:
                costs.append(f"{color_name} {amount}")
        body.add_widget(self._detail_label(
            "Cost: " + (", ".join(costs) or "none"),
            cfg["meta_font_name"], cfg["meta_font_size"], cfg["meta_color"]))

        # Detail labels are plain (markup off), so brackets in rules text render
        # verbatim and need no escaping.
        body.add_widget(self._detail_label(
            getattr(card, "text", "") or "(no rules text)",
            cfg["body_font_name"], cfg["body_font_size"], cfg["body_color"]))

        flavor = (getattr(card, "flavor_text", "") or "").strip()
        if flavor:
            body.add_widget(self._detail_label(
                f'"{flavor}"',
                cfg["body_font_name"], cfg["meta_font_size"], cfg["flavor_color"]))

        tags = sorted(t for t in (getattr(card, "tags", None) or frozenset()))
        if tags:
            body.add_widget(self._detail_label(
                "Tags: " + ", ".join(tags),
                cfg["italic_font_name"], cfg["meta_font_size"], cfg["tags_color"]))
        return body

    def _detail_action_button(self, card, popup, removable=False):
        """Primary action for the detail popup, by wizard step (or None)."""
        cfg = CFG["card_detail"]
        phase = self.logic.phase
        if phase == wiz.PHASE_HEROINE:
            current = self.logic.heroines[self.logic.heroine_index]
            is_selected = (current is not None
                           and wiz.card_identity(current) == wiz.card_identity(card))
            # Cards already in the deck (e.g. opened from the sidebar) cannot be
            # picked again - show details only.
            if not is_selected and self.logic.copies_of(card) > 0:
                return None
            btn = Button(
                text=cfg["selected_text"] if is_selected else cfg["select_text"],
                font_name=cfg["button_font_name"],
                font_size=cfg["button_font_size"],
                background_color=(cfg["action_disabled_bg"] if is_selected
                                  else cfg["action_bg"]),
                color=(cfg["action_disabled_text"] if is_selected
                       else cfg["button_text"]),
            )
            btn.disabled = is_selected

            def _pick(*_a):
                popup.dismiss()
                self.logic.pick_heroine(card)
                self._render()

            btn.bind(on_release=_pick)
            return btn
        if phase in (wiz.PHASE_ITEMS, wiz.PHASE_TAG_ROUND):
            # Opened from the sidebar: offer removal instead of adding, so a
            # card that no longer fits (mana, tags, quota) can be replaced.
            if removable and self.logic.copies_of(card) > 0:
                btn = Button(
                    text=cfg["remove_text"],
                    font_name=cfg["button_font_name"],
                    font_size=cfg["button_font_size"],
                    background_color=cfg["remove_bg"], color=cfg["button_text"],
                )

                def _remove(*_a):
                    popup.dismiss()
                    self.logic.remove_card(card, 1)
                    self._render()

                btn.bind(on_release=_remove)
                return btn
            maximum = (self.logic.max_addable_items(card)
                       if phase == wiz.PHASE_ITEMS
                       else self.logic.max_addable(card))
            if maximum <= 0:
                return None
            btn = Button(
                text=cfg["add_text"],
                font_name=cfg["button_font_name"],
                font_size=cfg["button_font_size"],
                background_color=cfg["action_bg"], color=cfg["button_text"],
            )

            def _add(*_a):
                popup.dismiss()
                if phase == wiz.PHASE_ITEMS:
                    self._open_quantity_picker(
                        card, lambda qty: self.logic.add_items_or_advance(card, qty))
                else:
                    self._open_quantity_picker(
                        card, lambda qty: self.logic.add_tag_card(card, qty))

            btn.bind(on_release=_add)
            return btn
        return None

    def _open_card_detail(self, card, removable=False):
        """Full card view: art, stats, rules text, flavour and tags."""
        cfg = CFG["card_detail"]
        popup = Popup(
            title=card.name, title_color=cfg["title_color"],
            background_color=cfg["panel_bg"],
            separator_color=cfg["separator_color"],
            size_hint=cfg["size_hint"],
        )
        root = BoxLayout(orientation="vertical", spacing=12, padding=14)
        art = self._card_art(card)
        if art is not None:
            # BoxLayout ignores pos_hint, so centre the art with side spacers.
            art_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                                height=cfg["art_height"])
            art_row.add_widget(Widget())
            art_row.add_widget(art)
            art_row.add_widget(Widget())
            root.add_widget(art_row)

            def _fit_art(*_a):
                height = int(popup.height * cfg["art_height_frac"]) \
                    if popup.height > 0 else cfg["art_height"]
                height = max(cfg["art_min"], min(height, cfg["art_max"]))
                art_row.height = height
                art.size = (int(height * 9 / 16), height)

            popup.bind(height=_fit_art, width=_fit_art)
            _fit_art()

        scroll = ScrollView()
        scroll.add_widget(self._card_detail_body(card))
        root.add_widget(scroll)

        row = BoxLayout(orientation="horizontal", spacing=10,
                        size_hint_y=None, height=cfg["button_height"])
        action = self._detail_action_button(card, popup, removable=removable)
        if action is not None:
            row.add_widget(action)
        close = Button(
            text=cfg["close_text"],
            font_name=cfg["button_font_name"], font_size=cfg["button_font_size"],
            background_color=cfg["button_bg"], color=cfg["button_text"],
        )
        close.bind(on_release=lambda *_a: popup.dismiss())
        row.add_widget(close)
        root.add_widget(row)

        popup.content = root
        self._detail_popup = popup
        popup.open()

    def _render_heroine(self):
        logic = self.logic
        index = logic.heroine_index
        self._content.add_widget(self._section_label(f"Heroine #{index + 1}"))
        hcfg = CFG["header"]
        cost = logic.heroine_total_cost()
        ok = cost >= wiz.HEROINE_MIN_TOTAL_COST
        self._content.add_widget(Label(
            text=f"Total Heroine Cost [{cost}/{wiz.HEROINE_MIN_TOTAL_COST}]",
            font_name=hcfg["font_name"], font_size=hcfg["font_size"],
            color=hcfg["cost_ok_color"] if ok else hcfg["cost_bad_color"],
            size_hint_y=None, height=28,
        ))

        current = logic.heroines[index]
        if current is not None:
            self._selected_ids = {wiz.card_identity(current)}
            self._content.add_widget(self._line(
                f"Selected: {current.name}", hcfg["cost_ok_color"]))
            self._content.add_widget(self._line(
                "Kept in the list below, highlighted gold.",
                hcfg["stats_label_color"]))

        picked = [h for h in logic.heroines if h is not None]
        if picked:
            names = ", ".join(h.name for h in picked)
            self._content.add_widget(self._line(
                f"Heroines picked: {names}", hcfg["stats_value_color"]))
        else:
            self._content.add_widget(self._line(
                "Tap a card for its details, then press Select.",
                hcfg["stats_label_color"]))

        pool = list(logic.available_heroines())
        if current is not None:
            pool = [current] + pool
        self._add_pool_section(pool)

    def _render_items(self):
        self._content.add_widget(self._section_label(
            f"Items [{self.logic.item_count()}/{wiz.ITEMS_TARGET}]"
        ))
        self._add_pool_section(self.logic.items_pool())

    def _render_tag_round(self):
        counts = self.logic.tag_pool_counts()
        chosen = self.logic.current_tag
        if chosen is None:
            self._content.add_widget(self._section_label("Choose a tag"))
            for category in TAG_CATEGORY_ORDER:
                values = [v for v in TAG_CATEGORY_VALUES[category] if counts.get(v)]
                if not values:
                    continue
                self._content.add_widget(
                    self._section_label(TAG_CATEGORY_LABELS[category])
                )
                chips = [
                    self._chip(
                        f"{tag} ({counts.get(tag, 0)})",
                        tag == chosen,
                        lambda t=tag: self._select_tag(t), italic=True,
                    )
                    for tag in values
                ]
                self._content.add_widget(self._grid(chips, cols=4))
            return

        back = self._chip(f"Tag: {chosen}   (change)", True, self._change_tag,
                          italic=True)
        back.size_hint_x = None
        back.width = 340
        self._content.add_widget(back)
        pool = self.logic.current_tag_pool()
        if not pool:
            self._content.add_widget(Label(
                text="No eligible cards for this tag - pick another",
                size_hint_y=None, height=40,
            ))
            return
        self._add_pool_section(pool)

    def _select_tag(self, tag):
        self.logic.choose_tag(tag)
        self._render()

    def _change_tag(self):
        self.logic.choose_tag(None)
        self._render()

    # ------------------------------------------------------------------
    # Quantity picker
    # ------------------------------------------------------------------

    def _step_max_addable(self, card):
        """Addable quantity for the current step (Items stop at the target)."""
        if self.logic.phase == wiz.PHASE_ITEMS:
            return self.logic.max_addable_items(card)
        return self.logic.max_addable(card)

    def _open_quantity_picker(self, card, on_confirm):
        maximum = self._step_max_addable(card)
        if maximum <= 0:
            return
        cfg = CFG["quantity_popup"]
        popup = Popup(
            title=f"{cfg['title']}: {card.name}",
            title_color=cfg["title_color"],
            background_color=cfg["panel_bg"],
            separator_color=(0.60, 0.55, 0.45, 0.40),
            size_hint=cfg["size_hint"],
        )
        box = BoxLayout(orientation="vertical", spacing=12, padding=16)
        box.add_widget(Label(
            text=f"How many copies?   (max {maximum})",
            font_name=cfg["font_name"], font_size=cfg["font_size"],
            size_hint_y=None, height=32,
        ))
        # Default to 4, or the largest legal value when capped (D17/D18).
        spinner = Spinner(
            text=str(min(4, maximum)),
            values=[str(n) for n in range(1, maximum + 1)],
            font_size=cfg["spinner_font_size"],
            size_hint_y=None, height=cfg["spinner_height"],
        )
        box.add_widget(spinner)
        row = BoxLayout(orientation="horizontal", spacing=10,
                        size_hint_y=None, height=cfg["button_height"])

        def _confirm(*_a):
            popup.dismiss()
            on_confirm(int(spinner.text))
            # Items auto-advance to the tag round once the 16th lands.
            self._render()

        confirm = Button(
            text="Confirm", font_name=cfg["button_font_name"],
            font_size=cfg["button_font_size"],
            background_color=cfg["confirm_bg"], color=cfg["button_text"],
        )
        confirm.bind(on_release=_confirm)
        row.add_widget(confirm)
        cancel = Button(
            text="Cancel", font_name=cfg["button_font_name"],
            font_size=cfg["button_font_size"],
            background_color=cfg["button_bg"], color=cfg["button_text"],
        )
        cancel.bind(on_release=lambda *_a: popup.dismiss())
        row.add_widget(cancel)
        box.add_widget(row)
        popup.content = box
        popup.open()

    # ------------------------------------------------------------------
    # FIN
    # ------------------------------------------------------------------

    def _render_finish(self):
        fcfg = CFG["finish"]
        self._content.add_widget(self._section_label("Deck Name"))
        name_input = TextInput(
            text=self.logic.deck_name or
            (getattr(self.logic.deck, "deck_name", "") or ""),
            multiline=False, size_hint_y=None, height=fcfg["input_height"],
            input_filter=None, padding=(12, 8, 12, 8),
            font_size=fcfg["input_font_size"],
            background_color=fcfg["input_bg"], foreground_color=fcfg["input_text"],
        )
        name_input.bind(text=self._on_name_changed)
        self._content.add_widget(name_input)

        self._content.add_widget(self._section_label("Deck Power"))
        self._content.add_widget(self._power_grid())

        self._content.add_widget(self._section_label("Summary"))
        for line in self._summary_lines():
            lbl = Label(
                text=line, font_name=fcfg["font_name"],
                font_size=fcfg["summary_font_size"], color=fcfg["summary_color"],
                size_hint_y=None, height=fcfg["summary_height"],
                halign="left", valign="middle",
            )
            lbl.bind(size=lbl.setter("text_size"))
            self._content.add_widget(lbl)

        self._content.add_widget(self._section_label("Rules Checklist"))
        for label, passed in self.logic.rules_checklist():
            mark = "[b]PASS[/b]" if passed else "[b]FAIL[/b]"
            color = fcfg["ok_color"] if passed else fcfg["bad_color"]
            bg = fcfg["check_ok_bg"] if passed else fcfg["check_bad_bg"]
            row = BoxLayout(
                orientation="horizontal", size_hint_y=None,
                height=fcfg["check_height"], padding=(12, 0, 12, 0),
            )
            self._rounded_bg(row, bg, 6)
            lbl = Label(
                text=f"{mark} {label}", markup=True,
                font_name=fcfg["font_name"], font_size=fcfg["check_font_size"],
                color=color, halign="left", valign="middle",
            )
            lbl.bind(size=lbl.setter("text_size"))
            row.add_widget(lbl)
            self._content.add_widget(row)

    def _on_name_changed(self, _inst, value):
        self.logic.set_deck_name(value)

    def _power_grid(self):
        fcfg = CFG["finish"]
        grid = GridLayout(
            cols=fcfg["power_cols"], spacing=fcfg["power_spacing"],
            size_hint_y=None,
        )
        grid.bind(minimum_height=grid.setter("height"))
        current = self.logic.deck_power or deck_power_loader.default_power_name()
        for name in deck_power_loader.power_names():
            selected = name == current
            btn = Button(
                text=name, size_hint_y=None, height=fcfg["power_button_height"],
                background_color=CFG["buttons"]["bg_next"] if selected
                else CFG["buttons"]["bg"],
                color=CFG["buttons"]["text"],
            )
            attach_power_icon(btn, name, font_size="14sp")
            btn.bind(on_release=lambda _b, n=name: self._select_power(n))
            grid.add_widget(btn)
        return grid

    def _select_power(self, name):
        self.logic.set_deck_power(name)
        self._render()

    def _summary_lines(self):
        logic = self.logic
        types = logic.type_counts()
        type_line = "   ".join(
            f"{key.title()}: {count}" for key, count in sorted(types.items())
        )
        sources = logic.mana_sources()
        needs = logic.color_needs()
        mana_line = "  ".join(
            f"{color} {sources.get(color, 0)}/{needs.get(color, 0)}"
            for color in wiz.MANA_COLORS
        )
        curve = logic.curve_counts()
        curve_line = "   ".join(
            f"{slot}: {curve.get(slot, 0)}" for slot in ("Early", "Mid", "Late")
        )
        heroines = [
            f"{h.name} ({wiz.printed_cost(h)})"
            for h in logic.heroines if h is not None
        ]
        return [
            f"Types: {type_line or 'none'}",
            f"Mana Src/Need: {mana_line}",
            f"Curve: {curve_line}",
            f"Heroines: {', '.join(heroines) or 'none'}",
        ]

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def _on_next(self):
        if self.logic.phase == wiz.PHASE_FINISH:
            self._save()
            return
        if self.logic.advance():
            self._render()

    def _on_back(self):
        if self.logic.back():
            self._render()

    def _confirm_exit(self):
        popup = Popup(title="Discard this deck?", size_hint=(0.4, 0.3))
        box = BoxLayout(orientation="vertical", spacing=8, padding=10)
        box.add_widget(Label(text="All wizard progress will be lost."))
        row = BoxLayout(orientation="horizontal", spacing=8)
        yes = KivyButton(text="Discard")
        yes.bind(on_release=lambda *_a: (popup.dismiss(), self.dismiss()))
        no = KivyButton(text="Keep editing")
        no.bind(on_release=lambda *_a: popup.dismiss())
        row.add_widget(yes)
        row.add_widget(no)
        box.add_widget(row)
        popup.content = box
        popup.open()

    def _return_with_deck(self):
        """Hand the partial deck to the normal deckbuilder and close."""
        self.dismiss()
        builder = self.builder
        if getattr(builder, "current_deck", None) is not None:
            builder.original_deck = CollectionDeck(is_single_player=False)
        for refresh in ("_update_deck_display", "_update_deck_info_label",
                        "_update_mana_preview"):
            method = getattr(builder, refresh, None)
            if callable(method):
                try:
                    method()
                except Exception as exc:
                    print(f"[NewDeckWizard] {refresh} failed: {exc}")

    def _save(self):
        deck = self.logic.deck
        deck.deck_name = self.logic.deck_name or getattr(deck, "deck_name", None)
        deck.deck_fx = deck_power_loader.resolve_power(self.logic.deck_power)
        result = deck.save_deck()
        if result:
            self.dismiss()
            loader = getattr(self.builder, "load_deck_into_view", None)
            if callable(loader):
                try:
                    loader(deck.deck_id)
                except Exception as exc:
                    print(f"[NewDeckWizard] load_deck_into_view failed: {exc}")
