# Project Organization

Use this guide to keep future additions consistent as ClickForMe grows.

## Core Source Layout

- `src/clickforme/models.py`: shared data models
- `src/clickforme/recorder.py`: input capture and recording flow
- `src/clickforme/player.py`: playback and timing behavior
- `src/clickforme/serializer.py`: file format and persistence logic
- `src/clickforme/screen_utils.py`: monitor and coordinate helpers
- `src/clickforme/ui.py`: Tkinter view, UI orchestration, and translation catalog
- `src/clickforme/main.py`: package entry point

## Where New Work Should Go

- Add new user-facing features to the smallest relevant module first, then wire them into `ui.py`
- Put reusable logic in `src/clickforme/` instead of expanding `app.py`
- Keep `app.py` as a thin launcher
- Put regression tests in `tests/`
- Put planning, QA, and contributor docs in `docs/`
- Keep media assets in `logos/` or a future dedicated `assets/` folder

## Preferred Growth Pattern

1. Add or update a focused module
2. Add or update documentation in `docs/`
3. Add or update smoke checks or tests
4. Wire the feature into the UI
5. Verify before release

## Localization Rule

- If a feature adds new visible text, update the translation catalog in the same change
- Keep placeholder names unchanged across languages
- Run the translation completeness check before committing
