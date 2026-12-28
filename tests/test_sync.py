from types import SimpleNamespace as NS

import main
import scraper
import store


class FakeClient:
    def __init__(self):
        self.docs, self.n = {}, 0
        documents = NS(list=lambda parent: list(self.docs.values()),
                       delete=lambda name, config: self.docs.pop(name))
        self.file_search_stores = NS(
            list=lambda: [NS(display_name="kb-sync-store", name="stores/x")],
            documents=documents, upload_to_file_search_store=self.upload)

    def upload(self, file, file_search_store_name, config):
        self.n += 1
        name = f"doc{self.n}"
        meta = [NS(**m) for m in config["custom_metadata"]]
        self.docs[name] = NS(name=name, custom_metadata=meta, state="STATE_ACTIVE")
        return NS(done=True, error=None)


def article(body="<h2>Step</h2><p>Add a video.</p>"):
    return {"id": 1, "title": "YouTube", "html_url": "https://x/a/1", "body": body}


def test_delta(tmp_path):
    client = FakeClient()
    assert main.run(client, [article()], tmp_path)["added"] == 1
    again = main.run(client, [article()], tmp_path)
    assert (again["skipped"], again["chunks_embedded"]) == (1, 0)
    assert main.run(client, [article("<p>New text</p>")], tmp_path)["updated"] == 1
    assert len(client.docs) == 1


def test_markdown_keeps_links_and_code():
    md = scraper.to_markdown('<nav>menu</nav><h2>T</h2><a href="/hc/x">l</a><pre>a = 1</pre>')
    assert "## T" in md and "[l](/hc/x)" in md and "```" in md and "menu" not in md


def test_chunks_lose_nothing():
    body = "\n\n".join(["word " * 90] * 7 + ["long " * 900])
    chunks = scraper.chunk(body)
    assert all(len(c.split()) <= 250 for c in chunks)
    assert sum(len(c.split()) for c in chunks) == len(body.split())


def test_chunk_empty_and_multiline_oversized():
    assert scraper.chunk("") == []
    assert scraper.chunk("   \n\n  ") == []
    chunks = scraper.chunk("\n".join(["token"] * 600), max_words=250)
    assert all(len(c.split()) <= 250 for c in chunks)
    assert sum(len(c.split()) for c in chunks) == 600


def test_empty_article_is_not_saved_or_uploaded(tmp_path):
    client = FakeClient()
    res = main.run(client, [article("<nav>only nav</nav>")], tmp_path)
    assert res["added"] == 0 and res["chunks_embedded"] == 0
    assert not client.docs
    assert list(tmp_path.glob("*.md")) == []


def test_slugify_trims_trailing_hyphen_and_handles_symbols():
    a = {"id": 42, "title": "How to play licensed background music on digital signs with OptiSigns"}
    slug = scraper.slugify(a)
    assert not slug.endswith("-")
    assert scraper.slugify({"id": 7, "title": "!!!"}) == "7-article"


def test_markdown_cleans_iframe_base64_and_boilerplate():
    html = (
        '<header>top</header><footer>bot</footer>'
        '<script>alert(1)</script><style>.a{}</style><aside>ad</aside><form>f</form>'
        '<p>Hello</p>'
        '<img src="data:image/png;base64,abc"/>'
        '<iframe src="https://youtu.be/abc"></iframe>'
    )
    md = scraper.to_markdown(html)
    assert "Hello" in md
    assert "[Embedded video](https://youtu.be/abc)" in md
    for noise in ("top", "bot", "alert", ".a{}", "ad", "data:image"):
        assert noise not in md


def test_partial_sync_and_duplicate_cleanup():
    client = FakeClient()
    texts = ["chunk zero", "chunk one"]
    h = store.digest(texts)
    existing = [
        ("doc-keep", h, "0", True),
        ("doc-dup", h, "0", True),
        ("doc-old", "old-hash", "1", True),
    ]
    for name, _, _, _ in existing:
        client.docs[name] = NS(name=name)
    status, uploaded = store.sync_article(client, "stores/x", "1", texts, existing)
    assert (status, uploaded) == ("updated", 1)
    assert "doc-keep" in client.docs
    assert "doc-dup" not in client.docs
    assert "doc-old" not in client.docs
    assert len(client.docs) == 2
