#!/usr/bin/env python3
"""Read-only release presentation and maintainer-note custody checks."""
from __future__ import annotations

import argparse
from collections.abc import Iterator
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REPO_PATH = "/senyo888/humidity-intelligence"
NOTES = "## Maintainer notes"
RESERVED = "<!-- Reserved for the maintainer's manual notes. -->"
_THEMATIC_BREAK = re.compile(r" {0,3}([*_-])(?: *\1){2,} *")
# CommonMark type 1 HTML blocks can interrupt prose and span blank lines.
_RAW_TAGS = r"(?:pre|script|style|textarea)"
_RAW_START = re.compile(r" {0,3}<" + _RAW_TAGS + r"(?=[ >]|$)", re.I)
_RAW_END = re.compile(r"</" + _RAW_TAGS + ">", re.I)
_COMMENT_END = re.compile("-->")

# GFM HTML blocks (section 4.6). The first opener determines the end condition.
# A block tag can interrupt prose. An otherwise complete tag needs a block boundary.
_BLOCK_TAGS = frozenset(
    "address article aside base basefont blockquote body caption center col colgroup dd "
    "details dialog dir div dl dt fieldset figcaption figure footer form frame frameset "
    "h1 h2 h3 h4 h5 h6 head header hr html iframe legend li link main menu menuitem nav "
    "noframes ol optgroup option p param section source summary table tbody td tfoot th thead "
    "title tr track ul".split()
)
_TAG_START = re.compile(r" {0,3}</?([A-Za-z][A-Za-z0-9-]*)(?= |/?>|$)")
_COMPLETE_TAG = re.compile(
    r" {0,3}(?:</[A-Za-z][A-Za-z0-9-]* *|<[A-Za-z][A-Za-z0-9-]*"
    r"""(?: +[a-zA-Z_:][a-zA-Z0-9_.:-]*(?: *= *(?:'[^']*'|"[^"]*"|[^ "'=<>`]+))?)* */?)> *"""
)
_BLANK_LINE = re.compile(r"^ *\r?\n?\Z")


# In Markdown prose, only raw HTML reaches the browser unescaped. Skip
# backslash escapes and code spans before looking for comments or tags.
_INLINE_HTML = re.compile(
    r"\\.|(?<!`)(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)"
    rf"|(?P<html><!--.*?-->|{_COMPLETE_TAG.pattern})",
)


class _ReleaseHistory(HTMLParser):
    """Recognise a real disclosure across lines, ignoring comments and attributes."""

    def __init__(self):
        super().__init__()
        self.lines: list[str] = []
        self.pending_tag = ""
        self.in_comment = False
        self.found = False

    def handle_starttag(self, tag, attrs):
        if tag == "details":
            self.found = True

    def finish_prose(self, lines: list[str]) -> bool:
        # A soft break separates attributes like a space. Scan a paragraph
        # together so quoted values, comments and code spans can wrap.
        for match in _INLINE_HTML.finditer(" ".join(lines)):
            if match["html"]:
                self.lines.append(match["html"])
        lines.clear()
        return self.finish_block()

    def finish_block(self) -> bool:
        # Only adjacent HTML blocks can continue a tag. A comment may
        # also span intervening blank lines and Markdown.
        prefix = "<!--\n" if self.in_comment else self.pending_tag
        if not self.lines:
            self.pending_tag = ""
            return False
        # HTMLParser can defer short feeds. Parse each complete block at once.
        self.reset()
        self.found = False
        self.feed(prefix + "".join(self.lines))
        # A comment block ends at -->. The tag after it may continue on
        # the next line, including a quoted attribute containing <details>.
        pending = "" if self.cdata_elem else self.rawdata
        self.in_comment = pending.startswith("<!--")
        # An attribute still open at a blank line can swallow the heading.
        if self.pending_tag and not self.lines[-1].strip() and pending.startswith(prefix):
            self.found = True
        self.pending_tag = pending if self.lines[-1].strip() and re.match(r"<[A-Za-z]", pending) else ""
        self.lines.clear()
        self.close()
        return self.found or bool(re.match(r"<details(?=[\s/]|$)", self.pending_tag, re.I))


