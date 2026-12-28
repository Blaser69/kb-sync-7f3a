# kb-sync
Mini support bot: Zendesk articles -> Markdown -> Gemini File Search, refreshed daily.

## Setup and run
    cp .env.sample .env        # add your Google AI Studio key as API_KEY
    pip install -r requirements.txt -r requirements-dev.txt
    python main.py             # scrape + upload delta
    python ask.py "How do I add a YouTube video?"
    python -m pytest

Docker: `docker build -t kb-sync . && docker run --rm -e API_KEY=... kb-sync main.py`

## Design
- **Chunking:** paragraphs packed up to 250 words, preferring heading boundaries. Every chunk repeats the title and `Article URL:` so any retrieved chunk can be cited. One chunk is uploaded as one document, so the logged chunk count is the number of documents sent (server limit set to 512 tokens).
- **Delta:** SHA-256 of the chunk texts is stored as document metadata. The store is the state, so the job needs no database or volume. New chunks are uploaded before old ones are deleted.
- **Scope:** `ARTICLE_LIMIT=40` (titles containing "youtube" first, then oldest ids); `0` syncs everything. Articles removed upstream are not deleted from the store.

## Daily job
GitHub Actions, 02:17 UTC. Add the repo secret `API_KEY`.
Logs and `last_run.json` artifact: https://github.com/Blaser69/kb-sync-7f3a/actions/runs/52332238346

## Sample answer
![Sample answer](docs/screenshot.png)
