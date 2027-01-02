"""Keep release emphasis separate from product identity and human-owned notes."""
import importlib.util
from pathlib import Path
import re
from textwrap import indent
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("presentation_contract", ROOT / "scripts/check_release_presentation.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_owned_presentation_contract_is_preserved():
    assert module.check_sources(ROOT) == []


def _check_page(html):
    """Exercise the production checker against an alternate in-memory homepage."""
    read = Path.read_text

    def override(path, *args, **kwargs):
        if path == ROOT / "site/index.html":
            return html
        return read(path, *args, **kwargs)

    with patch.object(Path, "read_text", override):
        return module.check_sources(ROOT)


@pytest.mark.parametrize("first,second", [
    ("about", "stability"),
    ("stability", "inside"),
    ("inside", "hi-mcp"),
    ("hi-mcp", "harmonization"),
    ("harmonization", "ventilation"),
])
def test_rejects_swapped_homepage_sections(first, second):
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    start = html.rindex("<section ", 0, html.index(f'id="{first}"'))
    middle = html.rindex("<section ", 0, html.index(f'id="{second}"'))
    end = html.index("</section>", middle) + len("</section>")
    assert _check_page(html[:start] + html[middle:end] + html[start:middle] + html[end:])


@pytest.mark.parametrize("target", ["release-status", "discussions/181"])
@pytest.mark.parametrize("wrapper", [
    "<details><summary>Setup</summary>{}</details>",
    "<details open><summary>Setup</summary>{}</details>",
    "<div hidden>{}</div>",
    '<div aria-hidden="true">{}</div>',
    '<div style="display: none">{}</div>',
    "<!-- {} -->",
    "<template>{}</template>",
    "<dialog><div>{}</div></dialog>",
    "<noscript>{}</noscript>",
    '<div style="visibility: hidden !important">{}</div>',
])
def test_stable_and_community_links_must_be_visible(target, wrapper):
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    tag = "div" if target == "release-status" else "a"
    start = html.rindex(f"<{tag} ", 0, html.index(target))
    end = html.index(f"</{tag}>", start) + len(f"</{tag}>")
    assert _check_page(html[:start] + wrapper.format(html[start:end]) + html[end:])


@pytest.mark.parametrize("pattern,replacement", [
    (r"<strong>[Vv]\d+\.\d+\.\d+ ·", "<strong>v0.0.0 ·"),
    ("releases/latest", "releases/tag/v2.3.0"),
    (r"docs/releases/v\d+\.\d+\.\d+\.md#rollback", "docs/releases/v0.0.0.md#rollback"),
    ("discussions/181", "discussions/18"),
    ('class="release-status"', 'class="release-status" hidden'),
    (r"<strong>[Vv](?=\d+\.\d+\.\d+ ·)", "<strong hidden>v"),
])
def test_rejects_incorrect_or_hidden_release_information(pattern, replacement):
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    changed, count = re.subn(pattern, replacement, html, count=1)
    assert count == 1
    assert _check_page(changed)


@pytest.mark.parametrize("wrapper", [
    "",
    "<details><summary>Setup</summary>{}</details>",
    "<div hidden>{}</div>",
    '<figure class="hi-conversation"><figcaption>Signed-in Assist</figcaption></figure>',
])
def test_discussion_must_keep_a_visible_conversation_example(wrapper):
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    start = html.index('<figure class="hi-conversation"')
    end = html.index("</figure>", start) + len("</figure>")
    changed = html[:start] + wrapper.format(html[start:end]) + html[end:]
    assert _check_page(changed)


def test_paragraph_can_end_with_its_parent():
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    link = html.index('href="guides/humidity-air-quality-control/"', html.index('id="about"'))
    end = html.index("</p>", link)
    assert _check_page(html[:end] + html[end + len("</p>"):]) == []


def test_omitted_end_tags_keep_hidden_content_separate():
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    start = html.index('<p><a class="text-link" href="guides/humidity-air-quality-control/"')
    # A hidden paragraph ends when the next paragraph starts.
    assert _check_page(html[:start] + "<p hidden>Hidden" + html[start:]) == []
    # Closing the paragraph implicitly must not expose a link inside a hidden parent.
    end = html.index("</p>", start)
    changed = html[:start] + "<div hidden>" + html[start:end] + "</div>" + html[end + len("</p>"):]
    assert _check_page(changed) == ["About Humidity Intelligence must link to the control guide."]


@pytest.mark.parametrize("label, visible", [
    ("<strong>Signed-in Assist</strong>", True),
    ("Signed-<em>in</em>\n  Assist", True),
    ("<strong hidden>Signed-in Assist</strong>", False),
    ("Signed-in <span aria-hidden='true'>Assist</span>", False),
])
def test_example_label_uses_visible_caption_text(label, visible):
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    changed = html.replace("<figcaption>Signed-in Assist", "<figcaption>" + label, 1)
    assert changed != html
    assert _check_page(changed) == ([] if visible else [
        "Keep the signed-in Assist example visible beside the community invitation."
    ])


@pytest.mark.parametrize("href", [
    "https://github.com/senyo888/humidity-intelligence/releases/tag/next",
    "https://github.com/senyo888/Humidity-Intelligence/releases/tag/v2.3.0",
    "https://GITHUB.COM/Senyo888/Humidity-Intelligence/releases",
    "https://github.com/senyo888/humidity-intelligence/releases",
    "https://github.com/senyo888/humidity-intelligence/releases/latest",
    "https://github.com/senyo888/humidity-intelligence/releases?after=v2.3.0",
    "https://github.com/senyo888/humidity-intelligence/releases/latest#assets",
    "//github.com/senyo888/humidity-intelligence/releases/",
])
def test_release_links_cannot_return_to_the_product_hero(href):
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    link = f'<a href="{href}">Release</a>'
    assert _check_page(html.replace("</h1>", "</h1>" + link, 1)) == [
        "Keep release links after the introduction and everyday control."
    ]


@pytest.mark.parametrize("wrapper,visible", [
    ("<details open><summary>More</summary>{}</details>", True),
    ('<details open="false">{}</details>', True),
    ("<details><summary><span>{}</span></summary></details>", True),
    ("<details><summary>More</summary>{}</details>", False),
    ("<details><summary>More</summary><summary>{}</summary></details>", False),
    ("<details><summary hidden>More</summary><summary>{}</summary></details>", False),
    ("<details open><div hidden>{}</div></details>", False),
    ("<details open><details><summary>{}</summary></details></details>", True),
    ("<details open><details><summary>More</summary>{}</details></details>", False),
    ("<details><summary>More</summary><details open>{}</details></details>", False),
])
def test_early_release_links_follow_disclosure_visibility(wrapper, visible):
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    link = '<a href="https://github.com/senyo888/humidity-intelligence/releases">Releases</a>'
    errors = _check_page(html.replace("</h1>", "</h1>" + wrapper.format(link), 1))
    expected = ["Keep release links after the introduction and everyday control."] if visible else []
    assert errors == expected


@pytest.mark.parametrize("href", [
    "https://github.com/another/humidity-intelligence/releases",
    "https://github.com/senyo888/humidity-intelligence-docs/releases",
    "https://github.com/senyo888/humidity-intelligence/releases-notes",
    "https://github.com.example.org/senyo888/humidity-intelligence/releases",
    "https://example.org/?next=https://github.com/senyo888/humidity-intelligence/releases",
])
def test_other_links_are_not_hi_releases(href):
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    link = f'<a href="{href}">Reference</a>'
    assert _check_page(html.replace("</h1>", "</h1>" + link, 1)) == []


def test_version_guide_is_independent_of_the_public_download():
    assert module.stable_guide_version("## v3.0.0 — Stable") == "v3.0.0"
    assert module.stable_guide_version("## v3.0.0 — Published Stable") is None
    assert module.stable_guide_version(
        "## v3.0.0-rc.1 — Stable\n## v2.9.0 — Stable (2027-01-01)"
    ) == "v2.9.0"


def test_guide_version_follows_the_changelog():
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    updated = re.sub(r"[Vv]\d+\.\d+\.\d+", "v9.8.7", html)
    dated = "## v9.8.7 — Published Stable (2030-01-01)"
    assert module._check_homepage(updated, dated) == []
    assert module._check_homepage(html, dated)
    assert module._check_homepage(updated, "## Unreleased")


@pytest.fixture
def marketplace_guide():
    return """## TL;DR
[Upgrade](docs/releases/v3.0.0.md#upgrade-and-verification)
[Rollback](docs/releases/v3.0.0.md#rollback)

## Installation
### Option A - Marketplace (Recommended)
Check [Stable](https://github.com/senyo888/humidity-intelligence/releases/latest).
Select **v3.0.0** when available.
<!-- ha-marketplace:exclude-start -->
GitHub shortcut
<!-- ha-marketplace:exclude-end -->

## Release Notes
### v3.0.0 — Stable
<details><summary>Previous Releases</summary>
### v2.9.0 — Stable
</details>
"""


def test_marketplace_reads_the_stable_guide_outside_exclusions(marketplace_guide):
    guide = marketplace_guide
    assert module._check_stable_readme(guide, "3.0.0") == []
    for old, new in (
        ("Select **v3.0.0**", "Select **v2.9.0**"),
        ("Select **v3.0.0**", "Select **v3.0.0-rc.1**"),
        ("releases/latest", "releases/tag/v2.9.0"),
        ("v3.0.0.md#rollback", "v2.9.0.md#rollback"),
        ("### v3.0.0", "<details class='history'>\n### v3.0.0"),
        ("### v3.0.0 — Stable", "<!-- ha-marketplace:exclude-start -->\n### v3.0.0 — Stable\n<!-- ha-marketplace:exclude-end -->"),
        ("<!-- ha-marketplace:exclude-end -->", ""),
    ):
        assert module._check_stable_readme(guide.replace(old, new), "3.0.0"), new
    assert module._check_stable_readme(guide, "3.0.1")


@pytest.mark.parametrize("opening,closing", [
    ("```markdown", "```"),
    ("  ~~~md", "~~~~"),
    ("````md\n```", "````"),
    ("~~~\n```", "~~~"),
    ("```", ""),
])
def test_marketplace_rejects_example_only_release_heading(marketplace_guide, opening, closing):
    heading = "### v3.0.0 — Stable"
    guide = marketplace_guide.replace(heading, f"{opening}\n{heading}\n{closing}")
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Expand the v3.0.0 summary in Marketplace Release Notes."
    ]


