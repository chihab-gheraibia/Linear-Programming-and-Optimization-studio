"""WCAG contrast audit for the design tokens in ``static/css/styles.css``.

The style sheet is the single source of truth: this script parses the token
blocks, rebuilds every (palette, theme) combination and checks the text and UI
pairs that the interface actually uses.  It exits with status 1 if any required
pair is below AA (4.5:1 for text, 3:1 for essential graphics), so CI fails on a
regression.

Run with ``python tools/check_contrast.py``.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS_PATH = ROOT / "static" / "css" / "styles.css"
PALETTES = ("teal", "indigo", "amber", "rose", "graphite")

# (foreground token, background token, minimum ratio, label)
TEXT_PAIRS = [
    ("text", "bg", 4.5, "body text on page"),
    ("text", "surface", 4.5, "body text on card"),
    ("text", "surface-2", 4.5, "body text on subtle card"),
    ("muted", "bg", 4.5, "muted text on page"),
    ("muted", "surface", 4.5, "muted text on card"),
    ("muted", "surface-2", 4.5, "muted text on subtle card"),
    ("accent-text", "bg", 4.5, "accent link on page"),
    ("accent-text", "surface", 4.5, "accent link on card"),
    ("accent-text", "accent-soft", 4.5, "accent text on accent chip"),
    ("accent-contrast", "accent-strong", 4.5, "primary button label"),
    ("success", "success-soft", 4.5, "success pill"),
    ("warning", "warning-soft", 4.5, "warning pill"),
    ("danger", "danger-soft", 4.5, "danger pill"),
]

UI_PAIRS = [
    ("accent", "surface", 3.0, "accent graphic on card"),
    ("accent-strong", "surface", 3.0, "focus / border accent on card"),
    ("danger", "surface", 3.0, "danger graphic on card"),
    ("text", "surface", 3.0, "UI text on card"),
]

HEX = re.compile(r"#([0-9a-fA-F]{6})\b")


def block_tokens(css: str, selector: str) -> dict[str, str]:
    """Return the custom properties declared inside one CSS selector block."""
    pattern = re.escape(selector) + r"\s*\{(.*?)\}"
    match = re.search(pattern, css, re.S)
    if not match:
        raise SystemExit(f"selector not found in styles.css: {selector}")
    tokens = {}
    for name, value in re.findall(r"--([a-z0-9-]+)\s*:\s*([^;]+);", match.group(1)):
        value = value.strip()
        if HEX.fullmatch(value):
            tokens[name] = value
    return tokens


def resolve(css: str, palette: str, theme: str) -> dict[str, str]:
    """Build the effective token map for one palette and theme."""
    tokens = block_tokens(css, ":root")
    if palette != "teal":
        tokens.update(block_tokens(css, f'html[data-palette="{palette}"]'))
    if theme == "dark":
        tokens.update(block_tokens(css, 'html[data-theme="dark"]'))
        if palette != "teal":
            tokens.update(block_tokens(
                css, f'html[data-theme="dark"][data-palette="{palette}"]'))
    return tokens


def rgb(hex_colour: str) -> tuple[float, float, float]:
    """Turn ``#rrggbb`` into three sRGB channels in 0..1."""
    value = hex_colour.lstrip("#")
    return tuple(int(value[index:index + 2], 16) / 255 for index in (0, 2, 4))


def luminance(hex_colour: str) -> float:
    """WCAG relative luminance."""
    channels = []
    for channel in rgb(hex_colour):
        channels.append(channel / 12.92 if channel <= 0.03928
                        else ((channel + 0.055) / 1.055) ** 2.4)
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(foreground: str, background: str) -> float:
    """WCAG contrast ratio between two colours."""
    lighter = max(luminance(foreground), luminance(background))
    darker = min(luminance(foreground), luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def audit(css: str) -> tuple[list[str], int]:
    """Return printable rows and the number of failures."""
    rows, failures = [], 0
    for theme in ("light", "dark"):
        for palette in PALETTES:
            tokens = resolve(css, palette, theme)
            for pair in TEXT_PAIRS + UI_PAIRS:
                front, back, minimum, label = pair
                if front not in tokens or back not in tokens:
                    continue
                ratio = contrast(tokens[front], tokens[back])
                ok = ratio >= minimum
                failures += 0 if ok else 1
                rows.append(
                    f"{theme:5} {palette:8} {label:28} "
                    f"{tokens[front]} on {tokens[back]}  "
                    f"{ratio:5.2f}:1  {'OK' if ok else 'FAIL'}")
    return rows, failures


def main() -> int:
    """Print the audit table and return a process status."""
    css = CSS_PATH.read_text(encoding="utf-8")
    rows, failures = audit(css)
    print("\n".join(rows))
    print(f"\n{len(rows)} pairs checked, {failures} below the target.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
