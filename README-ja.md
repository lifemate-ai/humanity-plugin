# humanity-plugin

<p align="center">
  <a href="./README.md">English</a> | <strong>日本語</strong>
</p>

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-Compatible-166c58.svg)](https://modelcontextprotocol.io/)

[`lifemate-ai/embodied-*`](https://github.com/lifemate-ai) の認知アーキテクチャから、カメラや発話などの身体・コンパニオン要素を切り離し、**「人間との共同作業・創作における社会的知性・心の理論（ToM）・視野狭窄防止（無文脈反証ゲート）・任意の連想記憶」**を軽量プラグインとしてパッケージ化したプロジェクトです。

**Antigravity / Claude Code / Codex CLI** の 3 環境にそのまま導入できます。

---

## 解決する 2 つの構造的バグ

1. **「不満を言われているのに『打ち切りますか？』と聞く」問題（行動ゲートの文脈欠落）**
   - ユーザーが成果物にダメ出しをした直後、重い再実行をためらう安全ブレーキが `{再実行する / しない}` の 2 値に潰れ、「このまま打ち切りますか？」という文脈に反する撤退選択肢を出してしまう事故を防ぎます。
   - 明確な中止指示と「修正を求める不満」を区別し、未完了コミットメント（`open_loops`）を保持したままドラフト応答・選択肢を監査します（過剰謝罪・迎合も同時に検知）。
2. **「1 点直したことに満足して全体が別人・別物になっているのを見落とす」問題（仮説による視野狭窄）**
   - `latent-loop-mcp` の停止制御と `recursive-context-mcp` の無文脈パケット設計を組み合わせ、**「自己申告の `self_audit` や `contradictions=[]` だけでは `PASS_TO_REPORT` を出さない」反証ゲート**を提供します。
   - 仮説や作業時間をすべて剥がした **無文脈の反証パケット**（`humanity_prepare_blind_refutation` ＋ `blind-critic` サブエージェント）で直交する評価軸（記号を剥がした顔造形・頭身・画風・リグレッション等）を必ず 1 回攻撃してからでないと完了報告できません。

---

## アーキテクチャ

```mermaid
flowchart LR
    U[ユーザー発話] --> H[ライフサイクルフック / PreInvocation]
    H --> S[社会性ストア\n不満検知・コミットメント・境界]
    S --> T[心の理論 監査器\nhumanity_tom_check]
    M[(任意の連想記憶\nGlobal Workspace ＋ 発散想起)] --> T
    W[作業・修正結果] --> R[反証ゲート\nhumanity_start_review]
    R --> B[無文脈ブラインド批評\n仮説・サンクコスト遮断]
    B --> E{報告可否判定}
    E -- "REQUIRE_REFUTATION / HOLD_AND_FIX" --> W
    E -- "ESCALATE_WITH_PLAN" --> T
    E -- "PASS_TO_REPORT" --> T
    T --> Out[検証済み応答]
```

| パッケージ | モジュール | 役割 | 任意切替 |
|---|---|---|---|
| `packages/humanity-core` (`humanity_core`) | `social.py`, `tom.py`, `refutation.py`, `storage.py`, `runtime.py`, `config.py` | 日英対応の共同作業シグナル検知、未完了コミットメント、心の理論（ToM）応答監査、無文脈反証ゲート、共有 SQLite WAL ストレージ | コア（必須） |
| `packages/humanity-memory` (`humanity_memory`) | `store.py` | 重い ML モデル不要の純 Python＋SQLite 連想記憶（Global Workspace 競合＋発散想起で過去の NG 基準や好みを想起） | 任意（`HUMANITY_ENABLE_MEMORY=true\|false`） |
| `packages/humanity-mcp` (`humanity_mcp`) | `server.py` | 全ツールを公開する MCP サーバー（`humanity-mcp`） | MCP アダプタ |
| `packages/humanity-hooks` (`humanity_hooks`) | `cli.py` | Antigravity（`PreInvocation`, `Stop`）および Claude Code（`UserPromptSubmit`, `Stop`）向け軽量フック CLI（`humanity-hook`） | ハーネス連携 |

---

## クイックインストール

[uv](https://docs.astral.sh/uv/) と Python 3.11 以上が必要です。

### Antigravity

`agy` CLI から GitHub リポジトリを直接 1 コマンドで導入できます：

```bash
agy plugin install https://github.com/lifemate-ai/humanity-plugin
```

ローカルチェックアウトからの導入は `agy plugin install .`（Windows でメモリ無効化オプションを使いたい場合は `.\scripts\install-antigravity.ps1 -DisableMemory`）も利用できます。

同梱ファイル：`plugin.json`, `mcp_config.json`, `hooks.json`, `rules/AGENTS.md`, `skills/humanity-review/SKILL.md`, `agents/blind-critic.md`

### Claude Code

GitHub から 1 コマンドで直接導入できます：

```bash
claude plugin install humanity --marketplace lifemate-ai/humanity-plugin
```

対話セッション内のスラッシュコマンドからも導入できます：

```text
/plugin install humanity --marketplace lifemate-ai/humanity-plugin
```

同梱ファイル：`.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json`, `.mcp.json`, `adapters/claude-code/hooks.json`, `skills/`, `agents/blind-critic.md`

### Codex CLI

Codex プラグインマーケットプレイス経由で GitHub から直接導入できます：

```bash
codex plugin marketplace add lifemate-ai/humanity-plugin
codex plugin add humanity@lifemate-ai
```

MCP サーバーのみを単体登録する場合：

```bash
codex mcp add humanity -- uv run --directory /path/to/humanity-plugin --frozen --package humanity-mcp humanity-mcp
```

同梱ファイル：`.agents/plugins/marketplace.json`, `.codex-plugin/plugin.json`, `adapters/codex/mcp.json`, `skills/`, [`AGENTS.md`](./AGENTS.md)（手動設定例は [`adapters/codex/config.toml`](./adapters/codex/config.toml)）

### ローカル開発

このリポジトリは **仮想 `uv` workspace**（`packages/*`）として構成されています：

```bash
git clone https://github.com/lifemate-ai/humanity-plugin.git
cd humanity-plugin
uv sync --all-packages
uv run pytest -v
uv run ruff check .

# 各ワークスペースパッケージの個別実行
uv run --package humanity-mcp humanity-mcp
uv run --package humanity-hooks humanity-hook agy pre-invocation
```

---

## 提供する MCP ツール（`humanity-mcp`）

| カテゴリ | ツール |
|---|---|
| **社会性・コミットメント** | `humanity_ingest_turn`, `humanity_get_social_state`, `humanity_upsert_person`, `humanity_create_commitment`, `humanity_complete_commitment`, `humanity_list_open_loops` |
| **心の理論（ToM）** | `humanity_tom_check` |
| **無文脈反証ゲート** | `humanity_start_review`, `humanity_prepare_blind_refutation`, `humanity_record_refutation`, `humanity_evaluate_readiness` |
| **任意の連想記憶**（`HUMANITY_ENABLE_MEMORY=true` 時） | `humanity_remember`, `humanity_recall`, `humanity_recall_divergent` |

---

## 環境変数

| 変数 | デフォルト | 説明 |
|---|---|---|
| `HUMANITY_ENABLE_MEMORY` | `true` | 連想記憶ツールの ON/OFF（`true` / `false`） |
| `HUMANITY_DB_PATH` | `$PLUGIN_DATA/humanity.db` または `~/.humanity-plugin/humanity.db` | 共有 SQLite WAL データベースのパス |
| `HUMANITY_DEFAULT_PERSON` | `user` | デフォルトの共同作業者 ID |
| `HUMANITY_OVERTHINKING_PATIENCE` | `2` | 高重要度の矛盾が連続停滞したときに `ESCALATE_WITH_PLAN` へ切り替える回数 |
| `HUMANITY_STOP_ENFORCE_REVIEW` | `true` | 未反証レビューが残っているとき Stop フックで 1 回だけ引き止めるか |

## 関連プロジェクト

[`lifemate-ai`](https://github.com/lifemate-ai) エコシステムの一部として [`embodied-claude`](https://github.com/lifemate-ai/embodied-claude)・[`embodied-codex`](https://github.com/lifemate-ai/embodied-codex)・[`embodied-agy`](https://github.com/lifemate-ai/embodied-agy) の知見から切り出しています。

## ライセンス

[MIT](./LICENSE)
