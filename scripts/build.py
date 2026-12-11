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

class Doc:
    def __init__(self, src):
        self.src = src
        rel = src.relative_to(CONTENT)
        parts = list(rel.with_suffix("").parts)
        self.is_index = parts[-1] == "_index"
        if self.is_index:
            parts = parts[:-1]
        self.parts = parts
        self.url = "/" + "/".join(parts) + "/"
        text = src.read_text(encoding="utf-8")
        self.meta, self.body = split_front_matter(text, src)
        self.title = self.meta.get("title", parts[-1])
        self.weight = int(self.meta.get("weight", "100"))
        self.description = self.meta.get("description", "")

    @property
    def parent_url(self):
        if len(self.parts) <= 1:
            return None
        return "/" + "/".join(self.parts[:-1]) + "/"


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
    the table row it sits in.
    """
    blocks = []

    def stash(match):
        blocks.append((match.group(1), match.group(2).rstrip("\n")))
        return f"HLBLOCK{len(blocks) - 1:05d}X"

    text = HIGHLIGHT.sub(stash, text)
    md = markdown.Markdown(extensions=["extra", "toc", "admonition", "sane_lists"],
                           extension_configs={"toc": {"permalink": False}})
    out = md.convert(text)
    for i, (lang, code) in enumerate(blocks):
        pre = f'<pre><code class="language-{lang}">{html.escape(code)}</code></pre>'
        token = f"HLBLOCK{i:05d}X"
        out = out.replace(f"<p>{token}</p>", pre).replace(token, pre)
    # Wide tables scroll inside their own box instead of widening the page.
    out = out.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    return out


def sidebar(docs, current):
    by_url = {d.url: d for d in docs}
    sections = sorted((d for d in docs if len(d.parts) == 2), key=lambda d: (d.weight, d.title))
    items = []
    for sec in sections:
        cls = ' class="active"' if sec.url == current.url else ""
        children = sorted((d for d in docs if d.parent_url == sec.url),
                          key=lambda d: (d.weight, d.title))
        sub = "".join(
            f'<li><a href="{c.url}"{" class=\"active\"" if current.url.startswith(c.url) else ""}>'
            f'{html.escape(c.title)}</a></li>' for c in children)
        items.append(f'<li><a href="{sec.url}"{cls}>{html.escape(sec.title)}</a>'
                     + (f"<ul>{sub}</ul>" if sub else "") + "</li>")
    root = by_url.get("/docs/")
    head = f'<a class="side-home" href="/docs/">{html.escape(root.title if root else "Docs")}</a>'
    return f'<aside class="side">{head}<ul>{"".join(items)}</ul></aside>'


def breadcrumbs(docs, doc):
    by_url = {d.url: d for d in docs}
    trail = []
    for i in range(1, len(doc.parts)):
        url = "/" + "/".join(doc.parts[:i]) + "/"
        if url in by_url:
            trail.append(f'<a href="{url}">{html.escape(by_url[url].title)}</a>')
    return '<p class="crumbs">' + " / ".join(trail) + "</p>" if trail else ""


def child_list(docs, doc):
    children = sorted((d for d in docs if d.parent_url == doc.url), key=lambda d: (d.weight, d.title))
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


def build_docs(out):
    docs = [Doc(p) for p in sorted((CONTENT / "docs").rglob("*.md"))]
    for doc in docs:
        body = render_markdown(doc.body)
        if doc.is_index and doc.meta.get("list_children", "true") != "false":
            body += child_list(docs, doc)
        content = (f'<main class="docs">{sidebar(docs, doc)}<article class="doc" id="top">'
                   f'{breadcrumbs(docs, doc)}<h1>{html.escape(doc.title)}</h1>'
                   f'{body}{source_note(doc)}</article></main>')
        target = out / doc.url.strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page(doc.title, doc.description or doc.title, content, active="Docs"),
                          encoding="utf-8")
    # Recordings, images and other files that live next to the Markdown.
    for f in (CONTENT / "docs").rglob("*"):
        if f.is_file() and f.suffix != ".md":
            target = out / f.relative_to(CONTENT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
    return len(docs)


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
