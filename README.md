# humanity-plugin

<p align="center">
  <strong>English</strong> | <a href="./README-ja.md">日本語</a>
</p>

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-Compatible-166c58.svg)](https://modelcontextprotocol.io/)

**Social intelligence, Theory of Mind, anti-tunnel-vision blind refutation gates, and optional associative memory** — extracted from the [`lifemate-ai/embodied-*`](https://github.com/lifemate-ai) cognitive stack as a lightweight, zero-hardware plugin for **Antigravity**, **Claude Code**, and **Codex CLI**.

---

## Why This Exists

Coding and creative AI agents routinely fall into two structural failure modes during iterative collaboration:

1. **Pragmatic / Action-Gate Tone-Deafness**
   When a user rejects an output (*"this looks wrong"*, *"the face is a different character"*), agentic safety/cost gates collapse into a binary `{run_again / do_not_run}` branch and absurdly ask *"Should we stop here and keep this broken result?"* instead of treating dissatisfaction as continuation toward the real goal.
2. **Hypothesis Tunnel Vision (Checklist Grading)**
   After fixing one local bug (e.g. removing an eye artifact or making one unit test pass), the agent's context window is flooded with its own hypothesis and sunk effort. It grades its own homework on superficial symbols and misses holistic regressions.

`humanity-plugin` addresses both structurally with deterministic state machines, Theory-of-Mind response auditing, and context-stripped blind refutation gates — **zero sycophancy, zero heavy ML downloads, fast SQLite WAL state**.

---

## Architecture

```mermaid
flowchart LR
    U[User Turn] --> H[Lifecycle Hook / PreInvocation]
    H --> S[Sociality Store\ndissatisfaction · commitments · boundaries]
    S --> T[Theory of Mind Auditor\nhumanity_tom_check]
    M[(Optional Associative Memory\nGlobal Workspace + Divergent Recall)] --> T
    W[Work / Fix Output] --> R[Refutation Gate\nhumanity_start_review]
    R --> B[Context-Stripped Blind Critic\nno hypothesis · no sunk cost]
    B --> E{Readiness Gate}
    E -- "REQUIRE_REFUTATION / HOLD_AND_FIX" --> W
    E -- "ESCALATE_WITH_PLAN" --> T
    E -- "PASS_TO_REPORT" --> T
    T --> Out[Verified Response]
```

| Package | Modules | Responsibility | Optional? |
|---|---|---|---|
| `packages/humanity-core` (`humanity_core`) | `social.py`, `tom.py`, `refutation.py`, `storage.py`, `runtime.py`, `config.py` | Bilingual (EN/JA) collaborative pragmatics, open commitments, Theory of Mind response/option auditor, blind refutation gate, shared SQLite WAL storage | Core |
| `packages/humanity-memory` (`humanity_memory`) | `store.py` | Pure-Python SQLite associative memory with Global Workspace competition (`relevance + novelty + prediction_error + salience - redundancy`) and divergent recall for past rejection criteria | Optional (`HUMANITY_ENABLE_MEMORY=true\|false`) |
| `packages/humanity-mcp` (`humanity_mcp`) | `server.py` | MCP server (`humanity-mcp`) exposing all social, ToM, refutation, and optional memory tools | MCP adapter |
| `packages/humanity-hooks` (`humanity_hooks`) | `cli.py` | Fast fail-open lifecycle hook CLI (`humanity-hook`) for Antigravity (`PreInvocation`, `Stop`) and Claude Code (`UserPromptSubmit`, `Stop`) | Harness adapter |

---

## Quick Install

Requires [uv](https://docs.astral.sh/uv/) and Python 3.11+.

### Antigravity

Install directly from GitHub via the `agy` CLI:

```bash
agy plugin install https://github.com/lifemate-ai/humanity-plugin
```

Or install from a local clone (`agy plugin install .`, or `.\scripts\install-antigravity.ps1` / `.\scripts\install-antigravity.ps1 -DisableMemory` on Windows).

Bundled native assets: `plugin.json`, `mcp_config.json`, `hooks.json`, `rules/AGENTS.md`, `skills/humanity-review/SKILL.md`, and `agents/blind-critic.md`.

### Claude Code

Install directly from GitHub in one command:

```bash
claude plugin install humanity --marketplace lifemate-ai/humanity-plugin
```

Or inside an interactive Claude Code session:

```text
/plugin install humanity --marketplace lifemate-ai/humanity-plugin
```

Bundled assets: `.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json`, `.mcp.json`, `adapters/claude-code/hooks.json`, `skills/`, and `agents/blind-critic.md`.

### Codex CLI

Install directly from GitHub via the Codex plugin marketplace:

```bash
codex plugin marketplace add lifemate-ai/humanity-plugin
codex plugin add humanity@lifemate-ai
```

Or register the MCP server alone without the plugin bundle:

```bash
codex mcp add humanity -- uv run --directory /path/to/humanity-plugin --frozen --package humanity-mcp humanity-mcp
```

Bundled assets: `.agents/plugins/marketplace.json`, `.codex-plugin/plugin.json`, `adapters/codex/mcp.json`, `skills/`, and [`AGENTS.md`](./AGENTS.md) (see also [`adapters/codex/config.toml`](./adapters/codex/config.toml)).

### Local Development

This repository is structured as a **virtual `uv` workspace** (`packages/*`):

```bash
git clone https://github.com/lifemate-ai/humanity-plugin.git
cd humanity-plugin
uv sync --all-packages
uv run pytest -v
uv run ruff check .

# Run individual workspace packages
uv run --package humanity-mcp humanity-mcp
uv run --package humanity-hooks humanity-hook agy pre-invocation
```

---

## Exposed MCP Tools (`humanity-mcp`)

| Category | Tools |
|---|---|
| **Social & Commitments** | `humanity_ingest_turn`, `humanity_get_social_state`, `humanity_upsert_person`, `humanity_create_commitment`, `humanity_complete_commitment`, `humanity_list_open_loops` |
| **Theory of Mind** | `humanity_tom_check` |
| **Blind Refutation Gate** | `humanity_start_review`, `humanity_prepare_blind_refutation`, `humanity_record_refutation`, `humanity_evaluate_readiness` |
| **Optional Memory** (`HUMANITY_ENABLE_MEMORY=true`) | `humanity_remember`, `humanity_recall`, `humanity_recall_divergent` |

---

## Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `HUMANITY_ENABLE_MEMORY` | `true` | Toggle optional associative memory tools (`true` / `false`) |
| `HUMANITY_DB_PATH` | `$PLUGIN_DATA/humanity.db` or `~/.humanity-plugin/humanity.db` | Shared SQLite WAL database path |
| `HUMANITY_DEFAULT_PERSON` | `user` | Default collaborator ID |
| `HUMANITY_OVERTHINKING_PATIENCE` | `2` | Consecutive stalled refutation passes before `ESCALATE_WITH_PLAN` |
| `HUMANITY_STOP_ENFORCE_REVIEW` | `true` | Whether Stop hook reminds the agent to finish an open unrefuted review |

## Related Projects

Part of the [`lifemate-ai`](https://github.com/lifemate-ai) ecosystem alongside [`embodied-claude`](https://github.com/lifemate-ai/embodied-claude), [`embodied-codex`](https://github.com/lifemate-ai/embodied-codex), and [`embodied-agy`](https://github.com/lifemate-ai/embodied-agy).

## License

[MIT](./LICENSE)
