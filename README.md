# 4QueensAndroid

Android version of 4Queens. This is a fork: it keeps the game rules and the card
data, and gets a new phone-first UI. The desktop game stays in the parent folder.

Plan: `../android-migration-plan.md`.

## Layout

```
engine/     rules, AI, economy, progress, net, data files (copied, synced)
app/        NEW: theme, widget kit, data layer, screens, match view
assets/     card art built for the phone
tests/      headless checks
tools/      sync_engine.py (keeps engine/ in step with the desktop repo)
```

## Run it on a desktop

```bash
PYTHONPATH=. python app/main.py
```

Screenshot one screen (writes `app/_shot.png`, 412 x 916):

```bash
KIVY_NO_ARGS=1 PYTHONPATH=. python app/main.py --shot home
# or: play, settings, match, sheet, after, result
```

The match shots deal a real match first, so they take about five seconds.

The screens are at `app/screens/`; the match view is `app/match/view.py`.
Things to know:

- Font sizes use `dp()`, never `sp()`. Kivy's `sp()` returns a negative value on
  this Windows box, and a negative font size draws nothing at all.
- The window is set to 412 x 916 in `buildozer`-style dp units, so Kivy renders
  it at 721 x 1603 px on this 1.75 density desktop. The screenshot is that size.
- `Window.screenshot()` crops to the physical size and misses the DPI scale.
  The shot mode exports the screen widget instead.
- The Android loading screen is the presplash (`assets/presplash.jpg`, the
  Classical Sages logo on `#12100f`), and the launcher icon is
  `assets/icon.png` (the 4Q mark at 512 x 512). `tools/build_assets.py` builds
  both; `buildozer.spec` points at them.
- A deck must be dealt before the match screen has anything to show. `Play` does
  this; the shot mode does it too.

## Build the APK

The Kivy packer (`python-for-android`) runs on Linux or macOS only. This repo
builds on a free GitHub runner instead, so nothing has to be installed here.

1. Make an empty **private** repo on GitHub for this fork.
2. Add it and push:

```bash
git remote add origin https://github.com/<you>/4QueensAndroid.git
git branch -M main
git push -u origin main
```

3. Open the repo's **Actions** tab, pick **Build APK**, then **Run workflow**.
4. When the run ends, download `4queens-debug-apk` from the run page.
5. Copy the `.apk` to the phone and install it (allow installs from your
   browser or file manager when Android asks).

The build signs every APK with the same key, `tools/debug.keystore` (the CI job
copies it to `$HOME/.android/debug.keystore`) and the job fails if the APK comes
out signed by another key. So a new APK installs over the old one. An APK built
before that key existed has a different key: Android then says "App not installed
as package conflicts with an existing package". Remove the old app completely
(also from a dual-app or work-profile space), reboot the phone, then install.

The first run downloads the Android SDK and NDK, so it takes 40-60 minutes.
Later runs reuse the cache and take a few minutes. The workflow file is
`.github/workflows/android.yml`.

The build works. Run 49176459658 (commit `21d762e`) made
`queens4-0.1.0-arm64-v8a_armeabi-v7a-debug.apk`: 46 MB, both ARM ABIs, package
`org.queens.queens4`, rule questions and the card art inside.

Two things the build taught us, both already fixed in the spec:

- `p4a.branch` must sit in `[app]`, or the newest packer builds Python 3.14 and
  Kivy 2.3.0 will not compile.
- A package part must not start with a digit: `org.4queens` fails at the Gradle
  resource step, so the domain is `org.queens`.

If the build stops on the SDK version, lower `android.api` in `buildozer.spec`
from 36 to 34 and run it again.

## Sync with the desktop repo

`engine/` is a copy. Fix a rule in the desktop repo, then pull it in here.

```bash
python tools/sync_engine.py --check   # report what changed, and where
python tools/sync_engine.py --pull    # take desktop changes into the fork
python tools/sync_engine.py --push    # send a fork fix back to desktop
```

A file changed on both sides is reported, never copied.

## Headless check

Runs one AI-vs-AI match with no game window, and proves no Kivy widget is built.
`KIVY_NO_ARGS=1` is needed, or Kivy eats the command-line flags.

```bash
KIVY_NO_ARGS=1 PYTHONPATH=engine python tests/phase1_no_widgets.py
KIVY_NO_ARGS=1 PYTHONPATH=engine python tests/phase4_interactive.py
```

The phase 4 check plays a whole match through the same calls the buttons make:
`actions()`, `play(card_id)`, `end_phase()`, with the AI answering.

## Status

- Phase 0 (fork setup, sync script, headless match): done.
- Phase 1 (engine front door): done. `engine/facade.py` starts a match and steps
  it; `engine/headless_modals.py` stubs the popup helper, the window, the click
  effects and the sfx. `tests/phase1_no_widgets.py` runs a full match with no
  widgets. The fork no longer carries `engine/fonts/` or the desktop screens.
- Phase 2 (theme + widget kit): done. `app/theme.py` holds the editor palette and
  type scale; `app/kit/` has Label, Panel, Chip, ListRow, Tile, MeterBar and
  PrimaryButton. `app/kitchen_sink.py` shows them together.
- Phase 3 (menus): done for Home, Play and Settings. `app/data.py` reads decks,
  the collection, currency and opponents with no widgets.
- Phase 4 (match view): done. `engine/facade.py` now has `actions()`, `play()`,
  `activate()`, `use_power()` and `end_phase()`; `end_phase()` runs the AI seat
  to the end of its turn. `app/match/view.py` draws the opponent strip, the rule
  feed, the hand and field as text rows, a pulled-up card sheet and the result
  sheet. Play's Start button opens it. `tests/phase4_interactive.py` plays a full
  match through the facade (turn 49, 43 plays, 794 rule lines, AI won).
