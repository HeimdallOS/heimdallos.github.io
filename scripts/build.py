#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Build the HeimdallOS website into a directory of static files.

The hand-written pages (index.html, meeting/, brand/) are copied as they are.
Markdown under content/docs becomes /docs/, posts under content/blog become
/blog/, and the JSON test reports under reports/ become /reports/.

    python3 scripts/build.py            # writes _site/
    python3 scripts/build.py --out DIR
"""

import argparse
import datetime
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys

import markdown
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
REPORTS = ROOT / "reports"
SITE_REPO = "https://github.com/HeimdallOS/heimdallos.github.io"
SITE_URL = "https://heimdallos.github.io"
TODAY = datetime.date.today()

# Files and directories that are sources or tooling, not part of the website.
NOT_PUBLISHED = {".git", ".github", "_site", "content", "scripts", "reports",
                 "README.md", "requirements.txt", ".gitignore", "node_modules",
                 "redirects.yaml", "versions.yaml", "tests"}

NAV = [
    ("Docs", "/docs/"),
    ("Blog", "/blog/"),
    ("Test reports", "/reports/"),
    ("Roadmap", "/#roadmap"),
    ("Community", "/#community"),
    ("GitHub", "https://github.com/HeimdallOS/heimdall"),
    ("Slack", "https://heimdallos.github.io/slack/"),
    ("Telegram", "https://t.me/heimdallOS"),
]

FOOTER = ("Code inherited from Talos Linux is licensed under MPL-2.0, and new code is licensed "
          "under Apache-2.0. Talos Linux is a trademark of Sidero Labs, Inc. HeimdallOS is an "
          "independent project and is not affiliated with or endorsed by Sidero Labs or Yardi.")


def page(title, description, body, active="", extra_head="", canonical=None, image=None,
         noindex=False, og_type="website"):
    nav = "\n".join(
        f'      <a href="{href}"{" class=\"active\"" if label == active else ""}>{label}</a>'
        for label, href in NAV)
    image = absolute(image or "/brand/social-card.png")
    head = [f'<meta property="og:type" content="{og_type}">',
            '<meta property="og:site_name" content="HeimdallOS">',
            '<meta name="twitter:card" content="summary_large_image">',
            f'<meta name="twitter:title" content="{html.escape(title)}">',
            f'<meta name="twitter:description" content="{html.escape(description)}">',
            f'<meta name="twitter:image" content="{html.escape(image)}">']
    if canonical:
        head += [f'<link rel="canonical" href="{html.escape(absolute(canonical))}">',
                 f'<meta property="og:url" content="{html.escape(absolute(canonical))}">']
    if noindex:
        head.append('<meta name="robots" content="noindex">')
    head = "".join("\n  " + h for h in head)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)} | HeimdallOS</title>
  <meta name="description" content="{html.escape(description)}">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(description)}">
  <meta property="og:image" content="{html.escape(image)}">{head}
  <link rel="icon" href="/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/style.css">
  <link rel="stylesheet" href="/site.css">{extra_head}
</head>
<body>
  <header class="top wide">
    <a class="brand" href="/"><img src="/brand/heimdallos-mark.svg" alt="" width="30" height="30"> HeimdallOS</a>
    <nav>
{nav}
    </nav>
  </header>
{body}
  <footer class="wide">
    <p>{FOOTER}</p>
  </footer>
</body>
</html>
"""


# ---------------------------------------------------------------- docs
#
# The documentation is stored by kind, following Diátaxis: tutorials/,
# how-to/, reference/ and explanation/. Readers navigate it by task instead,
# through ten sections (Getting started, Install, Configure and so on). A
# section is a directory with an _index.md whose front matter says
# `kind: section`. A page belongs to the section of its directory when that
# directory is a section, to the section named by `section:` in its front
# matter, or to the section that lists it in content/docs/_plan.yaml.
#
# Every version in versions.yaml is built from its own copy of the content:
# the current version under /docs/ and under /docs/<version>/, every other
# version under /docs/<version>/ only.

KIND_FOLDERS = {"tutorials": "Tutorial", "how-to": "How-to guide",
                "reference": "Reference", "explanation": "Explanation"}
# Where a page goes when neither its front matter nor the plan names a section.
DEFAULT_SECTION = {"tutorials": "getting-started", "how-to": "operate",
                   "reference": "reference", "explanation": "explanation"}
REQUIRED_META = ("title", "description")


class Doc:
    def __init__(self, src, root, prefix):
        self.src = src
        rel = src.relative_to(root)
        parts = list(rel.with_suffix("").parts)
        self.is_index = parts[-1] == "_index"
        if self.is_index:
            parts = parts[:-1]
        self.parts = parts                      # relative to the docs root
        self.rel = rel.as_posix()               # path of the source, as the plan names it
        self.path = "".join(p + "/" for p in parts)   # URL path below the docs root
        self.url = prefix + self.path
        text = src.read_text(encoding="utf-8")
        self.meta, self.body = split_front_matter(text, src)
        missing = [k for k in REQUIRED_META if not self.meta.get(k)]
        if missing:
            sys.exit(f"{src}: front matter has no {' and no '.join(missing)}; "
                     "every page needs both for search results and link previews")
        self.title = self.meta["title"]
        self.description = self.meta["description"]
        self.weight = int(self.meta.get("weight", "100"))
        self.is_section = self.is_index and self.meta.get("kind") == "section"
        self.section = None                     # the section Doc, set by DocSet
        self.nav_parent = None                  # the Doc above this one in menus and breadcrumbs
        self.verified = parse_verified(self.meta.get("verified", ""), src)

    @property
    def folder(self):
        return self.parts[0] if self.parts else ""

    @property
    def kind_label(self):
        return KIND_FOLDERS.get(self.folder, "")

    @property
    def generated(self):
        return bool(self.meta.get("generated_from"))


