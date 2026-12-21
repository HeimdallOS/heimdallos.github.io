#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Fail when the built website has a broken link.

Every link inside the site must point to a file that exists and, when it has a
#fragment, to an element with that id or name. With --external, links to other
sites are requested too; a 404, 410 or a host that does not resolve fails the
check, while rate limits and timeouts are reported as warnings.

With --previous-sitemap, every URL of that sitemap (the published site's
sitemap.xml, or a file) must still exist in the new build, as a page or as a
redirect from redirects.yaml, so that no published address turns into a 404.

    python3 scripts/check-links.py _site [--external]
        [--previous-sitemap https://heimdallos.github.io/sitemap.xml]
"""

import argparse
import concurrent.futures
import html.parser
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

# Links that cannot exist before a pull request is merged, such as "edit this
# page" links to files the pull request adds.
EXTERNAL_SKIP = (
    "https://github.com/HeimdallOS/heimdallos.github.io/edit/",
    "https://github.com/HeimdallOS/heimdallos.github.io/blob/",
    "https://heimdallos.github.io/",
    "https://meet.google.com/",
    "https://calendar.google.com/",
)

# Paths on this host that other repositories of the organization publish with
# their own GitHub Pages, such as the Slack invitation from HeimdallOS/slack.
# They are not part of this build, so they are checked over HTTP.
OTHER_REPO_PAGES = ("/slack/",)


class Collector(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.anchors = [], set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for key in ("id", "name"):
            if attrs.get(key) and (key == "id" or tag == "a"):
                self.anchors.add(attrs[key])
        for key in ("href", "src"):
            if attrs.get(key) and not (tag == "link" and attrs.get("rel") == "preconnect"):
                self.links.append(attrs[key])


def target_file(site, page, url_path):
    if url_path.startswith("/"):
        path = site / url_path.lstrip("/")
    else:
        path = (page.parent / url_path)
    if url_path.endswith("/") or path.is_dir():
        path = path / "index.html"
    return path.resolve()


SITE_URL = "https://heimdallos.github.io"


def previous_urls(source):
    """Read the <loc> entries of a sitemap from a URL or a file. A sitemap that
    does not exist yet (HTTP 404) gives no URLs; any other failure stops the
    check, so that a network problem never lets a removed page through."""
    if source.startswith(("http://", "https://")):
        req = urllib.request.Request(source, headers={"User-Agent": "heimdallos-link-check"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                text = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                print(f"warning: {source} does not exist yet; skipping the check of removed pages")
                return []
            sys.exit(f"cannot read {source}: HTTP {e.code}")
        except Exception as e:  # DNS failure, refused connection, timeout
            sys.exit(f"cannot read {source}: {e}")
    else:
        text = pathlib.Path(source).read_text(encoding="utf-8")
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("site")
    parser.add_argument("--external", action="store_true")
    parser.add_argument("--previous-sitemap", metavar="URL_OR_FILE",
                        help="fail when a URL of this sitemap is missing from the new build")
    args = parser.parse_args()
    site = pathlib.Path(args.site).resolve()

    pages = {}
    for f in site.rglob("*.html"):
        c = Collector()
        c.feed(f.read_text(encoding="utf-8"))
        pages[f.resolve()] = c

    if not pages:
        sys.exit(f"{site}: no HTML pages to check")

    broken, external = [], {}
    for page, c in pages.items():
        for raw in c.links:
            if raw.startswith(tuple(SITE_URL + p for p in OTHER_REPO_PAGES)):
                external.setdefault(raw.split("#")[0], page)
                continue
            if raw.startswith(SITE_URL + "/"):
                # An absolute link to this site, such as a canonical link, must
                # point to a page of this build.
                raw = raw[len(SITE_URL):]
            url = urllib.parse.urlsplit(raw)
            if url.scheme in ("mailto", "tel", "data", "webcal"):
                continue
            if url.scheme in ("http", "https"):
                external.setdefault(raw.split("#")[0], page)
                continue
            path = urllib.parse.unquote(url.path)
            target = page if not path else target_file(site, page, path)
            if not target.exists():
                broken.append(f"{page.relative_to(site)}: {raw} -> no such file")
                continue
            if url.fragment and target.suffix == ".html":
                fragment = urllib.parse.unquote(url.fragment)
                if fragment not in pages[target].anchors:
                    broken.append(f"{page.relative_to(site)}: {raw} -> no element with id {fragment!r}")

    if args.previous_sitemap:
        for url in previous_urls(args.previous_sitemap):
            if not url.startswith(SITE_URL + "/"):
                continue
            path = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
            if not target_file(site, site / "index.html", path).exists():
                broken.append(f"sitemap: {url} was published and is gone; "
                              "add it to redirects.yaml")

    warnings = []
    if args.external:
        todo = {
            u: p
            for u, p in external.items()
            if not u.startswith(EXTERNAL_SKIP) or u.startswith(tuple(SITE_URL + p for p in OTHER_REPO_PAGES))
        }

        def check(url):
            req = urllib.request.Request(url, headers={"User-Agent": "heimdallos-link-check"})
            try:
                with urllib.request.urlopen(req, timeout=20):
                    return url, None
            except urllib.error.HTTPError as e:
                return url, e.code
            except Exception as e:  # DNS failure, refused connection, timeout
                return url, str(e)

        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            for url, err in pool.map(check, todo):
                where = todo[url].relative_to(site)
                if err is None:
                    continue
                if err in (404, 410) or (isinstance(err, str) and "Name or service not known" in err):
                    broken.append(f"{where}: {url} -> {err}")
                else:
                    warnings.append(f"{where}: {url} -> {err}")

    for w in warnings:
        print(f"warning: {w}")
    for b in broken:
        print(f"broken: {b}")
    print(f"checked {len(pages)} pages, {len(external)} external links; {len(broken)} broken")
    sys.exit(1 if broken else 0)


if __name__ == "__main__":
    main()
