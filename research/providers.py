"""Operator-configured embedding/reranking adapters; no provider is enabled implicitly.

The explicit hash/lexical demo adapters are reproducible retrieval baselines, not
semantic models. HTTP endpoints are constructor configuration, never tool input.
httpx is BSD-3-Clause; qdrant-client (used by retrieval) is Apache-2.0.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Protocol, Sequence
from urllib.parse import urlparse


class ProviderConfigurationError(ValueError):
    """A requested retrieval mode has no explicitly configured provider."""


class EmbeddingProvider(Protocol):
    fingerprint: str
    label: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class Reranker(Protocol):
    label: str

    def rerank(self, query: str, documents: Sequence[str]) -> list[float]: ...


def tokens(text: str) -> list[str]:
    """Keep English words, CVEs and model versions intact; add CJK uni/bigrams."""
    result = re.findall(r'[a-z0-9]+(?:[._+\-][a-z0-9]+)*', text.lower())
    for run in re.findall(r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+', text):
        result.extend(run)
        result.extend(run[i:i + 2] for i in range(len(run) - 1))
    return result


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def _validate_vectors(vectors, count: int, dimensions: int | None = None):
    if not isinstance(vectors, list) or len(vectors) != count:
        raise ValueError('Embedding provider returned a different number of vectors')
    width = dimensions or (len(vectors[0]) if vectors else 0)
    for vector in vectors:
        if not vector or len(vector) != width:
            raise ValueError('Embedding dimensions are inconsistent')
        if any(not math.isfinite(float(value)) for value in vector):
            raise ValueError('Embedding contains nonfinite values')
        if not any(float(value) for value in vector):
            raise ValueError('Embedding must not be a zero vector')
    return [[float(value) for value in vector] for vector in vectors]


def _endpoint(url: str, allow_http: bool) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ({'https', 'http'} if allow_http else {'https'}):
        raise ProviderConfigurationError('Provider endpoint requires HTTPS (HTTP must be explicitly enabled)')
    if parsed.scheme == 'http' and parsed.hostname not in {'localhost','127.0.0.1','::1'}:
        raise ProviderConfigurationError('HTTP is restricted to explicit loopback services')
    if not parsed.netloc or parsed.username or parsed.password or parsed.fragment or parsed.query:
        raise ProviderConfigurationError('Provider endpoint must be a configured URL without credentials, query or fragment')
    return url.rstrip('/')


class HashDemoEmbedding:
    """Explicit deterministic token hashing demo. It does NOT provide semantics."""

    label = 'hash-demo-nonsemantic'

    def __init__(self, dimensions: int = 128):
        if not 16 <= dimensions <= 4096:
            raise ValueError('Demo dimensions must be between 16 and 4096')
        self.dimensions = dimensions
        self.fingerprint = _fingerprint(f'{self.label}:v1:{dimensions}')

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * self.dimensions
            for term, count in Counter(tokens(text)).items():
                digest = hashlib.sha256(term.encode('utf-8')).digest()
                index = int.from_bytes(digest[:4], 'big') % self.dimensions
                vector[index] += count * (1.0 if digest[4] & 1 else -1.0)
            if not any(vector):
                vector[0] = 1.0
            norm = math.sqrt(sum(value * value for value in vector))
            vectors.append([value / norm for value in vector])
        return vectors


class OpenAIEmbeddingProvider:
    """Real OpenAI-compatible /embeddings API, enabled only by explicit construction.

    Set revision when a provider changes weights behind an unchanged model name;
    it participates in the cache fingerprint. API keys never enter that fingerprint.
    """

    label = 'openai-compatible-embedding'

    def __init__(self, base_url: str, model: str, api_key: str, *,
                 dimensions: int | None = None, revision: str = '', timeout: float = 30,
                 batch_size: int = 32, allow_http: bool = False):
        if not model or not api_key:
            raise ProviderConfigurationError('Embedding model and API key must be explicitly configured')
        if dimensions is not None and not 1 <= dimensions <= 65536:
            raise ValueError('Invalid embedding dimensions')
        self.base_url = _endpoint(base_url, allow_http)
        self.model, self.api_key, self.dimensions = model, api_key, dimensions
        self.usage = []
        self.timeout = max(1.0, min(float(timeout), 120.0))
        self.batch_size = max(1, min(int(batch_size), 128))
        self.fingerprint = _fingerprint(f'{self.label}:v1:{self.base_url}:{model}:{revision}:{dimensions}')

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        import httpx
        output = []
        with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
            for start in range(0, len(texts), self.batch_size):
                batch = list(texts[start:start + self.batch_size])
                payload = {'model': self.model, 'input': batch}
                if self.dimensions is not None:
                    payload['dimensions'] = self.dimensions
                response = client.post(self.base_url + '/embeddings', json=payload,
                                       headers={'Authorization': 'Bearer ' + self.api_key})
                response.raise_for_status()
                payload_result = response.json()
                self.usage.append(payload_result.get('usage'))
                rows = payload_result['data']
                if sorted(row['index'] for row in rows) != list(range(len(batch))):
                    raise ValueError('Embedding response indices do not match input')
                batch_vectors = [row['embedding'] for row in sorted(rows, key=lambda row: row['index'])]
                output.extend(_validate_vectors(batch_vectors, len(batch), self.dimensions))
        return _validate_vectors(output, len(texts), self.dimensions) if texts else []


class LexicalDemoReranker:
    """Explicit lexical overlap demo; not a trained relevance/cross-encoder model."""

    label = 'lexical-demo-nonsemantic'

    def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
        query_terms = set(tokens(query))
        if not query_terms:
            return [0.0] * len(documents)
        return [len(query_terms.intersection(tokens(document))) / len(query_terms)
                for document in documents]


class HTTPReranker:
    """Real Cohere/Jina-compatible score API at an operator-configured endpoint."""

    label = 'http-reranker'

    def __init__(self, endpoint: str, model: str, api_key: str, *,
                 timeout: float = 30, allow_http: bool = False):
        if not model or not api_key:
            raise ProviderConfigurationError('Reranker model and API key must be explicitly configured')
        self.endpoint = _endpoint(endpoint, allow_http)
        self.model, self.api_key = model, api_key
        self.usage = []
        self.timeout = max(1.0, min(float(timeout), 120.0))

    def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
        import httpx
        if not documents:
            return []
        if len(documents) > 128:
            raise ValueError('At most 128 documents may be reranked')
        with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
            response = client.post(self.endpoint,
                                   json={'model': self.model, 'query': query, 'documents': list(documents),
                                         'top_n': len(documents)},
                                   headers={'Authorization': 'Bearer ' + self.api_key})
            response.raise_for_status()
            payload = response.json()
            self.usage.append(payload.get('usage') or payload.get('meta'))
        if 'scores' in payload:
            scores = payload['scores']
        else:
            rows = payload['results']
            if sorted(row['index'] for row in rows) != list(range(len(documents))):
                raise ValueError('Reranker response indices do not match input')
            scores = [row['relevance_score'] for row in sorted(rows, key=lambda row: row['index'])]
        if len(scores) != len(documents) or any(not math.isfinite(float(value)) for value in scores):
            raise ValueError('Reranker returned invalid scores')
        return [float(value) for value in scores]