class DocSet:
    """All pages of one copy of the documentation, with their navigation."""

    def __init__(self, root, prefix="/docs/", version=None, edit_base=None):
        self.root, self.prefix, self.version = root, prefix, version
        self.edit_base = edit_base
        self.docs = [Doc(p, root, prefix) for p in sorted(root.rglob("*.md"))]
        self.by_url = {d.url: d for d in self.docs}
        self.by_path = {d.path: d for d in self.docs}
        self.home = self.by_url.get(prefix)
        if self.home is None:
            sys.exit(f"{root}: the documentation has no _index.md at its root")
        if not any(d.is_section for d in self.docs):
            # Older copies of the documentation have no task sections; their
            # top-level folders (tutorials/, how-to/ and so on) serve instead.
            for d in self.docs:
                d.is_section = d.is_index and len(d.parts) == 1
        self.sections = sorted((d for d in self.docs if d.is_section), key=order)
        by_name = {d.parts[0]: d for d in self.sections}
        plan = load_plan(root)
        planned = {e["path"]: name for name, entries in plan.items() for e in entries if e.get("path")}
        for d in self.docs:
            if d.is_section or d is self.home:
                d.nav_parent = self.home
                continue
            name = (d.meta.get("section") or (d.folder if d.folder in by_name else None)
                    or planned.get(d.rel) or DEFAULT_SECTION.get(d.folder))
            if name not in by_name and len(d.parts) > 1 and d.folder in by_name:
                name = d.folder
            if name not in by_name:
                sys.exit(f"{d.src}: section {name!r} does not exist; "
                         f"use one of {', '.join(sorted(by_name))}")
            d.section = by_name[name]
            parent = self.by_url.get(d.url.rsplit("/", 2)[0] + "/")
            if d.is_index and len(d.parts) == 1:
                # tutorials/ and how-to/ list their pages by kind; menus skip them.
                d.nav_parent = self.home
            elif parent is None or parent is self.home or (parent.is_index and len(parent.parts) == 1):
                d.nav_parent = d.section
            else:
                d.nav_parent = parent
        self.plan = plan

    def children(self, doc):
        return sorted((d for d in self.docs if d.nav_parent is doc and d is not doc
                       and not (doc is self.home and not d.is_section)), key=order)

    def trail(self, doc):
        chain, d = [], doc.nav_parent
        while d is not None and d is not doc:
            chain.append(d)
            d = d.nav_parent if d.nav_parent is not d else None
        return list(reversed(chain))

    def reading_order(self):
        """Pages in the order of the menu: home, then each section and its pages."""
        seen, result = set(), []

        def walk(d):
            if id(d) in seen:
                return
            seen.add(id(d))
            result.append(d)
            for c in self.children(d):
                walk(c)

        walk(self.home)
        result += [d for d in self.docs if id(d) not in seen and not (d.is_index and len(d.parts) == 1)]
        return result


def order(d):
    return (d.weight, d.title.lower())


def load_plan(root):
    path = root / "_plan.yaml"
    if not path.exists():
        return {}
    plan = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return plan.get("sections", {})


def split_front_matter(text, src):
    if not text.startswith("---\n"):
        sys.exit(f"{src}: missing front matter")
    end = text.index("\n---\n", 4)
    meta = {}
    for line in text[4:end].splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        meta[key.strip()] = value
    return meta, text[end + 5:]


VERIFIED = re.compile(r"^(v\d+\.\d+\.\d+\S*?),?\s+(\d{4}-\d{2}-\d{2})$")


def parse_verified(value, src):
    """Read `verified: <version>, <YYYY-MM-DD>`: the release a page was last
    run on and the date of that run."""
    if not value:
        return None
    m = VERIFIED.match(value.strip())
    if not m:
        sys.exit(f"{src}: write verified as 'v1.15.0-heimdall.1, 2026-12-11', not {value!r}")
    return m.group(1), datetime.date.fromisoformat(m.group(2))


def version_key(tag):
    """Order release tags: v1.15.0-dev.8 < v1.15.0-heimdall.1 < v1.15.0."""
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)(?:-(.+))?$", tag)
    if not m:
        return ((0, 0, 0), 0, ())
    pre = m.group(4)
    ids = tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in pre.split(".")) if pre else ()
    return (tuple(int(x) for x in m.group(1, 2, 3)), 0 if pre else 1, ids)


HIGHLIGHT = re.compile(r"\{\{<\s*highlight\s+(\w+)\s*>\}\}\n?(.*?)\{\{<\s*/highlight\s*>\}\}", re.S)


def render_markdown(text):
    """Render Markdown to HTML and return it with the table of contents.

    Code blocks written as {{< highlight >}} shortcodes (the generated reference
    uses them, also inside table cells) are swapped for placeholders before
    Markdown runs and restored afterwards, so a multi-line block does not break
    the table row it sits in. Every heading gets an id made from its text, so
    links to it stay stable while the heading does not change, and a link to
    itself that appears on hover.
    """
    blocks = []

    def stash(match):
        blocks.append((match.group(1), match.group(2).rstrip("\n")))
        return f"HLBLOCK{len(blocks) - 1:05d}X"

    text = HIGHLIGHT.sub(stash, text)
    md = markdown.Markdown(extensions=["extra", "toc", "admonition", "sane_lists"],
                           extension_configs={"toc": {"permalink": "#", "permalink_class": "anchor",
                                                      "permalink_title": "Link to this section"}})
    out = md.convert(text)
    for i, (lang, code) in enumerate(blocks):
        pre = f'<pre><code class="language-{lang}">{html.escape(code)}</code></pre>'
        token = f"HLBLOCK{i:05d}X"
        out = out.replace(f"<p>{token}</p>", pre).replace(token, pre)
    # Wide tables scroll inside their own box instead of widening the page.
    out = out.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    return out, md.toc_tokens


def plain_markdown(text):
    """The Markdown of a page as a reader or a language model should get it:
    {{< highlight >}} shortcodes become fenced code blocks."""
    return HIGHLIGHT.sub(lambda m: f"\n```{m.group(1)}\n{m.group(2).rstrip()}\n```\n", text).strip()


def retarget(body, prefix):
    """Point links to /docs/ pages at the same version of the documentation."""
    if prefix == "/docs/":
        return body
    return re.sub(r'(href|src)="/docs/(?!v\d|next/)', lambda m: f'{m.group(1)}="{prefix}', body)


# ---------------------------------------------------------------- versions

class Version:
    def __init__(self, entry, current):
        self.name = str(entry["name"])
        if not re.fullmatch(r"v\d+\.\d+|next", self.name):
            sys.exit(f"versions.yaml: version name {self.name!r} must look like v1.15 or be 'next'")
        self.release = entry.get("release")
        self.source = entry.get("source") or {}
        eos = entry.get("end_of_support")
        self.end_of_support = datetime.date.fromisoformat(str(eos)) if eos else None
        self.is_current = self.name == current
        self.prefix = f"/docs/{self.name}/"
        self.docs = None                         # DocSet of the versioned copy
        self.unversioned = None                  # DocSet under /docs/, for the current version

    @property
    def label(self):
        if self.name == "next":
            return "next (main branch)"
        return f"{self.name} (current)" if self.is_current else self.name

    @property
    def supported(self):
        return self.end_of_support is None or self.end_of_support >= TODAY

    @property
    def noindex(self):
        return self.name == "next" or not self.supported


VERSIONS_FILE = ROOT / "versions.yaml"


