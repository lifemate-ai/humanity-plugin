"""humanity-hooks: Fast lifecycle hook CLI package for Antigravity and Claude Code."""

from .cli import (
    handle_agy_pre_invocation,
    handle_agy_stop,
    handle_claude_stop,
    handle_claude_user_prompt_submit,
    main,
)

__all__ = [
    "__version__",
    "handle_agy_pre_invocation",
    "handle_agy_stop",
    "handle_claude_stop",
    "handle_claude_user_prompt_submit",
    "main",
]
__version__ = "0.1.0"
