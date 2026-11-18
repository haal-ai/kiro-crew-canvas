# Managed account-owned publication contract

Integration contract for the Canvas 0.2.0 source PR; not yet installed.

## Capability discovery

Authenticated `GET /api/apps/canvas/bootstrap` returns the existing `canvasDir` and
`appDir` plus `capabilities: {managedPublications: true, standaloneHtmlExport: true}`.
Require `managedPublications === true` before publishing private evidence. An
older installation without that flag must fail closed; do not retry as a legacy
publication. These flags declare API support, not export-tooling readiness;
export can still return 503 if Node/npm runtime dependencies are unavailable.
The host reserves `/api/apps/{name}/config` for generic app settings; it cannot
serve an app backend's bootstrap capabilities. Do not use `/config` here.

## Publish

`POST /api/apps/canvas/canvas` using the authenticated browser SDK:

The publishing app must declare the Canvas API paths in its own SDK API allowlist
(`/api/apps/canvas` and `/api/apps/canvas/*`). Canvas does not add a backend
cross-app import, filesystem handoff, service credential or caller-selected owner.

```json
{
  "scope": "account",
  "name": "account~personal-agi-history-HISTORY_ID-REVISION",
  "source": "EXACT_TSX_UTF8_TEXT",
  "managed": {
    "kind": "personal-agi-history",
    "historyId": "HISTORY_ID",
    "revision": "REVISION",
    "reportDigest": "64_lowercase_hex_sha256_of_immutable_report_revision",
    "sourceDigest": "64_lowercase_hex_sha256_of_exact_source_utf8_bytes"
  },
  "prompt": "Optional provenance",
  "canvasType": "freestyle",
  "sources": []
}
```

`historyId` and `revision` are 1–80 ASCII letters, digits, underscores or hyphens.
The exact name is derived from those fields as shown; `.canvas.tsx` is optional
on input and always present on the returned `name`. The `account~` handle cannot
collide with any valid legacy name (legacy names cannot contain `~`).

Canvas derives the namespace only from `request.get('user')`, using the existing
authenticated identity convention. Do not send owner/account/user fields; they
are rejected. Each account can publish the same handle without seeing another
account's content. `reportDigest` is a caller-pinned revision identifier; Canvas
does not read or import Personal AGI's backend or verify the original report.
Canvas verifies `sourceDigest` against the exact UTF-8 source bytes.

Success is HTTP 200:

```json
{
  "ok": true,
  "name": "account~personal-agi-history-HISTORY_ID-REVISION.canvas.tsx",
  "scope": "account",
  "managed": {"kind":"personal-agi-history","historyId":"HISTORY_ID","revision":"REVISION","reportDigest":"...","sourceDigest":"..."},
  "idempotent": false,
  "immutable": true,
  "refreshable": false,
  "navigationUrl": "/apps/canvas?canvas=account~personal-agi-history-HISTORY_ID-REVISION.canvas.tsx",
  "readUrl": "/api/apps/canvas/canvas/account~personal-agi-history-HISTORY_ID-REVISION.canvas.tsx",
  "exportUrl": "/api/apps/canvas/canvas/account~personal-agi-history-HISTORY_ID-REVISION.canvas.tsx/export"
}
```

Repeating the same source and managed pin returns the same response with
`idempotent:true`; it does not change source or provenance. Reusing a handle with
different source, reportDigest or managed pins returns 409 and writes nothing.
Bad shapes/digests/name return 400; renderability failures return 422 even with
`force=1`. New revisions require new names, preserving earlier sources.

## Read, navigation and export

The returned URLs are relative to the dashboard origin. Use SDK navigation to
`navigationUrl`; Canvas selects the exact requested handle and does not fall back
to another report if it is absent or belongs to another account. `GET readUrl`
returns the usual source/data/meta/dataBlock plus `scope`, `managed`, `immutable`.
`GET exportUrl?theme=light|dark` downloads the Canvas-owned standalone HTML.

`GET /api/apps/canvas/canvases` lists legacy shared canvases plus the requesting
account's managed canvases. No other account's managed names or metadata appear.
All named routes resolve `account~` handles only in the current authenticated
account's namespace and never fall back to the shared directory. Missing/foreign
handles return 404 for read/export/state/refresh/meta. Source replacement,
refresh and metadata updates on an existing managed canvas return 409. The
owner may update interaction state through the existing `/data` route; another
account receives 404. There is currently no Canvas delete route (404); any future
delete route must use the same account-aware resolver. Legacy routes and valid
legacy names retain existing behavior.

This isolates Canvas API access, not arbitrary host filesystem capabilities.
No account identifier, credentials or hidden host APIs enter exported HTML.
