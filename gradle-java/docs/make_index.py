#!/usr/bin/env python3
"""Write the repository's front door and coverage list from what exists on disk.

    python3 gradle-java/docs/make_index.py

Produces, at the repository root:
  index.md / index.html         every project, grouped by category, with links
  index-all.md / .html          everything in one document: counts, every project with its
                                kind, tool, twin, summary and every document link, and the
                                catalogue status
  index-plain.md / .html        only the plain-Java projects (no framework)
  index-frameworks.md / .html   only the framework and real-infrastructure versions
  gradle-java/index.md / .html  the same index, with links relative to gradle-java/
  gradle-java/youtube.md / .html
                                every project's YouTube video, from gradle-java/youtube-links.json
  youtube-index.md / .html      the channel, every playlist and every video in it, from
                                youtube-links.json and gradle-java/youtube-playlists.json
  docs/design-patterns-catalog.md
                                the patterns this course means to cover, marked
                                covered, planned (being built) or pending

A project is any gradle-java/<category>/<slug>-pattern/ with a README.md.
Framework or infrastructure versions (slugs that extend a plain one, such as
retry-with-resilience4j) are listed under their plain-Java project. Never edit
the outputs by hand: add a project, then re-run this.
"""

import html
import json
import importlib.util
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
GRADLE = os.path.dirname(HERE)
REPO = os.path.dirname(GRADLE)

spec = importlib.util.spec_from_file_location("pattern_catalog", os.path.join(HERE, "pattern_catalog.py"))
CAT = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CAT)


def taglines():
    """Short one-liners from the thumbnail table, e.g. "Never wait forever"."""
    src = open(os.path.join(HERE, "make_thumbnails.py")).read()
    return dict(re.findall(r'^    "([a-z0-9-]+)": \(\[[^\]]*\],\s*\n?\s*[\'"](.+?)[\'"],', src, re.M))


def readme_summary(text):
    """The first prose paragraph of a README, as plain text, one sentence."""
    body = re.sub(r"```.*?```", "", text, flags=re.S)
    for para in re.split(r"\n\s*\n", body):
        p = para.strip()
        if not p or p[0] in "#|-*>!<" or p.startswith("```"):
            continue
        p = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", p)
        p = re.sub(r"[*_`]", "", " ".join(p.split()))
        m = re.match(r"(.+?[.!?])(\s|$)", p)
        return (m.group(1) if m else p)[:160]
    return ""


def pattern_toml_tagline(path):
    f = os.path.join(path, "pattern.toml")
    if os.path.exists(f):
        import tomllib
        return tomllib.loads(open(f).read()).get("project", {}).get("tagline", "")
    return ""


def projects():
    """{category: [(slug, title, summary, dir)]} for every project on disk."""
    tags, found = taglines(), {}
    for cat in sorted(os.listdir(GRADLE)):
        cdir = os.path.join(GRADLE, cat)
        if not os.path.isdir(cdir) or cat == "docs":
            continue
        for name in sorted(os.listdir(cdir)):
            pdir = os.path.join(cdir, name)
            readme = os.path.join(pdir, "README.md")
            if not name.endswith("-pattern") or not os.path.exists(readme):
                continue
            slug = name[:-len("-pattern")]
            text = open(readme).read()
            h1 = re.search(r"^# (.+)$", text, re.M)
            title = re.sub(r"\s+Pattern$", "", h1.group(1)).strip() if h1 else slug
            summary = pattern_toml_tagline(pdir) or tags.get(slug) or readme_summary(text)
            found.setdefault(cat, []).append((slug, title, summary, pdir))
    return found


def base_of(slug, plain):
    """The plain-Java project a framework version belongs to, or None."""
    cands = [p for p in plain if slug != p and slug.startswith(p + "-")]
    return max(cands, key=len) if cands else None


#: The 23 patterns of the Gang of Four book (Design Patterns, 1994), by its three groups.
GOF = {
    "creational": ["abstract-factory", "builder", "factory-method", "prototype", "singleton"],
    "structural": ["adapter", "bridge", "composite", "decorator", "facade", "flyweight", "proxy"],
    "behavioural": ["chain-of-responsibility", "command", "interpreter", "iterator", "mediator",
                    "memento", "observer", "state", "strategy", "template-method", "visitor"],
}


