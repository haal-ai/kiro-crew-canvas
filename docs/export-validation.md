# Standalone export verification

Source verification on 8 November 2026:

- 55 Python tests passed, including existing Canvas regression tests and export
  authentication, attachment headers, source preservation, missing tooling and
  timeout cleanup.
- Managed publication tests cover authenticated ownership, two-account list/read/
  export/state/update isolation, legacy-name alias resistance, immutable source
  and pins, idempotent retries, concurrent conflicting publication, earlier
  revision preservation, exact UTF-8/newline hashing and refusal of owner fields.
  The owner can export while a foreign account receives 404. No DELETE route is
  registered; unsupported delete operations cannot change either namespace.
- The actual Canvas UI passed a separate isolated browser test for exact managed
  deep-link selection, same-app query navigation to another immutable revision,
  disabled mutation controls and a foreign-account 404 with no legacy fallback.
  The receipt is `test-results/managed-navigation-proof.json`.
- 4 Node tests passed: embedded dependencies/component surface, restricted import
  resolution, named aliases, and export from an isolated package without any
  `node_modules` directory.
- Headless Chromium rendered a generic canvas and a read-only historical report.
  Each standalone HTML ran with browser networking disabled and recorded zero
  HTTP requests and zero page errors. Tabs, table filtering/search, evidence
  expansion and both themes were exercised. The generic case also checked
  functional state updates, unavailable-host-action feedback, literal script-tag
  handling and isolation from the containing page.
- The same two sources rendered through the installed Canvas loader in an
  isolated iframe preview. The loader was read without modification; its pinned
  React and esbuild-WASM URL dependencies were fulfilled from local fixtures.
  The generic preview omits the deliberately hostile script-tag test text, which
  is tested against standalone export rather than the historical loader.
- Generated screenshots were visually inspected. Exports, screenshots and the
  machine-readable browser receipt are local ignored `test-results/` files,
  including `render-proof.json`; private report content is not committed.
- `npm audit` reported no vulnerabilities in the pinned dependency set.

The backend route is source-tested, including its actual compiler subprocess.
This is **not** installed-app or live gateway verification. No reinstall, enable
cycle, gateway restart or Crew core edit was performed. The shared-instance read
authorization for legacy canvases and external evidence/offline limits are documented in
[the contract](export-contract.md). Canvas remains a proof of concept.