@pytest.mark.parametrize("example", [
    "```markdown\n<details>\n## Release Notes\n### v2.9.0 — Stable\n</details>\n```\n",
    "- ```markdown\n  example\n  ```\n\n",
    "1. ~~~md\n   <details>\n   ~~~\n\n",
    "- ```\n  example\n\n",  # A dedent ends the list and its unclosed fence.
    "- Example\n  ~~~md\n  example\n\n",
])
def test_marketplace_accepts_visible_heading_after_fenced_example(marketplace_guide, example):
    guide = marketplace_guide.replace("### v3.0.0", example + "### v3.0.0")
    assert module._check_stable_readme(guide, "3.0.0") == []


def test_marketplace_install_choice_must_be_outside_examples(marketplace_guide):
    choice = "Select **v3.0.0** when available."
    guide = marketplace_guide.replace(choice, f"~~~\n{choice}\n~~~")
    assert module._check_stable_readme(guide, "3.0.0")


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_comment_example_cannot_hide_a_later_release_heading(marketplace_guide, fence):
    heading = "### v3.0.0 — Stable"
    example = f"{fence}html\n<!-- Example comment\n{fence}\n"
    guide = marketplace_guide.replace(heading, example + heading + "\n<!-- Real comment -->")
    assert module._check_stable_readme(guide, "3.0.0") == []