def load_versions():
    data = yaml.safe_load(VERSIONS_FILE.read_text(encoding="utf-8"))
    current = data.get("current")
    versions = [Version(e, current) for e in data.get("versions", [])]
    if sum(v.is_current for v in versions) != 1:
        sys.exit(f"versions.yaml: current is {current!r}, which is not one of the listed versions")
    return versions


def fetch_source(version):
    """Return the content directory of a version and the base URL for its
    "edit this page" links.

    A source with only `path` is read from this repository's working tree. A
    source with `repo` and `ref` is cloned (only that path, only that commit)
    into .cache/, so a version can be built from a release branch of
    HeimdallOS/heimdall, for example website/content/docs on release-1.15.
    """
    src = version.source
    path = src.get("path")
    if not path:
        sys.exit(f"versions.yaml: version {version.name} has no source path")
    if not src.get("repo"):
        return ROOT / path, f"{SITE_REPO}/edit/main/{path}/"
    repo, ref = src["repo"], src.get("ref", "main")
    dest = ROOT / ".cache" / "versions" / version.name
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    run = lambda *args: subprocess.run(args, check=True, capture_output=True, text=True)  # noqa: E731
    try:
        run("git", "clone", "--quiet", "--depth", "1", "--branch", ref, "--filter=blob:none",
            "--sparse", repo, str(dest))
        run("git", "-C", str(dest), "sparse-checkout", "set", path)
    except subprocess.CalledProcessError as e:
        sys.exit(f"versions.yaml: cannot fetch {path} from {repo} at {ref}: {e.stderr.strip()}")
    if not (dest / path).is_dir():
        sys.exit(f"versions.yaml: {repo} has no directory {path} at {ref}")
    web = repo.removesuffix(".git")
    return dest / path, f"{web}/edit/{ref}/{path}/"


def version_switcher(versions, current_version, ds, doc):
    """A list of links to this page in every version, without JavaScript."""
    items = []
    for v in versions:
        target_ds = v.unversioned if v.is_current else v.docs
        same = target_ds.by_path.get(doc.path) if doc else None
        url = same.url if same else target_ds.prefix
        cls = ' class="active"' if v is current_version else ""
        items.append(f'<li><a href="{url}"{cls}>{html.escape(v.label)}</a></li>')
    return (f'<details class="versions"><summary>Version {html.escape(current_version.name)}</summary>'
            f'<ul>{"".join(items)}</ul></details>')


def version_banner(versions, version, ds, doc):
    if version.is_current:
        return ""
    cur = next(v for v in versions if v.is_current)
    same = cur.unversioned.by_path.get(doc.path)
    link = (f'<a href="{same.url}">read this page in {cur.name}</a>' if same
            else f'<a href="{cur.unversioned.prefix}">go to the {cur.name} documentation</a>')
    if version.name == "next":
        what = ("You are reading the documentation for the next release, built from the main branch; "
                "it describes changes that no release has yet.")
    elif not version.supported:
        what = (f"You are reading the documentation for HeimdallOS {version.name}, "
                f"which reached the end of support on {version.end_of_support:%-d %B %Y}.")
    else:
        what = f"You are reading the documentation for HeimdallOS {version.name}."
    return f'<p class="banner">{what} The current version is {cur.name}: {link}.</p>'


# ---------------------------------------------------------------- page parts

def sidebar(ds, current, switcher=""):
    trail = set(id(d) for d in ds.trail(current)) | {id(current)}
    items = []
    for sec in ds.sections:
        cls = ' class="active"' if sec is current else ""
        sub = ""
        if id(sec) in trail:
            sub = "".join(
                f'<li><a href="{c.url}"{" class=\"active\"" if id(c) in trail else ""}>'
                f'{html.escape(c.title)}</a></li>' for c in ds.children(sec))
        items.append(f'<li><a href="{sec.url}"{cls}>{html.escape(sec.title)}</a>'
                     + (f"<ul>{sub}</ul>" if sub else "") + "</li>")
    head = f'<a class="side-home" href="{ds.prefix}">{html.escape(ds.home.title)}</a>'
    return (f'<aside class="side"><nav aria-label="Documentation">{head}{switcher}'
            f'<ul>{"".join(items)}</ul></nav></aside>')


def breadcrumbs(ds, doc):
    links = [f'<a href="{d.url}">{html.escape(d.title)}</a>' for d in ds.trail(doc)]
    return '<p class="crumbs">' + " / ".join(links) + "</p>" if links else ""


def child_list(ds, doc):
    if doc.is_index and len(doc.parts) == 1 and not doc.is_section:
        # A folder of one kind (tutorials/, how-to/) lists the pages it holds.
        children = sorted((d for d in ds.docs if len(d.parts) == 2 and d.parts[0] == doc.parts[0]
                           and d is not doc), key=order)
    else:
        children = ds.children(doc)
    if not children:
        return ""
    rows = "".join(
        f'<li><a href="{c.url}">{html.escape(c.title)}</a>'
        f'<br><span class="muted">{html.escape(c.description)}</span></li>' for c in children)
    return f'<ul class="children">{rows}</ul>'


def freshness(doc):
    """The release and date a page was last checked on, shown under its title."""
    if doc.verified:
        tag, day = doc.verified
        return f'<p class="meta verified">Verified on {html.escape(tag)}, {day:%-d %B %Y}.</p>'
    if doc.generated:
        sha = re.search(r"/blob/([0-9a-f]{7,40})/", doc.meta["generated_from"])
        commit = f" at commit {sha.group(1)[:12]}" if sha else ""
        return (f'<p class="meta verified">Generated from the HeimdallOS source code{commit}.</p>')
    return ""


def source_note(ds, doc):
    if doc.generated:
        return (f'<p class="source">This page is generated from <a href="{doc.meta["generated_from"]}">'
                f'the HeimdallOS source code</a>, which HeimdallOS inherited from Talos Linux. '
                f'The generated text is licensed under '
                f'<a href="https://www.mozilla.org/en-US/MPL/2.0/">MPL-2.0</a>; '
                f'it still names Talos where the code does.</p>')
    return f'<p class="source"><a href="{ds.edit_base}{doc.rel}">Edit this page on GitHub</a></p>'


# ---------------------------------------------------------------- structured data

PUBLISHER = {"@type": "Organization", "name": "HeimdallOS", "url": SITE_URL + "/",
             "logo": SITE_URL + "/brand/heimdallos-mark.png"}
NOT_STEPS = {"before you begin", "before you start", "prerequisites", "requirements", "what you need",
             "frequently asked questions", "next steps", "what's next", "what to read next",
             "see also", "summary"}