def gof_section(found, html_page, only=None):
    """The Gang of Four patterns: how many have a plain-Java and a framework version.
    With `only` (a set of project paths) it counts just those, such as the uploaded videos."""
    parts, ext = split(found), ".html" if html_page else ".md"
    names = {c[0]: c[1] for c in CAT.CATEGORIES}
    keep = lambda rows: [r for r in rows if only is None or os.path.relpath(r[3], GRADLE) in only]
    what = "videos" if only is not None else "projects"
    out = ["## Gang of Four", "",
           "The 23 patterns of the Gang of Four book, *Design Patterns* (1994), in its three groups. "
           "Every one has a plain-Java project; a framework version shows the same pattern inside a "
           "real framework. Counted in %s." % what, "",
           "| Group | Patterns in the book | Without frameworks | With frameworks | Total |",
           "| --- | ---: | ---: | ---: | ---: |"]
    tot = [0, 0, 0]
    for c, pats in GOF.items():
        plain, fw = parts.get(c, ([], []))
        slugs = [r[0] for r in found.get(c, [])]
        a = len(keep([r for r in plain if r[0] in pats]))
        b = len(keep([r for r in fw if base_of(r[0], slugs) in pats]))
        tot = [tot[0] + len(pats), tot[1] + a, tot[2] + b]
        out.append("| %s | %d | %d | %d | %d |" % (names.get(c, c), len(pats), a, b, a + b))
    out.append("| **Total** | **%d** | **%d** | **%d** | **%d** |" % (tot[0], tot[1], tot[2], tot[1] + tot[2]))
    allrows = [r for rows in found.values() for r in keep(rows)]
    out += ["", "The other %d %s go beyond the Gang of Four: the same three categories also hold "
            "related patterns from later books, and the remaining categories cover enterprise, "
            "architectural, concurrency, messaging, microservice and other patterns."
            % (len(allrows) - tot[1] - tot[2], what)]
    return out


def anchor(title):
    """The id GitHub gives a heading: lower case, spaces to hyphens, punctuation dropped."""
    return re.sub(r"[^a-z0-9 -]", "", title.lower()).replace(" ", "-")


#: The folder the page being written sits in; links are made relative to it.
BASE = REPO

#: project path relative to gradle-java -> {"id": YouTube video ID, "title": ...}
REGISTRY_FILE = os.path.join(GRADLE, "youtube-links.json")


def youtube():
    import json
    return json.load(open(REGISTRY_FILE)) if os.path.exists(REGISTRY_FILE) else {}


#: category -> {"plain" | "framework": {"title": playlist name, "id": playlist ID}}
PLAYLISTS_FILE = os.path.join(GRADLE, "youtube-playlists.json")
CHANNEL_URL = "https://www.youtube.com/channel/UCc6PxT_gmoPZj_r1q1mwx7Q"


COURSE_FILE = os.path.join(GRADLE, "youtube-course-playlists.json")
ORDER_FILE = os.path.join(BASE, "tools", "ytupload", "learning-order.txt")


def course_counts():
    """{course playlist title: number of videos} from the learning-order file."""
    counts, name, total = {}, None, 0
    if not os.path.exists(ORDER_FILE):
        return counts
    for line in open(ORDER_FILE):
        line = line.strip()
        if line.startswith("## "):
            name = line[3:].split(" | ")[1]
        elif line and not line.startswith("#"):
            counts[name] = counts.get(name, 0) + 1
            total += 1
    counts["Design Patterns in Java - Full Course, All Categories"] = total
    return counts


def playlists():
    import json
    return json.load(open(PLAYLISTS_FILE)) if os.path.exists(PLAYLISTS_FILE) else {}


def video_url(pdir):
    entry = youtube().get(os.path.relpath(pdir, GRADLE))
    return "https://youtu.be/%s" % entry["id"] if entry else None


def rel(path):
    return os.path.relpath(path, BASE)


def links(pdir, html_page):
    out = []
    for label, md, htm in (("README", "README.md", "README.html"),
                           ("animation", "docs/animation.html", "docs/animation.html"),
                           ("spec", "docs/spec.md", "docs/spec.html")):
        target = htm if html_page else md
        if os.path.exists(os.path.join(pdir, target)):
            out.append("[%s](%s)" % (label, rel(os.path.join(pdir, target))))
    url = video_url(pdir)
    if url:
        out.append("[▶ YouTube](%s)" % url)
    return " · ".join(out)


