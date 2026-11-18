# KiroCrew Canvas

<!-- kirocrew-install-block -->
> **This is a Kiro Crew app.** It is not a standalone program — it installs into a Kiro Crew instance and is driven from the dashboard/chat.

## Install (Kiro Crew)

```bash
# 1. Clone this repo, then cd into it
git clone <this repo URL> && cd <repo>

# 2. Install the app from the cloned directory
kirocrew app install .

# 3. Enable it
kirocrew app enable canvas

# 4. Trust it (third-party apps are disabled by default)
#    Dashboard: Settings > Security > trust "canvas"
#    OR add "canvas" to agent.apps_trusted in ~/.kiro/crew/config.json
#    (edit config.json from a normal editor, NOT inside Kiro Crew), then restart the gateway.
```

Verify with `kirocrew app list` (should show `canvas`). After enable + trust + gateway restart the app is live.

---

Ask the agent for an analysis and get a **live, interactive React canvas** rendered
beside the chat.

## Self-sufficient

No third-party canvas SDK is installed, downloaded or bundled. The app ships its
own component surface — the `crew/canvas` module, which is the `const S = {...}`
object inside `ui/index.mjs` — and compiles the agent's `.canvas.tsx` in the
browser with `esbuild-wasm`. A bug in any component is fixed in that file and
picked up on a page reload; there is no upstream to wait for.

The only external dependency is a public CDN (esm.sh) serving React and
`esbuild-wasm` **at render time**, because the dashboard's CSP admits only that
origin for connections. Running fully offline would need those vendored locally.

## Provenance

The `crew/canvas` component surface was written for this app. Its component
**names** (`Card`, `Table`, `Stat`, `Row`, `useHostTheme`, `useCanvasState`) and
the shape of its theme-token paths (`text.primary`, `fill.secondary`,
`diff.add`) follow the conventions of Cursor's published canvas type
declarations, so the file format stays familiar. **No vendor code is included**:
the implementations, the palette values and the authoring skill are original —
a line-by-line comparison of this app's skill against Cursor's found zero shared
non-trivial lines, and Cursor's own runtime bundle is never read or shipped.
The module specifier is deliberately `crew/canvas`, carrying no third-party name.

Consequence worth knowing: a `.canvas.tsx` written for Cursor needs its one
import line changed to `crew/canvas` to render here, and vice versa.

## How it works

1. You type a request on the Canvas page ("break down our AWS bill by service"),
   optionally picking a canvas type and naming data sources.
2. The agent loads the `canvas-author` skill, writes ONE self-contained
   `.canvas.tsx` component (imports only `crew/canvas` + `react`, all data
   inline), and saves it via `POST /api/apps/canvas/canvas`, which **validates**
   it and returns `422` with the reasons if it would not render.
3. The Canvas page transpiles that file with esbuild-wasm, resolves the
   `crew/canvas` import to the built-in component surface, and mounts the
   default-exported React component in a sandboxed iframe.
4. Interaction state (`useCanvasState`) is persisted back to a
   `.canvas.data.json` sidecar, so it survives reloads.

## Refreshing a canvas on newer data

A canvas inlines its numbers, which is what makes it shareable and offline — and
also means newer source data cannot flow in by itself. Regenerating the whole
file would work but re-rolls the layout the reader has got used to, so canvases
support a narrower update instead.

An author wraps every literal the sources determine in one region:

```tsx
// >>> canvas:data
const WINDOW = { title: "Activity — last 15 days", from: "2026-09-11", to: "2026-09-26" }
const DAYS = [ /* ... */ ]
// <<< canvas:data
```

The layout then reads those values (`<H1>{WINDOW.title}</H1>`) instead of
repeating them, and anything derivable is computed rather than stored. Pressing
**⟳** on a canvas row starts a **hidden background job**: the backend runs the
app's own restricted agent (`agents/canvas-refresher.json`, via the app SDK's
`ctx.spawn`, so no chat session appears in the sidebar). The agent re-reads the
canvas's recorded sources and writes a replacement region to a staging file;
when it finishes, the server splices it in and re-validates the whole file,
writing nothing on failure. The panel polls the job, so the spinner stays on
until the refresh has really landed (or failed, with the reason), and leaving
the page reconnects to it. The layout, the component and the reader's filters
are untouched. `POST /api/apps/canvas/canvas/<name>/refresh` still accepts a
region directly for callers that already have one.

Two supporting pieces make it work:

- **Provenance.** `<name>.canvas.meta.json` records the original ask, the canvas
  type and the sources, so a refresh needs no restatement. The **✎** button edits
  the sources of a canvas that has none.
- **Honesty about staleness.** Each row shows how old its data is, and a canvas
  without a data region is reported as not refreshable rather than offering a
  button that would be refused. A label typed outside the region would keep
  describing the previous data after a refresh, so the authoring skill treats
  that as a defect.

## Changing a canvas conversationally

A refresh updates the numbers. Changing **what the canvas measures, how it is
grouped, or how it looks** is a conversation, so each canvas can open one of its
own: **💬 Discuss & change** creates a session keyed `canvas-<stem>`, titled
`Canvas: <stem>`, seeded with that canvas's path, recorded sources and the
endpoints that edit it — then routes you into it.

