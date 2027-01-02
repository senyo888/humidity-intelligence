# Humidity Intelligence website

The HI logo and product name lead the homepage. Place **About Humidity Intelligence** and **How steady has your home been?** immediately after the header, in that order. Link each section to its guide. Explain everyday control before introducing releases.

Keep the v2.3 HI MCP artwork, signed-in Assist example and Stable guide version together. Link to the latest published Stable release. The [community invitation](https://github.com/senyo888/humidity-intelligence/discussions/181) stays visible without expanding setup instructions. Verify the [published release](https://github.com/senyo888/humidity-intelligence/releases/latest), package, installation link, badge and card revisions together.

Link the [v2.3.1 fan example](guides/hi-mcp/index.html#fan-reports) from HI MCP. At publication, check the release badge, download link, upgrade and rollback links and both card revisions against the new tag. Retain the previous banner URL.

The Ventilation Guidance section preserves the v2.2 artwork and [dashboard examples](../assets/ui/v2.2/README.md). The [Stability Score guide](guides/stability-score/index.html) retains the v2.1 artwork, optional animation and historical dashboard capture.

Build the static site using the Pages workflow. It also builds the browser-local Support Bundle Inspector and preserves earlier public image URLs. Pages publishes from `main`. A local preview lets you verify the release presentation before publication.

Check phone, tablet and desktop layouts, image links and keyboard disclosures. In the historical Stability Score guide, verify the light sequence, its pause control and the still image for reduced motion. Keep the monitoring warning visible in the archived dashboard. [Asset sources and attribution](../assets/site/README.md)

## Discovery guides

The homepage introduces humidity and air quality control in Home Assistant before
the optional, read-only Assist and MCP explanations. HI retains equipment control.
Keep each page’s title and description consistent across HTML, Open Graph, Twitter
and JSON-LD. Use the homepage title as the WebSite headline and retain Humidity
Intelligence as the site name. Link the current Stable release to its installation
and card upgrade instructions.

Five static guides cover coordinated control, condensation and mould risk,
Stability Score, [Ventilation Guidance](guides/ventilation-guidance/index.html)
and [HI MCP](guides/hi-mcp/index.html). Keep the room comparisons in line with
[ventilation guidance](../docs/ventilation-guidance.md#reading-the-dashboard).
Warming and cooling estimates assume unchanged water vapour. Keep follow-up
examples specific to [signed-in Assist](../docs/assist-answers.md#asking-for-an-explanation)
or [MCP clients](../docs/mcp-answers.md#keeping-a-follow-up-in-context).

Each guide has its own canonical URL and metadata, shares the site's navigation,
styles and footer, and appears in `sitemap.xml`. The existing Pages workflow copies
that directory without a new build dependency. Inspector remains excluded from
indexing and the sitemap.

Validate the built artifact, including nested guide links, fragments, shared assets,
unique metadata and sitemap coverage. Check all guide routes at phone, tablet and
desktop widths and follow their navigation with a keyboard. No analytics, search
ranking promise, external widget or version bump accompanies these pages.
