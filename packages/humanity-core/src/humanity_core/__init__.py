"""humanity-core: Social intelligence, Theory of Mind, and anti-tunnel-vision scaffolding."""

from .config import HumanityConfig, default_db_path
from .refutation import (
    DEFAULT_ORTHOGONAL_AXES,
    ReadinessDecision,
    RefutationEngine,
    RefutationFinding,
    ReviewState,
)
from .runtime import HumanityRuntime
from .social import Commitment, PersonModel, SocialState, SocialStore, analyze_utterance_signals
from .storage import HumanityDB
from .tom import AntiPatternFlag, MemoryReader, TheoryOfMindEngine, ToMResult, audit_proposed_output

__all__ = [
    "__version__",
    "AntiPatternFlag",
    "Commitment",
    "DEFAULT_ORTHOGONAL_AXES",
    "HumanityConfig",
    "HumanityDB",
    "HumanityRuntime",
    "MemoryReader",
    "PersonModel",
    "ReadinessDecision",
    "RefutationEngine",
    "RefutationFinding",
    "ReviewState",
    "SocialState",
    "SocialStore",
    "TheoryOfMindEngine",
    "ToMResult",
    "analyze_utterance_signals",
    "audit_proposed_output",
    "default_db_path",
]
__version__ = "0.1.0"
