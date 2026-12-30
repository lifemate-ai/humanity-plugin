"""humanity-memory: Optional pure-Python SQLite associative memory for humanity-plugin."""

from .store import MEMORY_SCHEMA_SQL, MemoryStore, extract_terms

__all__ = [
    "__version__",
    "MEMORY_SCHEMA_SQL",
    "MemoryStore",
    "extract_terms",
]
__version__ = "0.1.0"
