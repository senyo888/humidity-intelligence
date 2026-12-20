#!/usr/bin/env python3
"""Synchronize the display-preference and dialog helpers in the four Stability badges."""
from pathlib import Path
import argparse
import re

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "custom_components/humidity_intelligence/ui/stability_presentation.js"
TARGETS = (
    "custom_components/humidity_intelligence/ui/cards/v2_mobile.yaml",
    "custom_components/humidity_intelligence/ui/cards/v2_tablet.yaml",
    "ui-gallery/default-v2-mobile-aq/card.yaml",
    "ui-gallery/default-v2-tablet-zone-1-cooking/card.yaml",
)
SOURCES = {
    "HI-STABILITY-PRESENTATION": SOURCE,
    "HI-STABILITY-DIALOG": SOURCE.with_name("stability_dialog.js"),
}


def replace_helpers(name, original, sources):
    spans = []
    for marker in sources:
        if any(original.count(f"// {marker}:{edge}") != 1 for edge in ("START", "END")):
            raise SystemExit(f"{name}: expected one {marker} marker pair")
        match = re.search(rf"(?m)^( +)// {marker}:START\n.*?^\1// {marker}:END$", original, re.S)
        if not match:
            raise SystemExit(f"{name}: malformed {marker} helper")
        spans.append((*match.span(), marker, match.group(1)))

    # Validate the original ranges before either replacement can erase the other.
    spans.sort()
    for previous, current in zip(spans, spans[1:]):
        if current[0] < previous[1]:
            raise SystemExit(f"{name}: overlapping {previous[2]} and {current[2]} helpers")
    updated = original
    for start, end, marker, indent in reversed(spans):
        lines = [f"// {marker}:START", *sources[marker].splitlines(), f"// {marker}:END"]
        embed = "\n".join(indent + line if line else "" for line in lines)
        updated = updated[:start] + embed + updated[end:]
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sources = {marker: path.read_text() for marker, path in SOURCES.items()}
    stale = {}
    for name in TARGETS:
        path = ROOT / name
        original = path.read_text()

        updated = replace_helpers(name, original, sources)
        if updated != original:
            stale[name] = updated
    if args.check and stale:
        raise SystemExit("Outdated Stability helper embeds: " + ", ".join(stale))
    if not args.check:
        for name, updated in stale.items():
            (ROOT / name).write_text(updated)
    print("Stability helper embeds verified." if args.check else f"Updated {len(stale)} cards.")


if __name__ == "__main__":
    main()
