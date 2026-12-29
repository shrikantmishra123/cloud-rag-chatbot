import pytest
import tiktoken

from rag.chunking import split_text


def test_token_limit_and_overlap():
    encoding = tiktoken.get_encoding("cl100k_base")
    text = " ".join(f"word{number}" for number in range(100))
    chunks = split_text(text, 20, 5)
    assert len(chunks) > 1
    assert all(len(encoding.encode(chunk)) <= 20 for chunk in chunks)
    assert encoding.encode(chunks[0])[-5:] == encoding.encode(chunks[1])[:5]


def test_invalid_overlap():
    with pytest.raises(ValueError):
        split_text("hello", 10, 10)