def status(found):
    """{category: (planned names, pending names)} and overall counts, from the catalogue."""
    have = {s for rows in found.values() for s, *_ in rows}
    per, counts = {}, {"covered": 0, "planned": 0, "pending": 0}
    for cat, _, _, items in CAT.CATEGORIES:
        planned = [n for s, n in items if s not in have and s in CAT.PLANNED]
        pending = [n for s, n in items if s not in have and s not in CAT.PLANNED]
        counts["covered"] += sum(1 for s, _ in items if s in have)
        counts["planned"] += len(planned)
        counts["pending"] += len(pending)
        per[cat] = (planned, pending)
    return per, counts


def split(found):
    """{category: (plain rows, framework rows)}: a framework row extends a plain slug in its category."""
    out = {}
    for c, rows in found.items():
        slugs = [r[0] for r in rows]
        plain_slugs = [s for s in slugs if not base_of(s, slugs)]
        out[c] = ([r for r in rows if r[0] in plain_slugs], [r for r in rows if r[0] not in plain_slugs])
    return out


def counts_table(found, html_page):
    """Plain, framework and total projects per category, with links to the three indexes."""
    sp, ext = split(found), (".html" if html_page else ".md")
    order = [c[0] for c in CAT.CATEGORIES]
    names = {c[0]: c[1] for c in CAT.CATEGORIES}
    cats = sorted(found, key=lambda c: order.index(c) if c in order else len(order))
    tp = sum(len(sp[c][0]) for c in cats)
    tf = sum(len(sp[c][1]) for c in cats)
    out = ["## Without framework, with framework, and both", "",
           "| Index | Projects |", "| --- | ---: |",
           "| [Without framework](%s): plain Java, nothing to install but a JDK | %d |"
           % (rel(os.path.join(REPO, "index-plain" + ext)), tp),
           "| [With framework](%s): real frameworks and infrastructure | %d |"
           % (rel(os.path.join(REPO, "index-frameworks" + ext)), tf),
           "| [Both](index%s): every project | %d |" % (ext, tp + tf), "",
           "| Category | Without framework | With framework | Both |", "| --- | ---: | ---: | ---: |"]
    for c in cats:
        out.append("| %s | %d | %d | %d |" % (names.get(c, c), len(sp[c][0]), len(sp[c][1]),
                                             len(sp[c][0]) + len(sp[c][1])))
    out.append("| **Total** | **%d** | **%d** | **%d** |" % (tp, tf, tp + tf))
    return out


def tool_of(slug, base):
    return slug[len(base) + len("-with-"):].replace("-", " ") if base else ""


def variant_markdown(found, which, html_page=False):
    """index-plain (which=0) or index-frameworks (which=1)."""
    sp = split(found)
    order = [c[0] for c in CAT.CATEGORIES]
    names = {c[0]: (c[1], c[2]) for c in CAT.CATEGORIES}
    cats = [c for c in sorted(found, key=lambda c: order.index(c) if c in order else len(order)) if sp[c][which]]
    total = sum(len(sp[c][which]) for c in cats)
    ext = ".html" if html_page else ".md"
    if which == 0:
        head = ["# Design Patterns in Java — Without Framework", "",
                "The %d plain-Java projects in %d categories. Each runs with nothing installed but a "
                "JDK: brokers, databases and networks are simulated inside one program, so every run "
                "prints the same numbers." % (total, len(cats))]
    else:
        head = ["# Design Patterns in Java — With Framework", "",
                "The %d framework and real-infrastructure versions in %d categories. Each is a separate "
                "project beside its plain-Java twin, using the real tool: Spring, Camel, RabbitMQ, Kafka, "
                "Redis, PostgreSQL, NGINX and others. Most need Docker running." % (total, len(cats))]
    out = head + ["", "Also: [without framework](index-plain%s) · [with framework](index-frameworks%s) · "
                      "[both](index%s)." % (ext, ext, ext), "",
                  "Generated by `gradle-java/docs/make_index.py` — do not edit by hand.", ""]
    out += counts_table(found, html_page)
    for c in cats:
        title, blurb = names.get(c, (c, ""))
        rows = sp[c][which]
        out += ["", "## %s (%d)" % (title, len(rows)), ""]
        if which == 0:
            out += ["| Pattern | In one line | Open |", "| --- | --- | --- |"]
            out += ["| **%s** | %s | %s |" % (t, summ, links(pdir, html_page)) for _, t, summ, pdir in rows]
        else:
            plain = [r[0] for r in sp[c][0]]
            titles = {r[0]: r[1] for r in sp[c][0]}
            out += ["| Project | Framework | Plain-Java twin | In one line | Open |", "| --- | --- | --- | --- | --- |"]
            for s, t, summ, pdir in rows:
                b = base_of(s, plain)
                out.append("| **%s** | %s | %s | %s | %s |" % (t, tool_of(s, b), titles.get(b, b or ""), summ,
                                                             links(pdir, html_page)))
    return "\n".join(out) + "\n"


