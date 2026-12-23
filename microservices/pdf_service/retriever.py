"""Hybrid retrieval over a document's chunks.

    query -> BM25 keyword top N  ┐
          -> dense embedding top N ┘-> reciprocal-rank fusion -> cross-encoder rerank -> top k

The embedder and reranker sit behind small interfaces, so a hosted model can replace the
local ones. When no embedder is configured or it cannot load, search answers in keyword
mode (BM25) and /health says so."""
import logging
import math
import threading
from collections import Counter
from typing import Any, Dict, List, Optional, Protocol, Tuple

import numpy as np

from ..grounding.retrieval import tokenize
from .config import settings
from .storage import DocumentStorage

log = logging.getLogger(__name__)

RRF_K = 60  # the usual reciprocal-rank-fusion constant
MODES = ("hybrid", "keyword", "dense")


class Embedder(Protocol):
    """Interface for a model that turns text into normalised vectors."""
    name: str
    dim: int

    def embed_documents(self, texts: List[str]) -> np.ndarray: ...  # (n, dim), L2-normalised float32
    def embed_query(self, text: str) -> np.ndarray: ...  # (dim,), L2-normalised float32


class Reranker(Protocol):
    """Interface for a model that scores how well passages answer a query."""
    name: str

    def score(self, query: str, passages: List[str]) -> List[float]: ...  # higher is more relevant


def _device() -> str:
    """Return the device to run models on: the configured one, or CUDA when available, else CPU."""
    if settings.retrieval_device != "auto":
        return settings.retrieval_device
    import torch
    return "cuda" if torch.cuda.is_available() else "cpu"


