"""Fast lifecycle hook CLI for Antigravity (`agy`) and Claude Code (`claude`).

Strict schema adherence:
- Antigravity PreInvocation -> {"injectSteps": [...], "terminationBehavior": ""} or {}
- Antigravity Stop          -> {"decision": "continue", "reason": "..."} or {}
- Claude UserPromptSubmit   -> {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "..."}} or {}
- Claude Stop               -> {"decision": "block", "reason": "..."} or {}

All handlers are fail-open (never crash or block normal chat) and debounced so they
never repeat reminders mid-turn or loop infinitely on Stop.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from humanity_core.runtime import HumanityRuntime


def _build_turn_reminder(rt: HumanityRuntime, *, text: str, conversation_id: str) -> str:
    """Ingest the user's message and return a concise reminder only when warranted."""
    cleaned = text.strip()
    if not cleaned:
        return ""

    person_id = rt.config.default_person_id
    rt.social.ingest_turn(
        speaker="human",
        text=cleaned,
        person_id=person_id,
        conversation_id=conversation_id,
    )
    state = rt.social.get_social_state(
        person_id=person_id,
        conversation_id=conversation_id,
    )

    lines: list[str] = []
    if state.interaction_phase == "dissatisfied_fix_expected":
        lines.append("[humanity-plugin] User dissatisfaction detected (no explicit abort request).")
        lines.append(
            "- Do NOT offer to stop/abandon or keep a rejected output; assume continuation toward the real goal."
        )
        lines.append(
            "- Diagnose the concrete gap honestly, and audit draft options with humanity_tom_check if asking a question."
        )
    elif state.interaction_phase == "holistic_review_demanded":
        lines.append(
            "[humanity-plugin] User flagged narrow/surface checking. Step back from local hypotheses and inspect holistically."
        )

    if state.open_commitments and (
        state.dissatisfaction_level >= 0.35 or state.tunnel_vision_flagged
    ):
        top = state.open_commitments[0]
        nn = "; ".join(top.get("non_negotiables", [])[:3])
        if nn:
            lines.append(f"- Active commitment '{top['title']}' non-negotiables: {nn}")

    if rt.memory is not None and (
        state.dissatisfaction_level >= 0.35 or state.tunnel_vision_flagged
    ):
        recalled = rt.memory.recall(
            context=cleaned,
            person_id=person_id,
            n_results=2,
            divergent=True,
        )
        strong = [
            m for m in recalled if m["relevance"] >= 0.15 or m["kind"] == "rejection_criterion"
        ]
        for m in strong[:2]:
            lines.append(f"- Recalled ({m['kind']}): {m['content']}")

    return "\n".join(lines)


def _check_stop_gate(rt: HumanityRuntime, *, conversation_id: str) -> str | None:
    """Return a continuation reason if an open review has not passed blind refutation."""
    if not rt.config.stop_hook_enforce_review:
        return None
    open_rev = rt.refutation.latest_open_review(conversation_id=conversation_id)
    if open_rev is None:
        return None
    decision = rt.refutation.evaluate_readiness(open_rev.id)
    if decision.decision == "REQUIRE_REFUTATION":
        return (
            f"[humanity-plugin] Active review '{open_rev.target_summary}' ({open_rev.id}) has not "
            f"completed blind refutation ({decision.reason}). Run humanity_prepare_blind_refutation "
            "and humanity_record_refutation before reporting success, or honestly report FAIL."
        )
    return None


def handle_agy_pre_invocation(payload: dict[str, Any], rt: HumanityRuntime) -> dict[str, Any]:
    # Fire only once at the start of a user turn (invocationNum == 0).
    if int(payload.get("invocationNum", 0)) != 0:
        return {}
    text = str(payload.get("lastUserInput") or "")
    conv_id = str(payload.get("conversationId") or "")
    reminder = _build_turn_reminder(rt, text=text, conversation_id=conv_id)
    if not reminder:
        return {}
    return {
        "injectSteps": [{"systemMessage": {"systemMessage": reminder}}],
        "terminationBehavior": "",
    }


def handle_agy_stop(payload: dict[str, Any], rt: HumanityRuntime) -> dict[str, Any]:
    if str(payload.get("terminationReason") or "") != "NO_TOOL_CALL":
        return {}
    if bool(payload.get("continuationActive", False)):
        return {}
    conv_id = str(payload.get("conversationId") or "")
    reason = _check_stop_gate(rt, conversation_id=conv_id)
    if not reason:
        return {}
    return {"decision": "continue", "reason": reason}


def handle_claude_user_prompt_submit(
    payload: dict[str, Any], rt: HumanityRuntime
) -> dict[str, Any]:
    text = str(payload.get("prompt") or payload.get("user_prompt") or "")
    conv_id = str(payload.get("session_id") or "")
    reminder = _build_turn_reminder(rt, text=text, conversation_id=conv_id)
    if not reminder:
        return {}
    return {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": reminder,
        }
    }


def handle_claude_stop(payload: dict[str, Any], rt: HumanityRuntime) -> dict[str, Any]:
    if bool(payload.get("stop_hook_active", False)):
        return {}
    conv_id = str(payload.get("session_id") or "")
    reason = _check_stop_gate(rt, conversation_id=conv_id)
    if not reason:
        return {}
    return {"decision": "block", "reason": reason}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="humanity-hook")
    parser.add_argument("harness", choices=["agy", "claude"])
    parser.add_argument(
        "event",
        choices=["pre-invocation", "stop", "user-prompt-submit"],
    )
    args = parser.parse_args(argv)

    raw = sys.stdin.read().lstrip("\ufeff").strip()
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {}

    # Fast path: bail out BEFORE importing pydantic / opening SQLite when debounced!
    if (
        args.harness == "agy"
        and args.event == "pre-invocation"
        and int(payload.get("invocationNum", 0)) != 0
    ):
        sys.stdout.write("{}")
        sys.stdout.flush()
        return 0
    if (
        args.harness == "agy"
        and args.event == "stop"
        and (
            str(payload.get("terminationReason") or "") != "NO_TOOL_CALL"
            or bool(payload.get("continuationActive", False))
        )
    ):
        sys.stdout.write("{}")
        sys.stdout.flush()
        return 0
    if (
        args.harness == "claude"
        and args.event == "stop"
        and bool(payload.get("stop_hook_active", False))
    ):
        sys.stdout.write("{}")
        sys.stdout.flush()
        return 0

    from humanity_core.config import HumanityConfig
    from humanity_core.runtime import HumanityRuntime

    rt = HumanityRuntime.create(config=HumanityConfig.from_env())
    try:
        if args.harness == "agy" and args.event == "pre-invocation":
            out = handle_agy_pre_invocation(payload, rt)
        elif args.harness == "agy" and args.event == "stop":
            out = handle_agy_stop(payload, rt)
        elif args.harness == "claude" and args.event == "user-prompt-submit":
            out = handle_claude_user_prompt_submit(payload, rt)
        elif args.harness == "claude" and args.event == "stop":
            out = handle_claude_stop(payload, rt)
        else:
            out = {}
    except Exception:
        out = {}
    finally:
        rt.close()

    sys.stdout.write(json.dumps(out, ensure_ascii=False))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
