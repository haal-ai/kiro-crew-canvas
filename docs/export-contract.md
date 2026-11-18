# Canvas API and standalone HTML export

Canvas remains a proof of concept (source feature version 0.2.0). This feature belongs to Canvas, not
Personal AGI. No gateway changes or installed-app edits are required to develop it.

## Existing supported integration

All paths are relative to `/api/apps/canvas`; all require an authenticated user.

- `POST /canvas`: `{name, source, prompt?, canvasType?, sources?}` publishes or
  replaces a full self-contained TSX canvas. Success returns `name`, `path`,
  `savedAt`, `replaced`, `refreshable`, `truncated`, and `note`.
- `GET /canvas/{name}`: returns `name`, `source`, `data` (interaction state),
  `meta` (provenance), and `dataBlock`.
- `POST /canvas/{name}/refresh`: `{dataBlock, prompt?, canvasType?, sources?}`
  replaces only the marked data region; validation failures write nothing.
- `POST /canvas/{name}/meta`: updates provenance only.
- `POST /canvas/{name}/data`: replaces the small interaction-state JSON object.
- `GET /canvases`: lists the available canvases.

Names may include `.canvas.tsx`; only letters, numbers, dots, underscores and
hyphens are accepted. Authoring lint returns 422 with `problems`; do not bypass it.
The loader currently requires ordinary named imports, without `as` aliases.

## New bounded export contract

`GET /canvas/{name}/export?theme=light` downloads `{stem}.html` as
`text/html; charset=utf-8`, with attachment disposition and no-store caching.
Theme is `light` (default) or `dark`; the downloaded page also offers a switch.
The endpoint reads the current stored source and interaction state. It does not
publish, refresh, call an LLM, read original evidence, or change the saved canvas.
Missing names return 404, invalid names/theme 400, invalid source 422, and missing
export tooling 503. Generation has a bounded subprocess timeout.

The HTML embeds compiled JavaScript, React, ReactDOM, the existing Canvas shim,
data, and both palettes. Opening it needs no Crew host, login, network, compiler,
CDN or API. Tabs, search, tables and disclosures written in the canvas remain
React interactions. State changes last for the open page only; reopening starts
from the exported snapshot. Host actions are explicitly unavailable. External
evidence links still require their destination and permissions; source files
are not copied into the export. The page is executable content: share only
trusted canvases and review embedded data before sharing.

## Revisions and ownership

Account-owned managed reports use the explicit `scope: "account"` publication
contract in [managed-publication-contract.md](managed-publication-contract.md).
Their `account~` handles resolve only in the authenticated account's namespace
for list/read/export/state/update routes. Sources and provenance are immutable;
identical publications are idempotent and mismatched pins return 409.

Legacy full-source saves overwrite a name; there is no revision or conditional
write contract. Publish immutable report revisions under distinct deterministic
names (for example `lifecycle-<report-revision>`), and read the returned source
before export. This feature does not delete earlier named canvases or git history.
Do not assume a source hash is a server-side compare-and-swap guard.

Legacy names remain shared across authenticated users on the installation.
Personal AGI must use the account-owned managed contract for private lifecycle
reports. Legacy export retains existing read authorization; managed export uses
the account-aware resolver and never falls back to legacy storage.

## Export tooling

Generation needs Node.js 20+ plus the exact npm dependencies in `package-lock.json`
(`npm ci` in this source checkout). Dependency installation may require network;
generation itself performs no network calls. The generated file needs only a
modern browser with JavaScript enabled. Static HTML hosting must permit inline
scripts; SharePoint may download HTML instead of rendering it.

Registry setup also runs `node scripts/prepare-export.mjs`, copying the required
packages into `export-runtime/` (an ignored generated directory preserved by the
app package safe-copy). Crew intentionally excludes `node_modules/`. The runtime
contains an esbuild binary for the setup machine's platform and must be rebuilt
on a different OS/architecture. No global npm package or background service is used.

Existing installed APIs remain unchanged until the user merges and updates Canvas
through the registry. Source preview is not installation or live gateway verification.
