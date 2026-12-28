"""Scrape, convert, and upload the delta. Exit code 0 only if everything synced."""
import json
import logging
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from google import genai

import scraper
import store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sync")


def run(client, articles, out: Path) -> dict:
    target = store.get_store(client)
    existing = store.index_documents(client, target.name)
    counts = Counter(added=0, updated=0, skipped=0, failed=0, chunks_embedded=0, files_embedded=0)
    for article in articles:
        try:
            body = scraper.to_markdown(article["body"])
            texts = [scraper.header(article) + c for c in scraper.chunk(body)]
            if not texts:
                log.warning("empty article %s", article["id"])
                continue
            scraper.save(article, body, out)
            aid = str(article["id"])
            status, n = store.sync_article(client, target.name, aid, texts, existing.get(aid, []))
            counts[status] += 1
            counts["chunks_embedded"] += n
            counts["files_embedded"] += bool(n)
            log.info("%s %s (%d chunks)", status, scraper.slugify(article), n)
        except Exception:
            counts["failed"] += 1
            log.exception("failed article %s", article["id"])
    return dict(counts)


def main() -> int:
    load_dotenv()
    key = os.getenv("API_KEY")
    if not key:
        log.error("API_KEY is not set")
        return 2
    articles = scraper.fetch_articles(int(os.getenv("ARTICLE_LIMIT", "40")))
    if len(articles) < 30:
        log.error("only %d articles fetched, expected >= 30", len(articles))
        return 1
    out = Path(os.getenv("OUTPUT_DIR", "output"))
    result = run(genai.Client(api_key=key), articles, out / "articles")
    result["finished_at"] = datetime.now(timezone.utc).isoformat()
    out.mkdir(parents=True, exist_ok=True)
    (out / "last_run.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    log.info("SUMMARY %s", json.dumps(result))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