The seed tells the agent to read the canvas, say what it shows and what can
sensibly change, and then **stop and wait**. That restraint is the point: the
session exists so the user steers, and a canvas rewritten before they said what
they wanted is worse than no reply. From there the agent picks the narrower
path — the refresh endpoint for data, a full re-save for layout — keeping the
data region and the provenance intact either way.

One session per canvas, so a conversation about one does not drag another's
context along; pressing the button again returns to the same session.

## Where canvases are visible

- **In the app:** the **Canvas** page in the left sidebar. The left column asks
  the agent and lists saved canvases; the right pane renders the selected one live.
- **On disk:** `~/.kiro/crew/apps/canvas/data/canvases/<name>.canvas.tsx` (plus a
  `.canvas.data.json` sidecar for state). Each canvas is one plain file.

## How to share a canvas

A canvas is **one** `.canvas.tsx` file (plus a `.canvas.data.json` sidecar if it
holds interaction state), which makes it portable — but it is *source*, not a
viewable page: it needs a host that supplies `crew/canvas`, React and a TSX
compiler.

- **Send the file.** Hand someone the `<name>.canvas.tsx`; they drop it in their
  own Canvas app's canvases dir (or save it via the same POST route).
- **Commit it to git.** The file is self-contained, so a repo of canvases works.
- **Render it for people who do not run KiroCrew.** They need a page that
  provides the same module: either another Canvas app, or a static build that
  inlines React + the component surface + the compiled component into one HTML
  file. A recipient with only the `.tsx` and a browser cannot open it.
- **Publish it.** Load the `deploy-web` skill to push a rendered view to a public
  HTTPS URL on your own AWS account, then link that URL from anywhere.

## Install

```bash
kirocrew app install /path/to/kiro-crew-canvas
kirocrew restart
```

Then enable it in the dashboard App Store (external apps need
`agent.apps_allow_third_party=true` or the app added to `agent.apps_trusted`).

## Layout

| Path | Role |
|------|------|
| `app.json` | Manifest (backend hooks + UI page + skill) |
| `ui/index.mjs` | Canvas page: ask column + live esbuild-wasm renderer + shim |
| `backend/routes.py` | Save / list / read canvases + state sidecar |
| `skills/canvas-author/SKILL.md` | Teaches the agent to author `.canvas.tsx` |
| `canvases/welcome.canvas.tsx` | Demo canvas |

# Standalone HTML export (proof of concept)

The selected canvas has an **Export HTML** button. It downloads one interactive
HTML snapshot that opens outside Kiro Crew, including tabs, search, tables,
expandable evidence and a light/dark switch. React, ReactDOM and Canvas components
are embedded; viewing needs no network, login, Crew installation or compiler.
Interaction changes last until the page closes. Host actions are unavailable;
external evidence still needs its original location and access. Review the data
before sharing an executable HTML file. SharePoint may download HTML rather than
render it; this feature does not change hosting policies.

Generating a snapshot needs **Node.js 20+**, npm and this app's pinned packages.
Registry setup prepares them with `npm ci --omit=dev --ignore-scripts`; a local
source checkout needs that command before export. Setup copies only the required
packages and this platform's compiler to `export-runtime/`, because Crew excludes
`node_modules/` from installed packages. This generated runtime is platform-local;
rebuild it on the target OS/architecture instead of transferring it across machines.
Installation may need network;
generation and viewing do not. Missing tooling returns a useful 503 without
affecting ordinary Canvas viewing. No global dependencies or host credentials
are embedded in the file.

The authenticated endpoint is
`GET /api/apps/canvas/canvas/{name}/export?theme=light` (`dark` also supported).
See [the API contract](docs/export-contract.md) for existing publish/read/update
APIs, immutable naming guidance and the existing shared-instance ownership limit.
This source feature does not imply it is installed or live in the gateway.

Private lifecycle reports must use [managed account-owned publication](docs/managed-publication-contract.md).
The authenticated request determines ownership. Managed reports are omitted from
other accounts' lists; their read/export/state/refresh/provenance routes resolve
only in the requesting account. Source and provenance cannot be overwritten.
Identical revision pins and content are idempotent; conflicts return 409. Existing
legacy canvases retain their shared behavior. Returned navigation URLs select the
exact requested canvas and show an unavailable message on an inaccessible report.

For source verification, run `npm ci`, `npm run test:export`, the Python tests,
and `node tests/preview-export.mjs`. The browser preview uses an existing local
Chromium (`CANVAS_BROWSER` overrides its path); it reads the installed loader
without editing it and fulfills its pinned dependencies locally. Set
`CANVAS_LIFECYCLE_SOURCE` to a read-only TSX file to exercise an additional report.
Screenshots, exports and a proof receipt go into ignored `test-results/`.

## Portable source and local configuration

This repository contains the shared application source. Select repository paths,
service endpoints, accounts, and credentials in the installed app or its supported
local configuration. Keep private deployment settings and generated runtime data
outside the published source. Use the normal app manager to update an installation;
preserve its existing data and approved permissions. Do not copy runtime databases,
credentials, local session receipts, or the source repository's Git metadata into a
release snapshot.
