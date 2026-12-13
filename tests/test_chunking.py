from app.services.chunking import Chunking


def test_short_text_is_one_chunk():
    chunks = Chunking().chunk_text([{"source": "email:1", "text": "Hello world"}])
    assert len(chunks) == 1
    assert chunks[0]["source"] == "email:1"
    assert chunks[0]["text"] == "Hello world"
    assert chunks[0]["chunk_id"].endswith("_0")


def test_long_text_is_split_within_chunk_size():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 40 for i in range(20))
    chunker = Chunking(chunk_size=300, chunk_overlap=50)
    chunks = chunker.chunk_text([{"source": "email:1", "text": text}])
    assert len(chunks) > 1
    assert all(len(c["text"]) <= 300 for c in chunks)


def test_chunk_index_counts_per_source():
    text = "sentence. " * 100
    chunker = Chunking(chunk_size=200, chunk_overlap=0)
    chunks = chunker.chunk_text([
        {"source": "email:a", "text": text},
        {"source": "email:b", "text": text},
    ])
    for src in ("email:a", "email:b"):
        idx = [int(c["chunk_id"].rsplit("_", 1)[1]) for c in chunks if c["source"] == src]
        assert idx == list(range(len(idx)))


def test_empty_input_gives_no_chunks():
    assert Chunking().chunk_text([]) == []