def _html_block_end(block: str, paragraph: bool) -> re.Pattern[str] | None:
    """Choose the terminator once. Ignore nested markup until this block ends."""
    if _RAW_START.match(block):
        return _RAW_END
    if re.match(r" {0,3}<!--", block):
        return _COMMENT_END
    if re.match(r" {0,3}<\?", block):
        return re.compile(r"\?>")
    if re.match(r" {0,3}<![A-Z]", block):
        return re.compile(">")
    if re.match(r" {0,3}<!\[CDATA\[", block, re.I):
        return re.compile(r"\]\]>")
    tag = _TAG_START.match(block)
    if tag and (tag[1].lower() in _BLOCK_TAGS or (not paragraph and _COMPLETE_TAG.fullmatch(block))):
        return _BLANK_LINE
    return None


def _list_indent(line: str, paragraph: bool) -> int:
    """Return the indentation required for continuation of a new list item."""
    marker = re.match(r" {0,3}(?:[-+*]|([0-9]{1,9})[.)])(?= |$)", line)
    if not marker:
        return 0
    rest = line[marker.end():]
    content = rest.lstrip(" ")
    # Empty items and ordered lists not starting at 1 cannot interrupt prose.
    if paragraph and (not content or (marker[1] is not None and int(marker[1]) != 1)):
        return 0
    # Empty items use a single space of padding. Five or more spaces start
    # indented code, with only the first space belonging to the marker.
    padding = len(rest) - len(content)
    return marker.end() + (padding if content and padding <= 4 else 1)


def _visible_lines(body: str, *, top_level_only: bool = False) -> Iterator[tuple[int, int, str]]:
    """Scan the document once, keeping source bounds for verbatim PR notes."""
    fence = ""
    html_end: re.Pattern[str] | None = None
    history = None if top_level_only else _ReleaseHistory()
    html_start = 0
    hidden_prose: list[str] = []
    paragraph = False
    indents = [0]
    empty_item = False
    offset = 0
    for line in body.splitlines(keepends=True):
        start = offset
        offset += len(line)
        text = line.expandtabs(4)
        # A blank line immediately after an empty marker ends that item.
        if empty_item and not text.strip():
            indents.pop()
        empty_item = False
        # A block inside a list item ends when a nonblank line leaves the item.
        while text.strip() and not text.startswith(" " * indents[-1]):
            fence = ""
            html_end = None
            paragraph = False
            indents.pop()
        text = text[indents[-1]:]
        if html_end is None and history and history.finish_block():
            yield html_start, start, "<details>\n"
        if fence:
            closing = r" {0,3}" + re.escape(fence[0]) + r"{" + str(len(fence)) + r",} *"
            if re.fullmatch(closing, text.rstrip("\r\n")):
                fence = ""
            continue
        if html_end:
            if history and history.lines:
                history.lines.append(text)
            if html_end.search(text):
                html_end = None
            continue

        block = text.rstrip("\r\n")
        # A setext underline ends a paragraph only when it has a title.
        if paragraph and re.fullmatch(r" {0,3}(?:=+|-+) *", block):
            paragraph = False
            continue
        # Each marker opens its own item, even on the same line. Keep all
        # depths so a partial dedent can end just the innermost example.
        indent = indents[-1]
        while not (rule := _THEMATIC_BREAK.fullmatch(block)):
            width = _list_indent(block, paragraph)
            if not width:
                break
            indents.append(indents[-1] + width)
            paragraph = False
            text = text[width:]
            block = block[width:]
            empty_item = not block.strip()
        skip = empty_item or rule or (not paragraph and block.startswith("    "))
        opening = re.match(r" {0,3}(`{3,}|~{3,})(.*)", text)
        html_end = None if skip else _html_block_end(block, paragraph)
        prose = bool(text.strip()) and not re.match(r" {0,3}(?:#{1,6}(?:\s|$)|>)", text)
        if history and hidden_prose and (skip or opening or html_end or not prose or indents[-1] != indent):
            # Inline HTML can end a comment carried from a previous block.
            if history.finish_prose(hidden_prose):
                yield html_start, start, "<details>\n"
        if skip:
            paragraph = False
            continue
        if opening and not (opening[1][0] == "`" and "`" in opening[2]):
            fence = opening[1]
            paragraph = False
            continue
        if html_end:
            # A comment can outlive its Markdown block, or end on the
            # same line as a real disclosure. Parse both kinds of block.
            if history and (html_end in (_BLANK_LINE, _COMMENT_END) or history.in_comment):
                html_start = start
                history.lines.append(text)
            if html_end.search(block):
                html_end = None
            paragraph = False
            continue
        paragraph = prose
        if history and history.in_comment:
            if text.strip():
                if not hidden_prose:
                    html_start = start
                hidden_prose.append(block)
            continue
        if not top_level_only or len(indents) == 1:
            yield start, offset, text
    if history and history.finish_block():
        yield html_start, offset, "<details>\n"


