import os
import xml.etree.ElementTree as ET
from kivy.clock import Clock
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.graphics import Color, Rectangle
from game.ui.menu_button import BackMenuButton
from unlockables_data import get_equipped_cardback_path
from game.ui.layouts.card_collection_layout import CARD_COLLECTION_LAYOUT
from card_economy import get_holo_tickets
from HoloCardWidget import get_holo_config, HoloCardWidget
from game.ui.screens.heroine_gifting_popup import HeroineDetailPopup
import game_assets


# Map each card rarity → text colour RGBA (colour on dark bg = near-black for vivid, white for grey)
RARITY_TEXT = {
    'S+': (0.05, 0.05, 0.05, 1.0),
    'S':  (0.05, 0.05, 0.05, 1.0),
    'A':  (0.05, 0.05, 0.05, 1.0),
    'B':  (0.05, 0.05, 0.05, 1.0),
    'C':  (0.95, 0.95, 0.95, 1.0),
}
DEFAULT_TEXT = (0.95, 0.95, 0.95, 1.0)

def _rarity_pair(rarity: str):
    return RARITY_TEXT.get(rarity, DEFAULT_TEXT)


class CardCollectionScreen(Screen):

    FILTER_TYPES     = ['All', 'Heroine', 'Item', 'Action', 'Event', 'Charm']
    FILTER_RARITIES  = ['All', 'S+', 'S', 'A', 'B', 'C']
    FILTER_OWNERSHIP = ['All', 'Owned', 'Missing']

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.all_cards           = []
        self.collection_counts   = {}
        self.current_type_filter      = 'All'
        self.current_rarity_filter    = 'All'
        self.current_ownership_filter = 'All'

        cfg = CARD_COLLECTION_LAYOUT

        self.active_holos = []
        self._holo_master_clock = None

        root = FloatLayout()

        # Background
        bg = cfg['background']
        root.add_widget(Image(source=bg['source'], pos_hint=bg['pos_hint'],
                              size_hint=bg['size_hint'],
                              allow_stretch=bg['allow_stretch'], keep_ratio=bg['keep_ratio']))

        # Title
        tc = cfg['title']
        self.title_label = Label(
            text=tc['text'], font_size=tc['font_size'],
            font_name=tc['font_name'],
            color=tc['color'],
            pos_hint=cfg['title_area']['pos_hint'],
            size_hint=cfg['title_area']['size_hint'],
            halign='center', valign='middle')
        root.add_widget(self.title_label)

        # Summary
        sc = cfg['summary']
        self.summary_label = Label(
            text='Loading...', font_size=sc['font_size'],
            color=sc['color'],
            pos_hint=cfg['summary_area']['pos_hint'],
            size_hint=cfg['summary_area']['size_hint'],
            halign='center', valign='middle')
        root.add_widget(self.summary_label)

        # Filter bar
        fc = cfg['filter_area']
        fb = cfg['filter_button']
        filter_bar = BoxLayout(orientation='horizontal', pos_hint=fc['pos_hint'],
                               size_hint=fc['size_hint'], spacing=6)

        for label_text, callback in [
            ('Type: All',    self._cycle_type_filter),
            ('Rarity: All',  self._cycle_rarity_filter),
            ('Owned: All',   self._cycle_ownership_filter)]:
            btn = Button(text=label_text, font_size=fb['font_size'],
                         size_hint=fb['size_hint'],
                         background_normal='', background_color=fb['bg_color'],
                         color=fb['text_color'])
            btn.bind(on_release=callback)
            filter_bar.add_widget(btn)

        self.type_dropdown        = filter_bar.children[2]
        self.rarity_dropdown     = filter_bar.children[1]
        self.ownership_dropdown  = filter_bar.children[0]
        root.add_widget(filter_bar)

        # Scrollable card grid
        gc = cfg['grid_area']
        gsc = cfg['scroll_view']
        gg = cfg['grid']
        self.scroll_view = ScrollView(
            pos_hint=gc['pos_hint'], size_hint=gc['size_hint'],
            bar_width=gsc['bar_width'],
            scroll_type=gsc['scroll_type'],
            do_scroll_x=gsc['do_scroll_x'],
            do_scroll_y=gsc['do_scroll_y'])
        self.card_grid = GridLayout(
            cols=gg['cols'],
            spacing=gg['spacing'],
            padding=gg['padding'],
            size_hint_y=None)
        self.card_grid.bind(minimum_height=self.card_grid.setter('height'))
        self.scroll_view.add_widget(self.card_grid)
        root.add_widget(self.scroll_view)

        # Back button
        bc = cfg['back_button_area']
        back_btn = BackMenuButton(text='Back', pos_hint=bc['pos_hint'], size_hint=bc['size_hint'])
        back_btn.bind(on_release=self.go_back)
        root.add_widget(back_btn)

        self.add_widget(root)

    def _cycle_type_filter(self, _):
        idx = (self.FILTER_TYPES.index(self.current_type_filter) + 1) % len(self.FILTER_TYPES)
        self.current_type_filter = self.FILTER_TYPES[idx]
        self.type_dropdown.text = f'Type: {self.current_type_filter}'
        self._refresh_grid()

    def _cycle_rarity_filter(self, _):
        idx = (self.FILTER_RARITIES.index(self.current_rarity_filter) + 1) % len(self.FILTER_RARITIES)
        self.current_rarity_filter = self.FILTER_RARITIES[idx]
        self.rarity_dropdown.text = f'Rarity: {self.current_rarity_filter}'
        self._refresh_grid()

    def _cycle_ownership_filter(self, _):
        idx = (self.FILTER_OWNERSHIP.index(self.current_ownership_filter) + 1) % len(self.FILTER_OWNERSHIP)
        self.current_ownership_filter = self.FILTER_OWNERSHIP[idx]
        self.ownership_dropdown.text = f'Owned: {self.current_ownership_filter}'
        self._refresh_grid()

    def on_enter(self, *args):
        self._load_data()
        self._refresh_grid()
        # Start master clock for holo animations (single clock drives all)
        if self._holo_master_clock is None:
            self._holo_master_clock = Clock.schedule_interval(self._tick_holos, 1 / 60.0)

    def on_leave(self, *args):
        """Clean up holos and stop master clock when leaving the screen."""
        self._cleanup_holos()
        if self._holo_master_clock:
            self._holo_master_clock.cancel()
            self._holo_master_clock = None

    def go_back(self, _):
        # on_leave handles cleanup + clock cancel automatically
        self.manager.current = 'progress_unlockables'

    def _go_holo_maker(self, card_number: int):
        """Navigate to the Holo Maker, asking it to pre-select the given card."""
        screen = self.manager.get_screen('holo_maker')
        screen.pre_select_card(card_number)
        self.manager.current = 'holo_maker'

    def _open_heroine_detail(self, card_number: int, name: str, owned_count: int = 0):
        """Open the card detail popup. Passes owned count for display."""
        popup = HeroineDetailPopup(
            card_number=card_number,
            heroine_name=name,
            owned_count=owned_count,
            on_refresh=self._on_heroine_affection_changed,
            go_holo_cb=self._go_holo_maker,
        )
        popup.open()

    def _on_heroine_affection_changed(self):
        """Called when affection data changes (e.g. reward claimed). Reload and refresh."""
        from card_economy import load_heroine_affection
        self._heroine_affection = load_heroine_affection()
        self._refresh_grid()

    def _resolve_image(self, card: dict) -> str:
        picture = card.get('picture', '')
        if picture:
            path = game_assets.card_art_path(picture)
            # Check for full art toggle (heroines only)
            cn = card.get('card_number', 0)
            if 1 <= cn <= 35:
                from game.ui.collection_helper import resolve_card_art_path
                path = resolve_card_art_path(cn, path)
            if os.path.exists(path):
                return path
        return get_equipped_cardback_path()

    def _load_data(self):
        self.all_cards = []
        self.collection_counts = {}
        self.holo_configs = {}  # card_number -> holo config dict or None

        try:
            root = ET.fromstring(game_assets.card_db_bytes())
            for card in root.findall('card'):
                try:
                    cnum = int((card.findtext('card_number', '0') or '0').strip())
                except ValueError:
                    cnum = 0
                self.all_cards.append({
                    'card_number': cnum,
                    'name':      (card.findtext('name', 'Unknown') or 'Unknown').strip(),
                    'card_type': ((card.findtext('card_type', '') or '').upper()).strip(),
                    'rarity':    ((card.findtext('rarity', 'C') or 'C').upper()).strip(),
                    'picture':   (card.findtext('picture', '') or '').strip(),
                })
        except Exception as e:
            print(f'[CardCollection] Failed to load card DB: {e}')

        try:
            data = game_assets.read_collection_xml()
            if data is not None:
                root = ET.fromstring(data)
                for node in root.findall('card'):
                    try:
                        num = int((node.get('card_number', '0') or '0').strip())
                        qty = int((node.get('quantity', '0') or '0').strip())
                        self.collection_counts[num] = qty
                        # Load holo config (omit collection_path; fallback handles it)
                        cfg = get_holo_config(num)
                        if cfg:
                            self.holo_configs[num] = cfg
                    except ValueError:
                        pass
        except Exception as e:
            print(f'[CardCollection] Failed to load collection: {e}')

        # Load heroine affection data (for full art unlock check)
        self._heroine_affection = {}
        try:
            from card_economy import load_heroine_affection
            self._heroine_affection = load_heroine_affection()
        except Exception as e:
            print(f'[CardCollection] Failed to load heroine affection: {e}')

    def _max_for_type(self, card_type: str) -> int:
        return 1 if card_type == 'HEROINE' else 4

    def _refresh_grid(self):
        self._cleanup_holos()
        self.card_grid.clear_widgets()

        type_up = self.current_type_filter.upper() if self.current_type_filter != 'All' else None

        filtered = []
        for card in self.all_cards:
            ctype     = card.get('card_type', '')
            rarity    = card.get('rarity', '')
            owned_cnt = self.collection_counts.get(card['card_number'], 0)
            if type_up and ctype != type_up:
                continue
            if self.current_rarity_filter != 'All' and rarity != self.current_rarity_filter:
                continue
            if self.current_ownership_filter == 'Owned'   and owned_cnt == 0:
                continue
            if self.current_ownership_filter == 'Missing' and owned_cnt > 0:
                continue
            filtered.append(card)

        cfg = CARD_COLLECTION_LAYOUT
        cell_cfg = cfg['cell']
        nr = cfg['no_results']
        if not filtered:
            self.card_grid.add_widget(Label(
                text='No cards match your filters.',
                font_size=nr['font_size'],
                color=nr['color'],
                size_hint_y=None, height=nr['height']))
            return

        img_h = cell_cfg['img_height']
        total_h = img_h
        img_frac = 1.0

        for card in filtered:
            owned   = self.collection_counts.get(card['card_number'], 0)
            max_cp  = self._max_for_type(card.get('card_type', ''))
            img_src = self._resolve_image(card)
            txt_col = _rarity_pair(card.get('rarity', 'C'))

            cell = FloatLayout(size_hint_y=None, height=total_h)

            # Card image
            card_img = Image(
                source=img_src,
                size_hint=(1.0, img_frac),
                pos_hint={'center_x': 0.5, 'y': 0.0},
                allow_stretch=True, keep_ratio=True)
            cell.add_widget(card_img)

            # Holo effect overlay (stacked on top of card image, tracked for master clock)
            holo_cfg = self.holo_configs.get(card['card_number'])
            if holo_cfg and holo_cfg.get('enabled', False):
                holo = HoloCardWidget(
                    card_number=card['card_number'],
                    card_size=(1, 1),  # temp, sized by deferred init
                )
                cell.add_widget(holo)
                # Deferred sizing: retries until card_img texture is loaded & laid out
                self._schedule_holo_init(holo, card_img)
                self.active_holos.append(holo)

            # Count badge
            badge_cfg = cfg['badge']
            count_label = Label(
                text=f'{owned}/{max_cp}',
                font_name=badge_cfg['font_name'],
                font_size=badge_cfg['font_size'],
                color=txt_col,
                halign='center', valign='middle',
                size_hint=(badge_cfg['size_hint_x'], None),
                height=badge_cfg['height'],
                pos_hint={'right': 0.99, 'top': 0.99})
            cell.add_widget(count_label)

            # Clickable overlay: tapping any card opens the detail popup
            click_btn = Button(
                background_normal='',
                background_color=(0, 0, 0, 0),  # fully transparent
                size_hint=(1, 1),
                pos_hint={'x': 0, 'y': 0},
            )
            click_btn.bind(on_release=lambda _, cn=card['card_number'], nm=card['name'], ow=owned:
                           self._open_heroine_detail(cn, nm, ow))
            cell.add_widget(click_btn)

            self.card_grid.add_widget(cell)

        self._update_summary()

    def _cleanup_holos(self):
        """Stop all holo clocks and clear the tracking list."""
        for holo in self.active_holos:
            holo.cleanup()
        self.active_holos.clear()

    def _tick_holos(self, dt: float):
        """Master clock: tick only holos whose cells overlap the visible viewport."""
        sv = self.scroll_view
        if not sv or sv.height <= 0 or not self.active_holos:
            return

        # Visible y-range in content (card_grid) coordinates
        content_h = self.card_grid.height
        viewport_h = sv.height
        scroll_bottom = sv.scroll_y * max(0, content_h - viewport_h)
        scroll_top = scroll_bottom + viewport_h
        # Overscan buffer: tick 1 row above/below viewport for smooth scrolling
        buffer_h = CARD_COLLECTION_LAYOUT['cell']['img_height'] + CARD_COLLECTION_LAYOUT['cell']['name_height']
        scroll_bottom -= buffer_h
        scroll_top += buffer_h

        for holo in self.active_holos:
            cell = holo.parent
            if cell is None:
                continue
            cell_top = cell.y + cell.height
            cell_bottom = cell.y
            if cell_top > scroll_bottom and cell_bottom < scroll_top:
                holo._tick(dt)

    @staticmethod
    def _schedule_holo_init(holo: HoloCardWidget, card_img: Image) -> None:
        """Retry-loop: size holo to card_img's rendered bounds once texture loads.

        Uses Clock.schedule_once with retry instead of binding to norm_image_size
        (binding can miss the update if texture loads before bind is wired).
        Once initialized, a norm_image_size binding keeps the holo sized on resize.
        Default-arg captures holo/card_img at call time to avoid loop-closure bug.
        """
        _MAX_RETRIES = 20  # ~1 second at 50ms intervals

        def _try_init(_holo, _img, dt, retries=0):
            nw, nh = _img.norm_image_size
            if nw > 0 and nh > 0:
                _holo._card_size = (nw, nh)
                _holo.size = (nw, nh)
                _holo.pos = (
                    _img.center_x - nw / 2,
                    _img.center_y - nh / 2,
                )
                _holo.load_and_start(start_clock=False)
                # Now that texture is loaded, bind for future resize updates
                _img.bind(norm_image_size=CardCollectionScreen._make_resize_cb(_holo, _img))
            elif retries < _MAX_RETRIES:
                # Texture not loaded yet — retry next frame
                Clock.schedule_once(
                    lambda dt, h=_holo, ci=_img, r=retries + 1: _try_init(h, ci, dt, r),
                    0.05,
                )
            # else: gave up after max retries (broken/missing image)

        Clock.schedule_once(lambda dt, h=holo, ci=card_img: _try_init(h, ci, dt), 0)

    @staticmethod
    def _make_resize_cb(holo: HoloCardWidget, card_img: Image):
        """Return a norm_image_size callback that keeps holo sized to card_img.

        Used after initial load to handle window resizes.
        """
        def _resize(inst, _):
            nw, nh = card_img.norm_image_size
            if nw > 0 and nh > 0:
                holo._card_size = (nw, nh)
                holo.size = (nw, nh)
                holo.pos = (
                    card_img.center_x - nw / 2,
                    card_img.center_y - nh / 2,
                )
        return _resize

    def _update_summary(self):
        type_counts = {}
        for card in self.all_cards:
            ct = card.get('card_type', 'UNKNOWN')
            if ct not in type_counts:
                type_counts[ct] = {'total': 0, 'owned': 0}
            type_counts[ct]['total'] += 1
            if self.collection_counts.get(card['card_number'], 0) > 0:
                type_counts[ct]['owned'] += 1

        total_all = sum(t['total']  for t in type_counts.values())
        owned_all = sum(t['owned']  for t in type_counts.values())
        pct = (owned_all / total_all * 100) if total_all else 0

        parts = []
        for ct in ['HEROINE', 'ITEM', 'ACTION', 'EVENT', 'CHARM']:
            info = type_counts.get(ct, {'total': 0, 'owned': 0})
            owned = info['owned']
            total = info['total']
            parts.append(f'{ct.capitalize()}s: {owned}/{total}')

        # Holo ticket count
        tickets = get_holo_tickets()
        parts.append(f'Holo Tickets: {tickets}')

        self.summary_label.text = '  |  '.join(parts) + f'  |  Total: {owned_all}/{total_all} ({pct:.0f}%)'