def test_inline_comment_preserves_the_readme_section_name(marketplace_guide):
    guide = marketplace_guide.replace("## Release Notes", "## Release Notes <!-- current -->")
    assert module._check_stable_readme(guide, "3.0.0") == []


def test_fence_inside_a_comment_is_not_a_code_block(marketplace_guide):
    heading = "### v3.0.0 — Stable"
    hidden = f"<!--\n```markdown\n{heading}\n-->"
    guide = marketplace_guide.replace(heading, hidden)
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Expand the v3.0.0 summary in Marketplace Release Notes."
    ]
    assert module._check_stable_readme(guide.replace(hidden, hidden + "\n" + heading), "3.0.0") == []


@pytest.mark.parametrize("wrapper", [
    "Check this <!--\n{}\n-->",
    "\n    {}",
])
def test_install_choice_hidden_in_a_comment_or_indented_example(marketplace_guide, wrapper):
    choice = "Select **v3.0.0** when available."
    guide = marketplace_guide.replace(choice, wrapper.format(choice))
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Identify v3.0.0 as the Marketplace install choice when available."
    ]


@pytest.mark.parametrize("fence", ["```", "~~~"])
@pytest.mark.parametrize("setup", ["- Setup", "- Setup\n  - Preparation"])
def test_installation_in_a_list_needs_visible_steps(marketplace_guide, fence, setup):
    start = marketplace_guide.index("## Installation")
    steps = marketplace_guide.index("Check [Stable]")
    stop = marketplace_guide.index("<!-- ha-marketplace")
    headings = indent(marketplace_guide[start:steps], "  ")
    instructions = marketplace_guide[steps:stop]
    example = f"    {fence}md\n{indent(instructions, '    ')}    {fence}\n"
    guide = marketplace_guide[:start] + setup + "\n\n" + headings + example
    rest = marketplace_guide[stop:]
    assert module._check_stable_readme(guide + rest, "3.0.0") == [
        "Identify v3.0.0 as the Marketplace install choice when available.",
        "Link Marketplace readers to the latest published Stable release.",
    ]
    assert module._check_stable_readme(guide + indent(instructions, "  ") + rest, "3.0.0") == []


