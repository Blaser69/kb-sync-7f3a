"""Fetch Help Center articles from Zendesk and normalise them to Markdown chunks."""
import re
from pathlib import Path

import requests
from markdownify import markdownify
from bs4 import BeautifulSoup

API = "https://support.optisigns.com/api/v2/help_center/en-us/articles.json?per_page=100"


def fetch_articles(limit: int, must_include: str = "youtube") -> list[dict]:
    """Stable selection: title matches first, then oldest ids. limit=0 means all."""
    url, items = API, []
    while url:
        res = requests.get(url, timeout=30)
        res.raise_for_status()
        data = res.json()
        items += [a for a in data["articles"] if not a.get("draft") and a.get("body")]
        url = data.get("next_page")
    items.sort(key=lambda a: (must_include not in a["title"].lower(), a["id"]))
    return items[:limit] if limit else items


def slugify(article: dict) -> str:
    name = re.sub(r"[^a-z0-9]+", "-", article["title"].lower()).strip("-")
    short = name[:60].strip("-") or "article"
    return f"{article['id']}-{short}"


def to_markdown(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "aside", "form", "header", "footer"]):
        tag.decompose()
    for frame in soup("iframe"):  # keep embedded videos as links
        src = frame.get("src")
        if not src:
            frame.decompose()
            continue
        link = soup.new_tag("a", href=src)
        link.string = "Embedded video"
        frame.replace_with(link)
    for img in soup("img"):  # inline base64 images would pollute the index
        if img.get("src", "").startswith("data:"):
            img.decompose()
    md = markdownify(str(soup), heading_style="ATX", bullets="-")
    md = md.replace("\xa0", " ")
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", md).strip()


def header(article: dict) -> str:
    return f"# {article['title']}\n\nArticle URL: {article['html_url']}\n\n"


def save(article: dict, body: str, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{slugify(article)}.md"
    path.write_text(header(article) + body + "\n", encoding="utf-8")
    return path


def chunk(body: str, max_words: int = 250) -> list[str]:
    """Pack paragraphs into chunks; start a new chunk at a heading once half full."""
    if not body.strip():
        return []
    blocks = []
    for block in body.split("\n\n"):
        words = block.split()
        if not words:
            continue
        if len(words) <= max_words:
            blocks.append(block)
        else:  # oversized block: hard split so no text is lost
            blocks += [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]
    chunks, cur, size = [], [], 0
    for block in blocks:
        n = len(block.split())
        if cur and (size + n > max_words or (block.startswith("#") and size > max_words // 2)):
            chunks.append("\n\n".join(cur))
            cur, size = [], 0
        cur.append(block)
        size += n
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks
