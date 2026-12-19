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


def replace_helper(text, marker, source):
    pattern = re.compile(rf"(?m)^( +)// {marker}:START\n.*?^\1// {marker}:END$", re.S)

    def embed(match):
        indent = match.group(1)
        lines = [f"// {marker}:START", *source.splitlines(), f"// {marker}:END"]
        return "\n".join(indent + line if line else "" for line in lines)

    return pattern.subn(embed, text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sources = {marker: path.read_text() for marker, path in SOURCES.items()}
    stale = {}
    for name in TARGETS:
        path = ROOT / name
        original = path.read_text()

        for marker in sources:
            if any(original.count(f"// {marker}:{edge}") != 1 for edge in ("START", "END")):
                raise SystemExit(f"{name}: expected one {marker} marker pair")
        updated = original
        for marker, source in sources.items():
            updated, count = replace_helper(updated, marker, source)
            if count != 1:
                raise SystemExit(f"{name}: expected one {marker} helper, found {count}")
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
