"""Render the English documentation pages and the sitemap for GitHub Pages.

Usage: python scripts/build-docs.py target/demo
"""
import html
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://kent-tokyo.github.io/abmseed/"
REPO = "https://github.com/kent-tokyo/abmseed"
# Markdown source -> (path under docs/ on the site, meta description)
PAGES = {
    "docs/comparison.md": ("comparison", "Choosing an agent-based modeling library: abmseed compared with Mesa, Agents.jl, NetLogo and krABMaga."),
    "docs/benchmarks.md": ("benchmarks", "Measured speed of abmseed against krABMaga, Mesa, mesa-frames and NumPy, with conditions and commands."),
    "docs/models.md": ("models", "Built-in agent-based models in abmseed, each with a short Python example."),
    "docs/mesa-migration.md": ("mesa-migration", "How to migrate an agent-based model from Mesa to abmseed, with the API mapping."),
    "docs/feature-matrix.md": ("feature-matrix", "Which abmseed features are available from Rust, Python and WebAssembly."),
    "docs/guides/schelling-python.md": ("schelling-python", "Run the Schelling segregation model in Python with a Rust engine, step by step."),
    "docs/guides/sensitivity-analysis.md": ("sensitivity-analysis", "Sensitivity analysis of an agent-based model in Python with Morris screening and Sobol indices."),
    "docs/guides/calibration-abc.md": ("calibration-abc", "Calibrate an agent-based model in Python with ABC-SMC and check that it recovers a known parameter."),
}
# Other pages of the site, with the files that decide when they last changed.
APP_PAGES = {
    "": ["crates/abmseed-wasm/index.html"],
    "gallery/": ["crates/abmseed-wasm/gallery.html"],
    "housing/": ["crates/abmseed-housing-wasm/index.html"],
}
STYLE = """body{font:16px/1.65 system-ui,sans-serif;max-width:52rem;margin:0 auto;padding:1rem;color:#1d2321;background:#fff}
a{color:#17655b}pre{background:#f3f5f4;padding:.8rem;overflow-x:auto}code{font-size:.92em}
table{border-collapse:collapse;display:block;overflow-x:auto}td,th{border:1px solid #cdd5d2;padding:.35rem .6rem;text-align:left}
nav,footer{font-size:.9rem}footer{margin-top:3rem;border-top:1px solid #cdd5d2;padding-top:.8rem}
@media(prefers-color-scheme:dark){body{color:#e4e9e7;background:#141817}a{color:#6fc7b9}pre{background:#202624}td,th,footer{border-color:#3a4442}}"""


def modified(paths):
    """Date of the last commit that touched any of the paths (needs full history)."""
    out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", *paths],
                         cwd=ROOT, check=True, capture_output=True, text=True)
    return out.stdout.strip()


def rewrite(source, target):
    """Turn a repository-relative link into a site or GitHub link."""
    if re.match(r"(https?:|mailto:|#)", target):
        return target
    path, mark, anchor = target.partition("#")
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
    if resolved in PAGES:
        return f"../{PAGES[resolved][0]}/{mark}{anchor}"
    if resolved.startswith("..") or not (ROOT / resolved).exists():
        raise SystemExit(f"{source}: broken link {target}")
    kind = "tree" if (ROOT / resolved).is_dir() else "blob"
    return f"{REPO}/{kind}/main/{resolved}{mark}{anchor}"


def render(source):
    slug, description = PAGES[source]
    text = (ROOT / source).read_text(encoding="utf-8")
    title = re.search(r"^# (.+)$", text, re.MULTILINE).group(1).replace("`", "")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "toc"])
    body = re.sub(r'href="([^"]*)"',
                  lambda m: f'href="{html.escape(rewrite(source, html.unescape(m.group(1))))}"', body)
    url = f"{SITE}docs/{slug}/"
    date = modified([source])
    data = [
        {"@context": "https://schema.org", "@type": "TechArticle", "headline": title,
         "description": description, "url": url, "dateModified": date, "inLanguage": "en",
         "about": {"@type": "SoftwareSourceCode", "name": "abmseed", "codeRepository": REPO}},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "abmseed", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": title, "item": url}]},
    ]
    t, d = html.escape(title), html.escape(description)
    # "</" must not appear inside a script element.
    ld = json.dumps(data).replace("</", "<\\/")
    nav = " · ".join(f'<a href="../{s}/">{s.replace("-", " ")}</a>' for s, _ in PAGES.values())
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{t} · abmseed</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="abmseed">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{url}">
<script type="application/ld+json">{ld}</script>
<style>{STYLE}</style>
</head>
<body>
<nav><a href="../../">abmseed</a> · <a href="{REPO}">GitHub</a> · <a href="https://abmseed.io">abmseed.io</a></nav>
<main>
{body}
</main>
<footer>
<p>Last updated {date}. <a href="{REPO}/blob/main/{source}">Source of this page</a></p>
<p>{nav}</p>
</footer>
</body>
</html>
"""


def main(out):
    out = Path(out)
    urls = [(SITE + path, modified(files)) for path, files in APP_PAGES.items()]
    for source, (slug, _) in PAGES.items():
        page = out / "docs" / slug / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(render(source), encoding="utf-8")
        urls.append((f"{SITE}docs/{slug}/", modified([source])))
    entries = "".join(f"  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls)
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + entries + "</urlset>\n",
        encoding="utf-8")
    print(f"{len(PAGES)} pages and sitemap.xml written to {out}")


if __name__ == "__main__":
    main(sys.argv[1])
