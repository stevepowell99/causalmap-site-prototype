#!/usr/bin/env python3
"""Build causalmap.app: content/*.md to dist/, with the shared generator sitegen.

sitegen, pinned in requirements.txt, does the work. This file holds only what is
particular to this site: its footer, the tag chips and tag listing pages used by
the event write-ups, the facts about the Causal Map app filled in from the app's
own code, and the CSS values and blocks no other site uses.
"""

import html as html_lib
import json
import os
import re
import urllib.request
from datetime import date
from pathlib import Path

import sitegen
import yaml
from sitegen import md, normalize_whitespace

ROOT = Path(__file__).parent


# ---- Tags: chips at the foot of each tagged page, and one listing page per tag ----

TAG_INDEX_BASE = "/events/tags"
_TAG_MONTHS = ["January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December"]

def slugify_tag(tag):
    return re.sub(r"[^a-z0-9]+", "-", str(tag).strip().lower()).strip("-")

def tag_display(tag):
    t = str(tag).replace("-", " ").strip()
    return (t[:1].upper() + t[1:]) if t else t

def page_tags(page):
    tags = page.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",")]
    return [str(t).strip() for t in tags if str(t).strip()]

def event_date_label(value):
    """'2025-05-21' -> 'May 2025'; '2022' -> '2022'."""
    if not value:
        return ""
    parts = str(value).split("-")
    year = parts[0]
    if len(parts) >= 2 and parts[1].isdigit():
        idx = int(parts[1])
        if 1 <= idx <= 12:
            return f"{_TAG_MONTHS[idx - 1]} {year}"
    return year

def render_tag_chips(tags):
    chips = "".join(
        f'<a class="tag-chip" href="{TAG_INDEX_BASE}/{slugify_tag(t)}">{html_lib.escape(tag_display(t))}</a>'
        for t in tags
    )
    return (f'<section class="tag-chips-section"><div class="container">'
            f'<div class="tag-chips">{chips}</div></div></section>')

def event_card(page, label, data_end=None):
    """One event as a search-result card; data_end lets the events page hide it once it has passed.
    An upcoming event with `provisional: true` is greyed out and its date marked provisional."""
    desc = normalize_whitespace(page.get("description", ""))
    attr = f' data-event-end="{html_lib.escape(data_end)}"' if data_end else ""
    css = "search-result-card"
    if data_end and page.get("provisional"):
        css += " event-provisional"
        label = f"Provisional: {label}"
    title = html_lib.escape(page.get("title", "Untitled"))
    href = page.get("_path") or page.get("url")
    return (
        f'<article class="{css}"{attr}>'
        + (f'<h2><a href="{html_lib.escape(href)}">{title}</a></h2>' if href else f"<h2>{title}</h2>")
        + (f'<p class="search-result-desc">{html_lib.escape(label)}</p>' if label else "")
        + (f'<p class="search-result-snippet">{html_lib.escape(desc)}</p>' if desc else "")
        + "</article>"
    )

def cards_by_year(pages, heading="h2"):
    """Cards grouped under a heading per year. pages is expected to be sorted
    by date descending, so years come out newest-first."""
    groups = []  # list of (year_label, cards_html)
    current_year = None
    cards = ""
    for p in pages:
        year = str(p.get("date") or "").split("-")[0] or "Undated"
        if year != current_year:
            if cards:
                groups.append((current_year, cards))
            current_year = year
            cards = ""
        cards += event_card(p, event_date_label(p.get("date")))
    if cards:
        groups.append((current_year, cards))
    return "".join(
        f'<{heading} class="tag-year-heading">{html_lib.escape(year)}</{heading}>'
        f'<div class="search-results">{cards}</div>'
        for year, cards in groups
    )

def listing_page(title, intro, body_html):
    return (
        '<section class="hero-light"><div class="container">'
        f'<h1>{html_lib.escape(title)}</h1>'
        f'<div class="hero-sub">{md(intro)}</div>'
        "</div></section>"
        '<section class="search-section"><div class="container">'
        f'{body_html}'
        "</div></section>"
    )

