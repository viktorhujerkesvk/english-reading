#!/usr/bin/env python3
"""Builds the RSS feed from articles/*.md.

Only articles whose `publish` time (Europe/Bratislava) is in the past are included.
Usage: python build.py <base_url>   e.g. https://user.github.io/english-reading/
"""
import html
import re
import sys
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import markdown

TZ = ZoneInfo("Europe/Bratislava")
ROOT = Path(__file__).parent
OUT = ROOT / "_site"
FEED_TITLE = "Daily English Reading"
FEED_DESC = "Krátke články v americkej angličtine (A2–B1) so slovíčkami a gramatikou."


WORD_SECTIONS = {"New words", "Other words", "Review", "Topic words", "Verbs of the week"}
PHRASE_SECTIONS = {"Useful phrases"}
WORD_RE = re.compile(r"^- \*\*(.+?)\*\*(.*?) – (.+)$")
PHRASE_RE = re.compile(r"^- \*(.+?)\*(.*?) – (.+)$")


def pron_url(term: str) -> str:
    """Merriam-Webster (American English) page with an audio button."""
    word = re.sub(r"\(.*?\)", "", re.split(r"[/→]", term)[0]).strip().lower()
    return "https://www.merriam-webster.com/dictionary/" + quote(word)


def process_body(body: str, meta: dict) -> str:
    """Links vocabulary to pronunciation and collects glossary entries."""
    section, out = None, []
    meta["words"], meta["phrases"] = [], []
    for line in body.splitlines():
        if line.startswith("### "):
            section = line[4:].strip()
        elif section in WORD_SECTIONS and (m := WORD_RE.match(line)):
            term, extra, trans = m.groups()
            meta["words"].append((term + extra, trans))
            line = f"- **[{term}]({pron_url(term)})**{extra} – {trans}"
        elif section in PHRASE_SECTIONS and (m := PHRASE_RE.match(line)):
            meta["phrases"].append((m.group(1) + m.group(2), m.group(3)))
        out.append(line)
    return "\n".join(out)


def parse(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError(f"{path.name}: missing front matter")
    _, front, body = text.split("---", 2)
    meta = {}
    for line in front.strip().splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    meta["id"] = path.stem
    meta["publish_dt"] = datetime.strptime(meta["publish"], "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
    meta["html"] = markdown.markdown(process_body(body.strip(), meta))
    return meta


def glossary(published: list) -> str:
    def rows(kind: str, link_audio: bool) -> str:
        seen, entries = set(), []
        for a in sorted(published, key=lambda a: a["publish_dt"]):
            for term, trans in a[kind]:
                key = term.lower().strip()
                if key not in seen:
                    seen.add(key)
                    entries.append((term, trans, a))
        entries.sort(key=lambda e: e[0].lower().lstrip("*"))
        out = []
        for term, trans, a in entries:
            t = html.escape(term)
            if link_audio:
                t = f"<a href=\"{pron_url(term)}\">{t}</a>"
            out.append(
                f"<tr><td><strong>{t}</strong></td><td>{html.escape(trans)}</td>"
                f"<td><a href=\"articles/{a['id']}.html\">{html.escape(a['title'])}</a></td></tr>"
            )
        return "".join(out)

    table = "<table>{}</table>"
    return (
        "<h1>Slovník</h1><p>Klikni na slovo a na stránke Merriam-Webster si pusti americkú výslovnosť.</p>"
        "<h2>Slovíčka</h2>" + table.format(rows("words", True))
        + "<h2>Frázy</h2>" + table.format(rows("phrases", False))
        + "<p><a href=\"index.html\">← Všetky články</a></p>"
    )


def page(title: str, body: str) -> str:
    return (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:Georgia,serif;max-width:40rem;margin:2rem auto;padding:0 1rem;"
        "line-height:1.6;color:#222}h1{line-height:1.2}a{color:#1a5fb4}table{border-collapse:collapse;width:100%}td{border-bottom:1px solid #ddd;padding:.3rem .4rem;vertical-align:top}</style>"
        f"</head><body>{body}</body></html>"
    )


def cdata(s: str) -> str:
    return "<![CDATA[" + s.replace("]]>", "]]]]><![CDATA[>") + "]]>"


def main() -> None:
    base = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost/").rstrip("/") + "/"
    now = datetime.now(TZ)
    articles = [parse(p) for p in sorted((ROOT / "articles").glob("*.md"))]
    published = sorted(
        (a for a in articles if a["publish_dt"] <= now),
        key=lambda a: a["publish_dt"],
        reverse=True,
    )

    (OUT / "articles").mkdir(parents=True, exist_ok=True)
    items = []
    footer = f"<p>📖 <a href=\"{base}glossary.html\">Slovník všetkých slovíčok a fráz</a></p>"
    for a in published:
        a["html"] += footer
        link = f"{base}articles/{a['id']}.html"
        (OUT / "articles" / f"{a['id']}.html").write_text(
            page(a["title"], f"<h1>{html.escape(a['title'])}</h1>{a['html']}"
                 f"<p><a href=\"../index.html\">← All articles</a></p>"),
            encoding="utf-8",
        )
        items.append(
            "<item>"
            f"<title>{html.escape(a['title'])}</title>"
            f"<link>{link}</link>"
            f"<guid isPermaLink=\"false\">{a['id']}</guid>"
            f"<pubDate>{format_datetime(a['publish_dt'])}</pubDate>"
            f"<description>{cdata(a['html'])}</description>"
            f"<content:encoded>{cdata(a['html'])}</content:encoded>"
            "</item>"
        )

    feed = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<rss version=\"2.0\" xmlns:content=\"http://purl.org/rss/1.0/modules/content/\" "
        "xmlns:atom=\"http://www.w3.org/2005/Atom\"><channel>"
        f"<title>{FEED_TITLE}</title><link>{base}</link>"
        f"<description>{html.escape(FEED_DESC)}</description><language>en-us</language>"
        f"<atom:link href=\"{base}feed.xml\" rel=\"self\" type=\"application/rss+xml\"/>"
        f"<lastBuildDate>{format_datetime(now)}</lastBuildDate>"
        + "".join(items)
        + "</channel></rss>\n"
    )
    (OUT / "feed.xml").write_text(feed, encoding="utf-8")

    links = "".join(
        f"<li><a href=\"articles/{a['id']}.html\">{html.escape(a['title'])}</a> "
        f"<small>{a['publish_dt']:%d.%m.%Y}</small></li>"
        for a in published
    )
    (OUT / "index.html").write_text(
        page(FEED_TITLE, f"<h1>{FEED_TITLE}</h1><p>RSS: <a href=\"feed.xml\">{base}feed.xml</a> · <a href=\"glossary.html\">Slovník</a></p>"
                         f"<ul>{links}</ul>"),
        encoding="utf-8",
    )
    (OUT / "glossary.html").write_text(page("Slovník", glossary(published)), encoding="utf-8")
    print(f"{len(published)} of {len(articles)} articles published")


if __name__ == "__main__":
    main()