def all_links(pdir, slug, html_page):
    """Every document a project has, as links."""
    out = []
    for label, md, htm in (("README", "README.md", "README.html"),
                           ("problem", "docs/problem-statement.md", "docs/problem-statement.md"),
                           ("prerequisites", "docs/prerequisites.md", "docs/prerequisites.md"),
                           ("dependencies", "docs/dependencies.md", "docs/dependencies.md"),
                           ("explained", "docs/%s-pattern-explained.md" % slug, "docs/%s-pattern-explained.md" % slug),
                           ("session", "docs/session.md", "docs/session.md"),
                           ("animation", "docs/animation.html", "docs/animation.html"),
                           ("spec", "docs/spec.md", "docs/spec.html"),
                           ("YouTube", "docs/youtube.md", "docs/youtube.md"),
                           ("thumbnail", "docs/thumbnail.png", "docs/thumbnail.png")):
        target = htm if html_page else md
        if os.path.exists(os.path.join(pdir, target)):
            out.append("[%s](%s)" % (label, rel(os.path.join(pdir, target))))
    url = video_url(pdir)
    if url:
        out.append("[▶ YouTube](%s)" % url)
    return " · ".join(out)


def complete_markdown(found, html_page=False):
    """index-all: one document holding everything."""
    sp = split(found)
    order = [c[0] for c in CAT.CATEGORIES]
    names = {c[0]: (c[1], c[2]) for c in CAT.CATEGORIES}
    cats = sorted(found, key=lambda c: order.index(c) if c in order else len(order))
    ext = ".html" if html_page else ".md"
    tp = sum(len(sp[c][0]) for c in cats)
    tf = sum(len(sp[c][1]) for c in cats)
    per, counts = status(found)
    out = ["# Design Patterns in Java — Complete Index", "",
           "Everything in one place: %d projects in %d categories, of which %d are plain Java (without "
           "framework) and %d are framework or real-infrastructure versions (with framework). Every project "
           "is a self-contained Gradle project with code, tests, a demo in acts, written notes, diagrams, an "
           "animated walkthrough and a narrated video, taught through one online store." % (tp + tf, len(cats), tp, tf), "",
           "Other views: [without framework](index-plain%s) · [with framework](index-frameworks%s) · "
           "[both, by category](index%s) · [catalogue status](docs/design-patterns-catalog.md)." % (ext, ext, ext), "",
           "Generated by `gradle-java/docs/make_index.py` — do not edit by hand.", "",
           "## Contents", "",
           "1. [Summary](#summary)", "2. [How to run any project](#how-to-run-any-project)",
           "3. [Every project, by category](#every-project-by-category)",
           "4. [Framework and infrastructure register](#framework-and-infrastructure-register)",
           "5. [Catalogue status](#catalogue-status)", "",
           "## Summary", "",
           "| Measure | Count |", "| --- | ---: |",
           "| Projects, both kinds | %d |" % (tp + tf),
           "| Without framework (plain Java) | %d |" % tp,
           "| With framework (real tools) | %d |" % tf,
           "| Plain projects that also have a framework version | %d |"
           % sum(1 for c in cats for r in sp[c][0] if any(base_of(f[0], [r[0]]) for f in sp[c][1])),
           "| Categories | %d |" % len(cats),
           "| Catalogue patterns covered | %d |" % counts["covered"],
           "| Catalogue patterns being built | %d |" % counts["planned"],
           "| Catalogue patterns still to come | %d |" % counts["pending"], ""]
    out += counts_table(found, html_page)[8:] + [""]
    out += ["## How to run any project", "",
            "Open the project folder and run `./gradlew run` for the demo or `./gradlew test` for the tests. "
            "Plain projects need only a Java 21 JDK. Framework projects say in their README and "
            "`docs/dependencies.md` what else they need; most that use real infrastructure need Docker "
            "running, and start and stop their own containers. Videos are built with `video/build_video.sh` "
            "and are not committed.", "",
            "## Every project, by category", ""]
    for c in cats:
        title, blurb = names.get(c, (c, ""))
        plain, fw = sp[c]
        plain_slugs = [r[0] for r in plain]
        out += ["### %s — %d without framework, %d with framework" % (title, len(plain), len(fw)), ""]
        if blurb:
            out += ["*%s.*" % blurb, ""]
        out += ["| # | Project | Kind | In one line | Documents |", "| ---: | --- | --- | --- | --- |"]
        n = 0
        for slug, t, summ, pdir in plain:
            n += 1
            out.append("| %d | **%s** | plain Java | %s | %s |" % (n, t, summ, all_links(pdir, slug, html_page)))
            for fs, ft, fsumm, fdir in fw:
                if base_of(fs, plain_slugs) == slug:
                    n += 1
                    out.append("| %d | ↳ %s | with %s | %s | %s |" % (n, ft, tool_of(fs, slug), fsumm,
                                                                     all_links(fdir, fs, html_page)))
        for fs, ft, fsumm, fdir in fw:
            if not base_of(fs, plain_slugs):
                n += 1
                out.append("| %d | %s | framework | %s | %s |" % (n, ft, fsumm, all_links(fdir, fs, html_page)))
        out.append("")
    out += ["## Framework and infrastructure register", "",
            "Every framework version, the tool it uses, and the plain-Java project it sits beside. "
            "The plain project is never changed by its framework version.", "",
            "| # | Framework version | Tool | Plain-Java twin | Category |", "| ---: | --- | --- | --- | --- |"]
    n = 0
    for c in cats:
        plain_titles = {r[0]: r[1] for r in sp[c][0]}
        for fs, ft, _, fdir in sp[c][1]:
            n += 1
            b = base_of(fs, list(plain_titles))
            out.append("| %d | [%s](%s) | %s | %s | %s |" % (n, ft, rel(os.path.join(fdir, "README.html" if html_page else "README.md")),
                                                          tool_of(fs, b), plain_titles.get(b, "—"), names.get(c, (c,))[0]))
    out += ["", "## Catalogue status", "",
            "| ✅ Covered | 🔨 Being built | ⏳ Still to come |", "| ---: | ---: | ---: |",
            "| %d | %d | %d |" % (counts["covered"], counts["planned"], counts["pending"]), ""]
    for c, title, _, _ in CAT.CATEGORIES:
        planned, pending = per.get(c, ([], []))
        if planned or pending:
            out.append("- **%s:** %s" % (title, ", ".join(planned + pending)))
    if not any(per[c][0] or per[c][1] for c in per):
        out.append("Every pattern in the catalogue has a project.")
    return "\n".join(out) + "\n"


