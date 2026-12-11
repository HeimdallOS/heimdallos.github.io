#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Copy the generated reference from HeimdallOS/heimdall into content/docs/reference.

The CLI, API and machine configuration reference in heimdall is generated from
the code (cobra commands, protobuf definitions and Go struct comments) by
`make docs`, and it is licensed under MPL-2.0 like the code it comes from.
This script reads it from a git ref, so the working tree of the heimdall
checkout does not matter, and rewrites only the front matter and Hugo
shortcodes that this site does not have.

    python3 scripts/import-reference.py --heimdall ../heimdall --ref origin/main
"""

import argparse
import pathlib
import re
import subprocess

from markdown.extensions.toc import slugify as toc_slugify

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEST = ROOT / "content" / "docs" / "reference"
REPO = "https://github.com/HeimdallOS/heimdall"
LICENSE_NOTE = ("<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. "
                "Licensed under MPL-2.0. Do not edit by hand. -->\n")

RELREF = re.compile(r"\[([^\]]+)\]\(\{\{<\s*relref\s+\"[^\"]*\"\s*>\}\}\)")
LOCAL_LINK = re.compile(r"\[([^\]]+)\]\(#([^)\s]+)\)")
HEADING = re.compile(r"^#+\s+(.*?)\s*(\{#([^}]+)\})?\s*$", re.M)
PROTOBUF_TYPES = "https://protobuf.dev/reference/protobuf/google.protobuf/#"


def fix_local_links(body):
    """Point links to well-known protobuf types at the protobuf docs, and unlink
    references to anchors that the generated page does not define (the
    generators link to types and commands that have no section of their own)."""
    anchors = set(re.findall(r'<a name="([^"]+)"', body))
    for m in HEADING.finditer(body):
        anchors.add(m.group(3) or toc_slugify(m.group(1), "-"))

    def repl(m):
        text, frag = m.groups()
        if frag in anchors:
            return m.group(0)
        if frag.startswith("google.protobuf."):
            return f"[{text}]({PROTOBUF_TYPES}{frag.rsplit('.', 1)[1].lower()})"
        return text

    return LOCAL_LINK.sub(repl, body)


def git(heimdall, *args):
    return subprocess.run(["git", "-C", str(heimdall), *args], check=True,
                          capture_output=True, text=True).stdout


def parse_front_matter(text):
    """Read the small subset of YAML that `make docs` writes: plain, quoted,
    folded and `|` block scalars."""
    assert text.startswith("---\n")
    end = text.index("\n---\n", 4)
    meta, key = {}, None
    for line in text[4:end].splitlines():
        if line[:1] not in (" ", "\t") and ":" in line:
            key, _, value = line.partition(":")
            value = value.strip()
            meta[key] = "" if value in ("|", ">") else value.strip("\"'")
        elif key:
            meta[key] = (meta[key] + " " + line.strip()).strip()
    return meta, text[end + 5:]


def write(rel, title, description, body, source, weight=None):
    target = DEST / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    description = description.replace('"', "'")
    fm = [f"title: {title}", f'description: "{description}"', f"generated_from: {source}"]
    if weight is not None:
        fm.append(f"weight: {weight}")
    body = RELREF.sub(r"\1", body).replace("<!-- markdownlint-disable -->", "").strip()
    body = fix_local_links(body)
    target.write_text("---\n" + "\n".join(fm) + "\n---\n" + LICENSE_NOTE + "\n" + body + "\n",
                      encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--heimdall", required=True, help="path to a clone of HeimdallOS/heimdall")
    parser.add_argument("--ref", default="origin/main")
    parser.add_argument("--version", default="v1.15", help="directory under website/content")
    args = parser.parse_args()
    heimdall = pathlib.Path(args.heimdall)
    sha = git(heimdall, "rev-parse", args.ref).strip()
    base = f"website/content/{args.version}/reference"
    files = git(heimdall, "ls-tree", "-r", "--name-only", sha, base).split()

    # Remove the previous import so that documents deleted upstream disappear;
    # configuration/_index.md is written by hand on this site and stays.
    keep = DEST / "configuration" / "_index.md"
    for f in (DEST / "configuration").rglob("*.md") if (DEST / "configuration").exists() else []:
        if f != keep:
            f.unlink()
    # Groups removed upstream leave empty directories behind.
    for d in sorted((DEST / "configuration").glob("*/"), reverse=True):
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()

    count = 0
    groups = []
    for path in files:
        rel = path[len(base) + 1:]
        if rel in ("_index.md", "configuration/_index.md", "kernel.md"):
            # These pages are written by hand upstream, not generated from code.
            continue
        source = f"{REPO}/blob/{sha}/{path}"
        meta, body = parse_front_matter(git(heimdall, "show", f"{sha}:{path}"))
        title = meta.get("title", pathlib.Path(rel).stem)
        description = meta.get("description", "")
        if rel == "cli.md":
            write("cli.md", "talosctl CLI", "Commands and flags of talosctl, generated from the code.",
                  body, source, weight=10)
        elif rel == "api.md":
            write("api.md", "gRPC API", "Services and messages of the node API, generated from the protobuf definitions.",
                  body, source, weight=20)
        elif rel.startswith("configuration/") and rel.endswith("/_index.md"):
            group = rel.split("/")[1]
            groups.append(group)
            write(rel, group, description or f"Configuration documents in the {group} group.", body, source)
        elif rel.startswith("configuration/"):
            write(rel, title, description, body, source)
        else:
            continue
        count += 1
    print(f"imported {count} reference pages from {args.ref} ({sha[:12]})")


if __name__ == "__main__":
    main()
