"""Unit tests cho retrieval: khối ngữ cảnh và cách nuốt lỗi embedding."""

import pytest

from app.services import retrieval
from app.services.retrieval import Hit, render_context_block, search_chunks
from app.services.ollama_client import OllamaError


def _hit(i: int) -> Hit:
    return Hit(
        chunk_id=i,
        content=f"Nội dung tài liệu số {i}",
        score=0.9 - i * 0.1,
        doc_title=f"Tài liệu {i}",
        source_url=f"https://example.com/{i}",
    )


def test_context_block_numbers_each_source():
    block = render_context_block([_hit(1), _hit(2)])
    assert "[1]" in block and "[2]" in block
    assert "Tài liệu 1" in block and "Tài liệu 2" in block
    assert "Nội dung tài liệu số 1" in block


def test_context_block_empty_when_no_hits():
    # Không có tài liệu liên quan → không chèn gì vào prompt
    assert render_context_block([]) == ""


def test_search_returns_empty_when_embedding_fails(monkeypatch):
    """Ollama/bge-m3 hỏng thì chat vẫn phải chạy - retrieval chỉ trả về rỗng."""
    def boom(*a, **k):
        raise OllamaError("ollama down")

    monkeypatch.setattr(retrieval, "get_embedding", boom)
    # db không được đụng tới vì lỗi xảy ra trước khi truy vấn
    assert search_chunks(None, "câu hỏi bất kỳ") == [] # type: ignore


def test_to_citation_mang_document_id_de_mo_bai_trong_app():
    import uuid
    doc_id = uuid.uuid4()
    hit = Hit(chunk_id=1, content="x", score=0.9, doc_title="T", source_url=None, document_id=doc_id)
    cite = retrieval.to_citation(hit)
    assert cite["document_id"] == str(doc_id)
    assert retrieval.to_citation(_hit(1))["document_id"] is None


def test_search_chunks_doc_document_id_tu_sql(monkeypatch):
    import uuid
    doc_id = uuid.uuid4()
    monkeypatch.setattr(retrieval, "get_embedding", lambda q: [0.0] * 3)
    monkeypatch.setattr(retrieval, "_has_searchable_chunks", lambda db: True)

    class _Res:
        def mappings(self):
            return self

        def all(self):
            return [{"id": 7, "content": "nội dung", "doc_title": "T", "source_url": None,
                     "document_id": doc_id, "score": 0.95}]

    class _Db:
        def execute(self, *a, **k):
            return _Res()

    hits = search_chunks(_Db(), "câu hỏi")  # type: ignore
    assert hits and hits[0].document_id == doc_id