def index_markdown(found, html_page=False):
    order = [c[0] for c in CAT.CATEGORIES]
    cats = sorted(found, key=lambda c: order.index(c) if c in order else len(order))
    names = {c[0]: (c[1], c[2]) for c in CAT.CATEGORIES}
    total = sum(len(v) for v in found.values())
    out = ["# Design Patterns in Java — Index", "",
           "Every project in this repository: %d projects in %d categories. Each is a "
           "self-contained Gradle Java project with runnable code, tests, written notes, "
           "diagrams, an animated walkthrough and a narrated video, taught through one "
           "online store. Framework and real-infrastructure versions are listed under "
           "the plain-Java project they build on." % (total, len(cats)), "",
           "**Everything in one document:** [index-all](%s). "
           "What is covered and what is still to come: "
           "[docs/design-patterns-catalog.md](%s). Every video: [YouTube links](%s). "
           "Every video and playlist: [YouTube index](%s)."
           % (rel(os.path.join(REPO, "index-all" + (".html" if html_page else ".md"))),
              rel(os.path.join(REPO, "docs", "design-patterns-catalog.md")),
              rel(os.path.join(GRADLE, "youtube" + (".html" if html_page else ".md"))),
              rel(os.path.join(REPO, "youtube-index" + (".html" if html_page else ".md")))), "",
           "Generated by `gradle-java/docs/make_index.py` — do not edit by hand.", ""]
    out += counts_table(found, html_page) + [""] + gof_section(found, html_page) + [""]
    per, counts = status(found)
    out += ["## Status", "",
            "| ✅ Covered | 🔨 Being built | ⏳ Still to come | Total in the catalogue |",
            "| ---: | ---: | ---: | ---: |",
            "| %d | %d | %d | %d |" % (counts["covered"], counts["planned"], counts["pending"],
                                       sum(counts.values())), "",
            "Each category below ends with what it is still missing; the full list with "
            "links is in [docs/design-patterns-catalog.md](%s)."
            % rel(os.path.join(REPO, "docs", "design-patterns-catalog.md")), "",
            "| Category | Projects | Being built | Still to come |", "| --- | ---: | ---: | ---: |"]
    all_cats = cats + [c for c, *_ in CAT.CATEGORIES if c not in cats]
    for c in all_cats:
        planned, pending = per.get(c, ([], []))
        t = names.get(c, (c,))[0]
        link = "[%s](#%s)" % (t, anchor(t)) if c in found else t
        out.append("| %s | %d | %d | %d |" % (link, len(found.get(c, [])), len(planned), len(pending)))
    for c in cats:
        title, blurb = names.get(c, (c, ""))
        rows = found[c]
        plain = [s for s, *_ in rows if not base_of(s, [r[0] for r in rows])]
        out += ["", "## %s" % title, ""]
        if blurb:
            out += ["*%s.*" % blurb, ""]
        out += ["| Pattern | In one line | Open |", "| --- | --- | --- |"]
        by = {r[0]: r for r in rows}
        for s in plain:
            slug, t, summ, pdir = by[s]
            out.append("| **%s** | %s | %s |" % (t, summ, links(pdir, html_page)))
            for v in sorted(r for r in by if base_of(r, plain) == s):
                _, vt, vs, vdir = by[v]
                out.append("| ↳ %s | %s | %s |" % (vt, vs, links(vdir, html_page)))
        planned, pending = per.get(c, ([], []))
        if planned:
            out += ["", "**🔨 Being built:** " + ", ".join(planned) + "."]
        if pending:
            out += ["", "**⏳ Still to come:** " + ", ".join(pending) + "."]
    for c, title, blurb, items in CAT.CATEGORIES:
        if c in found:
            continue
        planned, pending = per[c]
        out += ["", "## %s" % title, "", "*%s.* No project yet." % blurb, ""]
        if planned:
            out += ["**🔨 Being built:** " + ", ".join(planned) + ".", ""]
        if pending:
            out += ["**⏳ Still to come:** " + ", ".join(pending) + "."]
    return "\n".join(out) + "\n"