FAQ_TITLE = "frequently asked questions"


def strip_tags(fragment):
    text = re.sub(r"</(p|li|h\d|pre|div|tr|td|th)>|<br\s*/?>", " ", fragment)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def section_text(body, anchor):
    """The text from the heading with this id to the next heading."""
    m = re.search(rf'<h[2-6] id="{re.escape(anchor)}">.*?</h[2-6]>(.*?)(?=<h[1-6][ >]|$)', body, re.S)
    return strip_tags(m.group(1)) if m else ""


def heading_name(token):
    return strip_tags(token["name"]).rstrip("#").strip()


def structured_data(ds, doc, body, toc, canonical):
    """schema.org JSON-LD for a documentation page: TechArticle, BreadcrumbList,
    HowTo for tutorials and guides that have steps, and FAQPage for a page with
    a "Frequently asked questions" section."""
    url = absolute(canonical)
    graph = []
    article = {"@type": "TechArticle", "headline": doc.title, "description": doc.description,
               "url": url, "inLanguage": "en", "publisher": PUBLISHER, "author": PUBLISHER,
               "isPartOf": {"@type": "WebSite", "name": "HeimdallOS", "url": SITE_URL + "/"}}
    if doc.verified:
        article["dateModified"] = doc.verified[1].isoformat()
        article["version"] = doc.verified[0]
    graph.append(article)
    crumbs = ds.trail(doc) + [doc]
    graph.append({"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": d.title, "item": absolute(d.url)}
        for i, d in enumerate(crumbs)]})
    h2 = [t for t in toc if t["level"] == 2]
    steps = [t for t in h2 if heading_name(t).lower() not in NOT_STEPS]
    if (doc.folder in ("tutorials", "how-to") and not doc.is_index and len(steps) >= 2
            and doc.meta.get("howto", "true") != "false"):
        graph.append({"@type": "HowTo", "name": doc.title, "description": doc.description,
                      "step": [{"@type": "HowToStep", "position": i + 1, "name": heading_name(t),
                                "url": f"{url}#{t['id']}",
                                "text": section_text(body, t["id"])[:500] or heading_name(t)}
                               for i, t in enumerate(steps)]})
    faq = next((t for t in h2 if heading_name(t).lower() == FAQ_TITLE), None)
    if faq and faq["children"]:
        graph.append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": heading_name(q),
             "acceptedAnswer": {"@type": "Answer", "text": section_text(body, q["id"])}}
            for q in faq["children"]]})
    data = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
    return f'\n  <script type="application/ld+json">{data.replace("</", "<\\/")}</script>'


# ---------------------------------------------------------------- coverage

COVERAGE_URL = "project/docs-coverage/"
STATUS_TEXT = {"exists": "exists", "in-progress": "in progress", "missing": "missing"}


def coverage(ds):
    """Compare the plan with the pages that exist.

    A planned page exists when its file is there, and is in progress when its
    front matter says `status: draft` or the plan entry names the branch or pull
    request that writes it.
    """
    by_rel = {d.rel: d for d in ds.docs}
    rows, seen = [], set()
    for sec in ds.sections:
        for e in ds.plan.get(sec.parts[0], []):
            doc = by_rel.get(e.get("path", ""))
            if doc is not None:
                seen.add(doc.rel)
                status = "in-progress" if doc.meta.get("status") == "draft" else "exists"
            elif e.get("url"):
                status = "exists"
            else:
                status = "in-progress" if e.get("in_progress") else "missing"
            rows.append((sec, e, doc, status))
    unplanned = [d for d in ds.docs if d.rel not in seen and not d.is_index and not d.generated]
    return rows, unplanned


def coverage_page(ds):
    rows, unplanned = coverage(ds)
    counts = {s: sum(1 for r in rows if r[3] == s) for s in STATUS_TEXT}
    parts = [f"<p>This page compares the documentation plan in "
             f'<a href="{SITE_REPO}/blob/main/content/docs/_plan.yaml">content/docs/_plan.yaml</a> '
             f"with the pages that exist. Of {len(rows)} planned pages, {counts['exists']} exist, "
             f"{counts['in-progress']} are being written and {counts['missing']} are missing. "
             f"The build makes this page from the plan and the front matter of the pages, so it "
             f"is always current; search engines do not index it.</p>"]
    for sec in ds.sections:
        sec_rows = [r for r in rows if r[0] is sec]
        if not sec_rows:
            continue
        trs = []
        for _, e, doc, status in sec_rows:
            if doc is not None:
                title = f'<a href="{doc.url}">{html.escape(doc.title)}</a>'
            elif e.get("url"):
                title = f'<a href="{html.escape(e["url"])}">{html.escape(e["title"])}</a>'
            else:
                title = html.escape(e["title"])
            where = html.escape(e.get("path") or e.get("url") or "")
            notes = []
            if e.get("in_progress") and doc is None:
                notes.append(f"being written in {html.escape(e['in_progress'])}")
            if doc is not None and not doc.verified and not doc.generated and not doc.is_index:
                notes.append("no verified release in its front matter")
            if e.get("query"):
                notes.append(f"answers the search “{html.escape(e['query'])}”")
            trs.append(f'<tr><td>{title}</td><td><code>{where}</code></td>'
                       f'<td><span class="status s-{status}">{STATUS_TEXT[status]}</span></td>'
                       f'<td>{"; ".join(notes)}</td></tr>')
        parts.append(f'<h2 id="{sec.parts[0]}">{html.escape(sec.title)}</h2>'
                     '<div class="table-wrap"><table><thead><tr><th>Page</th><th>File</th>'
                     '<th>Status</th><th>Notes</th></tr></thead><tbody>' + "".join(trs)
                     + "</tbody></table></div>")
    if unplanned:
        items = "".join(f'<li><a href="{d.url}">{html.escape(d.title)}</a> '
                        f'<code>{html.escape(d.rel)}</code>, shown under {html.escape(d.section.title)}</li>'
                        for d in unplanned)
        parts.append('<h2 id="not-in-the-plan">Pages that are not in the plan</h2>'
                     "<p>These pages exist but no plan entry names them. Add them to the plan, "
                     "so that their section is chosen on purpose.</p>"
                     f"<ul>{items}</ul>")
    return "".join(parts), counts


# ---------------------------------------------------------------- docs output

