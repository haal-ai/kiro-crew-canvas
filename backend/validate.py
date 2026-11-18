"""Static validation of an agent-authored .canvas.tsx BEFORE it is stored.

This is a LOADER/RENDERABILITY LINT, not a security control. The runtime
security boundary is elsewhere and is enforced regardless of this file: the
compiled canvas runs inside a sandboxed iframe on an opaque origin, under the
dashboard's Content-Security-Policy, which is what actually confines it (no
eval, no arbitrary script source, a connect-src that does not admit the
canvas's own network calls). These checks do not enforce any of that and must
not be relied on for it -- they are intentionally bypassable with ``?force=1``,
which a security boundary never would be. Their only job is to catch the
mistakes that make a canvas fail to LOAD or RENDER, and to say so at save time.

Why this exists: the canvas runtime is deliberately tiny -- the browser compiles
the file with esbuild-wasm and resolves exactly three module specifiers
(``crew/canvas``, ``react``, ``react/jsx-runtime``) against in-scope objects.
Anything else cannot be resolved at all, and a component name the shim does not
export becomes ``undefined``, which surfaces in the panel as a React
"Element type is invalid" stack instead of saying what is wrong.

So the authoring agent got its feedback from the USER noticing a broken panel.
These checks move that feedback to the save call, where the agent can act on it:
every problem names the offending token and what is allowed instead.

Deliberately static and cheap -- no parser, no transpile. It catches the failure
classes an LLM actually produces (an invented component, an npm import, a
forgotten default export, a network call), not every possible runtime error. A
canvas that passes can still throw at render; that is what the loader's own
error box is for. And a canvas that FAILS a check is still confined by the
sandbox+CSP if stored with ``?force=1`` -- the lint is about whether it works,
not about whether it is safe to run.
"""

from __future__ import annotations

import re
from pathlib import Path

#: Module specifiers the in-browser loader rewrites to in-scope objects. Keep in
#: step with the `code.replace(...)` chain in ui/index.mjs.
ALLOWED_MODULES = ("crew/canvas", "react", "react/jsx-runtime")

#: Markers delimiting the REFRESHABLE data region of a canvas. A canvas that
#: declares every literal it derives from its sources inside this region can be
#: refreshed against newer data without regenerating its layout: the agent emits
#: a replacement region and the server splices it back (see
#: :func:`splice_data_block`). A canvas without the markers still renders, it is
#: simply not refreshable -- which is what `refreshable` reports to the panel.
DATA_BLOCK_OPEN = "// >>> canvas:data"
DATA_BLOCK_CLOSE = "// <<< canvas:data"

#: Fallback shim surface, used only when the live list cannot be parsed out of
#: ui/index.mjs (see :func:`shim_names`). A stale constant here would reject a
#: valid canvas, so the parsed list is always preferred.
_FALLBACK_SHIM_NAMES = (
    "H1", "H2", "H3", "Text", "Code", "Link",
    "Stack", "Row", "Grid", "Spacer", "Divider",
    "Card", "CardHeader", "CardBody",
    "Stat", "Pill", "Callout", "Button", "Table",
    "useCanvasState", "useHostTheme", "useCanvasAction",
)

_IMPORT_FROM = re.compile(r"""import\s+(?P<clause>[^;'"]*?)\s*from\s*['"](?P<mod>[^'"]+)['"]""")
_IMPORT_BARE = re.compile(r"""(?m)^\s*import\s*['"](?P<mod>[^'"]+)['"]""")
_DYNAMIC_IMPORT = re.compile(r"""\bimport\s*\(""")
_DEFAULT_EXPORT = re.compile(r"(?m)^\s*export\s+default\s")
_NAMED_CLAUSE = re.compile(r"\{(?P<names>[^}]*)\}")
_STAR_CLAUSE = re.compile(r"\*\s+as\s+[A-Za-z_$][\w$]*")
_SHIM_ENTRY = re.compile(r"(?m)^\s{4}([A-Za-z_$][\w$]*)\s*:")
_SHIM_SHORTHAND = re.compile(r"(?m)^\s{4}([A-Za-z_$][\w$]*\s*,\s*)+[A-Za-z_$][\w$]*\s*,?\s*$")
_IDENT = re.compile(r"[A-Za-z_$][\w$]*")


