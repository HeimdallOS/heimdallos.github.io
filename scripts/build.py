#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Build the HeimdallOS website into a directory of static files.

The hand-written pages (index.html, meeting/, brand/) are copied as they are.
Markdown under content/docs becomes /docs/, and the JSON test reports under
reports/ become /reports/.

    python3 scripts/build.py            # writes _site/
    python3 scripts/build.py --out DIR
"""

import argparse
import html
import json
import pathlib
import re
import shutil
import sys

import markdown
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
REPORTS = ROOT / "reports"
SITE_REPO = "https://github.com/HeimdallOS/heimdallos.github.io"
SITE_URL = "https://heimdallos.github.io"

# Files and directories that are sources or tooling, not part of the website.
NOT_PUBLISHED = {".git", ".github", "_site", "content", "scripts", "reports",
                 "README.md", "requirements.txt", ".gitignore", "node_modules",
                 "redirects.yaml"}

NAV = [
    ("Docs", "/docs/"),
    ("Test reports", "/reports/"),
    ("Roadmap", "/#roadmap"),
    ("Community", "/#community"),
    ("GitHub", "https://github.com/HeimdallOS/heimdall"),
    ("Telegram", "https://t.me/heimdallOS"),
]

FOOTER = ("Code inherited from Talos Linux is licensed under MPL-2.0, and new code is licensed "
          "under Apache-2.0. Talos Linux is a trademark of Sidero Labs, Inc. HeimdallOS is an "
          "independent project and is not affiliated with or endorsed by Sidero Labs or Yardi.")


def page(title, description, body, active="", extra_head=""):
    nav = "\n".join(
        f'      <a href="{href}"{" class=\"active\"" if label == active else ""}>{label}</a>'
        for label, href in NAV)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)} | HeimdallOS</title>
  <meta name="description" content="{html.escape(description)}">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(description)}">
  <meta property="og:image" content="https://heimdallos.github.io/brand/social-card.png">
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

KIND_FOLDERS = {"tutorials": "Tutorial", "how-to": "How-to guide",
                "reference": "Reference", "explanation": "Explanation"}
# Where a page goes when neither its front matter nor the plan names a section.
DEFAULT_SECTION = {"tutorials": "getting-started", "how-to": "operate",
                   "reference": "reference", "explanation": "explanation"}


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
        self.url = prefix + "".join(p + "/" for p in parts)
        text = src.read_text(encoding="utf-8")
        self.meta, self.body = split_front_matter(text, src)
        self.title = self.meta.get("title", parts[-1] if parts else "Documentation")
        self.weight = int(self.meta.get("weight", "100"))
        self.description = self.meta.get("description", "")
        self.is_section = self.is_index and self.meta.get("kind") == "section"
        self.section = None                     # the section Doc, set by DocSet
        self.nav_parent = None                  # the Doc above this one in menus and breadcrumbs

    @property
    def folder(self):
        return self.parts[0] if self.parts else ""

    @property
    def kind_label(self):
        return KIND_FOLDERS.get(self.folder, "")


class DocSet:
    """All pages of one copy of the documentation, with their navigation."""

    def __init__(self, root, prefix="/docs/"):
        self.root, self.prefix = root, prefix
        self.docs = [Doc(p, root, prefix) for p in sorted(root.rglob("*.md"))]
        self.by_url = {d.url: d for d in self.docs}
        self.home = self.by_url.get(prefix)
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


HIGHLIGHT = re.compile(r"\{\{<\s*highlight\s+(\w+)\s*>\}\}\n?(.*?)\{\{<\s*/highlight\s*>\}\}", re.S)


def render_markdown(text):
    """Render Markdown to HTML.

    Code blocks written as {{< highlight >}} shortcodes (the generated reference
    uses them, also inside table cells) are swapped for placeholders before
    Markdown runs and restored afterwards, so a multi-line block does not break
    the table row it sits in. Every heading gets an id made from its text, and a
    link to itself that appears on hover.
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
    return out


def sidebar(ds, current):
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
    title = ds.home.title if ds.home else "Documentation"
    head = f'<a class="side-home" href="{ds.prefix}">{html.escape(title)}</a>'
    return f'<aside class="side"><nav aria-label="Documentation">{head}<ul>{"".join(items)}</ul></nav></aside>'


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
        + (f"<br><span class=\"muted\">{html.escape(c.description)}</span>" if c.description else "")
        + "</li>" for c in children)
    return f'<ul class="children">{rows}</ul>'