def write_docset(out, ds, version, versions, canonical_ds):
    """Write every page of one copy of the documentation.

    canonical_ds is the copy under /docs/; a page links to its twin there as
    the canonical address when the twin exists, and to itself otherwise.
    """
    noindex = version.noindex
    for doc in ds.docs:
        body, toc = render_markdown(doc.body)
        body = retarget(body, ds.prefix)
        if doc.is_index and doc.meta.get("list_children", "true") != "false":
            body += child_list(ds, doc)
        twin = canonical_ds.by_path.get(doc.path)
        canonical = twin.url if twin else doc.url
        kind = f'<p class="kind">{doc.kind_label}</p>' if doc.kind_label and not doc.is_index else ""
        content = (f'<main class="docs">{sidebar(ds, doc, version_switcher(versions, version, ds, doc))}'
                   f'<article class="doc" id="top">{version_banner(versions, version, ds, doc)}'
                   f'{breadcrumbs(ds, doc)}{kind}<h1>{html.escape(doc.title)}</h1>{freshness(doc)}'
                   f'{body}{source_note(ds, doc)}</article></main>')
        md_url = doc.url + "index.md"
        head = (f'\n  <link rel="alternate" type="text/markdown" href="{md_url}">'
                + structured_data(ds, doc, body, toc, canonical))
        target = out / doc.url.strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page(doc.title, doc.description, content, active="Docs", extra_head=head,
                               canonical=canonical, image=doc.meta.get("image"), noindex=noindex,
                               og_type="article"), encoding="utf-8")
        (target.parent / "index.md").write_text(markdown_copy(doc), encoding="utf-8")
    # Recordings, images and other files that live next to the Markdown.
    for f in ds.root.rglob("*"):
        if f.is_file() and f.suffix != ".md" and not f.name.startswith("_"):
            target = out / ds.prefix.strip("/") / f.relative_to(ds.root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)


def write_coverage(out, ds, version, versions):
    body, counts = coverage_page(ds)
    project = next((s for s in ds.sections if s.parts[0] == "project"), ds.home)
    crumbs = (f'<p class="crumbs"><a href="{ds.prefix}">{html.escape(ds.home.title)}</a> / '
              f'<a href="{project.url}">{html.escape(project.title)}</a></p>')
    content = (f'<main class="docs">{sidebar(ds, project, version_switcher(versions, version, ds, None))}'
               f'<article class="doc" id="top">{crumbs}<h1>Documentation coverage</h1>{body}</article></main>')
    url = ds.prefix + COVERAGE_URL
    target = out / url.strip("/") / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page("Documentation coverage", "Which planned documentation pages exist, "
                           "which are being written and which are missing.", content, active="Docs",
                           canonical=url, noindex=True), encoding="utf-8")
    print(f"documentation plan: {counts['exists']} pages exist, {counts['in-progress']} in progress, "
          f"{counts['missing']} missing")


def check_freshness(ds, release):
    """Warn about hand-written pages that were not checked on the current release."""
    if not release:
        return
    for doc in ds.docs:
        if doc.is_index or doc.generated:
            continue
        if doc.verified is None:
            print(f"warning: {doc.rel}: no 'verified:' in front matter; "
                  f"check the page on {release} and record it")
        elif version_key(doc.verified[0]) < version_key(release):
            print(f"warning: {doc.rel}: verified on {doc.verified[0]}, older than the current "
                  f"release {release}; check the page again")


def build_docs(out):
    """Build every version in versions.yaml. Returns the DocSet under /docs/
    and the URL prefixes of the versioned copies, which stay out of the
    sitemap."""
    versions = load_versions()
    for v in versions:
        root, edit_base = fetch_source(v)
        v.docs = DocSet(root, v.prefix, v, edit_base)
        if v.is_current:
            v.unversioned = DocSet(root, "/docs/", v, edit_base)
    current = next(v for v in versions if v.is_current)
    check_freshness(current.unversioned, current.release)
    write_docset(out, current.unversioned, current, versions, current.unversioned)
    if current.unversioned.plan:
        write_coverage(out, current.unversioned, current, versions)
    count = len(current.unversioned.docs)
    for v in versions:
        write_docset(out, v.docs, v, versions, current.unversioned)
        count += len(v.docs.docs)
    return current, [v.prefix for v in versions], count


# ---------------------------------------------------------------- llms.txt

def markdown_copy(doc):
    return (f"# {doc.title}\n\n> {doc.description}\n\n"
            f"Source: {absolute(doc.url)}\n\n{plain_markdown(doc.body)}\n")


def absolute_links(text, base):
    """Make the links of a page's Markdown work outside its directory."""
    def repl(m):
        target = m.group(2)
        if re.match(r"[a-z]+:|#", target):
            return m.group(0)
        if target.startswith("/"):
            return f"{m.group(1)}({SITE_URL}{target})"
        return f"{m.group(1)}({SITE_URL}{base}{target})"
    return re.sub(r"(\])\(([^)\s]+)\)", repl, text)


def build_llms(out, ds, release):
    """Write /llms.txt, a map of the current documentation for language models,
    and /llms-full.txt, all of it in one Markdown file."""
    lines = ["# HeimdallOS", "", f"> {ds.home.description}", "",
             "HeimdallOS is an immutable operating system for Kubernetes nodes, managed through an API "
             "instead of a shell. It is a community-governed fork of Talos Linux and keeps the Talos "
             f"API and machine configuration format. This index covers the documentation of {release}. "
             "Every page is also available as Markdown at the address of the page followed by index.md.",
             ""]
    for sec in ds.sections:
        lines += [f"## {sec.title}", "", f"- [{sec.title}]({absolute(sec.url)}index.md): {sec.description}"]

        def walk(d, depth):
            for c in ds.children(d):
                lines.append(f"{'  ' * depth}- [{c.title}]({absolute(c.url)}index.md): {c.description}")
                walk(c, depth + 1)

        walk(sec, 0)
        lines.append("")
    lines += ["## Optional", "",
              f"- [All documentation in one file]({SITE_URL}/llms-full.txt): every page above as Markdown",
              f"- [Test reports]({SITE_URL}/reports/): results of the HeimdallOS test pipelines by version",
              f"- [Source code](https://github.com/HeimdallOS/heimdall): the HeimdallOS repository", ""]
    (out / "llms.txt").write_text("\n".join(lines), encoding="utf-8")
    full = [f"# HeimdallOS documentation ({release})", "",
            f"All pages of {SITE_URL}/docs/ in menu order, as Markdown.", ""]
    for doc in ds.reading_order():
        body = absolute_links(plain_markdown(doc.body), doc.url)
        full += ["---", "", f"# {doc.title}", "", f"URL: {absolute(doc.url)}", "",
                 f"> {doc.description}", "", body, ""]
    (out / "llms-full.txt").write_text("\n".join(full), encoding="utf-8")


# ---------------------------------------------------------------- reports

