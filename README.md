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
KIVY_NO_ARGS=1 PYTHONPATH=. python app/main.py --shot home    # or play, settings
```

The screens themselves are at `app/screens/`. Three things to know:

- Font sizes use `dp()`, never `sp()`. Kivy's `sp()` returns a negative value on
  this Windows box, and a negative font size draws nothing at all.
- `Window.size` takes physical pixels and reports logical units back. The app
  divides by the density so the canvas is exactly 412 x 916 dp.
- `Window.screenshot()` crops to the physical size and misses the DPI scale.
  The shot mode exports the screen widget instead.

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
KIVY_NO_ARGS=1 PYTHONPATH=engine python -u tests/ai_sim_runner.py \
    --deck-a 200 --deck-b 201 --games 1
```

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
  the collection, currency and opponents with no widgets. Play selects a deck and
  an opponent; Start says the match view is next because it is.
- Phase 4 (match view): not started. `engine/facade.py` has no `actions()` /
  `play()` / `answer()` yet, and the match view needs them.
- Phases 5-9 (assets, buildozer spec, polish, release): not started.

## Device target

Android 10, 2 GB RAM, OpenGL ES 2.0, portrait, `minapi 24`, `targetapi 36`.