def render_tag_index(tag, member_pages):
    """A listing page for one tag, reusing the search-result card styling."""
    intro = "Talks, workshops, posters and webinars where we have presented Causal Map and causal mapping."
    return listing_page(tag_display(tag), intro, cards_by_year(member_pages))

def add_tag_pages(pages, cfg):
    """Add tag chips to each tagged page, and a listing page per tag,
    e.g. /events/tags/academic-presentations. An event still to come is left
    off the listing, which lists what we have presented; /events shows it."""
    today = date.today().isoformat()
    tag_members = {}
    for page in pages:
        if page.get("redirect"):
            continue
        tags = page_tags(page)
        if not tags:
            continue
        for t in tags:
            tag_members.setdefault(slugify_tag(t), {"label": t, "pages": []})["pages"].append(page)
        page["_content_html"] += render_tag_chips(tags)

    # Synthetic tag index pages, e.g. /events/tags/academic-presentations
    for slug, info in sorted(tag_members.items()):
        held = [p for p in info["pages"] if not (is_event_page(p) and is_upcoming(p, today))]
        members = sorted(held, key=lambda p: str(p.get("date") or ""), reverse=True)
        pages.append({
            "title": tag_display(info["label"]),
            "path": f"{TAG_INDEX_BASE}/{slug}",
            "_path": f"{TAG_INDEX_BASE}/{slug}",
            "description": f"Causal Map talks, workshops and webinars tagged {tag_display(info['label']).lower()}.",
            "_content_html": render_tag_index(info["label"], members),
        })


# ---- Events: /events lists the dated pages in content/events/, upcoming first ----
#
# An event page is upcoming until its date_end (or its date, for a one-day event) has passed. The build
# sorts each page into Upcoming or Past on the day it runs, and a few lines of script on the page hide
# an upcoming card once its day has gone, so a past event never shows as upcoming between builds.

EVENTS_PATH = "/events"
NEWSLETTER_URL = "https://causalmap.eo.page/newsletter"
PAST_EVENTS_FILE = ROOT / "data" / "past-events.yml"  # past talks without a page of their own

def load_past_events():
    rows = yaml.safe_load(PAST_EVENTS_FILE.read_text(encoding="utf-8")) or []
    for row in rows:
        if not row.get("date") or not row.get("title"):
            raise SystemExit(f"{PAST_EVENTS_FILE.name}: every row needs a date and a title ({row})")
    return rows

def is_event_page(page):
    path = str(page.get("_path") or "")
    return (path.startswith(EVENTS_PATH + "/") and not path.startswith(TAG_INDEX_BASE)
            and not page.get("redirect") and bool(page.get("date")))

def event_end(page):
    return str(page.get("date_end") or page.get("date"))

def is_upcoming(page, today):
    return event_end(page) >= today

def _as_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None

def event_day_label(page):
    """'2027-01-26' -> '26 January 2027'; with date_end '2027-01-27' -> '26 and 27 January 2027'."""
    start, end = _as_date(page.get("date")), _as_date(page.get("date_end"))
    if not start:
        return event_date_label(page.get("date"))
    month = lambda d: _TAG_MONTHS[d.month - 1]
    if not end or end == start:
        return f"{start.day} {month(start)} {start.year}"
    joiner = "and" if (end - start).days == 1 else "to"
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day} {joiner} {end.day} {month(start)} {start.year}"
    start_year = f" {start.year}" if start.year != end.year else ""
    return f"{start.day} {month(start)}{start_year} to {end.day} {month(end)} {end.year}"

_HIDE_PASSED = """<script>
(function () {
  var today = new Date().toISOString().slice(0, 10);
  document.querySelectorAll("[data-event-end]").forEach(function (card) {
    if (card.getAttribute("data-event-end") < today) card.remove();
  });
})();
</script>"""

_PROVISIONAL_NOTE = ('<section class="event-provisional-note"><div class="container">'
                     '<p>Provisional: the dates and details may still change.</p></div></section>')

