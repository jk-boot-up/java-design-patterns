#!/usr/bin/env python3
"""Builds the website's front page, index.html, from the same projects as gradle-java/docs/make_index.py, which also runs it.

    python3 tools/sitekit/site.py            write index.html
    python3 tools/sitekit/site.py check      only say whether index.html is up to date, and whether something is missing
"""
import html
import importlib.util
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
GITHUB = "https://github.com/jk-boot-up/java-design-patterns"
e = html.escape


def load_index():
    spec = importlib.util.spec_from_file_location("make_index", ROOT / "gradle-java/docs/make_index.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(index):
    found = index.projects()
    split = index.split(found)
    names = {c[0]: (c[1], c[2]) for c in index.CAT.CATEGORIES}
    order = [path for path, _ in index.learning_order()]
    place = {path: i for i, path in enumerate(order)}
    videos = index.youtube()
    # the categories in the learning order, and the ones it does not know at the end
    categories = sorted(found, key=lambda c: min([place.get(pathlib.Path(r[3]).relative_to(ROOT / "gradle-java").as_posix(), 9999) for r in found[c]]))
    cards, chips, begin, paths = [], [], [], []
    for category in categories:
        title, about = names.get(category, (category, ""))
        plain, framework = split[category]
        chips.append('<a href="#%s">%s</a>' % (category, e(title)))
        begin.append('<li><a href="#%s">%s</a>: %s</li>' % (category, e(title), e(about[:1].lower() + about[1:])))
        cards.append('<section class="cat" id="%s"><h2>%s</h2><p class="sub">%s.</p><div class="cards">' % (category, e(title), e(about)))
        inside = [r[0] for r in plain]
        key = lambda r: (place.get(pathlib.Path(r[3]).relative_to(ROOT / "gradle-java").as_posix(), 9999), r[1])
        for slug, name, summary, folder in sorted(plain + framework, key=key):
            path = pathlib.Path(folder).relative_to(ROOT).as_posix()
            paths.append(path)
            twin = index.base_of(slug, inside)
            links = []
            for page, label in (("docs/animation.html", "▶ Watch"), ("docs/%s-pattern-explained.html" % slug, "Explained")):
                if (ROOT / path / page).exists():
                    links.append('<a%s href="%s/%s" aria-label="%s: %s">%s</a>' % (
                        ' class="go"' if "Watch" in label else "", path, page, label.replace("▶ ", ""), e(name), label))
            video = videos.get(path.partition("/")[2])
            if video:
                links.append('<a href="https://youtu.be/%s" aria-label="Video: %s">Video</a>' % (video["id"], e(name)))
            links.append('<a href="%s/tree/main/%s" aria-label="Code: %s">Code</a>' % (GITHUB, path, e(name)))
            cards.append('<article class="card"><h3>%s</h3><p>%s</p><p class="kind">%s</p><div class="links">%s</div></article>' % (
                e(name), e(summary), "With framework" if twin else "Plain Java", "".join(links)))
        cards.append("</div></section>")
    learn = '<ol>%s</ol><p>Inside each category the simpler patterns come first, and a framework version comes straight after its plain one.</p>' % "".join(begin)
    page = (pathlib.Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    for key, value in {"__COUNT__": str(len(paths)), "__CATEGORIES__": str(len(categories)), "__GITHUB__": GITHUB, "__CHIPS__": "".join(chips),
                       "__LEARN__": learn, "__CARDS__": "\n".join(cards)}.items():
        page = page.replace(key, value)
    return page, paths, [p for p in ("gradle-java/" + o for o in order) if p not in paths]


def write(index):
    """What make_index.py calls."""
    (ROOT / "index.html").write_text(build(index)[0], encoding="utf-8")


def main():
    page, paths, unknown = build(load_index())
    there = {p.parent.relative_to(ROOT).as_posix() for p in ROOT.glob("gradle-java/*/*-pattern/README.md")}
    problems = ["not on the page: " + p for p in sorted(there - set(paths))]
    problems += ["in learning-order.txt, but there is no such project: " + p for p in unknown]
    problems += ["no animation: " + p for p in paths if not (ROOT / p / "docs/animation.html").exists()]
    problems += ["a link of the front page leads nowhere: " + h for h in sorted(set(re.findall(r'href="([^"#:]+)"', page))) if not (ROOT / h).exists()]
    out = ROOT / "index.html"
    if sys.argv[1:] == ["check"]:
        if not out.exists() or out.read_text(encoding="utf-8") != page:
            problems.append("index.html is old: run python3 tools/sitekit/site.py")
    else:
        out.write_text(page, encoding="utf-8")
    print("\n".join(problems) or "%d projects, all listed" % len(paths))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