STATUS_LABEL = {"passed": "passed", "failed": "failed", "not-run": "not run",
                "skipped": "skipped", "cancelled": "cancelled", "in-progress": "in progress",
                "pass": "pass", "fail": "fail"}


SUITE_STATUSES = ("passed", "failed", "skipped", "cancelled", "in-progress", "not-run")


def badge(status):
    return f'<span class="status s-{html.escape(status)}">{STATUS_LABEL.get(status, html.escape(status))}</span>'


def num(value):
    return "&ndash;" if value is None else str(value)


def link(url, text):
    return f'<a href="{html.escape(url)}">{html.escape(text)}</a>' if url else "&ndash;"


def short(sha):
    return (sha or "")[:12]


def load_reports():
    reports = []
    for f in sorted(REPORTS.glob("*.json")):
        if f.name == "schema.json":
            continue
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("id") != f.stem:
            sys.exit(f"{f}: field id is {data.get('id')!r}, but the file name says {f.stem!r}")
        for key in ("schema", "version", "commit", "date", "suites", "scenarios", "coverage"):
            if key not in data:
                sys.exit(f"{f}: required field {key!r} is missing; see reports/README.md")
        bad = [s["name"] for s in data["suites"] if s.get("status") not in SUITE_STATUSES]
        bad += [s["name"] for s in data["scenarios"] if s.get("verdict") not in ("pass", "fail", "not-run")]
        if bad:
            sys.exit(f"{f}: unknown status or verdict in {bad}; see reports/README.md")
        if data.get("kind", "tests") not in ("tests", "verification"):
            sys.exit(f"{f}: unknown kind {data['kind']!r}; see reports/README.md")
        bad = [m.get("config") for m in data.get("verification", [])
               if m.get("expect") not in MODEL_OUTCOMES or m.get("outcome") not in MODEL_OUTCOMES + ("error",)]
        if bad:
            sys.exit(f"{f}: unknown expected outcome or outcome in {bad}; see reports/README.md")
        reports.append(data)
    reports.sort(key=lambda r: r["date"], reverse=True)
    return reports


def summary(report):
    counts = {}
    for s in report["suites"]:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    order = ["passed", "failed", "cancelled", "in-progress", "skipped", "not-run"]
    parts = [f'{badge(k)}&nbsp;{counts[k]}' for k in order if k in counts]
    verdicts = {}
    for s in report["scenarios"]:
        verdicts[s["verdict"]] = verdicts.get(s["verdict"], 0) + 1
    parts += [f'scenarios {badge(k)}&nbsp;{n}' for k, n in sorted(verdicts.items())]
    return " ".join(parts)


def commit_link(repo, sha):
    if not sha:
        return "&ndash;"
    return link(f"https://github.com/{repo}/commit/{sha}", short(sha))


MODEL_OUTCOMES = ("hold", "violation")


def model_result(outcome, invariant):
    if outcome == "violation":
        return f"violates {invariant}"
    return {"hold": "no violation", "error": "TLC did not finish"}.get(outcome, outcome)


