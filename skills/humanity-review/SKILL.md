---
name: humanity-review
description: >-
  Run a structured Theory-of-Mind response audit and context-stripped blind
  refutation review before claiming a deliverable, visual output, LoRA, or
  complex code change succeeded, or whenever the user expresses dissatisfaction.
---

# Humanity Review Workflow (ToM + Blind Refutation)

Use this workflow to break confirmation bias and prevent tone-deaf responses.

## When to Trigger

1. **Before reporting success** on any non-trivial visual/creative output (LoRA training, image generation, UI design) or multi-file engineering task.
2. **Immediately when the user is dissatisfied** or points out a holistic flaw ("it feels different", "you only checked surface details", "still broken").
3. **At the start of a multi-step goal** to lock in the user's non-negotiable quality criteria.

## Procedure

### Step 1: Lock Commitments & Criteria
- Call `humanity_create_commitment` with the real end-to-end goal and explicit `non_negotiables` (e.g., for character work: face geometry, eye size/vertical placement, upper lash weight, chin/cheek shape, head-to-body ratio, art style — never just surface colors or accessories).
- If the user just rejected an output, also store the concrete rejection reason via `humanity_remember(kind="rejection_criterion")` (when memory is enabled).

### Step 2: Start a Tracked Review
- Call `humanity_start_review(target_summary=..., claimed_fixes=[...], required_axes=[...])`.
- Always include axes **orthogonal** to what you tried to fix. Example: if you tried to fix `eye_color_burn`, add `facial_geometry_identity`, `eye_size_and_placement`, `head_to_body_proportion`, and `art_style_consistency`.

### Step 3: Execute a Context-Stripped Blind Refutation
- Call `humanity_prepare_blind_refutation(review_id=..., reference_artifacts=[...], candidate_artifacts=[...], non_negotiables=[...])`.
- Pass the returned `blind_critic_prompt` **verbatim** to the `blind-critic` subagent (or a clean external metric script) **without** adding your prior hypothesis, training duration, or claims of improvement.
- For visual/character verification: explicitly strip away surface tags (hair color, clips, ribbons, outfit) and inspect core geometry against ground-truth references side-by-side.

### Step 4: Record Refutation & Gate Readiness
- Call `humanity_record_refutation(review_id=..., findings=[...])` with `source="blind_refutation"` (or `"metric_tool"`).
- Call `humanity_evaluate_readiness(review_id=..., close_on_pass=True)`:
  - `PASS_TO_REPORT`: Report concisely with concrete evidence and any medium caveats.
  - `HOLD_AND_FIX`: Do **not** claim success. Fix the high-severity contradiction(s) first.
  - `ESCALATE_WITH_PLAN`: Be 100% honest that the artifact failed, show the measured root cause, and present the concrete next fix plan.

### Step 5: Audit Draft Response Under Friction
- Whenever dissatisfaction or friction is active, call `humanity_tom_check(situation=..., proposed_response=..., proposed_options=[...])` before replying.
- If `response_ok` is `false`, remove every flagged anti-pattern (`premature_abandonment_option`, `premature_victory_claim`, `sycophantic_groveling`) before sending.
