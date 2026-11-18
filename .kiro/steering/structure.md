---
inclusion: always
---

# Structure — kiro-crew-canvas

> Orientation to the real layout. Checked 2026-10-05.
> Branch: `fix/design-critique-a11y` (feature branch). Last commit `fc4f547` (2026-09-29).
> **Uncommitted work:** modified `README.md`, `app.json`, `backend/routes.py`,
> `skills/canvas-author/SKILL.md`, `ui/index.mjs`, two tests (~620 lines added);
> untracked `.kiro/`, `agents/`, `tests/test_refresh_job.py`, `tests/test_theme_contrast.py`.
> Leave this work as it is unless the owner says otherwise.

## Top-level layout

```
kiro-crew-canvas/
├─ app.json            # manifest: permissions, backend hook, UI page, skill, agent
├─ README.md           # install, how it works, refresh, discuss, share, layout
├─ backend/            # routes.py (API + refresh jobs), validate.py (render lint)
├─ ui/                 # index.mjs (Canvas page, renderer, crew/canvas surface), icon.svg
├─ skills/canvas-author/ # SKILL.md: how the agent writes a .canvas.tsx
├─ agents/             # canvas-refresher.json (background data-region refresher)
├─ canvases/           # welcome.canvas.tsx demo
├─ scripts/            # install.sh (skill link + data dir), uninstall.sh
├─ tests/              # pytest suites
└─ .kiro/              # local Kiro settings + a .bak canvas (untracked; not app payload)
```

## Where to look

| Capability | Entry file / function |
|---|---|
| Route table | `backend/routes.py` → `register_routes` |
| Save / list / read a canvas | `backend/routes.py` → `save_canvas`, `list_canvases`, `read_canvas` |
| Render check before save | `backend/validate.py` |
| Data-region refresh (direct) | `backend/routes.py` → `refresh_canvas`, `_apply_refresh` |
| Background refresh job | `backend/routes.py` → `start_refresh_job`, `get_refresh_job`, `_finalize_job` |
| Provenance / sources | `backend/routes.py` → `update_meta`, `_read_meta` |
| Interaction state sidecar | `backend/routes.py` → `save_canvas_data` |
| Page UI + component surface | `ui/index.mjs` (`const S = {...}` is `crew/canvas`) |
| Authoring rules for the agent | `skills/canvas-author/SKILL.md` |
| Refresher agent | `agents/canvas-refresher.json` |

## Conventions

- One canvas = one self-contained `.canvas.tsx`; all data inline, in the data region.
- Canvas names must match `^[a-zA-Z0-9][a-zA-Z0-9._-]*$` (`_SAFE_NAME`).
- Writes go through `_atomic_write`; a failed refresh writes nothing.