def _strip_comments(src: str) -> str:
    """Remove // and /* */ comments so a commented-out import is not flagged."""
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    return re.sub(r"(?m)//[^\n]*$", "", src)


def _strip_strings(src: str) -> str:
    """Blank out string and template literals.

    Only for checks whose token would otherwise match inside prose the canvas
    DISPLAYS -- a table cell reading "fetch(url)" must not be read as a network
    call. Import checks run before this, since they need their quotes.
    """
    src = re.sub(r"`(?:\\.|[^`\\])*`", "``", src, flags=re.S)
    src = re.sub(r"'(?:\\.|[^'\\\n])*'", "''", src)
    return re.sub(r'"(?:\\.|[^"\\\n])*"', '""', src)


def shim_names(ui_index: Path | str | None = None) -> tuple[str, ...]:
    """The names ``crew/canvas`` actually provides, read from the live shim.

    Parsed out of the ``const S = {`` object in ui/index.mjs rather than
    duplicated here, so widening the shim does not silently start rejecting
    canvases that use the new primitive. Falls back to
    :data:`_FALLBACK_SHIM_NAMES` when the parse yields an implausibly short list
    (the file was reshaped), because rejecting valid work is the worse failure.
    """
    path = Path(ui_index) if ui_index else Path(__file__).resolve().parent.parent / "ui" / "index.mjs"
    try:
        text = path.read_text()
    except OSError:
        return _FALLBACK_SHIM_NAMES
    start = text.find("const S = {")
    if start < 0:
        return _FALLBACK_SHIM_NAMES
    end = text.find("\n  }", start)
    block = text[start : end if end > start else len(text)]
    # Two entry shapes: keyed (`H1:(p)=>...`) and the trailing shorthand line
    # (`useCanvasState, useHostTheme, useCanvasAction,`). Missing the second is
    # what made an earlier version of this reject every real canvas.
    names = list(_SHIM_ENTRY.findall(block))
    for line in block.splitlines():
        if _SHIM_SHORTHAND.match(line):
            names.extend(_IDENT.findall(line))
    names = tuple(dict.fromkeys(names))
    return names if len(names) >= 10 else _FALLBACK_SHIM_NAMES


def _imported_names(clause: str) -> list[str]:
    """The names a named-import clause pulls in, ignoring any ``as`` alias."""
    m = _NAMED_CLAUSE.search(clause)
    if not m:
        return []
    out = []
    for part in m.group("names").split(","):
        part = part.strip()
        if not part:
            continue
        head = part.split()[0]  # "Text as T" -> "Text"
        if head != "type":  # `import { type Foo }` is erased by esbuild
            out.append(head)
    return out


def validate_canvas_source(source: str, ui_index: Path | str | None = None) -> list[str]:
    """Problems that would stop *source* rendering, worst first. Empty = OK."""
    problems: list[str] = []
    code = _strip_comments(source)

    if not _DEFAULT_EXPORT.search(code):
        problems.append(
            "No default export. The canvas must `export default` its top-level "
            "React component -- the loader mounts that export and nothing else."
        )

    allowed = set(ALLOWED_MODULES)
    shim = shim_names(ui_index)
    for m in _IMPORT_FROM.finditer(code):
        mod = m.group("mod")
        if mod not in allowed:
            problems.append(
                f"Imports {mod!r}, which the canvas runtime cannot resolve. Only "
                f"{', '.join(repr(a) for a in ALLOWED_MODULES)} are available -- there is no "
                "bundler and no network, so npm packages and relative imports both fail. "
                "Embed the data and draw the visuals with the shim primitives."
            )
            continue
        if mod == "crew/canvas" and not _STAR_CLAUSE.search(m.group("clause")):
            unknown = [n for n in _imported_names(m.group("clause")) if n not in shim]
            if unknown:
                problems.append(
                    f"Imports {', '.join(unknown)} from 'crew/canvas', which the shim does not "
                    f"provide (they would be undefined at render). Available: {' '.join(shim)}. "
                    "Compose anything else from plain elements plus useHostTheme() tokens."
                )

    for m in _IMPORT_BARE.finditer(code):
        problems.append(
            f"Side-effect import of {m.group('mod')!r}. The canvas runtime resolves named "
            "imports only, from " + ", ".join(repr(a) for a in ALLOWED_MODULES) + "."
        )

    if _DYNAMIC_IMPORT.search(code):
        problems.append(
            "Uses a dynamic import(). The compiled canvas runs as an inline script under a CSP "
            "with no blob:/data: script source, so a dynamic import cannot load. Inline the code."
        )

    stringless = _strip_strings(code)
    # Anchored on a preceding operator/keyword, NOT a bare `fetch(`: a canvas may
    # legitimately DISPLAY the text "call fetch(url)" in JSX, and JSX text is not
    # a string literal, so _strip_strings cannot blank it.
    executable_fetch = re.compile(r"(?:await\s+|return\s+|void\s+|[=;{}(,]\s*|^\s*)fetch\s*\(", re.M)
    if executable_fetch.search(stringless) or re.search(r"\bnew\s+XMLHttpRequest\b", stringless):
        problems.append(
            "Makes a network call. The canvas iframe is sandboxed to an opaque origin and the "
            "CSP's connect-src does not admit it, so the request always fails. Embed the data "
            "inline in the file -- that is also what makes the canvas shareable."
        )

    problems.extend(data_block_problems(source))
    return problems


