---
inclusion: always
---

# Product — kiro-crew-canvas (Canvas app)

> Orientation summary. Authoritative detail lives in `README.md`, `app.json` and
> `skills/canvas-author/SKILL.md`. Written 2026-10-05 from the working tree, which has
> uncommitted changes (see structure.md).

## What it is

A Kiro Crew app. You ask the agent for an analysis ("break down our AWS bill by
service"). The agent writes one self-contained React file (`.canvas.tsx`). The app
compiles it in the browser and shows it as a live, interactive canvas beside the chat.

## Who uses it

- **Kiro Crew users** who want a visual, interactive result instead of a text reply.
- **The agent**, which authors canvases with the `canvas-author` skill.

## Major capability areas

- **Author and save:** the agent saves a canvas through the app API. The backend checks
  that it will render and returns `422` with reasons if not.
- **Render:** the Canvas page compiles the file with `esbuild-wasm` and mounts it in a
  sandboxed iframe. The app ships its own component set (`crew/canvas`).
- **Keep state:** reader interaction state is saved to a `.canvas.data.json` file.
- **Refresh data:** a hidden background job runs the `canvas-refresher` agent. It
  rewrites only the marked data region (`// >>> canvas:data` … `// <<< canvas:data`).
  The layout stays the same.
- **Provenance:** `<name>.canvas.meta.json` keeps the original ask, type and sources.
- **Discuss and change:** each canvas can open its own chat session (`canvas-<stem>`).
- **Share:** a canvas is one plain file; it can be sent, committed, or published with
  the `deploy-web` skill.

## Status

- **v0.1.0 proof of concept** (from `app.json`): needs more work before it can be
  deployed and maintained.
- No Cursor vendor code is included; only component names and token-path shapes follow
  Cursor's published conventions (README "Provenance").