- Phase 5 (assets): done for card art and fonts. `tools/build_assets.py` writes
  140 card faces at 360 px wide (7.5 MB) into `assets/cards/` and copies the
  three Neuton faces into `assets/fonts/`. The sheet shows art; the board never
  does. Serif titles are registered by `app/fonts.py`.
- Phase 6 (build): `buildozer.spec` and a root `main.py` entry point exist, with
  `minapi 24`, `api 36`, both ARM ABIs and `kivy==2.3.0`. The APK is built on
  GitHub Actions (`.github/workflows/android.yml`); this machine is Windows and
  cannot run buildozer. lxml is not in the build: its C code fails against the
  Python 3.14 the packer now uses. `app/xmlcompat.py` gives the rules the few
  `etree` calls they make on top of the standard `xml.etree.ElementTree`.
  Check: `KIVY_NO_ARGS=1 python tests/phase5_no_lxml.py`.
- Phase 7 (more screens): Cards, Decks, Quests, Store and Heroines exist.
  Drafts and the rest of the plan's v1 list still need screens.
- Phases 8-9 (polish, release): not done.
- The APK: **built**. See *Build the APK* above.

## What a player can do today

Home shows real numbers. Play picks a deck and a rival. Rivals are grouped into
7 zones in order; only the first zone is open at the start. Beat all 6 rivals in
a zone to open the next. A locked zone shows which zone must be cleared first.
The board shows the opponent, a live rule feed, your field and hand. Tap a card
to pull it up, then Play it (or Activate a charm). When the rules ask something
(a colour, some cards, an order), a sheet stops the game until you answer.
End Phase advances and lets
the AI reply. A result sheet offers Rematch, Check out Deck (opens that deck
in the Deck Builder), Match Summary (the full timeline of the match) or Home.
The power chip uses your
deck power when its cost is paid and shows the reason when not; the deck sheet
lists your deck and has the power's cost, text and an ACTIVATE button. When
either seat completes the shared Journey, gold sparks burst around the JOURNEY
chip in the top bar. Turn changes are announced in the Timeline Box only in
large bold serif type: gold `YOUR TURN`, blue `RIVAL'S TURN`, and red
`COUNTER OP`.

Rules that ask a question (pick a mana colour, pick two cards, pick from a card
list) show a sheet, and the game waits for the tap.

Learn to Play, the first row under MORE on Home, is a scrolling page for new
players: the goal, how a turn runs, the turn states and flow (a numbered
diagram from Turn start to Turn end, with the Counter Op branch), the five
card types, the deckbuilding rules, Journeys (the sealed-to-claim flow, the
goals they can ask, every Journey in the game and the prize list), Deck Powers
(how they work, how to use them and the nine player powers), core words and a
keyword glossary.

The Store sells card packs and Silver Keys for gold: a tap arms the row and a
second tap buys. Each offer has a quantity bar (- count +, up to 10 or what the
player can pay for) and the row shows the total price. It also opens Card Backs, where all 58 card backs from
the desktop game are listed (56 for 1000 gold each, the default owned, the
Trivia Scholar quiz reward locked). A tap on an owned back equips it; the
equipped back shows on the deck pile in a match, and updates on the next match
without an app restart. Your unopened packs sit under it: a tap opens one and reveals its 7 cards
one at a time (REVEAL NEXT, or SKIP for the full list of NEW or DUPLICATE
rows). An S or S+ card throws a spark burst. Tap a card to see its face.
Heroines lists the 35 allies with their colour and
affection, and opens their card art. Giving a gift is not wired yet.

The Deck Builder filters cards by type, colour and mana cost (0-6+), and
shows the deck's mana sources from its Items in the STATS sheet. A DECKLIST
chip slides out a live list from the right, grouped by type and mana cost with
each card's colour stripe and symbols. Tap a card in the decklist to select it
and open its details, or use its − and + buttons to add or remove a copy
without closing the drawer. Deck Power icons from
`card_art/flats/pngs/*_FX.png` (built into `assets/powers/` by
`tools/build_assets.py powers`) show in the power picker and power row, in the
match power sheet and deck sheet, and beside the power name in a match.

The Holo Maker previews a pattern on an owned card with PULSE, SCROLL or
RAINBOW, a Speed slider, Min/Max or fixed Opacity sliders from 20% to 90%,
and RGB tint for Rainbow. Settings has a Music row that opens the Music
screen: unlocked songs toggle ON or OFF, and the chosen songs play in the
background. All 7 desktop songs ship in `assets/audio/`; the 4 heroine
rewards (33% affection) show as LOCKED until they are earned.

TRIVIA, under Single Player, opens a hub of the 8 desktop quiz games: Recall
Card Names (5 card-type categories, 300 gold each), Flavor Text Quiz in multiple
choice or typing form, Chain Game, Card Text Quiz, Hangman, Card Art Quiz and
Mana Cost Trivia. Each card shows its reward and whether it is repeatable or
one-time; optional categories and Easy/Medium/Hard (10/20/30 cards) are chips
on the card. The games use the desktop rules, timers and gold rewards; winning
Card Text Quiz unlocks the Trivia Scholar card back, and all 5 recall
categories unlock the Trivia Master icon. Card Art crops show 34–50% of the
phone flat art in `assets/flats/` (640 px, smooth filtered).

## Crafting

Materials drop from completed matches, quests and key spins. The Crafting
screen (Single Player -> CRAFTING) spends them on the 15 gifts, swaps
colours 2-for-1 and dismantles held gifts. Material icons live in
`assets/materials/` at 128 px.

## Device target

Android 10, 2 GB RAM, OpenGL ES 2.0, portrait, `minapi 24`, `targetapi 36`.
