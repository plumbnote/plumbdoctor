"""Build the GitHub Pages site from docs/: every Markdown page, the blog and the benchmark.

usage: python scripts/build_site.py OUT_DIR     (needs: pip install markdown)

Links between docs pages become .html links; links to anything else in the repository
(README, examples, code) point at the file on GitHub. Pages load nothing from other sites.
"""

import html
import os
import posixpath
import re
import shutil
import sys

import markdown

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
REPO_URL = "https://github.com/plumbnote/plumbdoctor"
NAV = [("index.html", "Home"), ("QUICKSTART.html", "Quickstart"), ("DIAGNOSE.html", "Diagnose"),
       ("REPAIR.html", "Repair"), ("REPORTS_AND_CI.html", "Reports & CI"),
       ("GITHUB_ACTION.html", "GitHub Action"), ("CONNECT_YOUR_AGENT.html", "Agents"),
       ("BENCHMARK.html", "Benchmark"), ("blog/index.html", "Blog"),
       ("TROUBLESHOOTING.html", "Troubleshooting"), ("PRIVACY.html", "Privacy")]
STYLE = """
body{font:16px/1.6 system-ui,-apple-system,'Segoe UI',sans-serif;margin:0;color:#1d232b;background:#fff}
header{background:#14181f;padding:12px 24px}header a{color:#cfe6f5;margin-right:16px;text-decoration:none}
header a.brand{color:#79ccf3;font-weight:700}main{max-width:820px;margin:0 auto;padding:24px}
pre,code{background:#f2f4f7;border-radius:4px}pre{padding:12px;overflow:auto}code{padding:1px 4px}
pre code{padding:0}table{border-collapse:collapse}td,th{border:1px solid #d5dae1;padding:4px 8px;vertical-align:top}
a{color:#0b6aa8}img{max-width:100%}footer{max-width:820px;margin:0 auto;padding:24px;color:#5b6573;font-size:14px}
@media (prefers-color-scheme:dark){body{background:#1a1d23;color:#e8eaed}pre,code{background:#23272f}
td,th{border-color:#3a404b}a{color:#79ccf3}footer{color:#9aa3ae}}
"""
_LINK = re.compile(r'(href|src)="([^"#?]*)([#?][^"]*)?"')
_FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def _rewrite(match, page_dir):
    """Point a relative link at the built page, or at the repository file on GitHub."""
    attr, target, suffix = match.group(1), match.group(2), match.group(3) or ""
    if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("/"):
        return match.group(0)
    repo_path = posixpath.normpath(posixpath.join("docs", page_dir, target))
    if repo_path == "docs" or repo_path.startswith("docs/"):
        inside = posixpath.relpath(repo_path, "docs")
        if inside.endswith(".md"):
            return f'{attr}="{posixpath.relpath(inside[:-3] + ".html", page_dir or ".")}{suffix}"'
        if os.path.isfile(os.path.join(DOCS, *inside.split("/"))):
            return match.group(0)  # an image or file copied with the site
    kind = "tree" if os.path.isdir(os.path.join(ROOT, *repo_path.split("/"))) else "blob"
    return f'{attr}="{REPO_URL}/{kind}/main/{repo_path}{suffix}"'


def front_matter(text):
    """({key: value}, body) for a page that starts with a --- block."""
    match = _FRONT.match(text)
    if not match:
        return {}, text
    fields = dict(line.split(":", 1) for line in match.group(1).splitlines() if ":" in line)
    return {k.strip(): v.strip() for k, v in fields.items()}, text[match.end():]


def page(title, body, depth):
    up = "../" * depth
    nav = "".join(f'<a href="{up}{href}">{label}</a>' for href, label in NAV[1:])
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{html.escape(title)} · PlumbDoctor</title><style>{STYLE}</style></head><body>"
            f'<header><a class="brand" href="{up}index.html">PlumbDoctor</a>{nav}</header>'
            f"<main>{body}</main><footer>PlumbDoctor is MIT-licensed open source by Nikolas Stepan / "
            f'Plumbnote. <a href="{REPO_URL}">Source on GitHub</a> · '
            f'<a href="{REPO_URL}/issues">Issues</a></footer></body></html>\n')


def render(path, out_dir):
    """Write one Markdown file as HTML. Returns (relative output path, title, front matter)."""
    rel = os.path.relpath(path, DOCS).replace(os.sep, "/")
    with open(path, encoding="utf-8") as f:
        meta, text = front_matter(f.read())
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "toc"])
    page_dir = posixpath.dirname(rel)
    body = _LINK.sub(lambda m: _rewrite(m, page_dir), body)
    heading = re.search(r"^#\s+(.+)$", text, re.M)
    title = meta.get("title") or (heading.group(1).strip() if heading else rel)
    if meta.get("date"):
        body = f'<p><time datetime="{html.escape(meta["date"])}">{html.escape(meta["date"])}</time></p>' + body
    target = os.path.join(out_dir, rel[:-3] + ".html")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(page(title, body, rel.count("/")))
    return rel[:-3] + ".html", title, meta


def build(out_dir):
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    shutil.copytree(DOCS, out_dir, ignore=shutil.ignore_patterns("*.md"))
    posts = []
    for folder, _dirs, files in os.walk(DOCS):
        for name in sorted(files):
            if name.endswith(".md"):
                built, title, meta = render(os.path.join(folder, name), out_dir)
                if built.startswith("blog/"):
                    posts.append((meta.get("date", ""), built[len("blog/"):], title, meta.get("summary", "")))
    items = "".join(f'<li><a href="{href}">{html.escape(title)}</a> <small>{html.escape(date)}</small>'
                    f"<br>{html.escape(summary)}</li>" for date, href, title, summary in sorted(posts, reverse=True))
    with open(os.path.join(out_dir, "blog", "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page("Blog", f"<h1>Blog</h1><ul>{items}</ul>", 1))
    with open(os.path.join(out_dir, ".nojekyll"), "w") as f:
        f.write("")  # serve the files as they are
    return out_dir


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/build_site.py OUT_DIR")
    print(f"Site written to {build(sys.argv[1])}")