# --------------------------------------------------------------------------- #
# Refreshable data region
#
# The markers are checked on the RAW source, not the comment-stripped copy:
# they ARE comments, so stripping would erase the thing being located.
# --------------------------------------------------------------------------- #

def _marker_lines(source: str) -> tuple[list[int], list[int]]:
    """Line indexes of the open and close markers, in file order."""
    opens, closes = [], []
    for i, line in enumerate(source.splitlines()):
        s = line.strip()
        if s.startswith(DATA_BLOCK_OPEN):
            opens.append(i)
        elif s.startswith(DATA_BLOCK_CLOSE):
            closes.append(i)
    return opens, closes


def data_block_problems(source: str) -> list[str]:
    """Problems with the data markers themselves. Absent markers are fine."""
    opens, closes = _marker_lines(source)
    if not opens and not closes:
        return []
    if len(opens) != 1 or len(closes) != 1:
        return [
            f"Malformed data markers: found {len(opens)} '{DATA_BLOCK_OPEN}' and "
            f"{len(closes)} '{DATA_BLOCK_CLOSE}' lines. Exactly one of each is required, "
            "so a refresh knows unambiguously which region to replace."
        ]
    if closes[0] < opens[0]:
        return [
            f"Data markers are inverted: '{DATA_BLOCK_CLOSE}' appears before "
            f"'{DATA_BLOCK_OPEN}'."
        ]
    return []


def has_data_block(source: str) -> bool:
    """Whether *source* carries exactly one well-formed refreshable region."""
    opens, closes = _marker_lines(source)
    return len(opens) == 1 and len(closes) == 1 and opens[0] < closes[0]


def extract_data_block(source: str) -> str | None:
    """The region BETWEEN the markers, markers excluded. None when absent."""
    if not has_data_block(source):
        return None
    opens, closes = _marker_lines(source)
    lines = source.splitlines()
    return "\n".join(lines[opens[0] + 1 : closes[0]])


def splice_data_block(source: str, new_block: str) -> str:
    """*source* with its data region replaced by *new_block*.

    Raises ValueError when the region cannot be located or *new_block* is not a
    legal payload. The caller must then re-validate the spliced result: a block
    that is individually plausible can still break the file it lands in.
    """
    if not has_data_block(source):
        raise ValueError(
            "This canvas has no refreshable data region. Add "
            f"'{DATA_BLOCK_OPEN}' / '{DATA_BLOCK_CLOSE}' around its data "
            "declarations first, then refresh."
        )
    stray_open, stray_close = _marker_lines(new_block)
    if stray_open or stray_close:
        raise ValueError(
            "The replacement block must not contain the marker lines themselves -- "
            "send only the region between them."
        )
    if re.search(r"(?m)^\s*import\s", new_block) or _DEFAULT_EXPORT.search(new_block):
        raise ValueError(
            "The replacement block must contain data declarations only -- no imports "
            "and no default export. Those live outside the region and are not refreshed."
        )
    opens, closes = _marker_lines(source)
    lines = source.splitlines()
    body = new_block.splitlines()
    out = lines[: opens[0] + 1] + body + lines[closes[0] :]
    tail = "\n" if source.endswith("\n") else ""
    return "\n".join(out) + tail