def _section_title(line: str) -> str | None:
    """Return a level-two ATX heading without its optional closing hashes."""
    heading = re.fullmatch(r" {0,3}##(?:[ \t]+(.*))?", line.rstrip("\r\n"))
    if heading:
        return re.sub(r"[ \t]+#+[ \t]*$", "", heading[1] or "").strip()
    return None


def _section_headings(body: str) -> list[tuple[str, int, int]]:
    # A list item's heading must not replace or truncate a reserved PR section.
    return [
        (title, start, end)
        for start, end, line in _visible_lines(body, top_level_only=True)
        if (title := _section_title(line)) is not None
    ]


def notes_block(body: str) -> str | None:
    headings = _section_headings(body)
    for index, (title, _start, end) in enumerate(headings):
        if title == "Maintainer notes":
            stop = headings[index + 1][1] if index + 1 < len(headings) else len(body)
            return body[end:stop]
    return None


def check_pr_notes(body: str, previous: str | None = None) -> list[str]:
    if sum(title == "Maintainer notes" for title, _, _ in _section_headings(body)) != 1:
        return ["PR body must contain exactly one reserved Maintainer notes section."]
    block = notes_block(body)
    if block is None:
        return ["PR body omits the reserved Maintainer notes section."]
    if not block.strip():
        return ["Blank Maintainer notes must retain the reserved template marker."]
    old = notes_block(previous) if previous is not None else None
    # Preserve the owned section exactly, including existing manual prose.
    if old is not None and old.strip() and block != old:
        return ["Existing Maintainer notes changed; preserve the owned block verbatim."]
    return []


class _Homepage(HTMLParser):
    """Read authored HTML, including disclosures, without running a browser."""

    _VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())

    _OPTIONAL_END = frozenset(
        "html head body li dt dd p rt rp optgroup option colgroup thead tbody tfoot tr td th".split()
    )
    _CLOSES_P = frozenset(
        "address article aside blockquote details div dl fieldset figcaption figure footer form "
        "h1 h2 h3 h4 h5 h6 header hgroup hr main menu nav ol p pre search section table ul".split()
    )

    def __init__(self):
        super().__init__()
        self.root = ET.Element("document")
        self.stack = [self.root]
        self.first_summary: dict[ET.Element, ET.Element] = {}

    def handle_starttag(self, tag, attrs):
        if self.stack[-1].tag == "p" and tag in self._CLOSES_P:
            self.stack.pop()
        node = ET.Element(tag, {key: value or "" for key, value in attrs})
        # A hidden first summary still occupies the disclosure's summary slot.
        if tag == "summary" and self.stack[-1].tag == "details":
            self.first_summary.setdefault(self.stack[-1], node)
        if not _hidden(node):
            self.stack[-1].append(node)
        # Detached subtrees keep their own children out of the visible document.
        if tag not in self._VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        # An ancestor can close an optional child, as in <div><p>text</div>.
        # Never skip a required wrapper or unwind the stack for a stray end tag.
        for index in range(len(self.stack) - 1, 0, -1):
            current = self.stack[index].tag
            if current == tag:
                del self.stack[index:]
                return
            if current not in self._OPTIONAL_END:
                return

    def handle_data(self, data):
        node = self.stack[-1]
        if len(node):
            node[-1].tail = (node[-1].tail or "") + data
        else:
            node.text = (node.text or "") + data