def source_note(doc):
    if doc.meta.get("generated_from"):
        return (f'<p class="source">This page is generated from <a href="{doc.meta["generated_from"]}">'
                f'the HeimdallOS source code</a>, which HeimdallOS inherited from Talos Linux. '
                f'The generated text is licensed under '
                f'<a href="https://www.mozilla.org/en-US/MPL/2.0/">MPL-2.0</a>; '
                f'it still names Talos where the code does.</p>')
    rel = doc.src.relative_to(ROOT).as_posix()
    return f'<p class="source"><a href="{SITE_REPO}/edit/main/{rel}">Edit this page on GitHub</a></p>'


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
    unplanned = [d for d in ds.docs if d.rel not in seen and not d.is_index
                 and not d.meta.get("generated_from")]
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

def build_docs(out, root=CONTENT / "docs", prefix="/docs/"):
    ds = DocSet(root, prefix)
    for doc in ds.docs:
        body = render_markdown(doc.body)
        if doc.is_index and doc.meta.get("list_children", "true") != "false":
            body += child_list(ds, doc)
        kind = f'<p class="kind">{doc.kind_label}</p>' if doc.kind_label and not doc.is_index else ""
        content = (f'<main class="docs">{sidebar(ds, doc)}<article class="doc" id="top">'
                   f'{breadcrumbs(ds, doc)}{kind}<h1>{html.escape(doc.title)}</h1>'
                   f'{body}{source_note(doc)}</article></main>')
        target = out / doc.url.strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page(doc.title, doc.description or doc.title, content, active="Docs"),
                          encoding="utf-8")
    if ds.plan:
        body, counts = coverage_page(ds)
        project = next((s for s in ds.sections if s.parts[0] == "project"), None)
        crumbs = (f'<p class="crumbs"><a href="{ds.prefix}">{html.escape(ds.home.title)}</a> / '
                  f'<a href="{project.url}">{html.escape(project.title)}</a></p>') if project else ""
        content = (f'<main class="docs">{sidebar(ds, project or ds.home)}<article class="doc" id="top">'
                   f'{crumbs}<h1>Documentation coverage</h1>{body}</article></main>')
        target = out / (prefix + COVERAGE_URL).strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page("Documentation coverage", "Which planned documentation pages exist, "
                               "which are being written and which are missing.", content, active="Docs",
                               extra_head='\n  <meta name="robots" content="noindex">'), encoding="utf-8")
        print(f"documentation plan: {counts['exists']} pages exist, {counts['in-progress']} in progress, "
              f"{counts['missing']} missing")
    # Recordings, images and other files that live next to the Markdown.
    for f in root.rglob("*"):
        if f.is_file() and f.suffix != ".md" and not f.name.startswith("_"):
            target = out / prefix.strip("/") / f.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
    return len(ds.docs)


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
    body = (f'<main class="wide-main"><p class="crumbs"><a href="/reports/">Test reports</a></p>'
            f'<h1>{html.escape(report.get("title") or report["version"])}</h1>'
            f'<p class="meta">Version <strong>{html.escape(report["version"])}</strong>, '
            f'commit {commit_link(repo, report["commit"])} of {link("https://github.com/" + repo, repo)}, '
            f'{html.escape(report["date"])}. '
            f'<a href="/reports/{html.escape(report["id"])}.json">Raw JSON</a></p>{notes}'
            f'<h2>Suites</h2>{suites}<h2>Scenarios</h2>{scenarios}<h2>Coverage</h2>{coverage}</main>')
    return body


def build_reports(out):
    reports = load_reports()
    (out / "reports").mkdir(parents=True, exist_ok=True)
    for f in REPORTS.glob("*.json"):
        shutil.copy2(f, out / "reports" / f.name)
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


def build_sitemap(out):
    """List every indexable page in sitemap.xml and point robots.txt at it.

    Redirect pages and pages marked noindex stay out of the sitemap.
    """
    urls = []
    for f in sorted(out.rglob("index.html")):
        if NOINDEX.search(f.read_text(encoding="utf-8")):
            continue
        rel = f.parent.relative_to(out).as_posix()
        urls.append(SITE_URL + ("/" if rel == "." else f"/{rel}/"))
    body = "".join(f"  <url><loc>{html.escape(u)}</loc></url>\n" for u in urls)
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n",
        encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n",
                                    encoding="utf-8")
    return len(urls)


# ---------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "_site"))
    args = parser.parse_args()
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
    pages = build_docs(out)
    reports = build_reports(out)
    redirects = build_redirects(out)
    indexed = build_sitemap(out)
    print(f"built {pages} documentation pages, {reports} test reports and {redirects} redirects "
          f"into {out}; {indexed} pages in the sitemap")


if __name__ == "__main__":
    main()