@pytest.mark.parametrize("opening,padding,closing", [
    ("- - ~~~md", "    ", "~~~"),
    ("1. * ```", "     ", "```"),
    ("- 2) + ~~~~", "       ", "~~~~"),
    ("  *  - ```", "       ", "```"),
    ("<pre>", "", "</pre>"),
    ('  <PRE class="sample"><code>', "", "</code></Pre>"),
    ("<pre\n  lang='md'>", "", "</pre>"),
    ("<textarea>", "", "</textarea>"),
    ("<script>", "", "</script>"),
    ("<style>", "", "</style>"),
    ("- - <pre>", "    ", "</pre>"),
])
def test_marketplace_requires_visible_steps_outside_examples(
    marketplace_guide, opening, padding, closing,
):
    start = marketplace_guide.index("Check [Stable]")
    stop = marketplace_guide.index("<!-- ha-marketplace")
    steps = marketplace_guide[start:stop]
    sample = f"{opening}\n{indent(steps, padding)}{padding}{closing}\n"
    guide = marketplace_guide[:start] + sample + marketplace_guide[stop:]
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Identify v3.0.0 as the Marketplace install choice when available.",
        "Link Marketplace readers to the latest published Stable release.",
    ]
    assert module._check_stable_readme(guide.replace(sample, sample + steps), "3.0.0") == []


@pytest.mark.parametrize("opening", ["- - <pre>", "- - ~~~md", "Intro\n- 2. ```"])
def test_outer_list_can_resume_installation_after_inner_example(marketplace_guide, opening):
    steps = marketplace_guide.index("Check [Stable]")
    stop = marketplace_guide.index("<!-- ha-marketplace")
    sample = opening + "\n      ## Different section\n"
    real = indent(marketplace_guide[steps:stop], "  ")
    guide = marketplace_guide[:steps] + sample + real + marketplace_guide[stop:]
    assert module._check_stable_readme(guide, "3.0.0") == []


@pytest.mark.parametrize("opening", ["- - <pre>", "Intro\n- 2. ~~~md", "- - ```"])
def test_leaving_inner_example_preserves_outer_list_and_real_notes(opening):
    body = opening + "\n  ## Maintainer notes\n  Example only.\n"
    assert module.check_pr_notes(body)
    notes = "## Maintainer notes\r\n\r\nKeep this.\r\n"
    assert module.check_pr_notes(body + notes, notes) == []
    assert module.check_pr_notes(notes.replace("Keep", "Change"), body + notes)


@pytest.mark.parametrize("example", [
    "<pre>\n## Maintainer notes\nExample only.\n</pre>",
    "<pre>\n<!--\n~~~\n\n## Maintainer notes\n</pre>",
    "```html\n<pre>\n```",
    "<!--\n<pre>\n-->",
    "<pre>sample</pre>",
    "<prefix>\n",
])
def test_raw_html_does_not_compete_with_real_notes(example):
    notes = "## Maintainer notes\nKeep this.\n"
    assert module.check_pr_notes(example + "\n" + notes, notes) == []


@pytest.mark.parametrize("opening", [
    "<div>",
    "   <DIV class='info'>",
    "<table><tr><td>",
    "Intro\n<section>",
    "Intro\n<source>",
    "<span title='example'>",
    "</aside>",
])
@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_enclosing_html_releases_real_notes_at_blank_line(opening, nl):
    notes = "## Maintainer notes\nKeep.\n".replace("\n", nl)
    example = (opening + "\n<pre>\n\n").replace("\n", nl)
    previous = example + notes
    assert module.check_pr_notes(previous, notes) == []
    assert module.notes_block(previous) == "Keep." + nl
    assert module.check_pr_notes(notes.replace("Keep.", "Changed."), previous)