def _hidden(node: ET.Element) -> bool:
    # Computed CSS and viewport behaviour need the separate browser checks.
    return (
        node.tag in {"template", "script", "style", "noscript"}
        or (node.tag == "dialog" and "open" not in node.attrib)
        or "hidden" in node.attrib
        or "inert" in node.attrib
        or node.get("aria-hidden", "").strip().lower() == "true"
        or bool(re.search(
            r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))\b",
            node.get("style", ""), re.I,
        ))
    )


def _has_link(node: ET.Element, href: str) -> bool:
    return any(a.get("href") == href and "".join(a.itertext()).strip() for a in node.iter("a"))


def _is_release_link(href: str) -> bool:
    """Match this repository's release index and subpaths, ignoring queries and fragments."""
    try:
        url = urlsplit(href.strip())
    except ValueError:
        return False
    if url.scheme not in {"", "http", "https"} or url.hostname != "github.com":
        return False
    path = url.path.lower()
    releases = f"{REPO_PATH}/releases"
    return path == releases or path.startswith(releases + "/")


def stable_guide_version(changelog: str) -> str | None:
    """The Stable guide can precede publication. Ignore candidate entries."""
    for title, _, _ in _section_headings(changelog):
        match = re.fullmatch(
            r"(v\d+\.\d+\.\d+) — (?:Stable|(?:Published )?Stable \(\d{4}-\d{2}-\d{2}\))",
            title,
        )
        if match:
            return match[1]
    return None


def _check_homepage(site: str, changelog: str) -> list[str]:
    page = _Homepage()
    page.feed(site)
    page.close()
    sections = page.root.findall(".//main/section")
    order = ["hero", "about", "stability", "inside", "hi-mcp", "harmonization", "ventilation"]
    names = ["hero" if "hero" in s.get("class", "").split() else s.get("id") for s in sections]
    if names[:len(order)] != order or any(names.count(name) != 1 for name in order):
        return ["Keep the homepage order: hero, About, Stability Score, everyday control, "
                "HI MCP, Stable upgrade guidance, Ventilation Guidance."]

    errors = []
    _, about, score, _, feature, _, ventilation = sections[:len(order)]
    if ventilation.find(".//img[@src='assets/release_banner/v2.2_ventilation-guidance.jpg']") is None:
        errors.append("Keep the v2.2 artwork with the earlier Ventilation Guidance feature.")

    # An open disclosure shows its body. A closed one shows only its first direct summary.
    for disclosure in page.root.findall(".//details"):
        if "open" not in disclosure.attrib:
            summary = page.first_summary.get(disclosure)
            disclosure[:] = [child for child in disclosure if child is summary]
    if any(
        _is_release_link(link.get("href", ""))
        for section in sections[:4]
        for link in section.iter("a")
    ):
        errors.append("Keep release links after the introduction and everyday control.")

    # Required links and current release content must stand outside all disclosures.
    for parent in page.root.findall(".//details/.."):
        for disclosure in parent.findall("details"):
            parent.remove(disclosure)
    if not _has_link(about, "guides/humidity-air-quality-control/"):
        errors.append("About Humidity Intelligence must link to the control guide.")
    if not _has_link(score, "guides/stability-score/"):
        errors.append("The Stability Score summary must link to its guide.")
    if feature.find(".//img[@src='assets/release_banner/v2.3_hi-mcp.png']") is None:
        errors.append("Keep the HI MCP artwork visible in the HI MCP section.")
    repo = f"https://github.com{REPO_PATH}"
    lead = next((n for n in feature.iter() if "release-lede" in n.get("class", "").split()), None)
    if lead is None or not _has_link(lead, f"{repo}/discussions/181"):
        errors.append("Show the community discussion link beside the HI MCP example.")
    example = lead.find(".//figure") if lead is not None else None
    caption = example.find("figcaption") if example is not None else None
    label = "".join(caption.itertext()) if caption is not None else ""
    if (
        example is None
        or "signed-in assist" not in " ".join(label.lower().split())
        or sum(bool("".join(p.itertext()).strip()) for p in example.iter("p")) < 2
    ):
        errors.append("Keep the signed-in Assist example visible beside the community invitation.")

    stable = stable_guide_version(changelog)
    statuses = [n for n in page.root.iter() if "release-status" in n.get("class", "").split()]
    if not stable:
        errors.append("Cannot identify the Stable guide version in CHANGELOG.md.")
    elif len(statuses) != 1 or statuses[0] not in feature.iter():
        errors.append("Show the Stable release details once in HI MCP outside setup instructions.")
    else:
        status = statuses[0]
        label = " ".join(status.itertext())
        if not re.match(rf"{re.escape(stable)}\s*·", label.strip(), re.I):
            errors.append(f"Show the {stable} guide version in HI MCP.")
        if not _has_link(status, f"{repo}/releases/latest"):
            errors.append("Link the visible Stable download to the published release.")
        guide = f"{repo}/blob/main/docs/releases/{stable}.md"
        for section in ("upgrade-and-verification", "rollback"):
            if not _has_link(sections[5], f"{guide}#{section}"):
                errors.append(f"Link the {stable} guide for {section}.")
    return errors