def add_events_page(pages, cfg):
    today = date.today().isoformat()
    events = [p for p in pages if is_event_page(p)]
    for p in events:
        if p.get("provisional"):  # the flag is the only source of the word on the event's own page
            p["_content_html"] = p["_content_html"].replace("</section>", "</section>" + _PROVISIONAL_NOTE, 1)
    upcoming = sorted((p for p in events if is_upcoming(p, today)), key=lambda p: str(p["date"]))
    past = [p for p in events if not is_upcoming(p, today)] + load_past_events()
    past.sort(key=lambda p: str(p["date"]), reverse=True)
    upcoming_cards = "".join(event_card(p, event_day_label(p), data_end=event_end(p)) for p in upcoming)
    body = (
        '<h2 class="events-heading">Upcoming</h2>'
        + (f'<div class="search-results">{upcoming_cards}</div>' if upcoming_cards else "")
        + '<div class="events-note">'
        + md(("Events in grey are provisional. " if any(p.get("provisional") for p in upcoming) else "")
             + f"To hear about new events, subscribe to [our newsletter]({NEWSLETTER_URL}).")
        + "</div>"
        + '<h2 class="events-heading">Past</h2>'
        + cards_by_year(past, heading="h3")
        + _HIDE_PASSED
    )
    pages.append({
        "title": "Events",
        "path": EVENTS_PATH,
        "_path": EVENTS_PATH,
        "description": "Upcoming Causal Map talks, webinars and sessions, and write-ups of past ones.",
        "_content_html": listing_page(
            "Events", "Upcoming talks, webinars and sessions, and write-ups of those we have already given.", body),
    })


# ---- Facts about the Causal Map app, from the app's own code ----
#
# A page marks where a fact goes with an HTML comment such as <!-- cm4:ai-region-table -->. The facts come
# from webapp/public-facts.json in causal-map-extension, generated there from the code and checked on every
# push, and served at cfg["cm4_facts_url"]. CM4_FACTS_FILE (a local path) reads a checkout's copy instead,
# for a build before the app is deployed. A marker that cannot be filled stops the build, so a page never
# goes out with a fact missing; Netlify then keeps the last good deploy.

CM4_MARKER = re.compile(r"<!--\s*cm4:([A-Za-z0-9:_,=-]+)\s*-->")


def load_cm4_facts(cfg):
    local = os.environ.get("CM4_FACTS_FILE")
    if local:
        try:
            return json.loads(Path(local).read_text(encoding="utf-8")), local
        except (OSError, ValueError) as e:
            raise SystemExit(f"cm4 facts: cannot read CM4_FACTS_FILE {local} ({e})")
    url = cfg.get("cm4_facts_url")
    if not url:
        raise SystemExit("cm4 facts: a page has a cm4: marker but config.yml has no cm4_facts_url")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "causalmap-site-build"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8")), url
    except Exception as e:  # noqa: BLE001 - any failure to read the facts stops the build
        raise SystemExit(f"cm4 facts: cannot read {url} ({e}). The app serves it from main; "
                         "set CM4_FACTS_FILE to a checkout's webapp/public-facts.json to build without it.")


def _region_name(region):
    """'Europe (EU + EEA + UK)' -> 'Europe', for prose."""
    return region["label"].split(" (")[0]


