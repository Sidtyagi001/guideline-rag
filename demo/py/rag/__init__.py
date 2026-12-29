"""Lightweight local RAG chatbot over annotation guideline documents."""

from .chatbot import ChatResponse, GuidelineChatbot, NOT_COVERED
from .ingest import IngestionError, Section, compute_file_hashes, load_guidelines, load_or_build_index, save_index
from .retriever import HybridRetriever, RetrievalResult

__all__ = [
    "ChatResponse",
    "GuidelineChatbot",
    "HybridRetriever",
    "IngestionError",
    "NOT_COVERED",
    "RetrievalResult",
    "Section",
    "compute_file_hashes",
    "load_guidelines",
    "load_or_build_index",
    "save_index",
]
