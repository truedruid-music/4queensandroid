# Progress note

Last updated: 2026-12-13. Continue tomorrow.

## Done

- **Phase 0**: fork set up, `tools/sync_engine.py` (±check/--pull/--push) with a
  hash manifest, an AI-vs-AI match ran. Commit `e54cdcd`.
- **Phase 1**: `engine/facade.py` and `engine/headless_modals.py`. A full match
  runs with no Kivy widgets. `engine/fonts/` and the 39 desktop screens are gone
  from the fork. Check: `KIVY_NO_ARGS=1 PYTHONPATH=engine python tests/phase1_no_widgets.py`.
- **Phase 2**: `app/theme.py` (editor palette, mana colours, type and spacing
  scale) and `app/kit/` (Label, Panel, Chip, ListRow, Tile, MeterBar,
  PrimaryButton). `app/kitchen_sink.py` shows them on one screen. Commit `f1dda9d`.
- **Phase 3**: `app/data.py` (decks, collection, currency, opponents with no
  widgets), `app/storage.py` (first-run profile, settings.ini), `app/screens/`
  (base + Home, Play, Settings), `app/main.py` with navigation. Commit `e2d9b44`.

Home, Play and Settings were rendered at 411 x 915 and looked at. Home shows
250 gold, 42 rivals, 8 decks, 94 of 140 cards. Play lists the real decks.
Settings reads and writes volume and sound.

## Not done

- **Phase 4**: match view. `engine/facade.py` has no `actions()`, `play()` or
  `answer()` yet. It needs the pending-decision queue that the sheet UI uses.
  The Start button in Play says so and does nothing else.
- **Phases 5-9**: card art pipeline, `buildozer.spec`, polish, release. An APK
  needs Linux or WSL with Docker, which this Windows machine does not have.

## Gotchas found today

- Kivy's `sp()` returns **-26.25** on this machine, so `font_size` was negative
  and every label drew as a 1 px speck. Use `dp()` for font sizes in `app/`.
- Kivy draws nothing when a Label has no `text_size` at this density. The kit's
  Label sets `text_size` from its width in `on_size`.
- `Window.size` takes physical pixels and reports logical units. Divide by
  `Metrics.density` to get a 412 x 916 dp canvas.
- `Window.screenshot()` crops to the physical size and misses the DPI scale.
  `--shot` exports the screen widget instead.
- A stroked `Line(rounded_rectangle=...)` warps on short, wide boxes. Panels draw
  a border as a slightly larger filled rounded rectangle.
- Do not name a kit widget `ActionButton`: Kivy applies its own `style.kv` rule
  for that class name and crashes.
- Settings volume is stored 0..1, not 0..100.

## Next

1. Add `actions()` / `play()` / `answer()` to `engine/facade.py`, driven by the
   modals' pending prompts.
2. Build the match view: text rows for the hand and field, the timeline in the
   centre, no card art until a card is tapped.
3. Then assets (Phase 5), `buildozer.spec` (Phase 6) and the rest of the plan.