def catalog_markdown(found):
    have = {s for rows in found.values() for s, *_ in rows}
    covered = pending = planned = 0
    out = ["# Design Patterns — What Is Covered and What Is Pending", "",
           "The patterns this course means to cover, by category. **✅ Covered** has a "
           "project (framework versions noted); **🔨 Planned** is being built now "
           "([plan](new-patterns-plan.md)); **⏳ Pending** is still to come.", "",
           "Generated by `gradle-java/docs/make_index.py` from "
           "`gradle-java/docs/pattern_catalog.py` and the projects on disk.", ""]
    body = []
    for cat, title, blurb, items in CAT.CATEGORIES:
        rows = found.get(cat, [])
        listed = {s for s, _ in items}
        body += ["", "## %s" % title, "", "*%s.*" % blurb, "",
                 "| Pattern | Status | Project |", "| --- | :---: | --- |"]
        for slug, name in items:
            versions = sorted(s for s, *_ in rows if s.startswith(slug + "-"))
            if slug in have:
                covered += 1
                pdir = next(r[3] for r in rows if r[0] == slug)
                extra = " (+ %s)" % ", ".join(v[len(slug) + 1:] for v in versions) if versions else ""
                body.append("| %s | ✅ Covered | [%s](../%s)%s |" % (name, slug, rel(pdir), extra))
            elif slug in CAT.PLANNED:
                planned += 1
                body.append("| %s | 🔨 Planned | |" % name)
            else:
                pending += 1
                body.append("| %s | ⏳ Pending | |" % name)
        # Projects that exist but are not in the catalogue list are still counted.
        plain = [s for s, *_ in rows if not base_of(s, [r[0] for r in rows])]
        for s in plain:
            if s not in listed:
                covered += 1
                pdir = next(r[3] for r in rows if r[0] == s)
                body.append("| %s | ✅ Covered | [%s](../%s) |" % (s.replace("-", " ").title(), s, rel(pdir)))
    total = covered + planned + pending
    out += ["| Covered | Planned | Pending | Total |", "| ---: | ---: | ---: | ---: |",
            "| %d | %d | %d | %d |" % (covered, planned, pending, total)]
    return "\n".join(out + body) + "\n"


