"""Contrast and accessibility checks for the Canvas host theme and chrome.

Design-critique findings A1 (WCAG 1.4.3 / 1.4.11), A2 (Callout info tone) and
A3 (WCAG 2.5.8 icon buttons). The contrast guard in ui/index.mjs is a pure block
between ``// >>> contrast-guard`` and ``// <<< contrast-guard``; these tests run
that exact block in node together with the BUILTIN palettes, so the numbers
checked are the ones the browser computes.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
UI_INDEX = APP_ROOT / "ui" / "index.mjs"
SRC = UI_INDEX.read_text(encoding="utf-8")

# The dashboard's own default theme variables (KiroCrew website/src/index.css),
# i.e. what Auto mode reads on a stock install.
DASH_DARK = {"--bg": "#12141a", "--card": "#181b22", "--bg-elevated": "#1a1d25", "--bg-hover": "#262a35",
             "--text": "#e4e4e7", "--text-strong": "#fafafa", "--muted": "#7f7f88", "--muted-strong": "#52525b",
             "--border-hover": "#52525b", "--info": "#0891b2"}
DASH_LIGHT = {"--bg": "#fafafa", "--card": "#ffffff", "--bg-elevated": "#ffffff", "--bg-hover": "#f0f0f0",
              "--text": "#3f3f46", "--text-strong": "#18181b", "--muted": "#71717a", "--muted-strong": "#52525b",
              "--border-hover": "#a1a1aa", "--info": "#0891b2"}


def _block(start: str, end: str) -> str:
    i, j = SRC.index(start), SRC.index(end)
    return SRC[i:j]


HARNESS = r"""
%(guard)s
%(builtin)s
const DASH = %(dash)s
// Auto mode as resolveCanvasTheme builds it, minus the DOM reads.
function auto(vars, base) {
  const v = (n) => vars[n] || null, pick = (n, f) => v(n) || f
  const bg = v('--bg')
  const muteds = [v('--muted'), v('--muted-strong')].filter(Boolean)
  muteds.sort((a, b) => (contrastRatio(b, bg) || 0) - (contrastRatio(a, bg) || 0))
  return enforcePaletteContrast({ kind: base.kind,
    text: { primary: pick('--text-strong', base.text.primary), secondary: pick('--text', base.text.secondary),
            tertiary: muteds[0] || base.text.tertiary, quaternary: muteds[1] || base.text.quaternary },
    bg: { editor: pick('--bg', base.bg.editor), chrome: pick('--card', base.bg.chrome), elevated: pick('--bg-elevated', base.bg.elevated) },
    fill: { secondary: pick('--bg-hover', base.fill.secondary) },
    stroke: { control: pick('--border-hover', base.stroke.control) },
    status: { info: pick('--info', base.status.info) } })
}
function report(p) {
  const surfaces = [p.bg.editor, p.bg.chrome, p.bg.elevated, p.fill.secondary]
  const pages = [p.bg.editor, p.bg.chrome, p.bg.elevated]
  const w = (fg, bgs) => Math.min(...bgs.map((b) => contrastRatio(fg, b)))
  return { secondary: w(p.text.secondary, surfaces), tertiary: w(p.text.tertiary, surfaces),
           quaternary: w(p.text.quaternary, surfaces), control: w(p.stroke.control, pages),
           info: w(p.status.info, surfaces), colors: { tertiary: p.text.tertiary, control: p.stroke.control } }
}
const raw = (p) => report({ ...p, fill: { ...p.fill } })
console.log(JSON.stringify({
  builtinDarkRaw: raw(BUILTIN.dark), builtinLightRaw: raw(BUILTIN.light),
  autoDark: report(auto(DASH.dark, BUILTIN.dark)), autoLight: report(auto(DASH.light, BUILTIN.light)),
  oldAutoDarkTertiary: contrastRatio('#52525b', '#181b22'),
  unchanged: ensureContrast('#ffffff', ['#000000'], 4.5, '#ffffff'),
}))
"""


@pytest.fixture(scope="module")
def ratios():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    guard = _block("// >>> contrast-guard", "// <<< contrast-guard")
    builtin = _block("const BUILTIN = {", "// >>> contrast-guard")
    code = HARNESS % {"guard": guard, "builtin": builtin,
                      "dash": json.dumps({"dark": DASH_DARK, "light": DASH_LIGHT})}
    out = subprocess.run([node, "--input-type=module", "-"], input=code, capture_output=True,
                         text=True, check=True, timeout=30)
    return json.loads(out.stdout)


@pytest.mark.parametrize("key", ["builtinDarkRaw", "builtinLightRaw", "autoDark", "autoLight"])
def test_reading_text_meets_4_5(ratios, key):
    r = ratios[key]
    assert r["secondary"] >= 4.5, r
    assert r["tertiary"] >= 4.5, r


@pytest.mark.parametrize("key", ["builtinDarkRaw", "builtinLightRaw", "autoDark", "autoLight"])
def test_non_text_meets_3(ratios, key):
    r = ratios[key]
    assert r["quaternary"] >= 3, r
    assert r["control"] >= 3, r
    assert r["info"] >= 3, r


def test_old_mapping_was_the_bug(ratios):
    # Auto-dark used to map tertiary to --muted-strong: 2.2:1 on a card.
    assert ratios["oldAutoDarkTertiary"] < 3
    assert ratios["autoDark"]["colors"]["tertiary"] != "#52525b"


def test_guard_keeps_passing_colors(ratios):
    assert ratios["unchanged"] == "#ffffff"


def test_callout_has_info_and_neutral_tones():
    m = re.search(r"Callout:\(p\)=>.*", SRC)
    assert m and "p.tone==='info'" in m.group(0) and "p.tone==='neutral'" in m.group(0)
    assert "T.status.info" in m.group(0)


def test_row_icon_buttons_are_labelled_and_24px():
    assert "'aria-label': 'Edit data sources for ' + c.stem" in SRC
    assert "'Refresh data for ' + c.stem" in SRC
    assert re.search(r"const iconBtn = \{[^}]*minWidth: 24, minHeight: 24", SRC)
    assert SRC.count("...iconBtn") == 2
