# causalmap-site-prototype

Static site for **causalmap.app**, live on Netlify. The folder and repo names keep "prototype" from before launch.

## How it works

A Python script (`build.py`) reads markdown files from `content/` (including nested folders such as `content/events/`, excluding `content/assets/`), renders them to HTML, and writes the output to `dist/`. Each markdown file uses YAML front matter to define the page path, navigation order, and layout sections. The prose body (below the second `---`) is rendered as standard markdown.

The generator is [sitegen](https://github.com/stevepowell99/sitegen), our own package, shared with qualiainterviews.com and pinned by version tag in `requirements.txt`. It holds the section renderers, navigation, the shared CSS and the build loop. `build.py` holds only what is particular to this site: the footer, the tag pages, and this site's values and extra blocks for the shared stylesheet. Shared behaviour is changed in sitegen. This site takes a new sitegen version when the tag in `requirements.txt` is bumped; sitegen's README covers the hooks and how to release.

## Structure

```
causalmap-site-prototype/
  build.py        This site's part of the build (footer, tag pages, CSS values); runs sitegen
  requirements.txt  The sitegen version pin
  config.yml      Brand colours, logo, input/output dirs, UTM and analytics settings
  content/        Markdown source files + assets/
    home.md         Homepage (path: /)
    product.md      Causal Map app page, with dropdown nav to Consultancy and QualiaInterviews
    pricing.md      Subscription tiers, feature table, pricing table, discounts
    consultancy.md  Consultancy services
    causal-mapping.md  "What is causal mapping?" explainer
    about.md        About us + team, with dropdown nav to causal-mapping
    resources.md    Links to Guide, case studies, bibliography, videos
    contact.md      Contact form / details
    search.md       Search page (client-side search over built page content)
    404.md          Netlify custom 404 page (path: /404.html)
    qualiainterviews.md  Redirect stub to qualiainterviews.com
    ethical-principles.md, privacy-policy.md, sla.md, terms-and-conditions.md  Legal pages
    events/         Event landing pages (omit `nav_order` for direct-link-only URLs)
    assets/         Logo files (logo-white.png, logo-dark.png) and team photos
  dist/           Generated HTML site (local output, not tracked)
```

## Content format

Each `.md` file has YAML front matter controlling the page layout:

```yaml
---
title: Page Title
path: /page-path
nav_order: 2          # position in top nav (omit to exclude from nav)
nav_label: Nav Text   # label shown in nav bar
nav_children:         # optional dropdown menu
  - label: Sub-item
    path: /sub-path
description: Meta description for SEO.
date: 2025-05-21      # optional; used to sort and label tag listings
tags: [academic-presentations]   # optional; adds the page to each tag's index
sections:
  - type: hero
    headline: Main heading
    subhead: Supporting text (rendered as markdown)
    cta_text: Button label
    cta_url: https://...
  - type: features
    columns:
      - title: Card title
        text: Card body (rendered as markdown)
  - type: prose       # signals that the markdown body below should be rendered
---

Markdown body goes here (only rendered if a `prose` section is listed).
```

Use extension-style paths such as `path: /404.html` for special root files that must be emitted directly into `dist/` rather than as `dist/<path>/index.html`.

## Section types

The build script supports these section types:

- **hero**: dark background, large headline, subhead, CTA button
- **hero-light**: light background; optional **`pillars`** renders rounded stand cards (white) below the subhead—each pillar: `heading`, optional `intro` (markdown) / `items` (bullets), `page_url` / `page_label`, optional `secondary_label` (first pillar defaults URL to `app_url` in `config.yml`), and/or `links` (label + url). Header chips and link pills share one visual style sitewide.
- **features**: grid of cards with optional `heading`, Font Awesome `icon`, `help_anchor` (links to Garden docs), and `hl hl-* hl-reveal` spans in text for cycling highlights
- **callout**: icon + title + text strip (same highlight cycling as features)
- **steps**: numbered workflow steps
- **video**: Vimeo or YouTube embed
- **two-col**: two-column layout with title and markdown body per column
- **trust-strip**: "Trusted by" organisation list
- **testimonials**: quote cards
- **team**: team member cards with photos
- **cta-banner**: call-to-action strip
- **search**: client-side search page with indexed site content
- **prose**: renders the markdown body below the front matter
- **logos**: logo images

## Tags and event pages

Any page can carry a `tags` list in its front matter (and an optional `date`). The build:

- adds a row of tag chips at the foot of each tagged page, linking to that tag's index;
- generates one listing page per tag at `/events/tags/<tag-slug>/`, showing every page with that tag, newest `date` first, with its date label and description. An event still to come is left off until it has happened.

Tag pages are generated, not authored: there is no markdown file for them. They are excluded from the top nav and reachable through the chips or a direct link. The event write-ups in `content/events/` (conference talks, workshops, webinars) use this with `tags: [academic-presentations]`. Their images live in `content/assets/events/`.

`/events` is generated the same way and lists every dated page in `content/events/`: those still to come under Upcoming, soonest first, then the rest by year. Past talks, webinars and seminars without a page of their own are rows in `data/past-events.yml` (date, title, description, optional public link), listed under Past with the pages. An event is upcoming until its `date_end` (or its `date`, for one day) has passed; a short script on the page hides an upcoming card once its day has gone, so the list stays right between builds. To announce an event, add its page to `content/events/` with its `date` (and `date_end` for more than one day) and how to register; after it, add the write-up to the same page. A pencilled session can go on with `provisional: true`, which shows its card in grey with its date marked provisional. In a programme table, each theme cell starts with a product pill: `<span class="cm-badge">Causal Map</span>` (brand dark purple) or `<span class="qualia-badge">Qualia</span>`, which also shades the row Qualia green.

## Facts from the Causal Map app

Facts about the app that the compliance pages state (AI regions, where each runs, Cloud Functions, storage, which AI regions offer which providers) are filled in at build time from the app's own `webapp/public-facts.json` in causal-map-extension, which is generated there from the code and checked on every push. A page marks each place with an HTML comment such as `<!-- cm4:ai-region-table -->`; `build.py` lists the markers it knows. The build reads the file from `cm4_facts_url` in `config.yml` (the live app), or from a local copy named by the `CM4_FACTS_FILE` environment variable. A marker the build cannot fill stops it, and Netlify keeps the last good deploy. Sentences around the filled cells are written by hand: when the app's code moves a fact, its test names the pages to reread.

## Brand colours

Brand colours are defined in `config.yml` and exposed in the generated CSS as the `:root` variables `--cm-ink`, `--cm-pink`, `--cm-green`, `--cm-teal`, `--cm-bg`, and `--cm-text`.

## Analytics

Umami is configured in `config.yml` under `analytics`. Set `umami_id` to your Umami website ID to inject the tracking script sitewide. If you are using a self-hosted Umami instance, change `umami_script`; otherwise leave the default cloud URL.

## Building

On Windows, double-click `Build.bat` for a one-off build (auto-installs Python 3 with `winget` if needed, then `requirements.txt`).

From a shell:

```bash
python build.py
```

Requires Python 3.8 or later, git, and the packages in `requirements.txt` (sitegen, which brings PyYAML and Markdown):

```bash
pip install -r requirements.txt
```

Output goes to `dist/`. Open `dist/index.html` in a browser to preview. `dist/` is generated output and is not tracked in git.

The build renders into a temporary folder outside Google Drive, then copies into `dist/` only the files whose contents changed and deletes pages that no longer exist. It never deletes `dist/` itself: doing that while Drive is still uploading the previous build leaves orphaned pages in the root of the Drive.

## Live preview on Windows

For a non-technical editor on Windows, the simplest option is to double-click `Start Preview.bat`.

That will:

- install Python 3 with `winget` if needed
- install `requirements.txt` (sitegen) and `livereload`
- run `preview.py`
- open a local preview at `http://127.0.0.1:5550`
- rebuild automatically when files in `content/`, `build.py`, or `config.yml` change

Keep the black terminal window open while editing. Closing it stops the preview server.

## Navigation

Top-level nav items are defined by `nav_order` in front matter. Dropdown menus use `nav_children`. The nav bar shows the logo (`logo_path` in `config.yml`, pointing at `content/assets/logo-white.png`), top-level items, and a sitewide search form that submits to `/search`.

## Links and cross-references

Internal links in markdown content use absolute paths (`/pricing`, `/causal-mapping`) which are converted to relative paths by `make_links_relative()` so the site works both from a web server and from `file://`.

Several pages link to specific Garden pages (garden.causalmap.app) using short-URL anchors defined by `((anchor))` tags in the Garden's markdown filenames (e.g. `((main-outcomes))`, `((comparing-groups))`).

Legacy URLs are kept as redirect stubs in `content/` using `redirect` in front matter. For example, `content/consultancy-more-detail.md` builds `dist/resources/cm-posts/consultancy-more-detail/index.html` and adds `_redirects` rules so old links redirect to `/consultancy`.

## Design decisions

- All content containers are 960px max-width for consistent alignment.
- Feature cards and steps render their text as markdown, so inline links work.
- Links inside cards and sections use ink-coloured text with teal underlines (not browser-default blue).
- Hero and hero-light headings are left-aligned, not centred.
- Pricing page uses green checkmarks in feature comparison tables.
- Visual accents (coloured card borders, gradient stripes, green h2 underlines) use the brand palette.
- `<td>Yes</td>` in tables is automatically replaced with a teal checkmark.
- Redirect pages (e.g. QualiaInterviews) use `redirect` in front matter to generate a meta-refresh page.

## Deployment

For Netlify, track the parent repo, not `dist/`. Netlify runs `python build.py` and publishes `dist/`, so the source files (`content/`, `build.py`, `config.yml`, `requirements.txt`, `netlify.toml`) stay versioned while generated output stays out of git.

Netlify serves `dist/404.html` automatically for missing paths; this is generated from `content/404.md`. Its links stay root-absolute because Netlify serves it at whatever URL was missing.

The build also emits `dist/robots.txt` and `dist/sitemap.xml` (all indexable pages, using `site_url` from `config.yml`; redirect stubs and the 404 page are excluded). Security response headers (CSP, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`) are set for every path in `netlify.toml`; update the CSP there if you add a new external script, font, or embed host.
