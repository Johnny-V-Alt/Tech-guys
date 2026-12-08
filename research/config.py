"""Explicit model configuration; provider addresses are never tool arguments."""
import os
import time
from .providers import OpenAIEmbeddingProvider, HTTPReranker, ProviderConfigurationError
from .retrieval import ResearchIndex


class BoundedEmbedding:
    def __init__(self, provider):
        self.provider = provider
        self.label, self.fingerprint = provider.label, provider.fingerprint
        self.calls, self.bytes = 0, 0
        self.deadline = time.monotonic() + 120

    def embed(self, texts):
        size = sum(len(t.encode("utf-8")) for t in texts)
        if self.calls >= 16 or self.bytes + size > 512000 or time.monotonic() >= self.deadline:
            raise ProviderConfigurationError("embedding_budget_exhausted")
        self.calls += 1
        self.bytes += size
        return self.provider.embed(texts)

    @property
    def usage(self):
        return self.provider.usage


def create_index(state, snapshot, mode="keyword"):
    embedding = reranker = None
    if mode != "keyword":
        if os.environ.get("RESEARCH_LIVE") != "1":
            raise ProviderConfigurationError("embedding_not_configured")
        url, model, key = (os.environ.get("RESEARCH_EMBEDDING_" + name, "") for name in ("URL", "MODEL", "KEY"))
        embedding = BoundedEmbedding(OpenAIEmbeddingProvider(url, model, key, batch_size=64,
            revision=os.environ.get("RESEARCH_EMBEDDING_REVISION", ""), timeout=20,
            allow_http=os.environ.get("RESEARCH_ALLOW_LOCAL_HTTP")=="1"))
        if mode == "rerank":
            url, model, key = (os.environ.get("RESEARCH_RERANK_" + name, "") for name in ("URL", "MODEL", "KEY"))
            reranker = HTTPReranker(url, model, key, timeout=20, allow_http=os.environ.get("RESEARCH_ALLOW_LOCAL_HTTP")=="1")
    return ResearchIndex(state, snapshot, embedding=embedding, reranker=reranker)


class QueryIndex:
    """Fresh per-query provider budgets for batch evaluation of one fixed index."""
    def __init__(self, root, snapshot):
        self.root, self.snapshot = root, snapshot
        self.embedding = self.reranker = None
        self.calls = []

    def search_articles(self, query, mode, **kwargs):
        index = create_index(self.root, self.snapshot, mode)
        hits = index.search_articles(query, mode=mode, **kwargs)
        self.calls.append({'mode': mode, 'embedding_usage': getattr(index.embedding, 'usage', None),
                           'reranker_usage': getattr(index.reranker, 'usage', None)})
        self.embedding, self.reranker = index.embedding, index.reranker
        return hits