def _check_stable_readme(readme: str, version: str) -> list[str]:
    """Check the instructions left after Marketplace removes its exclusions."""
    start, end = ("<!-- ha-marketplace:exclude-" + part + " -->" for part in ("start", "end"))
    visible = re.sub(re.escape(start) + r".*?" + re.escape(end), "", readme, flags=re.S)
    if start in visible or end in visible:
        return ["Check the README Marketplace exclusion markers."]
    # Retain list context across headings. Remove inline comments only after
    # filtering examples, so delimiters inside code cannot mask real text.
    prose = "".join(line for _, _, line in _visible_lines(visible))
    prose = re.sub(r"<!--.*?-->", "", prose, flags=re.S)
    sections: dict[str, list[str]] = {}
    lines: list[str] = []
    for line in prose.splitlines(keepends=True):
        title = _section_title(line)
        if title is not None:
            lines = sections[title] = []
        else:
            lines.append(line)
    content = {name: "".join(lines) for name, lines in sections.items()}
    errors = []
    notes = re.split(r"<details\b", content.get("Release Notes", ""), maxsplit=1, flags=re.I)[0]
    if not re.search(rf"^### v{re.escape(version)} ", notes, re.M):
        errors.append(f"Expand the v{version} summary in Marketplace Release Notes.")
    installation = content.get("Installation", "")
    option = installation.partition("### Option A - Marketplace")[2].partition("\n### ")[0]
    if not re.search(rf"\bselect\s+\*\*v{re.escape(version)}\*\*", option, re.I):
        errors.append(f"Identify v{version} as the Marketplace install choice when available.")
    if f"](https://github.com{REPO_PATH}/releases/latest)" not in option:
        errors.append("Link Marketplace readers to the latest published Stable release.")
    for section in ("upgrade-and-verification", "rollback"):
        if f"](docs/releases/v{version}.md#{section})" not in content.get("TL;DR", ""):
            errors.append(f"Link the README to v{version} for {section}.")
    return errors


