# Humidity Intelligence website

The release presentation introduces v2.2 Ventilation Guidance, with a separate installation block for the published Stable version. Verify publication and card revisions when promoting the release.

The product hero introduces HI. The v2.2 projection artwork opens the Ventilation Guidance feature directly below it. Interface examples use the [v2.2 visual guide](../assets/ui/v2.2/README.md). The [Stability Score guide](guides/stability-score/index.html) preserves the v2.1 artwork, optional animation and historical dashboard capture.

Build the static site using the Pages workflow. It also builds the browser-local Support Bundle Inspector and preserves earlier public image URLs. Pages publishes from `main`. A local preview lets you verify the release presentation before publication.

Check phone, tablet and desktop layouts, image links and keyboard disclosures. In the historical Stability Score guide, verify the light sequence, its pause control and the still image for reduced motion. Keep the monitoring warning visible in the archived dashboard. [Asset sources and attribution](../assets/site/README.md)

## Discovery guides

The homepage uses the positioning “Humidity and Air Quality Control for Home
Assistant”. Page titles, descriptions and social previews describe the same scope;
the homepage links the current Stable release to its installation and card upgrade instructions.

Three static guides under `site/guides/` explain coordinated control, condensation
and mould-risk context, and Stability Score. They are introductory explanations
of tracked product behaviour, with descriptive links to the detailed Wiki and
repository contracts. Keep those sources authoritative when updating a guide.
Each guide has its own canonical URL and metadata, shares the site's navigation,
styles and footer, and appears in `sitemap.xml`. The existing Pages workflow copies
that directory without a new build dependency. Inspector remains excluded from
indexing and the sitemap.

Validate the built artifact, including nested guide links, fragments, shared assets,
unique metadata and sitemap coverage. Check all guide routes at phone, tablet and
desktop widths and follow their navigation with a keyboard. No analytics, search
ranking promise, external widget or version bump accompanies these pages.