def youtube_markdown(found, html_page=False):
    """Every project with its YouTube video, by category, from youtube-links.json."""
    order = [c[0] for c in CAT.CATEGORIES]
    cats = sorted(found, key=lambda c: order.index(c) if c in order else len(order))
    names = {c[0]: c[1] for c in CAT.CATEGORIES}
    reg = youtube()
    total = sum(len(v) for v in found.values())
    up = sum(1 for rows in found.values() for *_, pdir in rows
             if os.path.relpath(pdir, GRADLE) in reg)
    readme = "README.html" if html_page else "README.md"
    out = ["# Design Patterns in Java — YouTube Videos", "",
           "Every project's narrated video on YouTube, by category. **%d of %d** projects "
           "are on YouTube; the rest are still to be uploaded." % (up, total), "",
           "Generated by `gradle-java/docs/make_index.py` from `gradle-java/youtube-links.json`, "
           "which the uploader (`tools/ytupload`) keeps up to date — do not edit by hand. "
           "The project index: [index](index%s)." % (".html" if html_page else ".md"), "",
           "| Category | On YouTube | Projects |", "| --- | ---: | ---: |"]
    for c in cats:
        n = sum(1 for *_, pdir in found[c] if os.path.relpath(pdir, GRADLE) in reg)
        out.append("| [%s](#%s) | %d | %d |" % (names.get(c, c), anchor(names.get(c, c)), n, len(found[c])))
    for c in cats:
        out += ["", "## %s" % names.get(c, c), "", "| Pattern | YouTube | Project |", "| --- | --- | --- |"]
        for slug, t, summ, pdir in sorted(found[c], key=lambda r: r[1].lower()):
            url = video_url(pdir)
            video = "[▶ Watch](%s)" % url if url else "not yet uploaded"
            out.append("| %s | %s | [%s](%s) |" % (t, video, slug, rel(os.path.join(pdir, readme))))
    return "\n".join(out) + "\n"


def youtube_index_markdown(found, html_page=False):
    """The channel, every playlist and every video in it, by category."""
    order = [c[0] for c in CAT.CATEGORIES]
    cats = sorted(found, key=lambda c: order.index(c) if c in order else len(order))
    names = {c[0]: c[1] for c in CAT.CATEGORIES}
    reg, pls, parts = youtube(), playlists(), split(found)
    ext = ".html" if html_page else ".md"
    kinds = (("plain", "Without frameworks"), ("framework", "With frameworks"))

    def videos(rows):
        return [(reg[os.path.relpath(r[3], GRADLE)], r) for r in rows
                if os.path.relpath(r[3], GRADLE) in reg]

    def playlist_link(c, kind):
        p = pls.get(c, {}).get(kind)
        return "[%s](https://www.youtube.com/playlist?list=%s)" % (p["title"], p["id"]) if p else ""

    nvid = sum(len(videos(rows)) for rows in found.values())
    npl = sum(len(v) for v in pls.values())
    out = ["# Design Patterns in Java — YouTube Index", "",
           "Every video and every playlist on the [Design Patterns in Java YouTube channel](%s): "
           "**%d videos in %d playlists**. Each category has two playlists, one for the plain-Java "
           "videos (without frameworks) and one for the framework and real-infrastructure versions "
           "(with frameworks)." % (CHANNEL_URL, nvid, npl), "",
           "Generated by `gradle-java/docs/make_index.py` from `gradle-java/youtube-links.json` and "
           "`gradle-java/youtube-playlists.json` — do not edit by hand. The project index: "
           "[index](index%s)." % ext, "",
           "## Course playlists", "",
           "Every video in learning order, from single objects to whole systems, a framework version "
           "straight after its plain one: one playlist for everything and one per category. The order is "
           "`tools/ytupload/learning-order.txt`; the playlists are in `gradle-java/youtube-course-playlists.json`.", "",
           "| Playlist | Videos |", "| --- | ---: |"]
    course = json.load(open(COURSE_FILE)) if os.path.exists(COURSE_FILE) else []
    counts = course_counts()
    for p in course:
        out.append("| [%s](https://www.youtube.com/playlist?list=%s) | %d |" % (p["title"], p["id"], counts.get(p["title"], 0)))
    out += ["", "## Without frameworks and with frameworks", "",
            "| | Videos | Playlists |", "| --- | ---: | ---: |"]
    for i, (kind, label) in enumerate(kinds):
        out.append("| %s | %d | %d |" % (label, sum(len(videos(parts[c][i])) for c in cats),
                                         sum(1 for c in cats if kind in pls.get(c, {}))))
    out += ["| **Total** | **%d** | **%d** |" % (nvid, npl), "",
            "| Category | Without frameworks | With frameworks | Total |",
            "| --- | ---: | ---: | ---: |"]
    for c in cats:
        a, b = len(videos(parts[c][0])), len(videos(parts[c][1]))
        out.append("| [%s](#%s) | %d | %d | %d |" % (names.get(c, c), anchor(names.get(c, c)), a, b, a + b))
    out += [""] + gof_section(found, html_page, only=set(reg))
    out += ["", "## Playlists", "",
            "| Category | Playlist | Videos |", "| --- | --- | ---: |"]
    for c in cats:
        for i, (kind, _) in enumerate(kinds):
            n = len(videos(parts[c][i]))
            if n:
                out.append("| [%s](#%s) | %s | %d |" % (names.get(c, c), anchor(names.get(c, c)),
                                                       playlist_link(c, kind), n))
    for c in cats:
        out += ["", "## %s" % names.get(c, c)]
        for i, (kind, label) in enumerate(kinds):
            vids = sorted(videos(parts[c][i]), key=lambda v: v[1][1].lower())
            if not vids:
                continue
            out += ["", "**%s** — playlist: %s" % (label, playlist_link(c, kind) or "none yet"), "",
                    "| Pattern | Video on YouTube | Project |", "| --- | --- | --- |"]
            for e, (slug, t, _, pdir) in vids:
                out.append("| %s | [%s](https://youtu.be/%s) | [%s](%s) |"
                           % (t, e["title"].replace("|", "\\|"), e["id"], slug,
                              rel(os.path.join(pdir, "README" + ext))))
    return "\n".join(out) + "\n"