def check_sources(root: Path, wiki_root: Path | None = None) -> list[str]:
    errors = []
    readme = (root / "README.md").read_text(encoding="utf-8")
    first_image = re.search(r"!\[[^\]]*\]\(([^)]+)\)", readme)
    if first_image is None or first_image.group(1) != "assets/header.png":
        errors.append("README must retain its canonical opening product banner.")
    if "## Release Notes" not in readme:
        errors.append("README Release Notes section is missing.")
    elif "assets/release_banner/" in readme.split("## Release Notes", 1)[0]:
        errors.append("README release artwork must stay in Release Notes.")
    site = (root / "site/index.html").read_text(encoding="utf-8")
    header = re.search(r'<header class="site-header".*?</header>', site, re.S)
    header_contract = ('src="assets/logo.png"', 'Humidity Intelligence',
                       'href="#inside"', 'In your home', 'href="#stability"', 'Stability Score')
    if header is None or any(item not in header.group(0) for item in header_contract):
        errors.append("Website must retain its established product header and navigation.")
    hero = re.search(r'<section class="hero".*?</section>', site, re.S)
    required = ('<h1 id="hero-title">Humidity Intelligence</h1>',
                'class="hero-logo" src="assets/logo.png"', 'class="hero-copy"',
                'href="#start">Get started</a>',
                'href="https://github.com/senyo888/Humidity-Intelligence/wiki">Read the support manual</a>')
    if hero is None or any(item not in hero.group(0) for item in required):
        errors.append("Website must retain its original product hero and logo.")
    elif "release_banner/" in hero.group(0):
        errors.append("Release artwork belongs below the original product hero.")
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    errors.extend(_check_homepage(site, changelog))
    guide = (root / "site/guides/stability-score/index.html").read_text(encoding="utf-8")
    artwork = ('src="../../assets/release_banner/v2.1_release.png"',
               'class="led-layer"', 'class="pause-motion"')
    if any(item not in guide for item in artwork):
        errors.append("The Stability Score guide must retain the v2.1 artwork and animation controls.")
    styles = (root / "site/styles.css").read_text(encoding="utf-8")
    hero_background = re.search(r"\.hero::before\s*\{([^}]+)\}", styles)
    welcome_workflow = (root / ".github/workflows/first-interaction.yml").read_text(encoding="utf-8")
    welcome_image = re.search(
        r"issue_message:\s*\|\s*!\[[^\]]*\]\([^)]*/(assets/[^)]+)\)",
        welcome_workflow,
    )
    if welcome_image is None:
        errors.append("The issue welcome image reference could not be verified.")
    elif hero_background is None or welcome_image.group(1) not in hero_background.group(1):
        errors.append("The website hero must use the same image as the issue welcome.")
    template = (root / ".github/pull_request_template.md").read_text(encoding="utf-8")
    if NOTES not in template or RESERVED not in template:
        errors.append("PR template lost the reserved Maintainer notes contract.")
    version = json.loads((root / "custom_components/humidity_intelligence/manifest.json").read_text(encoding="utf-8"))["version"]
    if "-" not in version:
        if stable_guide_version(changelog) != f"v{version}":
            errors.append(f"Match the Stable changelog entry to manifest v{version}.")
        errors.extend(_check_stable_readme(readme, version))
        release = root / "docs/releases" / f"v{version}.md"
        if not release.is_file() or "## A note from Senyo" not in release.read_text(encoding="utf-8"):
            errors.append("Stable release notes must retain the maintainer's personal notes section.")
    if wiki_root is not None:
        home = (wiki_root / "Home.md").read_text(encoding="utf-8")
        if not home.startswith("![Humidity Intelligence Wiki](assets/hi-wiki-banner.png)"):
            errors.append("Wiki Home must retain its canonical opening banner.")
        if "release_banner/" in home:
            errors.append("Wiki Home release emphasis must preserve the product header.")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wiki-root", type=Path)
    parser.add_argument("--pr-body", type=Path)
    parser.add_argument("--previous-pr-body", type=Path)
    args = parser.parse_args()
    errors = check_sources(ROOT, args.wiki_root)
    if args.previous_pr_body and not args.pr_body:
        parser.error("--previous-pr-body requires --pr-body")
    if args.pr_body:
        errors += check_pr_notes(args.pr_body.read_text(encoding="utf-8"), args.previous_pr_body.read_text(encoding="utf-8") if args.previous_pr_body else None)
    if errors:
        print("\n".join(errors))
        return 1
    print("Release presentation and selected maintainer-note custody checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