def model_rows(report, repo):
    """One table row per model-checked configuration of a verification report."""
    rows = []
    for m in report["verification"]:
        source = f"https://github.com/{repo}/blob/{report['commit']}/verification/tla/{m['config']}"
        got = model_result(m["outcome"], m.get("violated"))
        want = model_result(m["expect"], m.get("expectedInvariant"))
        status = "passed" if got == want else "failed"
        desc = f'<br><span class="muted">{html.escape(m["description"])}</span>' if m.get("description") else ""
        rows.append(
            f'<tr><td>{link(source, m["config"])}{desc}</td>'
            f'<td>{html.escape(", ".join(m.get("invariants", [])))}</td>'
            f'<td>{html.escape(want or "")}</td><td>{html.escape(got or "")} {badge(status)}</td>'
            f'<td class="n">{num(m.get("distinctStates"))}</td><td class="n">{num(m.get("depth"))}</td>'
            f'<td class="n">{num(m.get("seconds"))}</td></tr>')
    return ('<div class="table-wrap"><table><thead><tr><th>Configuration</th><th>Invariants</th>'
            '<th>Expected</th><th>Result</th><th>Distinct states</th><th>Depth</th><th>Seconds</th>'
            '</tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")


def build_report_page(report):
    repo = report.get("repository", "HeimdallOS/heimdall")
    rows = []
    for s in report["suites"]:
        where = ""
        if s.get("commit") and s["commit"] != report["commit"]:
            where = f'<br><span class="muted">on {html.escape(s.get("ref", ""))} at {commit_link(repo, s["commit"])}</span>'
        note = f'<br><span class="muted">{html.escape(s["notes"])}</span>' if s.get("notes") else ""
        rows.append(
            f'<tr><td>{html.escape(s["name"])}{where}{note}</td><td>{badge(s["status"])}</td>'
            f'<td class="n">{num(s.get("passed"))}</td><td class="n">{num(s.get("failed"))}</td>'
            f'<td class="n">{num(s.get("skipped"))}</td><td>{html.escape(s.get("unit") or "")}</td>'
            f'<td>{link(s.get("link"), "log")}</td></tr>')
    suites = ('<div class="table-wrap"><table><thead><tr><th>Suite</th><th>Status</th><th>Passed</th>'
              '<th>Failed</th><th>Skipped</th><th>Counted in</th><th>Run</th></tr></thead><tbody>'
              + "".join(rows) + "</tbody></table></div>")
    if not rows:
        suites = "<p>No test suites ran for this report.</p>"
    if report["scenarios"]:
        srows = "".join(
            f'<tr><td>{html.escape(s["name"])}'
            + (f'<br><span class="muted">{html.escape(s["notes"])}</span>' if s.get("notes") else "")
            + f'</td><td>{badge(s["verdict"])}</td><td>{link(s.get("recording"), "recording")}</td>'
            f'<td>{link(s.get("link"), "details")}</td></tr>' for s in report["scenarios"])
        scenarios = ('<div class="table-wrap"><table><thead><tr><th>Scenario</th><th>Verdict</th>'
                     '<th>Recording</th><th>Details</th></tr></thead><tbody>' + srows + "</tbody></table></div>")
    else:
        scenarios = "<p>No scenario tests ran for this report.</p>"
    cov = report["coverage"] or {}
    if cov.get("percent") is None:
        coverage = "<p>Code coverage was not measured for this report.</p>"
    else:
        coverage = f'<p>Unit tests covered {cov["percent"]:.1f}% of statements. {link(cov.get("link"), "Coverage report")}</p>'
    notes = f'<p>{html.escape(report["notes"])}</p>' if report.get("notes") else ""
    evidence = ""
    if report.get("evidence"):
        evidence = "<h2>Test evidence</h2><ul>" + "".join(
            f'<li>{link(item["link"], item["name"])}</li>' for item in report["evidence"]) + "</ul>"
    body = (f'<main class="wide-main"><p class="crumbs"><a href="/reports/">Test reports</a></p>'
            f'<h1>{html.escape(report.get("title") or report["version"])}</h1>'
            f'<p class="meta">Version <strong>{html.escape(report["version"])}</strong>, '
            f'commit {commit_link(repo, report["commit"])} of {link("https://github.com/" + repo, repo)}, '
            f'{html.escape(report["date"])}. '
            f'<a href="/reports/{html.escape(report["id"])}.json">Raw JSON</a></p>{notes}{evidence}'
            + (f'<h2>Model checking</h2><p>Each configuration was checked with TLC, the TLA+ model checker. '
               f'A configuration that describes the code before a fix, or a known limit, is expected to '
               f'violate an invariant; the result passes when TLC finds that violation.</p>'
               f'{model_rows(report, repo)}</main>'
               if report.get("kind") == "verification" else
               f'<h2>Suites</h2>{suites}<h2>Scenarios</h2>{scenarios}<h2>Coverage</h2>{coverage}</main>'))
    return body


def build_reports(out):
    reports = load_reports()
    (out / "reports").mkdir(parents=True, exist_ok=True)
    for f in REPORTS.glob("*.json"):
        shutil.copy2(f, out / "reports" / f.name)
    if (REPORTS / "evidence").is_dir():
        shutil.copytree(REPORTS / "evidence", out / "reports" / "evidence", dirs_exist_ok=True)
    versions = {}
    for r in reports:
        versions.setdefault(r["version"], []).append(r)
    sections = []
    for version, runs in versions.items():
        rows = "".join(
            f'<tr><td><a href="/reports/{html.escape(r["id"])}/">{html.escape(r["date"][:10])}</a></td>'
            f'<td>{html.escape(r.get("title") or "")}</td>'
            f'<td>{commit_link(r.get("repository", "HeimdallOS/heimdall"), r["commit"])}</td>'
            f'<td>{summary(r)}</td></tr>' for r in runs)
        sections.append(f'<h2 id="v-{html.escape(version)}">{html.escape(version)}</h2>'
                        '<div class="table-wrap"><table><thead><tr><th>Date</th><th>Report</th>'
                        '<th>Commit</th><th>Results</th></tr></thead><tbody>' + rows + "</tbody></table></div>")
    intro = ("<p>Every report on this page comes from a real run of the HeimdallOS test pipelines. "
             "A suite that did not run is listed as not run, and a number that the pipeline did not "
             "produce is shown as a dash. Reports are grouped by version, newest first, and each one "
             "links to the CI logs and recordings it was made from. The "
             f'<a href="{SITE_REPO}/blob/main/reports/README.md">report format</a> is documented with '
             "the website source.</p>")
    body = (f'<main class="wide-main"><h1>Test reports</h1>{intro}'
            + ("".join(sections) if sections else "<p>No reports have been published yet.</p>") + "</main>")
    (out / "reports" / "index.html").write_text(
        page("Test reports", "Results of the HeimdallOS test pipelines, by version.", body, active="Test reports"),
        encoding="utf-8")
    for r in reports:
        target = out / "reports" / r["id"] / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page(r.get("title") or f'Test report {r["id"]}',
                               f'Test results for HeimdallOS {r["version"]}.',
                               build_report_page(r), active="Test reports"), encoding="utf-8")
    compliance = [r for r in reports if re.fullmatch(r"compliance-\d+", r["id"])]
    if compliance:
        latest = max(compliance, key=lambda r: int(r["id"].removeprefix("compliance-")))
        target = out / "reports" / "compliance-latest" / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(redirect_page(f'/reports/{latest["id"]}/'), encoding="utf-8")
    return len(reports)


# ---------------------------------------------------------------- redirects and sitemap

def absolute(url):
    return SITE_URL + url if url.startswith("/") else url


def redirect_page(target):
    href = html.escape(target)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>This page has moved | HeimdallOS</title>
  <link rel="canonical" href="{html.escape(absolute(target))}">
  <meta name="robots" content="noindex">
  <meta http-equiv="refresh" content="0; url={href}">
</head>
<body>
  <p>This page has moved to <a href="{href}">{href}</a>.</p>