def _and_list(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _one_territory(locations, what):
    territories = {l["territory"] for l in locations}
    if len(territories) != 1:
        raise SystemExit(f"cm4 facts: {what} spans {sorted(territories)}; say so on the page before building")
    return territories.pop()


def _vertex_locations(region):
    """Gemini's and Claude's locations, multi-regions first, without repeats."""
    seen, out = set(), []
    for l in region["vertex_locations"]["gemini"] + region["vertex_locations"]["claude"]:
        if l["code"] not in seen:
            seen.add(l["code"])
            out.append(l)
    return sorted(out, key=lambda l: (len(l["code"]) > 2, l["code"]))


def _by_regions(facts, describe):
    """One clause per distinct description, naming the AI regions it holds for."""
    groups = {}
    for r in facts["ai_regions"]:
        groups.setdefault(describe(r), []).append(_region_name(r))
    clauses = [f"{text} for projects whose AI region is {' or '.join(names)}" for text, names in groups.items()]
    return "; ".join(clauses)


def _where_models_run(region):
    vertex = [f["family"] for f in region["model_families"] if f["host"] == "Google Vertex AI"]
    locs = region["vertex_locations"]
    territory = _one_territory(_vertex_locations(region), f"Vertex AI for {region['id']}")
    parts = []
    if vertex:
        detail = "; ".join(
            f"{fam} in {_and_list(l['label'] for l in locs[fam.lower()])}" for fam in vertex if fam.lower() in locs)
        parts.append(f"Google Vertex AI in {territory} locations: {detail}")
    for f in region["model_families"]:
        if f["host"] != "Google Vertex AI":
            parts.append(f"{f['family']} on {f['host']}")
    return "; ".join(parts)


def render_ai_region_table(facts):
    esc = html_lib.escape
    rows = []
    for r in facts["ai_regions"]:
        name = esc(r["label"]) + (", the default" if r.get("default") else "")
        models = esc(_and_list(f"{f['family']} ({f['provider']})" for f in r["model_families"]))
        rows.append(f"<tr><td>{name}</td><td>{models}</td><td>{esc(_where_models_run(r))}</td>"
                    f"<td>{esc(r['cloud_functions']['label'])}</td></tr>")
    return ("<table>\n<thead>\n<tr><th>AI Processing Region</th><th>Models</th><th>Where the models run</th>"
            "<th>Google Cloud Functions that pass on AI requests</th></tr>\n</thead>\n<tbody>\n"
            + "\n".join(rows) + "\n</tbody>\n</table>")


def _regions_offering(facts, provider):
    names = [_region_name(r) for r in facts["ai_regions"]
             if any(f["provider"] == provider for f in r["model_families"])]
    if not names:
        raise SystemExit(f"cm4 facts: no AI region offers {provider}; remove its row before building")
    if len(names) == len(facts["ai_regions"]):
        return "every AI region"
    return f"{' and '.join(names)} AI region{'s' if len(names) > 1 else ''} only"


def _supabase_location(facts):
    if facts["edge_functions_pinned_to_a_region"]:
        raise SystemExit("cm4 facts: Edge Functions are now pinned to a region; say which in build.py "
                         "and on the AI Compliance page before building")
    return f"{facts['storage']['region']['label']}; Edge Functions run in the Supabase region nearest the user"


def _lowest_plan(facts, feature):
    """The lowest plan the app grants a feature from, AI version or not ('pro' for one only pro_ai has)."""
    plans = facts["plans"]
    for p in plans["plans"]:
        if p in plans["features"].get(feature, []):
            return p.removesuffix("_ai")
    return None


def _check_team_only_features(facts, listed):
    """A page naming what Team adds must name exactly the features the app grants only from Team."""
    team_only = {f for f in facts["plans"]["features"] if _lowest_plan(facts, f) == "team"}
    named = {f for f in listed.split(",") if f}
    if named != team_only:
        raise SystemExit(f"cm4 facts: the page names Team features {sorted(named)}, but the app grants "
                         f"{sorted(team_only)} only from Team; correct the page and its marker before building")
    return ""


def _check_ai_credits(facts, listed):
    """Credit numbers typed on a page, checked against the app's: team_ai=4000,pro_ai=2000."""
    per_month = facts["plans"]["ai_credits_per_month"]
    for pair in listed.split(","):
        plan, n = pair.split("=")
        if per_month.get(plan) != int(n):
            raise SystemExit(f"cm4 facts: the page says {plan} has {n} AI credits a month, "
                             f"the app gives {per_month.get(plan)}; correct the page before building")
    return ""


def render_cm4_fact(key, facts):
    esc = html_lib.escape
    if key.startswith("team-only-features:"):
        return _check_team_only_features(facts, key.split(":", 1)[1])
    if key.startswith("check-ai-credits:"):
        return _check_ai_credits(facts, key.split(":", 1)[1])
    if key == "ai-region-table":
        return render_ai_region_table(facts)
    if key == "vertex-location":
        return esc(_by_regions(facts, lambda r: (
            f"{_one_territory(_vertex_locations(r), r['id'])} locations, "
            f"{_and_list(l['label'] for l in _vertex_locations(r))},")))
    if key == "cloud-functions-location":
        return esc(_by_regions(facts, lambda r: r["cloud_functions"]["label"]))
    if key == "supabase-location":
        return esc(_supabase_location(facts))
    if key.startswith("ai-regions-offering:"):
        return esc(_regions_offering(facts, key.split(":", 1)[1]))
    raise SystemExit(f"cm4 facts: unknown marker cm4:{key}")


def fill_cm4_facts(pages, cfg):
    """Replace every cm4: marker in the rendered pages; read the facts only if some page has one."""
    marked = [p for p in pages if CM4_MARKER.search(p.get("_content_html") or "")]
    if not marked:
        return
    facts, source = load_cm4_facts(cfg)
    for page in marked:
        page["_content_html"] = CM4_MARKER.sub(lambda m: render_cm4_fact(m.group(1), facts), page["_content_html"])
    print(f"  cm4 facts from {source} filled on {', '.join(p['_path'] for p in marked)}")


def extend_pages(pages, cfg):
    fill_cm4_facts(pages, cfg)
    add_events_page(pages, cfg)
    add_tag_pages(pages, cfg)


# ---- Footer ----

def footer(cfg):
    return '''<footer>
  <div class="container footer-inner">
    <div class="footer-links">
      <a href="/terms-and-conditions">Terms</a>
      <a href="/privacy-policy">Privacy</a>
      <a href="/information-security">Information Security</a>
      <a href="/ai-compliance">AI Compliance</a>
      <a href="/ethical-principles">Ethical Principles</a>
      <a href="https://causalmap.eo.page/newsletter">Newsletter</a>
    </div>
    <div class="footer-links">
      <a href="https://garden.causalmap.app/learn/">Learn Causal Map</a>
      <a href="https://garden.causalmap.app/learn-qualia/">Learn Qualia</a>
      <a href="/events">Events</a>
    </div>
    <div class="footer-social">
      <a href="https://www.linkedin.com/company/causalmap">LinkedIn</a>
      <a href="mailto:hello@causalmap.app">Email</a>
      <a href="https://www.youtube.com/@causalmapapp">YouTube</a>
      <a href="https://github.com/stevepowell99/">GitHub</a>
    </div>
    <a class="footer-badge" href="https://swidn.org.uk"><img src="/assets/swidn-member.png" alt="SWIDN member" width="96" height="36"></a>
    <p class="footer-legal">Causal Map Ltd, registered in England and Wales, company no. 12926630. Registered office: 39 Apsley Road, Bath BA1 3LP, United Kingdom. VAT no. GB 399950030.</p>
    <p class="footer-copy">This work is licensed under CC BY-NC 4.0</p>
  </div>
</footer>'''


# ---- CSS: this site's values and blocks for sitegen's shared stylesheet ----

CSS = {
    # Values every site sets (sitegen.css VALUES).
    'scroll_padding_top': '8rem',
    'nav_logo_height': '73px',
    'nav_logo_height_mobile': '57px',
    'nav_links': """\
.nav-links { display: flex; align-items: center; gap: 1rem; }
.nav-links > a { color: rgba(255,255,255,0.85); text-decoration: none; font-size: 0.92rem; transition: color 0.15s; padding: 0.5rem 0; }""",
    'search_form_flex': '0 1 15rem',
    'button_text': 'var(--cm-ink)',
    'ink_deep': '#2d2d52',
    # Overrides of values sitegen works out from config.yml colours.
    'tint_a': '121,187,147',
    'tint_b': '144,195,198',
    'hero_grid_line': 'rgba(121, 187, 147, 0.03)',
    # CSS blocks only this site uses, by where they land in the cascade (sitegen.css SLOTS).
    'after_search': """\
.tag-year-heading {
  font-size: 1.3rem;
  font-weight: 600;
  color: var(--cm-ink);
  margin: 2.5rem 0 1rem;
  padding-bottom: 0.3rem;
  border-bottom: 2px solid var(--cm-green);
  display: inline-block;
}
.tag-year-heading:first-child {
  margin-top: 0;
}
.events-heading { font-size: 1.6rem; font-weight: 700; color: var(--cm-ink); margin: 3rem 0 1.25rem; }
.events-heading:first-child { margin-top: 0; }
.events-note { color: #666; margin: 1.25rem 0 0; }
.search-result-card.event-provisional { background: #f5f5f5; border-left-color: #bbb; }
.event-provisional-note { background: #f5f5f5; color: #666; font-weight: 600; padding: 0.75rem 0; }
.event-provisional-note p { margin: 0; }
.event-provisional h2 a, .event-provisional .search-result-desc, .event-provisional .search-result-snippet { color: #888; }
""",
    'prose_lists': """\
.prose-section ol.ukes-programme-list > li { margin-bottom: 1.15rem; }
.prose-section ol.ukes-programme-list > li:last-child { margin-bottom: 0; }
.prose-section ol.ukes-programme-list p { margin-bottom: 0.5rem; }
.prose-section ol.ukes-programme-list p:last-child { margin-bottom: 0; }
""",
    'after_prose': """\
/* ---- Product pills in a programme table: the theme cell starts with <span class="cm-badge">Causal Map</span>
   or <span class="qualia-badge">Qualia</span>; a Qualia row is also shaded Qualia green ---- */
.cm-badge, .qualia-badge { display: inline-block; color: #fff; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; padding: 0.12rem 0.5rem; border-radius: 999px; margin-right: 0.45rem; vertical-align: 0.08em; white-space: nowrap; }
.cm-badge { background: #1F1F36; }
.qualia-badge { background: #0a9d78; }
.prose-section tr:has(.qualia-badge) td { background: #e8f6f1; }
.prose-section tr:has(.qualia-badge) td:first-child { box-shadow: inset 4px 0 0 #0a9d78; color: #0b7a5e; }

/* ---- Screenshots of the app ---- */
.prose-section img[src^="/assets/screenshots/"] { border: 1px solid var(--cm-border); box-shadow: 0 2px 12px rgba(0,0,0,0.08); }

/* ---- Event post images ---- */
.prose-section img { max-width: 100%; height: auto; border-radius: var(--radius); margin: 1.25rem 0; display: block; }
.prose-section .img-row { display: flex; gap: 1rem; flex-wrap: wrap; margin: 1.25rem 0; }
.prose-section .img-row img { flex: 1 1 240px; min-width: 0; margin: 0; object-fit: cover; }

/* ---- Tags ---- */
.tag-chips-section { padding: 0 0 3rem; }
.tag-chips { display: flex; flex-wrap: wrap; gap: 0.5rem; }
.tag-chip {
  display: inline-block; padding: 0.3rem 0.85rem; border-radius: 999px;
  font-size: 0.8rem; font-weight: 600; text-decoration: none;
  background: var(--cm-light); color: var(--cm-ink); border: 1px solid var(--cm-border);
}
.tag-chip:hover { background: var(--cm-teal-light); color: var(--cm-ink); }

""",
    'before_footer_copy': """\
.footer-badge { display: inline-block; margin-bottom: 1rem; opacity: 0.75; transition: opacity 0.15s; }
.footer-badge:hover { opacity: 1; }
.footer-badge img { display: block; height: 36px; width: auto; border-radius: 3px; }
.footer-legal { color: rgba(255,255,255,0.55); font-size: 0.78rem; max-width: 640px; margin: 0 auto 0.5rem; line-height: 1.5; }
""",
    'before_print': """\
/* ---- Print / Save as PDF link ---- */
.print-link { margin: 0.25rem 0 2rem; }
.print-link a {
  display: inline-block;
  padding: 0.35rem 0.9rem;
  border: 1px solid var(--cm-teal);
  border-radius: 999px;
  color: var(--cm-ink) !important;
  background: #fff;
  font-size: 0.85rem;
  text-decoration: none !important;
}
.print-link a:hover { background: var(--cm-teal); color: #fff !important; }

""",
}


def build():
    sitegen.build(ROOT, footer=footer, css=CSS, extend_pages=extend_pages)


if __name__ == "__main__":
    build()
