# 4QueensAndroid

Android version of 4Queens. This is a fork: it keeps the game rules and the card
data, and gets a new phone-first UI. The desktop game stays in the parent folder.

Plan: `../android-migration-plan.md`.

## Layout

```
engine/     rules, AI, economy, progress, net, data files (copied, synced)
app/        NEW: theme, widget kit, screens, match view
assets/     card art built for the phone
tests/      headless checks
tools/      sync_engine.py (keeps engine/ in step with the desktop repo)
```

## Sync with the desktop repo

`engine/` is a copy. Fix a rule in the desktop repo, then pull it in here.

```bash
python tools/sync_engine.py --check   # report what changed, and where
python tools/sync_engine.py --pull    # take desktop changes into the fork
python tools/sync_engine.py --push    # send a fork fix back to desktop
```

A file changed on both sides is reported, never copied.

## Headless check

Runs one AI-vs-AI match with no game window. Proves the copied rules work.

```bash
KIVY_NO_ARGS=1 PYTHONPATH=engine python -u tests/ai_sim_runner.py \
    --deck-a 200 --deck-b 201 --games 1
```

Three things are needed for now:
- `KIVY_NO_ARGS=1`, or Kivy eats the command-line flags.
- `PYTHONPATH=engine`, so the flat module imports resolve.
- `engine/fonts/`, because the modal helper builds real Kivy labels.

## Status

- Phase 0 (fork setup, sync script, headless match): done.
- Phase 1 (engine front door): not started. The rules still import the desktop
  `Modal_Helper`, which drags Kivy widgets and fonts into a "headless" run.
  `engine/facade.py` and `engine/headless_modals.py` are the next step.
- No Android UI exists yet.

## Device target

Android 10, 2 GB RAM, OpenGL ES 2.0, portrait, `minapi 24`, `targetapi 36`.
