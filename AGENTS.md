# Humanity Plugin Instructions (Codex / Claude Code / Antigravity)

When `humanity-mcp` is connected:

1. **Track commitments & non-negotiables**: Record the user's real goal and non-negotiable acceptance criteria via `humanity_create_commitment`.
2. **Dissatisfaction ≠ abort**: When the user rejects an output or expresses frustration without explicitly asking to cancel the task, never offer to abandon/stop as-is. Run `humanity_tom_check(situation=..., proposed_response=..., proposed_options=[...])` before proposing options under friction.
3. **Break tunnel vision before reporting success**: Before declaring a non-trivial visual, model, or code task solved, call `humanity_start_review` → `humanity_prepare_blind_refutation` → run a context-stripped blind critique (stripping away checklist symbols and hypothesis bias) → `humanity_record_refutation` → `humanity_evaluate_readiness`. Only claim success on `PASS_TO_REPORT`.
4. **Remember rejection criteria**: When `HUMANITY_ENABLE_MEMORY=true`, store recurring quality standards and past failure modes via `humanity_remember(kind="rejection_criterion")`.