class LocalEmbedder:
    """A sentence-transformers model on this machine (Qwen3-Embedding by default)."""

    def __init__(self, model_name: str, device: str):
        """Load the model (half precision on GPU)."""
        import torch
        from sentence_transformers import SentenceTransformer
        kwargs = {"dtype": torch.float16} if device == "cuda" else {}
        self.model = SentenceTransformer(model_name, device=device, model_kwargs=kwargs)
        self.name, self.device = model_name, device
        self.dim = self.model.get_sentence_embedding_dimension()
        self._query_prompt = "query" if "query" in (self.model.prompts or {}) else None
        self._lock = threading.Lock()  # one batch on the GPU at a time

    def embed_documents(self, texts: List[str]) -> np.ndarray:
        """Embed passages as normalised float32 vectors."""
        with self._lock:
            return self.model.encode(texts, batch_size=settings.embed_batch_size, normalize_embeddings=True,
                                     convert_to_numpy=True).astype(np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        """Embed a search query (with the model's query prompt, if it has one)."""
        with self._lock:
            return self.model.encode([text], prompt_name=self._query_prompt, normalize_embeddings=True,
                                     convert_to_numpy=True).astype(np.float32)[0]


class LocalReranker:
    """A sentence-transformers cross-encoder (bge-reranker-v2-m3 by default)."""

    def __init__(self, model_name: str, device: str):
        """Load the model (half precision on GPU)."""
        import torch
        from sentence_transformers import CrossEncoder
        kwargs = {"dtype": torch.float16} if device == "cuda" else {}
        self.model = CrossEncoder(model_name, device=device, model_kwargs=kwargs)
        self.name, self.device = model_name, device
        self._lock = threading.Lock()

    def score(self, query: str, passages: List[str]) -> List[float]:
        """Score each passage against the query; higher is more relevant."""
        with self._lock:
            return [float(s) for s in self.model.predict([(query, p) for p in passages], batch_size=8)]


class Backends:
    """Loads each model once, on first use or at start-up, and remembers why one could not load."""

    def __init__(self):
        """Start with nothing loaded."""
        self._lock = threading.Lock()
        self._embedder: Optional[Embedder] = None
        self._reranker: Optional[Reranker] = None
        self.errors: Dict[str, str] = {}
        self._tried: set = set()

    def set(self, embedder: Optional[Embedder] = None, reranker: Optional[Reranker] = None) -> None:
        """Install ready-made backends (tests, or a hosted-API adapter)."""
        with self._lock:
            self._embedder, self._reranker = embedder, reranker
            self._tried = {"embedder", "reranker"}
            self.errors = {}

    def reset(self) -> None:
        """Forget the loaded models and errors, so they load again on next use."""
        with self._lock:
            self._embedder = self._reranker = None
            self._tried, self.errors = set(), {}

    def _load(self, kind: str, model_name: str, factory) -> Any:
        """Load a model the first time it is asked for; on failure, log it and return None from then on."""
        with self._lock:
            if kind not in self._tried and model_name:
                self._tried.add(kind)
                try:
                    loaded = factory(model_name, _device())
                    setattr(self, f"_{kind}", loaded)
                    log.info("Loaded %s %s on %s", kind, model_name, loaded.device)
                except Exception as exc:  # missing package, no network for the first download, out of memory
                    self.errors[kind] = f"{exc.__class__.__name__}: {str(exc)[:300]}"
                    log.warning("Could not load the %s %s: %s", kind, model_name, exc)
            return getattr(self, f"_{kind}")

    def embedder(self) -> Optional[Embedder]:
        """The embedding model, or None if it is switched off or failed to load."""
        return self._load("embedder", settings.embedding_model, LocalEmbedder)

    def reranker(self) -> Optional[Reranker]:
        """The reranking model, or None if it is switched off or failed to load."""
        return self._load("reranker", settings.reranker_model, LocalReranker)

    def status(self) -> Dict[str, Any]:
        """Report the search mode (hybrid or keyword-only) and which models are loaded."""
        embedder, reranker = self._embedder, self._reranker
        dense = bool(embedder) or (bool(settings.embedding_model) and "embedder" not in self._tried)
        return {
            "mode": "hybrid" if dense else "keyword-only",
            "embedding_model": getattr(embedder, "name", None) or settings.embedding_model or None,
            "reranker_model": getattr(reranker, "name", None) or settings.reranker_model or None,
            "embedder_loaded": embedder is not None,
            "reranker_loaded": reranker is not None,
            "device": getattr(embedder, "device", None),
            "errors": dict(self.errors),
        }


backends = Backends()


def preload() -> None:
    """Load the models in a background thread so the first search does not wait for them."""
    def run():
        """Load both models."""
        backends.embedder()
        backends.reranker()
    threading.Thread(target=run, name="retrieval-preload", daemon=True).start()


# ── Indexing ─────────────────────────────────────────────────────────────────
def embedding_text(chunk: Dict[str, Any], title: str) -> str:
    """The chunk with its place in the document, so 'Death Benefit' text knows which plan it is about."""
    where = " > ".join([title] + list(chunk.get("section_path") or []) if title else chunk.get("section_path") or [])
    return f"{where}\n{chunk['content']}" if where else chunk["content"]


def index_document(document_id: str) -> Dict[str, Any]:
    """Embed every chunk of a document and store the vectors. Never raises: the outcome is recorded."""
    embedder = backends.embedder()
    if embedder is None:
        reason = backends.errors.get("embedder") or "no embedding model is configured"
        DocumentStorage.set_index_status(document_id, "keyword-only", reason)
        return {"document_id": document_id, "status": "keyword-only", "error": reason}
    try:
        doc = DocumentStorage.get_document(document_id) or {}
        chunks = DocumentStorage.get_chunks(document_id, limit=100000)
        if not chunks:
            DocumentStorage.set_index_status(document_id, "ready")
            return {"document_id": document_id, "status": "ready", "chunks": 0}
        matrix = embedder.embed_documents([embedding_text(c, doc.get("title") or "") for c in chunks])
        DocumentStorage.store_vectors(document_id, embedder.name,
                                      {c["chunk_id"]: matrix[i].tobytes() for i, c in enumerate(chunks)}, embedder.dim)
        return {"document_id": document_id, "status": "ready", "chunks": len(chunks), "model": embedder.name}
    except Exception as exc:
        log.exception("Indexing %s failed", document_id)
        DocumentStorage.set_index_status(document_id, "failed", f"{exc.__class__.__name__}: {str(exc)[:300]}")
        return {"document_id": document_id, "status": "failed", "error": str(exc)[:300]}


# ── Search ───────────────────────────────────────────────────────────────────
def _terms(chunk: Dict[str, Any]) -> List[str]:
    """The words of a chunk and its section path, for keyword search."""
    return tokenize(chunk["content"] + " " + " ".join(chunk.get("section_path") or [chunk.get("section_heading") or ""]))


def bm25(chunks: List[Dict[str, Any]], query: str, k1: float = 1.5, b: float = 0.75) -> List[Tuple[float, Dict[str, Any]]]:
    """Okapi BM25 score of each chunk that shares a term with the query, best first."""
    terms = set(tokenize(query))
    if not terms or not chunks:
        return []
    docs = [Counter(_terms(c)) for c in chunks]
    lengths = [sum(d.values()) for d in docs]
    avg = sum(lengths) / len(lengths) or 1.0
    n = len(chunks)
    idf = {t: math.log(1 + (n - df + 0.5) / (df + 0.5)) for t in terms for df in [sum(1 for d in docs if t in d)]}
    scored = []
    for doc, length, chunk in zip(docs, lengths, chunks):
        score = sum(idf[t] * doc[t] * (k1 + 1) / (doc[t] + k1 * (1 - b + b * length / avg)) for t in terms if t in doc)
        if score > 0:
            scored.append((score, chunk))
    return sorted(scored, key=lambda pair: pair[0], reverse=True)


def _dense(chunks: List[Dict[str, Any]], query: str, embedder: Embedder,
           vectors: Dict[str, bytes]) -> List[Tuple[float, Dict[str, Any]]]:
    """Rank chunks by cosine similarity between their stored vectors and the query."""
    indexed = [c for c in chunks if c["chunk_id"] in vectors]
    if not indexed:
        return []
    matrix = np.stack([np.frombuffer(vectors[c["chunk_id"]], dtype=np.float32) for c in indexed])
    scores = matrix @ embedder.embed_query(query)
    order = np.argsort(-scores)
    return [(float(scores[i]), indexed[i]) for i in order]


def _fuse(*rankings: List[Tuple[float, Dict[str, Any]]]) -> List[Tuple[float, Dict[str, Any]]]:
    """Combine several rankings with reciprocal rank fusion."""
    fused: Dict[str, float] = {}
    by_id: Dict[str, Dict[str, Any]] = {}
    for ranking in rankings:
        for rank, (_, chunk) in enumerate(ranking):
            fused[chunk["chunk_id"]] = fused.get(chunk["chunk_id"], 0.0) + 1.0 / (RRF_K + rank + 1)
            by_id[chunk["chunk_id"]] = chunk
    return sorted(((score, by_id[cid]) for cid, score in fused.items()), key=lambda pair: pair[0], reverse=True)


def search(document_id: str, query: str, limit: int = 10, mode: str = "hybrid") -> Tuple[List[Dict[str, Any]], str]:
    """Best chunks for the query, each with a 'score', and the mode actually used
    ('hybrid', 'dense' or 'keyword'; asking for dense without an index answers in keyword mode)."""
    chunks = DocumentStorage.get_chunks(document_id, limit=100000)
    n = settings.retrieval_candidates
    keyword = bm25(chunks, query)
    ranked, used = keyword, "keyword"

    if mode in ("hybrid", "dense"):
        embedder = backends.embedder()
        vectors = DocumentStorage.get_vectors(document_id, embedder.name) if embedder else {}
        if embedder and vectors:
            dense = _dense(chunks, query, embedder, vectors)
            ranked, used = (dense, "dense") if mode == "dense" else (_fuse(keyword[:n], dense[:n]), "hybrid")

    candidates = ranked[:n]
    reranker = backends.reranker() if used != "keyword" and len(candidates) > 1 else None
    if reranker:
        try:
            scores = reranker.score(query, [c["content"] for _, c in candidates])
            candidates = sorted(zip(scores, (c for _, c in candidates)), key=lambda pair: pair[0], reverse=True)
        except Exception as exc:  # keep the fused order
            log.warning("Rerank failed: %s", exc)
    return [{**chunk, "score": round(float(score), 6)} for score, chunk in candidates[:limit]], used