def to_html(md, title):
    spec = importlib.util.spec_from_file_location("make_specs", os.path.join(HERE, "make_specs.py"))
    ms = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ms)
    ms.LINK_BASE = REPO
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>%s</title>\n<style>%s</style>\n%s\n</head>\n<body>\n%s\n<main>\n%s\n</main>\n"
            "</body>\n</html>\n" % (html.escape(title), ms.CSS, ms.THEME_HEAD, ms.THEME_BAR, _ids(ms.to_html(md))))


def _ids(body):
    """Give each heading the same id GitHub would, so #links work in the HTML too."""
    return re.sub(r"<h([23])>(.*?)</h\1>",
                  lambda m: '<h%s id="%s">%s</h%s>' % (m.group(1), anchor(html.unescape(re.sub("<[^>]+>", "", m.group(2)))),
                                                     m.group(2), m.group(1)), body)


def main():
    found = projects()
    open(os.path.join(REPO, "index.md"), "w").write(index_markdown(found))
    open(os.path.join(REPO, "index.html"), "w").write(
        to_html(index_markdown(found, html_page=True), "Design Patterns in Java — Index"))
    open(os.path.join(REPO, "index-all.md"), "w").write(complete_markdown(found))
    open(os.path.join(REPO, "index-all.html"), "w").write(
        to_html(complete_markdown(found, html_page=True), "Design Patterns in Java — Complete Index"))
    for which, name, title in ((0, "index-plain", "Without Framework"), (1, "index-frameworks", "With Framework")):
        open(os.path.join(REPO, name + ".md"), "w").write(variant_markdown(found, which))
        open(os.path.join(REPO, name + ".html"), "w").write(
            to_html(variant_markdown(found, which, html_page=True), "Design Patterns in Java — " + title))
    global BASE
    BASE = GRADLE
    open(os.path.join(GRADLE, "index.md"), "w").write(index_markdown(found))
    open(os.path.join(GRADLE, "index.html"), "w").write(
        to_html(index_markdown(found, html_page=True), "Design Patterns in Java — Index"))
    open(os.path.join(GRADLE, "youtube.md"), "w").write(youtube_markdown(found))
    open(os.path.join(GRADLE, "youtube.html"), "w").write(
        to_html(youtube_markdown(found, html_page=True), "Design Patterns in Java — YouTube"))
    BASE = REPO
    open(os.path.join(REPO, "youtube-index.md"), "w").write(youtube_index_markdown(found))
    open(os.path.join(REPO, "youtube-index.html"), "w").write(
        to_html(youtube_index_markdown(found, html_page=True), "Design Patterns in Java — YouTube Index"))
    os.makedirs(os.path.join(REPO, "docs"), exist_ok=True)
    open(os.path.join(REPO, "docs", "design-patterns-catalog.md"), "w").write(catalog_markdown(found))
    n = sum(len(v) for v in found.values())
    print("index.md, index.html: %d projects; gradle-java/index and youtube pages: %d videos; "
          "docs/design-patterns-catalog.md written" % (n, len(youtube())))


if __name__ == "__main__":
    main()