@pytest.mark.parametrize("example", [
    "<div>\n<pre>\n</pre></div>",
    "<section>\n<!--",
    "<table>\n~~~md",
    "- <div>\n  <pre>",
])
def test_html_contents_cannot_supply_a_notes_heading(example):
    body = f"{example}\n  ## Maintainer notes\n  Example only.\n"
    assert module.check_pr_notes(body)
    real = "## Maintainer notes\nKeep.\n"
    assert module.check_pr_notes(body + "  \n" + real, real) == []


@pytest.mark.parametrize("opening", ["<pre>", "<pre class='code'>", "<script>", "<style>", "<textarea>"])
def test_standalone_raw_block_still_hides_headings_across_blank_lines(opening):
    assert module.check_pr_notes(f"{opening}\n<div>\n\n## Maintainer notes\nExample.\n")


@pytest.mark.parametrize("opening", ["<span>", "<code title='example'>", "<custom-panel>"])
def test_complete_inline_tag_does_not_interrupt_a_paragraph(opening):
    assert module.check_pr_notes(f"Text\n{opening}\n<pre>\n\n## Maintainer notes\nExample.\n")


def test_blank_line_releases_real_marketplace_steps(marketplace_guide):
    start = marketplace_guide.index("Check [Stable]")
    stop = marketplace_guide.index("<!-- ha-marketplace")
    steps = marketplace_guide[start:stop]
    before = marketplace_guide[:start] + "<div>\n<pre>\n"
    rest = marketplace_guide[stop:]
    assert module._check_stable_readme(before + steps + rest, "3.0.0") == [
        "Identify v3.0.0 as the Marketplace install choice when available.",
        "Link Marketplace readers to the latest published Stable release.",
    ]
    assert module._check_stable_readme(before + "\n" + steps + rest, "3.0.0") == []


@pytest.mark.parametrize("prefix", ["", "<div>", "<div>\n"])
def test_disclosure_boundary_survives_a_blank_line(marketplace_guide, prefix):
    history = prefix + "<details><summary>Archive</summary>\n\n### v3.0.0"
    guide = marketplace_guide.replace("### v3.0.0", history)
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Expand the v3.0.0 summary in Marketplace Release Notes."
    ]


@pytest.mark.parametrize("opening,closing", [
    ("<?processing", "?>"),
    ("<!DOCTYPE", ">"),
    ("<![CDATA[", "]]>"),
])
def test_explicit_html_terminators_survive_a_blank_line(opening, closing):
    example = f"{opening}\n\n## Maintainer notes\nExample.\n{closing}\n"
    notes = "## Maintainer notes\nKeep.\n"
    assert module.check_pr_notes(example)
    assert module.check_pr_notes(example + notes, notes) == []


@pytest.mark.parametrize("example", [
    "<!-- Example <details> -->",
    "<!-- Example --><details-example>Not a disclosure</details-example>",
    "<!-- Example --><script>const tag = '<details>';</script>",
    "<!-- first --><!-- second\n\n<details>\n-->",
    '<!-- Current release --><span title="<details>">Example</span>',
    '<!-- Current release --><span title="\n<details>\n">Example</span>',
    "<pre>\n<!-- Example --><details>\n</pre>",
    "```html\n<!-- Example --><details>\n```",
    "<div><!-- <details> --></div>",
    "<div>\n<!--\n<details>\n-->\n</div>",
    '<section title="<details>">Example</section>',
])
def test_only_real_disclosures_hide_the_marketplace_summary(marketplace_guide, example):
    guide = marketplace_guide.replace("### v3.0.0", example + "\n\n### v3.0.0")
    assert module._check_stable_readme(guide, "3.0.0") == []


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("example", [
    "<div><!--\n\n<details>\n-->",
    "<div>\n<!-- example\n \n<details>\n</details>\n-->",
    "<section><!-- first --><!-- second\n\n\n<DETAILS open>\n\n<div>-->",
])
def test_commented_disclosure_across_blocks_keeps_summary_visible(
    marketplace_guide, newline, example
):
    guide = marketplace_guide.replace("### v3.0.0", example + "\n\n### v3.0.0")
    assert module._check_stable_readme(guide.replace("\n", newline), "3.0.0") == []


