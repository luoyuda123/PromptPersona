# Changelog

Semantic versioning: major = behaviour change, minor = new features, patch = fixes only.

## 1.3.1 (2026-12-06)

### Fixed

- Adding, deleting or pinning a memory now invalidates the cached prompt, so "copy prompt" can no longer hand you a version without the latest entries

## 1.3.0 (2026-12-06)

### Added

- **Long-term memory** — a new `memory.json` next to the persona. Each entry is one short fact or preference (`我在广州做前端`, `回答先给结论`), with an optional tag and a pin flag:
  - the prompt gains a `【长期记忆】` section; pinned entries come first, the newest 40 are injected, older ones are summarised as one line
  - the GUI has a memory editor in the footer: add, delete, pin/unpin, double-click to toggle
  - memories travel inside `.personapack` files, so a pack is now a complete backup of persona + note + memory
- **Profile coverage** — the questionnaire header now shows `完整度 8/12`, and the prompt records which dimensions are still empty. When something is missing the assistant is told to confirm instead of inventing an answer (rule 6)
- **`memory` and `status` CLI commands** — `memory add/list/rm/import`, plus `status` printing coverage, missing dimensions, memory count, mounted models and the active add-on

### Changed

- `.personapack` schema is now `2`; packs without a `memories` key (schema 1) still import cleanly
- `persona.json` schema version is now `1.3`
- 28 new unit tests (83 total)

## 1.2.0 (2026-12-02)

### Added

- **Headless CLI** — `python -m app.cli` with four commands, no Tkinter window required:
  - `prompt` builds the system prompt from `persona.json`, from the questionnaire answers in `config.json`, or from a `.personapack`; `--addon`, `--note`, `--no-note`, `--out` control the result
  - `pack` exports the current answers to a `.personapack` from a script or CI job
  - `diff` compares two packs and prints added / removed / changed dimensions by their Chinese labels
  - `history` summarizes `history.jsonl`: runs, success rate, average latency, total tokens
- **Markdown export** — `--format md` wraps the prompt with a per-client usage header (`--client chatgpt|claude|ollama|generic`), so the same file can be dropped into a repo or a chat client
- 13 new unit tests for the CLI, pack diffing, history aggregation and Markdown export (55 total)

### Changed

- `persona.json` schema version is now `1.2`

## 1.1.0 (2026-12-01)

### Added

- **Run metering** — every model call now returns wall-clock latency and token usage, shown in the result window (`== name (model) · 1.8s · 512 tok`) and summed into one line in the status bar
- **Local run history** — each generation appends a record to `history.jsonl` (timestamp, strategy, add-on, per-model latency and tokens), capped at the last 200 runs and never uploaded
- **Portable persona packs** — export answers, private note and the generated prompt into one `.personapack` file, import it back on any machine; model credentials are never included in the pack
- **Task add-ons** — a compact behaviour block appended to the system prompt for coding, writing, analysis or teaching; `general` leaves the prompt unchanged
- Twelve new unit tests for token parsing, pack round-trip, history capping and add-on blocks (42 total)

### Repository and release engineering

- Static landing page under `docs/` (GitHub Pages), plus Open Graph / Twitter card metadata
- `build-exe.yml` publishes a GitHub Release on `v*` tags and writes `SHA256SUMS.txt`
- `SECURITY.md`, `CONTRIBUTING.md`, issue forms, a PR template and monthly Dependabot updates for GitHub Actions
- `pyproject.toml` (ruff, import sorting) and a lint job in CI
- Repository metadata: 18 topics, English description, Discussions enabled

## 1.0.0 (2026-11-25)

First usable release.

- 12-dimension questionnaire → persona with stable Chinese dimension labels (`persona.json`), plus a paste-ready Chinese system prompt (`persona_system.txt`)
- Ten interface languages: Simplified/Traditional Chinese, English, Japanese, Korean, French, Russian, Spanish, German, Arabic (RTL with mirrored panels and alignment)
- Language-aware catalog: built-in model suggestions are filtered by the current UI language, manual entries are unrestricted
- Model mounting: auto-discovery, manual add, reorder, enable/disable, connection test, clear
- Three execution strategies: poll (persisted cursor), parallel comparison (up to 8 workers), primary only
- OpenAI-compatible access (`POST {base_url}/chat/completions`), including local Ollama
- Fully local persistence: atomic JSON/TXT writes for config, persona and private note; nothing is reported anywhere
- 30 unit tests, including a local stub server covering HTTP success, HTTP error and non-JSON bodies
- GitHub Actions: Python 3.9 / 3.12 / 3.13 plus Windows; a `v*` tag builds a single-file exe automatically
- `v1.0.0` ships a signed-by-CI Windows exe on the Releases page (SHA-256 in README)
