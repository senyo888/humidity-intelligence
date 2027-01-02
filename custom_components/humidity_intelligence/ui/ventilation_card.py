"""Render entry-bound ventilation guidance for the V2 dashboards and standalone mini-card."""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from textwrap import indent

_UI = Path(__file__).parent


def render_header(feed_id: str, binding: str, context_id: str | None = None, *, mini: bool = False) -> str:
    """Embed one entry's observation into the shared guidance component."""
    if not re.fullmatch(r"sensor\.[a-z0-9_]+", feed_id) or not re.fullmatch(r"[a-f0-9]{64}", binding):
        raise ValueError("Unresolved ventilation guidance binding")
    if context_id is not None and not re.fullmatch(r"sensor\.[a-z0-9_]+", context_id):
        raise ValueError("Invalid native alert context binding")
    idle = (_UI / "inactivity.js").read_text(encoding="utf-8")
    header = (_UI / "ventilation_header.js").read_text(encoding="utf-8")
    history = (_UI / "ventilation_history.js").read_text(encoding="utf-8")
    markup = (_UI / "ventilation_dialog.html").read_text(encoding="utf-8")
    image = base64.b64encode((_UI.parent / "brand" / "icon@2x.png").read_bytes()).decode("ascii")
    view = ((_UI / "ventilation_mini.js").read_text(encoding="utf-8") if mini
            else "return customElements.get(tag).view(hass, verified ? feed : null, entity, context);")
    return (header.replace("__HI_IDLE__", idle).replace("__HI_CONTEXT__", json.dumps(context_id)).replace("__HI_HISTORY__", history).replace("__HI_VIEW__", view)
            .replace("__HI_MARKUP__", json.dumps(markup, ensure_ascii=False)).replace("__HI_LOGO__", image)
            .replace("__HI_FEED__", json.dumps(feed_id)).replace("__HI_BINDING__", json.dumps(binding)))


def render_mini(feed_id: str, binding: str, mode_id: str, context_id: str | None = None) -> str:
    """The mini-card uses its own entry's native mode and the full guidance dialog."""
    if not isinstance(mode_id, str) or not re.fullmatch(r"sensor\.[a-z0-9_]+", mode_id):
        raise ValueError("Unresolved ventilation mini-card mode binding")
    header = render_header(feed_id, binding, context_id, mini=True)
    triggers = "\n".join(f"  - {item}" for item in (feed_id, context_id) if item)
    return f'''type: custom:button-card
entity: {mode_id}
triggers_update:
{triggers}
show_icon: false
show_name: false
show_state: false
tap_action: {{action: none}}
hold_action: {{action: none}}
double_tap_action: {{action: none}}
grid_options: {{columns: full, rows: auto}}
styles:
  grid:
    - grid-template-areas: '"guidance"'
    - grid-template-columns: minmax(0,1fr)
  card:
    - padding: 0
    - border: 0
    - border-radius: 22px
    - background: transparent
    - box-shadow: "0 6px 18px #03141940"
    - --button-card-ripple-hover-opacity: 0
    - --button-card-ripple-pressed-opacity: 0
  custom_fields:
    guidance:
      - min-width: 0
      - width: 100%
custom_fields:
  guidance: |
    [[[
{indent(header, "      ")}
    ]]]
'''


def render(source: str, feed_id: str, binding: str, context_id: str | None = None) -> str:
    """Preserve the original native chips, reason, history, and all sibling cards."""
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

    header = render_header(feed_id, binding, context_id)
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
        :host([data-hi-chip-pointer]) #card .cv-chip:focus-visible { outline:none; }
        #card #status .cv-chip:first-child:is(:active,:focus,[data-hi-pressed]) { outline:2px solid #38bdf8; outline-offset:-2px; }
        @media (prefers-reduced-motion:reduce) { #card .cv-chip::after { transition:none; } }
""")
    start = card.index("          summary_open:\n")
    stop = card.index("          summary:\n", start)
    card = card[:start] + "          air_header:\n            - width: 100%\n            - min-width: 0\n            - overflow: visible\n" + card[stop:]
    # The trigger list precedes the card name in both canonical templates.
    start = head.rindex("      triggers_update:\n") + len("      triggers_update:\n")
    head = head[:start] + "".join(f"        - {item}\n" for item in (feed_id, context_id) if item) + head[start:]
    return head + marker + card + tail