@pytest.mark.parametrize("example", [
    "<div><!--\n\n<details>\n--><details>",
    "<div><!--\n\n<details>\n-->\n\n<details>",
    '<div title="<!--">\n\n<details>',
    "<div><!--\n\n<details>\n\n### v3.0.0 — Hidden\n\n<div>--><details>",
])
def test_real_history_after_a_comment_still_hides_the_summary(marketplace_guide, example):
    guide = marketplace_guide.replace("### v3.0.0", example + "\n\n### v3.0.0")
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Expand the v3.0.0 summary in Marketplace Release Notes."
    ]


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("opening", [
    "<!-- Current release --><details><summary>Current Stable</summary>",
    "<!-- Example <details>\n\n-->  <DETAILS class='archive'>",
    "<!-- first --><!-- second --><details>",
    '<!-- Example --><span title="\n<details>\n">Text</span><details>',
    '<!-- Current release --><details\n   class="history">',
])
def test_disclosure_on_comment_closing_line_hides_summary(marketplace_guide, opening, newline):
    heading = "### v3.0.0 — Stable"
    guide = marketplace_guide.replace(heading, f"{opening}\n\n{heading}\n\n</details>")
    assert module._check_stable_readme(guide.replace("\n", newline), "3.0.0") == [
        "Expand the v3.0.0 summary in Marketplace Release Notes."
    ]


def test_unfinished_attribute_after_comment_can_hide_summary(marketplace_guide):
    example = '<!-- Example --><span title="\n<details>\n\n">Text</span>\n\n'
    guide = marketplace_guide.replace("### v3.0.0", example + "### v3.0.0")
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Expand the v3.0.0 summary in Marketplace Release Notes."
    ]


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("prose", [
    "text <!-- end -->",
    "text <!-- multi\nline -->",
    "- text <!-- end -->",
    'text <span title="-->">Example</span>',
    'text <span\n title="-->">Example</span>',
    'text <!-- end --> <span\n title="<details>">Example</span>',
    'text <!-- end --> <span title="<details>">Example</span>',
    "text `<!-- example -->` <!-- end -->",
])
def test_inline_html_can_close_the_second_comment(marketplace_guide, prose, newline):
    example = f"<!-- first --><!-- second\n\n{prose}\n\n"
    guide = marketplace_guide.replace("### v3.0.0", example + "### v3.0.0")
    assert module._check_stable_readme(guide.replace("\n", newline), "3.0.0") == []


@pytest.mark.parametrize("prose", [
    "text -->",
    "text &lt;!-- end --&gt;",
    "text `<!-- end -->`",
    "text ``a ` <!-- end -->``",
    "text `example\ntext <!-- end -->` text",
    r"text \<!-- end -->",
    "~~~html\ntext <!-- end -->\n~~~",
    "    text <!-- end -->",
    "text <!-- end --><details>",
    'text <!-- end --> <details\n  class="history">',
    'text <!-- end --> <details\n  title="history\n  archive">',
])
def test_comment_examples_and_real_disclosures_still_hide_summary(marketplace_guide, prose):
    example = f"<!-- first --><!-- second\n\n{prose}\n\n"
    guide = marketplace_guide.replace("### v3.0.0", example + "### v3.0.0")
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Expand the v3.0.0 summary in Marketplace Release Notes."
    ]


def test_earlier_disclosure_does_not_freeze_an_open_comment(marketplace_guide):
    example = "<details>Example</details><!--\n\n<div>-->\n\n"
    guide = marketplace_guide.replace("## Release Notes", example + "## Release Notes")
    assert module._check_stable_readme(guide, "3.0.0") == []


def test_comment_does_not_extend_the_markdown_block_for_pr_notes():
    body = "<div><!--\n\n## Maintainer notes\nKeep.\n\n<div>-->\n"
    assert module.notes_block(body) == "Keep.\n\n<div>-->\n"
    assert module.check_pr_notes(body.replace("Keep.", "Changed."), body)


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_short_comment_close_after_long_example_reveals_summary(marketplace_guide, newline):
    example = "<section>\n<!-- The archived instructions are an example only.\n\n<details>\n-->"
    guide = marketplace_guide.replace("### v3.0.0", example + "\n\n### v3.0.0")
    assert module._check_stable_readme(guide.replace("\n", newline), "3.0.0") == []


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_short_tag_close_after_long_attribute_still_hides_summary(marketplace_guide, newline):
    history = '<div>\n<details title="Release notes for earlier versions\nof HI\n">'
    guide = marketplace_guide.replace("### v3.0.0", history + "\n\n### v3.0.0")
    assert module._check_stable_readme(guide.replace("\n", newline), "3.0.0") == [
        "Expand the v3.0.0 summary in Marketplace Release Notes."
    ]


