"""Traceable local research retrieval. Nothing contacts a model by default."""
from .retrieval import ResearchIndex, StaleSnapshotError
from .providers import (
    HashDemoEmbedding, HTTPReranker, LexicalDemoReranker,
    OpenAIEmbeddingProvider, ProviderConfigurationError,
)

__all__ = ['ResearchIndex', 'StaleSnapshotError', 'HashDemoEmbedding',
           'HTTPReranker', 'LexicalDemoReranker', 'OpenAIEmbeddingProvider',
           'ProviderConfigurationError']
