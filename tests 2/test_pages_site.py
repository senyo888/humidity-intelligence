"""Regression checks for the GitHub Pages SEO landing site."""

from __future__ import annotations

from html.parser import HTMLParser
import importlib.util
import json
import pathlib
import re
import runpy
import shlex
import subprocess
import tempfile
import unittest
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET


ROOT = pathlib.Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
spec = importlib.util.spec_from_file_location("presentation", ROOT / "scripts/check_release_presentation.py")
presentation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(presentation)


def stable_guide() -> str:
    version = presentation.stable_guide_version((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    if not version:
        raise AssertionError("Missing Stable guide version")
    return version


PAGES_URL = "https://senyo888.github.io/humidity-intelligence/"
INSPECTOR_URL = f"{PAGES_URL}inspector/"
INSPECTOR_SOURCE = SITE / "inspector"
GUIDE_ROUTES = {
    "guides/humidity-air-quality-control/",
    "guides/condensation-mould-risk/",
    "guides/stability-score/",
    "guides/ventilation-guidance/",
    "guides/hi-mcp/",
}


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.images: list[str] = []
        self.meta: dict[str, str] = {}
        self.canonical: str | None = None
        self.structured_data: list[str] = []
        self.title_parts: list[str] = []
        self.resources: list[str] = []
        self.ids: list[str] = []
        self._in_json_ld = False
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.append(values["id"])
        if tag == "link" and values.get("rel") in {"stylesheet", "icon"}:
            self.resources.append(values["href"])
        if tag == "a" and values.get("href"):
            self.links.append(values["href"] or "")
        if tag == "img" and values.get("src"):
            self.images.append(values["src"] or "")
        if tag == "meta":
            key = (
                values.get("name")
                or values.get("property")
                or values.get("http-equiv")
            )
            content = values.get("content")
            if key and content:
                self.meta[key] = content
        if tag == "link" and values.get("rel") == "canonical":
            self.canonical = values.get("href")
        if tag == "title":
            self._in_title = True
        if tag == "script" and values.get("type") == "application/ld+json":
            self._in_json_ld = True

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._in_json_ld:
            self.structured_data.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        if tag == "script":
            self._in_json_ld = False

    @property
    def title(self) -> str:
        return "".join(self.title_parts).strip()


def parse_index() -> tuple[str, PageParser]:
    html = (SITE / "index.html").read_text(encoding="utf-8")
    parser = PageParser()
    parser.feed(html)
    return html, parser


def parse_inspector() -> tuple[str, PageParser]:
    html = (INSPECTOR_SOURCE / "index.html").read_text(encoding="utf-8")
    parser = PageParser()
    parser.feed(html)
    return html, parser


def referenced_site_assets(parser: PageParser) -> set[str]:
    styles = (SITE / "styles.css").read_text(encoding="utf-8")
    css_assets = set(re.findall(r"url\([\"']?([^\"')]+)", styles))
    return set(parser.images) | {asset for asset in css_assets if asset.startswith("assets/")}


class PagesSiteTests(unittest.TestCase):
    def test_pages_site_has_required_seo_metadata(self) -> None:
        _html, parser = parse_index()

        self.assertEqual(
            parser.title,
            "Humidity Intelligence | Home Assistant Humidity & Air Quality Control",
        )
        self.assertEqual(parser.canonical, PAGES_URL)
        self.assertEqual(parser.meta.get("robots"), "index,follow")
        self.assertNotIn("noindex", " ".join(parser.meta.values()).lower())
        self.assertIn("humidity and air quality", parser.meta["description"].lower())
        self.assertIn("Home Assistant", parser.meta["description"])
        self.assertEqual(parser.meta["og:url"], parser.canonical)
        for channel in ("og", "twitter"):
            self.assertEqual(parser.meta[f"{channel}:title"], parser.title)
            self.assertEqual(parser.meta[f"{channel}:description"], parser.meta["description"])

    def test_homepage_introduces_the_integration_and_score_before_releases(self) -> None:
        html, _parser = parse_index()
        hero = html.split('<section class="hero"', 1)[1].split("</section>", 1)[0]
        stability = html.split('id="stability"', 1)[1].split("</section>", 1)[0]
        self.assertIn('<h1 id="hero-title">Humidity Intelligence</h1>', hero)
        self.assertIn('class="hero-logo" src="assets/logo.png"', hero)
        self.assertNotIn('release_banner/', hero)
        self.assertIn('href="guides/stability-score/"', stability)
        archive = (SITE / "guides/stability-score/index.html").read_text(encoding="utf-8")
        self.assertIn('src="../../assets/release_banner/v2.1_release.png"', archive)
        self.assertIn('class="pause-motion"', archive)
        self.assertEqual(archive.count('class="led-layer"'), 1)
        self.assertNotIn('class="led-layer"', html)
        release_art = html.index('src="assets/release_banner/v2.3_hi-mcp.png"')
        archive_art = html.index('src="assets/release_banner/v2.2_ventilation-guidance.jpg"')
        self.assertLess(html.index('id="ventilation"'), archive_art)
        self.assertLess(html.index('<section class="hero"'), release_art)
        self.assertLess(release_art, html.index('id="ventilation"'))
        sections = re.findall(r"<section\b[^>]*>", html)
        self.assertIn('class="hero"', sections[0])
        self.assertIn('id="about"', sections[1])
        self.assertIn('id="stability"', sections[2])
        self.assertLess(html.index('id="inside"'), release_art)
        self.assertLess(html.index('id="stability"'), html.index('id="harmonization"'))
        self.assertLess(html.index('id="hi-mcp"'), html.index('class="release-status"'))

    def test_pages_site_has_search_discovery_structured_data(self) -> None:
        _html, parser = parse_index()
        self.assertTrue(parser.structured_data)

        payload = json.loads("".join(parser.structured_data))
        graph = payload.get("@graph", [])
        graph_types = {entry.get("@type") for entry in graph}

        self.assertEqual(payload.get("@context"), "https://schema.org")
        self.assertIn("WebSite", graph_types)
        self.assertIn("SoftwareSourceCode", graph_types)
        website = next(entry for entry in graph if entry["@type"] == "WebSite")
        self.assertEqual(website["name"], parser.meta["og:site_name"])
        self.assertEqual(website["headline"], parser.title)
        self.assertEqual(website["description"], parser.meta["description"])
        self.assertEqual(website["url"], parser.canonical)
        self.assertIn(
            "https://github.com/senyo888/Humidity-Intelligence",
            json.dumps(payload),
        )

    def test_gallery_displays_full_mobile_and_tablet_cards(self) -> None:
        html, _ = parse_index()
        gallery = html.split('id="dashboards"', 1)[1].split("</section>", 1)[0]
        visible = PageParser()
        visible.feed(gallery.split("<details", 1)[0])
        for layout, extension in (("mobile", "jpg"), ("tablet", "png")):
            asset = f"assets/ui/v2.2/{layout}-dashboard.{extension}"
            with self.subTest(layout=layout):
                self.assertIn(asset, visible.images)
                self.assertIn(asset, visible.links)

    def test_pages_site_routes_to_canonical_public_sources(self) -> None:
        html, parser = parse_index()
        required_targets = {
            "https://my.home-assistant.io/redirect/hacs_repository/?owner=senyo888&repository=humidity-intelligence&category=integration",
            "https://github.com/senyo888/Humidity-Intelligence#installation",
            "https://github.com/senyo888/Humidity-Intelligence/releases",
            "https://github.com/senyo888/Humidity-Intelligence/wiki",
            "https://github.com/senyo888/Humidity-Intelligence/wiki/UI-Gallery",
            "https://github.com/senyo888/Humidity-Intelligence/tree/main/ui-gallery",
            "https://github.com/sponsors/senyo888",
        }

        self.assertIn('id="support"', html)
        self.assertIn("Support Humidity Intelligence", html)
        self.assertTrue(required_targets.issubset(set(parser.links)))
        inspector_links = [link for link in parser.links if link == "inspector/"]
        self.assertEqual(len(inspector_links), 1)
        self.assertEqual(urljoin(PAGES_URL, inspector_links[0]), INSPECTOR_URL)

    def test_referenced_site_assets_are_public_and_copied_by_workflow(self) -> None:
        html, parser = parse_index()
        normalized_html = " ".join(html.split())
        workflow = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
        assets = referenced_site_assets(parser)

        self.assertIn("assets/logo.png", parser.images)
        self.assertIn("assets/site/github-pages-hero.png", assets)
        self.assertIn("assets/first-interaction-welcome.png", assets)
        self.assertIn("assets/release_banner/v2.2_ventilation-guidance.jpg", parser.images)
        self.assertIn("assets/release_banner/v2.3_hi-mcp.png", parser.images)
        self.assertEqual(parser.images.count("assets/release_banner/v2.3_hi-mcp.png"), 1)
        self.assertIn("Home Assistant 2026.11 Harmonization", html)
        self.assertIn(f"{stable_guide()} ·", normalized_html)
        self.assertIn('class="release-badge badge-release" href="https://github.com/senyo888/humidity-intelligence/releases/latest"', html)
        self.assertIn("redirect/marketplace_repository/", html)
        self.assertIn("releases/tag/v2.1.2", html)
        self.assertIn("releases/tag/v2.1.1", html)
        self.assertIn("release-packaging.md#earlier-versions-and-current-evidence-limits", html)
        self.assertNotIn("Install from GitHub", html)
        self.assertIn("Open legacy HACS", html)

        for asset in assets:
            with self.subTest(asset=asset):
                source_asset = ROOT / asset
                self.assertTrue(source_asset.exists(), f"{source_asset} is missing")
                self.assertIn(f"cp {asset}", workflow)

    def test_current_release_and_discussion_are_visible_before_archived_material(self) -> None:
        discussion = "https://github.com/senyo888/humidity-intelligence/discussions/181"
        html, _ = parse_index()
        feature = html.split('id="hi-mcp"', 1)[1].split("</section>", 1)[0]
        self.assertIn(f'href="{discussion}"', feature.split("<details", 1)[0])
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"]({discussion})", readme.split("## Contents", 1)[0])
        notes = readme.split("## Release Notes", 1)[1]
        current, previous = notes.split("<summary>Previous Releases</summary>", 1)
        self.assertIn(f"### {stable_guide()} ", current)
        self.assertNotIn("### v2.3.0 ", current)
        self.assertIn("### v2.3.0 ", previous)
        self.assertNotIn("### v2.2.0 ", current)
        self.assertIn("### v2.2.0 ", previous)

    def test_stable_card_upgrade_covers_the_last_superseded_revision(self) -> None:
        # The public upgrade path applies to saved cards, including final RC exports.
        # Check each front door separately so historical release text cannot satisfy it.
        version = stable_guide()
        guide = (ROOT / "docs" / "releases" / f"{version}.md").read_text(encoding="utf-8")
        self.assertIn("\n## Rollback\n", guide)
        updating = guide.split("## Upgrade and verification", 1)[1].split("\n## ", 1)[0].lower()
        cutoff = re.search(r"revision (\d+) or earlier", updating)
        current = re.search(r"layouts are \*{0,2}revision (\d+)", updating)
        self.assertIsNotNone(cutoff, "The upgrade guide should identify the affected saved revisions")
        self.assertIsNotNone(current, "The upgrade guide should identify the Mobile and Tablet revision")

        html, _ = parse_index()
        site_upgrade = html.split("Updating your home</p>", 1)[1].split("</div>", 1)[0]
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        readme_upgrade = readme.split("## TL;DR", 1)[1].split("---", 1)[0]
        highlights, installation = readme.split("## Current Release Highlights", 1)[1].split("## Installation", 1)
        self.assertIn(f"docs/releases/{version}.md", highlights)
        installation = installation.split("### ", 1)[0].lower()
        self.assertIn(f"revision {current[1]}", installation)
        self.assertIn(f"revision {cutoff[1]} or earlier", installation)
        component = ROOT / "custom_components/humidity_intelligence"
        manifest = json.loads((component / "manifest.json").read_text(encoding="utf-8"))
        if version == f"v{manifest['version']}":
            parse_metadata = runpy.run_path(str(ROOT / "scripts/check_ui_revision_governance.py"))["parse_metadata"]
            metadata = parse_metadata((component / "ui/revision.py").read_text(encoding="utf-8"))
            for layout in ("v2_mobile", "v2_tablet"):
                with self.subTest(layout=layout):
                    self.assertEqual(int(current[1]), metadata["UI_LAYOUT_REVISIONS"][layout])
                    older = sorted(metadata["UI_LAYOUT_SUPERSEDES"][layout])
                    self.assertEqual(len(older), int(cutoff[1]))
                    self.assertEqual(older, list(range(1, len(older) + 1)))
        for name, content in (("homepage", site_upgrade), ("README", readme_upgrade)):
            with self.subTest(surface=name):
                text = " ".join(re.sub(r"<[^>]+>|\*\*", "", content).lower().split())
                self.assertIn(f"revision {current[1]}", text)
                self.assertIn(f"revision {cutoff[1]} or earlier", text)
                for step in ("restart home assistant", "refresh the hi mappings", "re-export", "entire manual-card yaml"):
                    self.assertIn(step, text)
                path = f"docs/releases/{version}.md"
                if name == "homepage":
                    path = f"https://github.com/senyo888/humidity-intelligence/blob/main/{path}"
                for section in ("upgrade-and-verification", "rollback"):
                    self.assertIn(f"{path}#{section}", content)

    def test_pages_workflow_builds_validated_inspector_at_public_route(self) -> None:
        workflow = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
        expected_files = {
            "app.mjs",
            "handoff.mjs",
            "index.html",
            "inspection-session.mjs",
            "parser.mjs",
            "styles.css",
        }

        self.assertIn(
            "python3 scripts/build_hi_inspector.py _site/inspector",
            workflow,
        )
        self.assertIn("branches: [main]", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        for job in ("build", "deploy"):
            with self.subTest(job=job):
                self.assertRegex(
                    workflow,
                    rf"(?m)^  {job}:\n"
                    r"    if: github\.ref == 'refs/heads/main'$",
                )
        self.assertIn('"scripts/build_hi_inspector.py"', workflow)
        self.assertEqual(
            {path.name for path in INSPECTOR_SOURCE.iterdir() if path.is_file()},
            expected_files,
        )

    def test_public_inspector_is_noindex_canonical_and_zero_network_egress(self) -> None:
        html, parser = parse_inspector()
        normalized = " ".join(html.split())
        robots = set(parser.meta.get("robots", "").split(","))
        csp = parser.meta.get("Content-Security-Policy", "")

        self.assertEqual(parser.canonical, INSPECTOR_URL)
        self.assertEqual(parser.images, ["../assets/logo.png"])
        self.assertEqual(
            urljoin(INSPECTOR_URL, parser.images[0]),
            f"{PAGES_URL}assets/logo.png",
        )
        self.assertEqual(
            robots,
            {"noindex", "nofollow", "noarchive", "nosnippet"},
        )
        for directive in (
            "default-src 'none'",
            "img-src 'self'",
            "connect-src 'none'",
            "worker-src 'none'",
            "form-action 'none'",
            "base-uri 'none'",
        ):
            self.assertIn(directive, csp)
        self.assertNotIn("img-src 'none'", csp)
        workflow = (ROOT / ".github/workflows/pages.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "cp assets/logo.png _site/assets/logo.png",
            workflow,
        )
        self.assertIn(
            "Diagnostic contents remain in this browser tab.",
            normalized,
        )
        self.assertIn(
            "selected file contents remain in this tab",
            normalized,
        )
        self.assertIn(
            "Native Home Assistant diagnostics remain the preferred support",
            normalized,
        )

    def test_public_inspector_and_triage_share_one_version_contract(self) -> None:
        html = (INSPECTOR_SOURCE / "index.html").read_text(encoding="utf-8")
        handoff = (INSPECTOR_SOURCE / "handoff.mjs").read_text(encoding="utf-8")
        triage = (ROOT / "scripts" / "issue_triage.py").read_text(encoding="utf-8")

        html_version = re.search(
            r"Inspector version\s*<strong>([^<]+)</strong>",
            html,
        )
        handoff_version = re.search(
            r'export const INSPECTOR_VERSION = "([^"]+)";',
            handoff,
        )
        triage_version = re.search(
            r'HANDOFF_INSPECTOR_VERSION = "([^"]+)"',
            triage,
        )
        self.assertIsNotNone(html_version)
        self.assertIsNotNone(handoff_version)
        self.assertIsNotNone(triage_version)
        self.assertEqual(
            {
                html_version.group(1),
                handoff_version.group(1),
                triage_version.group(1),
            },
            {"0.3.0-beta.1"},
        )

    def test_sitemap_and_robots_allow_indexing_the_project_site(self) -> None:
        robots = (SITE / "robots.txt").read_text(encoding="utf-8")
        sitemap = SITE / "sitemap.xml"
        root = ET.parse(sitemap).getroot()
        namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [node.text for node in root.findall("sm:url/sm:loc", namespace)]

        self.assertIn("Allow: /", robots)
        self.assertIn(f"Sitemap: {PAGES_URL}sitemap.xml", robots)
        guide_urls = {
            urljoin(PAGES_URL, path.parent.relative_to(SITE).as_posix() + "/")
            for path in (SITE / "guides").glob("*/index.html")
        }
        self.assertEqual(guide_urls, {urljoin(PAGES_URL, route) for route in GUIDE_ROUTES})
        self.assertEqual(set(locs), {PAGES_URL} | guide_urls)
        self.assertEqual(len(locs), len(set(locs)))
        self.assertNotIn(INSPECTOR_URL, locs)

    def test_guides_have_unique_metadata_and_crawlable_home_links(self) -> None:
        html, home = parse_index()
        directory = PageParser()
        directory.feed(html.split('id="guides"', 1)[1].split("</section>", 1)[0])
        self.assertCountEqual(directory.links, GUIDE_ROUTES)
        titles = {home.title}
        descriptions = {home.meta["description"]}
        for path in sorted((SITE / "guides").glob("*/index.html")):
            with self.subTest(page=path.parent.name):
                html = path.read_text(encoding="utf-8")
                parser = PageParser()
                parser.feed(html)
                route = path.parent.relative_to(SITE).as_posix() + "/"
                canonical = urljoin(PAGES_URL, route)
                self.assertIn(route, home.links)
                self.assertEqual(parser.canonical, canonical)
                self.assertEqual(parser.meta["og:url"], canonical)
                self.assertEqual(parser.meta["robots"], "index,follow")
                self.assertEqual(parser.meta["og:title"], parser.title)
                self.assertEqual(parser.meta["twitter:title"], parser.title)
                self.assertEqual(parser.meta["og:description"], parser.meta["description"])
                self.assertEqual(parser.meta["twitter:description"], parser.meta["description"])
                self.assertEqual(parser.meta["twitter:image"], parser.meta["og:image"])
                self.assertNotIn(parser.title, titles)
                self.assertNotIn(parser.meta["description"], descriptions)
                titles.add(parser.title)
                descriptions.add(parser.meta["description"])
                data = json.loads("".join(parser.structured_data))
                self.assertEqual(data["@type"], "WebPage")
                self.assertEqual(data["name"], parser.title)
                self.assertEqual(data["description"], parser.meta["description"])
                self.assertEqual(data["url"], canonical)
                self.assertEqual(data["isPartOf"]["url"], PAGES_URL)
                self.assertEqual(len(re.findall(r"<h1(?:\s|>)", html)), 1)
                self.assertEqual(len(parser.ids), len(set(parser.ids)))
                self.assertIn("../../#start", parser.links)
                self.assertTrue(any("/wiki/" in link for link in parser.links))
                # Discovery pages have no executable script or remote widget.
                self.assertEqual(html.count("<script"), 1)

    def test_built_guides_resolve_links_fragments_and_shared_assets(self) -> None:
        workflow = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as temp:
            artifact = (pathlib.Path(temp) / "_site").resolve()
            artifact.mkdir()
            # Exercise the workflow's real static-copy commands, including recursive
            # guide copying, with a temporary destination outside the checkout.
            for line in workflow.splitlines():
                command = line.strip()
                if not command.startswith("cp "):
                    continue
                args = shlex.split(command)
                destination = pathlib.Path(temp) / args[-1]
                destination.parent.mkdir(parents=True, exist_ok=True)
                args[-1] = str(destination) + ("/" if command.endswith("/") else "")
                subprocess.run(args, cwd=ROOT, check=True, capture_output=True)
            pages = sorted((artifact / "guides").glob("*/index.html"))
            self.assertEqual(
                {path.parent.relative_to(artifact).as_posix() + "/" for path in pages},
                GUIDE_ROUTES,
            )
            for path in pages:
                parser = PageParser()
                parser.feed(path.read_text(encoding="utf-8"))
                preview = parser.meta["og:image"]
                self.assertTrue(preview.startswith(PAGES_URL))
                self.assertTrue((artifact / preview.removeprefix(PAGES_URL)).is_file())
                for target in parser.links + parser.images + parser.resources:
                    url = urlsplit(target)
                    if url.scheme or url.netloc:
                        continue
                    with self.subTest(page=path.parent.name, target=target):
                        resolved = (path.parent / unquote(url.path)).resolve()
                        self.assertTrue(resolved.is_relative_to(artifact))
                        if resolved.is_dir():
                            resolved /= "index.html"
                        self.assertTrue(resolved.is_file(), f"Broken built link: {target}")
                        if url.fragment:
                            linked = PageParser()
                            linked.feed(resolved.read_text(encoding="utf-8"))
                            self.assertIn(unquote(url.fragment), linked.ids)

    def test_public_support_docs_record_gate3_status_and_route(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        support = (ROOT / "docs/support.md").read_text(encoding="utf-8")
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        normalized_changelog = " ".join(changelog.split())

        for source in (readme, support):
            self.assertIn(INSPECTOR_URL, source)
            self.assertIn("native", source.lower())
            self.assertIn("preferred", source.lower())
        self.assertIn("Wiki update status: `updated`", normalized_changelog)
        self.assertIn(
            "Services Reference now documents the final external service permission boundaries.",
            normalized_changelog,
        )
        self.assertIn("Release-documentation status:", normalized_changelog)
        self.assertIn("`updated` by this entry", normalized_changelog)

    def test_pages_public_copy_has_no_private_or_overclaiming_terms(self) -> None:
        site_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted(SITE.rglob("*"))
            if path.is_file() and path.suffix in {".html", ".css", ".txt", ".xml"}
        )
        private_patterns = (
            "/Users" + "/",
            "." + "codex",
            "HA" + " Lab",
            "ha-" + "lab",
        )
        risky_claims = {
            "latest",
            "guaranteed",
            "medical",
            "healthy",
            "healthier",
            "certified",
            "alarm",
            "official Home Assistant",
            "prevent",
            "prevention",
        }

        for pattern in private_patterns:
            with self.subTest(pattern=pattern):
                self.assertNotIn(pattern, site_text)

        # Permit publication-record navigation, not a claim that the source is latest.
        lower_site_text = site_text.lower().replace(
            "github releases records the latest published stable", "publication record"
        ).replace("humidity intelligence latest published release", "publication link").replace(
            '<span class="badge-value">latest</span>', '<span class="badge-value">release</span>'
        )
        lower_site_text = lower_site_text.replace(
            'href="https://github.com/senyo888/humidity-intelligence/releases/latest"',
            'href="published-release"',
        )
        for claim in risky_claims:
            with self.subTest(claim=claim):
                self.assertIsNone(re.search(rf"\b{re.escape(claim.lower())}\b", lower_site_text))


if __name__ == "__main__":
    unittest.main()
