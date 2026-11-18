---
inclusion: always
---

# Technology — kiro-crew-canvas

> Orientation summary; verify facts against `app.json`, `backend/` and `ui/index.mjs`.
> Facts below are **declared** in the files, not tested here. `app.json` has uncommitted
> edits; values are from the working tree.

## Stack

- **App:** `canvas` ("Canvas"), version `0.1.0`, author `Kiro Crew Maintainers`.
- **Backend:** Python, aiohttp handlers. Entry `backend.routes:register_routes`
  (declared under `backend.hooks.routes`). Routes are relative to `/api/apps/canvas`.
- **Validation:** `backend/validate.py` is a render lint, not a security control
  (bypassable with `?force=1`). The real boundary is the sandboxed iframe + dashboard CSP.
- **UI:** one hand-written ES module `ui/index.mjs`, no build step. Page route `/canvas`.
- **Canvas files:** TSX, compiled in the browser by `esbuild-wasm`. Only three imports
  resolve: `crew/canvas`, `react`, `react/jsx-runtime`.

## Key dependencies (declared)

- No `requirements.txt` or `package.json`. The backend uses the gateway's Python.
- React 18.3.1 and `esbuild-wasm` are loaded from the public CDN **esm.sh** at render
  time (seen in `ui/index.mjs`). Fully offline use would need them vendored.

## External services

- esm.sh CDN (render time).
- Optional: the `deploy-web` skill publishes a rendered view to the user's own **AWS** account.
- The `canvas-refresher` agent has `web_fetch`, so a refresh may read web sources.

## Permissions (from `app.json`)

- `network: false`, `storage: true`, `spawn: true`, `mcpTools: []`.
- `api`: `/api/chat*`, `/api/approvals*`, `/api/file-read`, `/api/apps/canvas*`.
- `canvas-refresher` agent tools: `fs_read`, `fs_write`, `grep`, `glob`, `web_fetch`;
  spawn/cron/task tools excluded. Run by the backend via `ctx.spawn` (no visible chat).

## Persistence

- `ctx.data_dir/canvases/` — `<name>.canvas.tsx`, `.canvas.data.json`, `.canvas.meta.json`.
  Installed path: `~/.kiro/crew/apps/canvas/data/canvases/`.
- `ctx.data_dir/refresh-jobs/` — background refresh job records.
- `scripts/install.sh` symlinks the skill to `~/.kiro/crew/skills/canvas-author` and
  creates the data dir. `scripts/uninstall.sh` removes the link; deletes canvases only
  with `PURGE_DATA=1`.

## Tests

- `pytest` suites in `tests/` (hardening, review regressions, refresh job, theme contrast).
  Not run for this document.