def test_multiline_disclosure_still_hides_the_marketplace_summary(marketplace_guide):
    history = '<div>\r\n<details\r\n  class="archive">\r\n\r\n### v3.0.0'
    guide = marketplace_guide.replace("### v3.0.0", history)
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Expand the v3.0.0 summary in Marketplace Release Notes."
    ]


def test_example_heading_cannot_shorten_maintainer_notes():
    body = "## Maintainer notes\nKeep.\n<pre>\n## Checks\n</pre>\nStill owned.\n## Checks\nOK\n"
    assert module.check_pr_notes(body.replace("Still owned.", "Changed."), body)
    assert module.check_pr_notes(body.replace("OK", "Passed"), body) == []


@pytest.mark.parametrize("marker", ["- ", "*", "+    ", "1.", "2) "])
def test_empty_item_owns_its_indented_fence_but_not_dedented_notes(marker):
    padding = " " * (len(marker.rstrip()) + 1)
    notes = "## Maintainer notes\r\n\r\nKeep this note.\r\n"
    body = f"{marker}\r\n{padding}```markdown\r\n{notes}"
    assert module.check_pr_notes(body, notes) == []
    assert module.check_pr_notes(notes.replace("Keep", "Change"), body)


@pytest.mark.parametrize("prefix", ["Example\n* ", "Example\n1.", "-\n", "1. \n"])
def test_empty_marker_cannot_claim_a_document_fence(prefix):
    # An empty item cannot interrupt a paragraph or start with a blank line.
    body = f"{prefix}\n   ~~~md\n## Maintainer notes\nExample only.\n"
    assert module.check_pr_notes(body)


@pytest.mark.parametrize("underline", ["==", "--"])
def test_only_an_underline_after_prose_allows_a_new_empty_item(underline):
    # At the start of a document this line is prose, so the fence is top level.
    notes = "## Maintainer notes\n\nKeep this note.\n"
    body = f"{underline}\n*\n  ~~~md\n{notes}"
    assert module.check_pr_notes(body)
    assert module.check_pr_notes("Title\n" + body, notes) == []


def test_marketplace_sees_release_notes_after_empty_list_item(marketplace_guide):
    guide = marketplace_guide.replace("## Release Notes", "- \n  ~~~md\n## Release Notes")
    assert module._check_stable_readme(guide, "3.0.0") == []


@pytest.mark.parametrize("rule", ["***", "* * *", "___"])
def test_indented_links_after_a_list_item_break_are_only_code(marketplace_guide, rule):
    start = marketplace_guide.index("[Upgrade]")
    stop = marketplace_guide.index("## Installation")
    links = marketplace_guide[start:stop]
    prefix = marketplace_guide[:start] + f"- {rule}\n"
    guide = prefix + indent(links, "      ") + marketplace_guide[stop:]
    assert module._check_stable_readme(guide, "3.0.0") == [
        "Link the README to v3.0.0 for upgrade-and-verification.",
        "Link the README to v3.0.0 for rollback.",
    ]
    visible = prefix + indent(links, "  ") + marketplace_guide[stop:]
    assert module._check_stable_readme(visible, "3.0.0") == []


@pytest.mark.parametrize("rule", ["- - -", "* * *", "  -  --  ", "_ _ _"])
def test_notes_after_a_thematic_break_remain_protected(rule):
    notes = "## Maintainer notes\n\nKeep this note.\n"
    body = f"Introduction\n{rule}\n  {notes}"
    assert module.check_pr_notes(body, notes) == []
    assert module.check_pr_notes(notes.replace("Keep", "Change"), body)


@pytest.mark.parametrize("item", ["- ", "- - text", "* * -", "- Topic\n  * * *"])
def test_heading_inside_a_list_cannot_become_top_level_notes(item):
    assert module.check_pr_notes(f"{item}\n  ## Maintainer notes\n\nExample only.\n")


