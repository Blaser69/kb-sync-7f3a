"""Delta sync into a Gemini File Search store. The store itself is the state."""
import hashlib
import logging
import tempfile
import time
from pathlib import Path

STORE_NAME = "kb-sync-store"
VERSION = "v1"  # bump when chunking or header format changes
log = logging.getLogger("sync")


def get_store(client):
    for store in client.file_search_stores.list():
        if store.display_name == STORE_NAME:
            return store
    return client.file_search_stores.create(
        config={"display_name": STORE_NAME, "embedding_model": "models/gemini-embedding-2"})


def index_documents(client, store_name: str) -> dict:
    """article_id -> list of (document_name, hash, part, is_active)."""
    index = {}
    for doc in client.file_search_stores.documents.list(parent=store_name):
        meta = {m.key: m.string_value for m in (doc.custom_metadata or [])}
        if "article_id" in meta:
            active = str(doc.state).endswith("ACTIVE")
            index.setdefault(meta["article_id"], []).append(
                (doc.name, meta.get("hash"), meta.get("part"), active))
    return index


def digest(texts: list[str]) -> str:
    return hashlib.sha256((VERSION + "\x00".join(texts)).encode()).hexdigest()


def retry(fn, attempts: int = 5):
    for i in range(attempts):
        try:
            return fn()
        except Exception as exc:
            if getattr(exc, "code", None) not in (429, 500, 503) or i == attempts - 1:
                raise
            time.sleep(15 * (i + 1))


def upload(client, store_name: str, text: str, name: str, meta: dict):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "chunk.md"
        path.write_text(text, encoding="utf-8")
        op = retry(lambda: client.file_search_stores.upload_to_file_search_store(
            file=str(path),
            file_search_store_name=store_name,
            config={
                "display_name": name,
                "mime_type": "text/markdown",
                "custom_metadata": [{"key": k, "string_value": v} for k, v in meta.items()],
                "chunking_config": {"white_space_config": {
                    "max_tokens_per_chunk": 512, "max_overlap_tokens": 0}},
            }))
    deadline = time.time() + 300
    while not op.done:
        if time.time() > deadline:
            raise TimeoutError(f"indexing timed out: {name}")
        time.sleep(2)
        op = retry(lambda: client.operations.get(op))
    if op.error:
        raise RuntimeError(f"indexing failed: {name}: {op.error}")


def delete(client, doc_name: str):
    retry(lambda: client.file_search_stores.documents.delete(name=doc_name, config={"force": True}))


def sync_article(client, store_name, article_id, texts, existing) -> tuple[str, int]:
    """Upload only what is missing, then remove stale copies. Returns (status, chunks)."""
    h = digest(texts)
    keep, stale = {}, []
    for name, doc_hash, part, active in existing:
        if active and doc_hash == h and part not in keep:
            keep[part] = name
        else:
            stale.append(name)
    missing = [(str(i), t) for i, t in enumerate(texts) if str(i) not in keep]
    for part, text in missing:
        upload(client, store_name, text, f"{article_id}-{part}",
               {"article_id": article_id, "hash": h, "part": part})
    for name in stale:  # delete after upload so the article never disappears
        delete(client, name)
    if not existing:
        return "added", len(missing)
    return ("updated" if missing or stale else "skipped"), len(missing)