</body>
</html>
"""


def build_redirects(out):
    """Write a redirect page at every old path listed in redirects.yaml."""
    path = ROOT / "redirects.yaml"
    entries = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for old, new in entries.items():
        if not (old.startswith("/") and old.endswith("/")):
            sys.exit(f"redirects.yaml: {old!r} must be a site path that starts and ends with '/'")
        if not isinstance(new, str) or not (new.startswith("/") or new.startswith("https://")):
            sys.exit(f"redirects.yaml: the target of {old} must be a site path or an https:// URL")
        target = out / old.strip("/") / "index.html"
        if target.exists():
            sys.exit(f"redirects.yaml: {old} is still a page of the site; remove the page or the redirect")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(redirect_page(new), encoding="utf-8")
    return len(entries)


NOINDEX = re.compile(r'<meta name="robots" content="[^"]*noindex')


def build_sitemap(out, skip_prefixes=()):
    """List every indexable page in sitemap.xml and point robots.txt at it.

    Redirect pages, pages marked noindex and the versioned copies of the
    documentation stay out of the sitemap: it lists the current version only,
    under /docs/.
    """
    urls = []
    for f in sorted(out.rglob("index.html")):
        rel = f.parent.relative_to(out).as_posix()
        if any(("/" + rel + "/").startswith(p) for p in skip_prefixes):
            continue
        if NOINDEX.search(f.read_text(encoding="utf-8")):
            continue
        urls.append(SITE_URL + ("/" if rel == "." else f"/{rel}/"))
    body = "".join(f"  <url><loc>{html.escape(u)}</loc></url>\n" for u in urls)
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n",
        encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n",
                                    encoding="utf-8")
    return len(urls)


def finish_html(out, release):
    """Give hand-written pages (the home page, the meeting page) and other pages
    without one a canonical link, and the home page its SoftwareApplication
    data."""
    for f in out.rglob("*.html"):
        text = f.read_text(encoding="utf-8")
        if 'rel="canonical"' in text or "</head>" not in text:
            continue
        rel = f.relative_to(out).as_posix()
        url = "/" + (rel[:-len("index.html")] if rel.endswith("index.html") else rel)
        head = f'  <link rel="canonical" href="{SITE_URL}{url}">\n'
        if 'name="twitter:card"' not in text:
            head += '  <meta name="twitter:card" content="summary_large_image">\n'
        if url == "/":
            app = {"@context": "https://schema.org", "@type": "SoftwareApplication",
                   "name": "HeimdallOS", "url": SITE_URL + "/",
                   "applicationCategory": "Operating system for Kubernetes nodes",
                   "operatingSystem": "Linux", "softwareVersion": release,
                   "license": "https://www.mozilla.org/en-US/MPL/2.0/",
                   "downloadUrl": "https://github.com/HeimdallOS/heimdall/releases",
                   "codeRepository": "https://github.com/HeimdallOS/heimdall",
                   "description": "An immutable operating system for Kubernetes nodes, managed through "
                                  "an API. A community-governed fork of Talos Linux.",
                   "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
                   "publisher": PUBLISHER}
            head += f'  <script type="application/ld+json">{json.dumps(app)}</script>\n'
        f.write_text(text.replace("</head>", head + "</head>", 1), encoding="utf-8")


# ---------------------------------------------------------------- blog
#
# A post is a directory content/blog/<slug>/ with index.md and the images it
# shows. The front matter needs title, description, date (YYYY-MM-DD) and
# author; image: names the picture for link previews. Posts are listed newest
# first at /blog/, and /blog/feed.xml carries them for feed readers.

BLOG = CONTENT / "blog"


def load_posts():
    posts = []
    if not BLOG.is_dir():
        return posts
    for d in sorted(p for p in BLOG.iterdir() if p.is_dir()):
        src = d / "index.md"
        meta, body = split_front_matter(src.read_text(encoding="utf-8"), src)
        for key in ("title", "description", "date", "author"):
            if not meta.get(key):
                sys.exit(f"{src}: front matter needs {key}")
        date = meta["date"]
        if not isinstance(date, datetime.date):
            date = datetime.date.fromisoformat(str(date))
        posts.append({"slug": d.name, "dir": d, "meta": meta, "body": body, "date": date,
                      "url": f"/blog/{d.name}/"})
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return posts


def post_date(post):
    return f'<time datetime="{post["date"].isoformat()}">{post["date"].strftime("%-d %B %Y")}</time>'


def build_blog(out):
    posts = load_posts()
    if not posts:
        return 0
    feed_head = '\n  <link rel="alternate" type="application/rss+xml" title="HeimdallOS blog" href="/blog/feed.xml">'
    for post in posts:
        meta = post["meta"]
        body, _ = render_markdown(post["body"])
        image = post["url"] + meta["image"] if meta.get("image") else None
        data = {"@context": "https://schema.org", "@type": "BlogPosting",
                "headline": meta["title"], "description": meta["description"],
                "datePublished": post["date"].isoformat(),
                "author": {"@type": "Person", "name": meta["author"]},
                "publisher": PUBLISHER, "mainEntityOfPage": SITE_URL + post["url"]}
        if image:
            data["image"] = absolute(image)
        head = feed_head + f'\n  <script type="application/ld+json">{json.dumps(data)}</script>'
        content = (f'<main class="wide-main blog"><article class="doc post" id="top">'
                   f'<p class="kind"><a href="/blog/">Blog</a></p>'
                   f'<h1>{html.escape(meta["title"])}</h1>'
                   f'<p class="byline">{html.escape(meta["author"])} · {post_date(post)}</p>'
                   f'{body}</article></main>')
        target = out / "blog" / post["slug"] / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page(meta["title"], meta["description"], content, active="Blog",
                               extra_head=head, canonical=post["url"], image=image, og_type="article"),
                          encoding="utf-8")
        for f in post["dir"].iterdir():
            if f.is_file() and f.name != "index.md":
                shutil.copy2(f, target.parent / f.name)
    items = "".join(
        f'<li><h2><a href="{p["url"]}">{html.escape(p["meta"]["title"])}</a></h2>'
        f'<p class="byline">{html.escape(p["meta"]["author"])} · {post_date(p)}</p>'
        f'<p>{html.escape(p["meta"]["description"])}</p></li>'
        for p in posts)
    content = (f'<main class="wide-main blog"><article class="doc" id="top"><h1>Blog</h1>'
               f'<p>Release notes, design write-ups and stories from the HeimdallOS community. '
               f'Subscribe with the <a href="/blog/feed.xml">RSS feed</a>.</p>'
               f'<ul class="posts">{items}</ul></article></main>')
    (out / "blog").mkdir(parents=True, exist_ok=True)
    (out / "blog" / "index.html").write_text(
        page("Blog", "Release notes, design write-ups and stories from the HeimdallOS community.",
             content, active="Blog", extra_head=feed_head, canonical="/blog/"), encoding="utf-8")
    rss_items = "".join(
        "  <item>\n"
        f"    <title>{html.escape(p['meta']['title'])}</title>\n"
        f"    <link>{SITE_URL}{p['url']}</link>\n"
        f"    <guid>{SITE_URL}{p['url']}</guid>\n"
        f"    <pubDate>{p['date'].strftime('%a, %d %b %Y')} 00:00:00 +0000</pubDate>\n"
        f"    <description>{html.escape(p['meta']['description'])}</description>\n"
        "  </item>\n"
        for p in posts)
    (out / "blog" / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>\n'
        f"  <title>HeimdallOS blog</title>\n  <link>{SITE_URL}/blog/</link>\n"
        "  <description>Release notes, design write-ups and stories from the HeimdallOS community.</description>\n"
        f"{rss_items}</channel></rss>\n", encoding="utf-8")
    return len(posts)


# ---------------------------------------------------------------- main

def main():
    global VERSIONS_FILE
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "_site"))
    parser.add_argument("--versions", default=str(VERSIONS_FILE),
                        help="the list of documentation versions to build (default: versions.yaml)")
    args = parser.parse_args()
    VERSIONS_FILE = pathlib.Path(args.versions)
    out = pathlib.Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for entry in ROOT.iterdir():
        if entry.name in NOT_PUBLISHED or entry.name.startswith("."):
            continue
        if entry.is_dir():
            shutil.copytree(entry, out / entry.name)
        else:
            shutil.copy2(entry, out / entry.name)
    (out / ".nojekyll").write_text("")
    current, versioned, pages = build_docs(out)
    build_llms(out, current.unversioned, current.release or current.name)
    posts = build_blog(out)
    reports = build_reports(out)
    redirects = build_redirects(out)
    finish_html(out, current.release or current.name)
    indexed = build_sitemap(out, versioned)
    print(f"built {pages} documentation pages, {posts} blog posts, {reports} test reports and {redirects} redirects "
          f"into {out}; {indexed} pages in the sitemap")


if __name__ == "__main__":
    main()
