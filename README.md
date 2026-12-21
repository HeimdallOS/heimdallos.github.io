# heimdallos.github.io

The website of [HeimdallOS](https://github.com/HeimdallOS/heimdall), a community-governed fork of Talos Linux, published at <https://heimdallos.github.io>.

## How the site is built

The `site` workflow builds the site with `scripts/build.py`, checks every link with `scripts/check-links.py`, and publishes the result to GitHub Pages when a change is merged to `main`. A pull request with a broken link fails the check.

| Path | What it is |
|---|---|
| `index.html`, `meeting/`, `style.css`, `brand/` | Hand-written pages and assets, copied to the site as they are |
| `content/docs/` | The documentation in Markdown, published under `/docs/` |
| `content/docs/reference/` | The generated reference, imported from `HeimdallOS/heimdall` |
| `content/blog/` | Blog posts, one directory per post with `index.md` and its images, published under `/blog/` with an RSS feed at `/blog/feed.xml` |
| `reports/` | Test reports as JSON, published under `/reports/`; the format is described in [reports/README.md](reports/README.md) |
| `site.css` | Layout of the documentation and the reports |

To build and check the site locally:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build.py
.venv/bin/python scripts/check-links.py _site
python3 -m http.server -d _site 8000
```

## Writing a blog post

A post is a directory `content/blog/<slug>/` with `index.md` and the images it shows; the slug becomes the address, `/blog/<slug>/`. The front matter needs `title`, `description`, `date` (YYYY-MM-DD) and `author`, and `image` names the picture used in link previews. The post starts with its first paragraph: the title comes from the front matter, and sections are `##` headings. The blog page lists posts newest first. Claims about how HeimdallOS or Talos behave follow the same rule as the documentation: they are checked on a real run, and the post links to it.

## Writing documentation

A page is a Markdown file with front matter: `title` and `description` are required, and an optional `weight` orders it in the menu. Files are stored by kind, following [Diátaxis](https://diataxis.fr/): `tutorials/`, `how-to/`, `reference/` and `explanation/`. Readers navigate by task instead, through ten sections (Getting started, Install, Configure, Operate, Security, Migrate, Integrations, Reference, Explanation, Project). A section is a directory whose `_index.md` has `kind: section`; its page lists the pages that belong to it.

A page belongs to the section of its directory when that directory is a section, to the section named by `section:` in its front matter, or to the section that lists it in [`content/docs/_plan.yaml`](content/docs/_plan.yaml). The plan lists every page the documentation should have, with the file where it lives or should be written. The build turns it into [/docs/project/docs-coverage/](https://heimdallos.github.io/docs/project/docs-coverage/), which shows which planned pages exist, which are being written and which are missing. When you start a planned page, set `status: draft` in its front matter until it is finished; when you add a page that the plan does not name, add it to the plan.

Every hand-written page records the release and the date it was last checked on, as `verified: v1.15.0-heimdall.1, 2026-12-11` in its front matter. The page shows this line under its title, and the build prints a warning for pages that have no such line or were checked on a release older than the current one.

A tutorial or how-to guide is written from a real run. Commands and output on the page are copied from a terminal session on a real machine, and the page carries the recording of that session; output is never reconstructed from the code. Do not copy or paraphrase the Talos documentation, which has no license that allows it.

Text follows the [English style guide](https://github.com/tym83/agent-proof/blob/main/style/english.md).

## Versions of the documentation

[`versions.yaml`](versions.yaml) lists the versions that the site publishes. The current version is published under `/docs/` and also under `/docs/v1.N/`; every other supported line only under `/docs/v1.N/`, and the main branch under `/docs/next/`. Each version reads its pages from its own source: a directory of this repository, or a branch or tag of another repository, such as `website/content/docs` on a release branch of `HeimdallOS/heimdall`. To add a version, add an entry:

```yaml
  - name: v1.16
    release: v1.16.0
    end_of_support:
    source:
      repo: https://github.com/HeimdallOS/heimdall.git
      ref: release-1.16
      path: website/content/docs
```

and change `current` when it becomes the current release. Every page of a version has a switcher to the same page in other versions. Pages of versioned copies point search engines to the same page under `/docs/` with a canonical link when that page exists; `next` and versions past `end_of_support` carry a banner that links to the current version and are not indexed. The sitemap lists the current version only.

## Search engines and language models

The build writes, for every documentation page, a canonical link, Open Graph and Twitter card tags (the image is `brand/social-card.png`, or `image:` from the front matter), and schema.org data: `TechArticle` and `BreadcrumbList` on every page, `HowTo` on tutorials and how-to guides with at least two steps (set `howto: false` to turn it off), and `FAQPage` when a page has a section called "Frequently asked questions" whose questions are `###` headings. The home page gets `SoftwareApplication` data. A page without `title` or `description` fails the build.

For language models, the site has [`/llms.txt`](https://heimdallos.github.io/llms.txt), a map of the current documentation, and [`/llms-full.txt`](https://heimdallos.github.io/llms-full.txt), all of it in one Markdown file. Every page also has a Markdown copy at its address followed by `index.md`, linked from the page with `<link rel="alternate" type="text/markdown">`.

## Moving or removing a page

A published address must keep working. When you move or delete a page, add its old path to [`redirects.yaml`](redirects.yaml) with the new path or a URL that explains the removal. The build writes a redirect page at the old path, and the link check in CI compares the new build with the `sitemap.xml` of the published site: if a published URL is neither a page nor a redirect, the check fails.

## Updating the reference

The reference pages are generated in `HeimdallOS/heimdall` by `make docs`. To bring them up to date, run the import against a clone of that repository:

```bash
.venv/bin/python scripts/import-reference.py --heimdall ../heimdall --ref origin/main
```

Do not edit the imported pages by hand; change the code in `heimdall` instead. The import deletes the pages of documents that were removed upstream, so add their old paths to `redirects.yaml` in the same pull request.

## License

The website is licensed under the [Apache License 2.0](LICENSE). The generated reference under `content/docs/reference/` (except the hand-written `_index.md` files) comes from code that HeimdallOS inherited from Talos Linux and is licensed under the [Mozilla Public License 2.0](https://www.mozilla.org/en-US/MPL/2.0/); each of its pages links to the source file it was generated from.