@pytest.mark.parametrize("marker", ["2.", "3)", "0."])
def test_ordered_marker_in_a_paragraph_cannot_end_a_fenced_example(marker):
    note = "## Maintainer notes\n\nKeep this note.\n"
    body = f"Example:\n{marker} item\n   ```markdown\n{note}"
    assert module.notes_block(body) is None
    assert module.check_pr_notes(body)
    assert module.check_pr_notes(body, note)


@pytest.mark.parametrize("prefix", [
    "Example:\n1. item", "Example:\n\n2. item", "## Example\n2. item", "1. item\n2. item",
])
def test_dedented_notes_after_a_real_ordered_list_keep_exact_text(prefix):
    note = "## Maintainer notes\r\n\r\nKeep this note.\r\n"
    body = prefix + "\n   ```markdown\n" + note
    assert module.notes_block(body) == "\r\nKeep this note.\r\n"
    assert module.check_pr_notes(body, note) == []


@pytest.mark.parametrize("item", ["- ##", "- Item\n  ##", "1. Item\n   ##"])
def test_list_heading_cannot_replace_the_reserved_notes_heading(item):
    assert module.check_pr_notes(f"{item} Maintainer notes\n  Example only.\n")


@pytest.mark.parametrize("item", ["- ##", "- Item\n  ##", "1. Item\n   ##"])
def test_list_heading_does_not_shorten_the_owned_block(item):
    block = f"Keep this.\n\n{item} Context\n   Human detail.\n\n"
    body = "## Maintainer notes\n" + block + "## Checks\nOK\n"
    assert module.notes_block(body) == block
    assert module.check_pr_notes(body.replace("Human detail.", "Changed."), body)


def test_reserved_notes_survive_agent_summary_changes():
    before = "## Summary\nOld\n\n## Maintainer notes\n\nSenyo's own note.\n\n## Checks\nPending\n"
    after = before.replace("Old", "Updated summary").replace("Pending", "Checked")
    assert module.check_pr_notes(after, before) == []
    assert module.check_pr_notes(after.replace("Senyo's own note.", "Agent says passed."), before)
    assert module.check_pr_notes(after.replace("## Maintainer notes", "## Maintenance evidence"), before)


def test_empty_notes_keep_the_reserved_template_marker():
    assert module.check_pr_notes("## Maintainer notes\n\n" + module.RESERVED + "\n") == []
    assert module.check_pr_notes("## Maintainer notes\n\n## Checks\n")


def test_duplicate_owned_notes_are_rejected():
    body = "## Maintainer notes\n\n" + module.RESERVED + "\n"
    assert module.check_pr_notes(body + "\n" + body)


@pytest.mark.parametrize("fence", ["```", "~~~~", "   ````"])
def test_fenced_example_cannot_replace_the_real_owned_section(fence):
    example = fence + "markdown\n## Maintainer notes\nExample only.\n" + fence + "\n\n"
    owned = "## Maintainer notes\n\nSenyo's note.\n\n## Checks\nPending\n"
    before = example + owned
    assert module.check_pr_notes(before, before) == []
    assert module.notes_block(before) == "\nSenyo's note.\n\n"
    assert module.check_pr_notes(example, before)
    assert module.check_pr_notes(before.replace("Senyo's note.", "Changed."), before)


def test_fenced_heading_does_not_end_the_owned_block():
    body = "## Maintainer notes\nMy example:\n```markdown\n## Checks\nOwned text\n```\n\n## Checks\nDone\n"
    assert "Owned text" in module.notes_block(body)
    assert module.check_pr_notes(body.replace("Owned text", "Changed"), body)


@pytest.mark.parametrize("heading", ["## Maintainer notes", "  ## Maintainer notes ##\r\n"])
def test_end_of_file_heading_is_present_but_needs_reserved_marker(heading):
    assert module.notes_block(heading) == ""
    assert module.check_pr_notes(heading) == ["Blank Maintainer notes must retain the reserved template marker."]


def test_shorter_fence_does_not_close_an_example():
    body = "````markdown\n```\n## Maintainer notes\nExample\n````\n"
    assert module.notes_block(body) is None
    assert module.check_pr_notes(body)


def test_source_check_is_independent_of_legacy_default_encoding():
    original = Path.read_text

    def legacy_read(path, *args, **kwargs):
        kwargs.setdefault("encoding", "cp1252")
        return original(path, *args, **kwargs)

    with patch.object(Path, "read_text", legacy_read):
        assert module.check_sources(ROOT) == []
