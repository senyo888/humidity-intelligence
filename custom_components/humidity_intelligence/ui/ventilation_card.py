"""Render an opt-in Current Air Control header in the two self-contained V2 exports."""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from textwrap import indent

_UI = Path(__file__).parent


def render(source: str, feed_id: str, binding: str) -> str:
    """Preserve the original native chips, reason, history, and all sibling cards."""
    if not re.fullmatch(r"sensor\.[a-z0-9_]+", feed_id) or not re.fullmatch(r"[a-f0-9]{64}", binding):
        raise ValueError("Unresolved ventilation guidance binding")
    marker = "      name: Current Air Control\n"
    if source.count(marker) != 1:
        raise ValueError("Expected one Current Air Control card")
    head, rest = source.split(marker)
    # Only edit the top-level configuration of this one button-card. Its native
    # history templates also contain snippets of YAML and must stay byte-exact.
    following = re.search(r"^    - type: ", rest, re.MULTILINE)
    end = following.start() if following else len(rest)
    card, tail = rest[:end], rest[end:]

    def replace(text, old, new):
        if old not in text:
            raise ValueError("Current Air Control template has changed")
        return text.replace(old, new, 1)

    header = (_UI / "ventilation_header.js").read_text(encoding="utf-8")
    history = (_UI / "ventilation_history.js").read_text(encoding="utf-8")
    header = header.replace("__HI_HISTORY__", history)
    markup = (_UI / "ventilation_dialog.html").read_text(encoding="utf-8")
    header = header.replace("__HI_MARKUP__", json.dumps(markup, ensure_ascii=False))
    image = base64.b64encode((_UI.parent / "brand" / "logo.png").read_bytes()).decode("ascii")
    header = header.replace("__HI_LOGO__", image).replace("__HI_FEED__", json.dumps(feed_id))
    header = header.replace("__HI_BINDING__", json.dumps(binding))
    start = card.index("        summary_open: |\n")
    stop = card.index("        summary: |\n", start)
    card = card[:start] + "        air_header: |\n          [[[\n" + indent(header, "            ") + "          ]]]\n" + card[stop:]
    for field in ("icon", "name", "state", "label"):
        card = replace(card, f"      show_{field}: true", f"      show_{field}: false")
    card = re.sub(r"""\s*'"i i"',\s*'"n n"',\s*'"s s"',\s*'"l l"',""",
                  """\n                  '"air_header air_header"',""", card, count=1)
    if '"air_header air_header"' not in card:
        raise ValueError("Current Air Control grid has changed")
    card = replace(card, "      extra_styles: |\n", """      extra_styles: |
        #card, #container { cursor:default; }
        #card > ha-ripple { display:none; }
        #card { --button-card-ripple-hover-opacity:0; --button-card-ripple-pressed-opacity:0; }
        #card .cv-chip { position:relative; cursor:pointer; isolation:isolate; }
        #card .cv-chip::after { content:""; position:absolute; inset:0; pointer-events:none; border-radius:inherit; background:radial-gradient(ellipse at center, #fff5, transparent 85%); opacity:0; transition:opacity 140ms ease-out; }
        #card .cv-chip:is(:active,[data-hi-pressed])::after { opacity:1; transition:none; }
        #card .cv-chip:focus-visible { outline:2px solid #e2e8f0; outline-offset:-2px; }
        #card #status .cv-chip:first-child:is(:active,:focus,[data-hi-pressed]) { outline:2px solid #38bdf8; outline-offset:-2px; }
        @media (prefers-reduced-motion:reduce) { #card .cv-chip::after { transition:none; } }
""")
    start = card.index("          summary_open:\n")
    stop = card.index("          summary:\n", start)
    card = card[:start] + "          air_header:\n            - width: 100%\n            - min-width: 0\n" + card[stop:]
    # The trigger list precedes the card name in both canonical templates.
    start = head.rindex("      triggers_update:\n") + len("      triggers_update:\n")
    head = head[:start] + "        - " + feed_id + "\n" + head[start:]
    return head + marker + card + tail
