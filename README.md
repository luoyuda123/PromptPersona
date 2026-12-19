# PromptPersona — Local AI Persona & System-Prompt Builder

[![CI](https://github.com/luoyuda123/PromptPersona/actions/workflows/ci.yml/badge.svg)](https://github.com/luoyuda123/PromptPersona/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/luoyuda123/PromptPersona?sort=semver)](https://github.com/luoyuda123/PromptPersona/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)](pyproject.toml)
[![Stars](https://img.shields.io/github/stars/luoyuda123/PromptPersona?style=social)](https://github.com/luoyuda123/PromptPersona/stargazers)

**Website:** https://luoyuda123.github.io/PromptPersona/

**Stop re-explaining yourself to every AI tool.** Answer 12 questions once, get a reusable persona file and a system prompt you can paste anywhere — in 10 languages, fully offline, with zero third-party dependencies.

> Pure Python standard library + Tkinter. No account, no cloud sync, no telemetry. Your answers and API keys never leave your machine.

**One session gives you three files:** `persona_system.txt` to paste into any chat, `persona.json` with stable `dim1…dim12` keys for scripts and diffing, and `config.json` holding your models and answers (git-ignored, never uploaded). Export them together as a single `.personapack` whenever you move machines.

**Jump to:** [Download](#download) · [Why](#why-people-use-it) · [Who it's for](#who-its-for) · [How it compares](#how-it-compares) · [Screenshots](#screenshots) · [Quick start](#quick-start) · [Languages](#interface-languages) · [Models](#connect-a-model) · [Strategies](#execution-strategies) · [Add-ons](#task-add-ons) · [Packs](#persona-packs--run-history) · [Budget](#prompt-budget--client-export) · [CLI](#command-line) · [Output files](#generated-files) · [Privacy](#privacy--security) · [FAQ](#faq)

## Download

**[⬇ PromptPersona.exe (Windows, single file, no Python needed)](https://github.com/luoyuda123/PromptPersona/releases/latest)** — built by GitHub Actions on every `v*` tag. Latest is **v1.4.0**.

- Windows 10/11, 13 MB, unsigned. SmartScreen may warn on first run: *More info → Run anyway*.
- Every release publishes `SHA256SUMS.txt` covering both assets — verify with `Get-FileHash PromptPersona.exe -Algorithm SHA256` before running.
- **Portable zip instead?** Each release also ships `PromptPersona-<version>-windows-portable.zip` — same exe plus `LICENSE` and `README.md`, unpack anywhere and run (no installer, no registry writes).
- Prefer running from source? See [Quick start](#quick-start) — it needs nothing but Python.

> If it saves you prompt-writing time, a ⭐ on the repo is the only way a small project like this gets found.

## Why people use it

- **Write once, reuse everywhere** — questionnaire → `persona.json` (stable `dim1…dim12` keys with readable Chinese labels) → `persona_system.txt` ready for any client that accepts a System Prompt
- **Ten UI languages** — Simplified/Traditional Chinese, English, Japanese, Korean, French, Russian, Spanish, German, and Arabic with a real RTL layout (mirrored panels, reversed table columns)
- **Bring your own models** — auto-discovery from a built-in OpenAI-compatible catalog, or add any endpoint manually; reorder, enable/disable, test the connection
- **Three execution strategies** — poll (round-robin with a persisted cursor), parallel comparison (up to 8 concurrent calls), or single-model primary
- **Measured runs** — each answer reports latency and tokens (`1.8s · 512 tok`), and every generation is appended to a local `history.jsonl` so you can compare providers with numbers
- **Portable persona packs** — one `.personapack` file carries your answers, note, long-term memory and prompt to another machine; API keys are never inside
- **Long-term memory** — keep adding facts and preferences after the questionnaire is done; pinned entries lead the prompt, everything else is capped so it never balloons
- **Prompt budget for ChatGPT's 1,500-character limit** — the result window counts characters as you look at the prompt, warns when it is over the ChatGPT Free / Go custom-instruction limit, and can compact it in one click (or export it split into the two custom-instruction boxes)
- **Coverage you can see** — `完整度 8/12` shows what is still empty, and the assistant is told to ask instead of guessing
- **Task add-ons** — coding, writing, analysis or teaching behaviour blocks appended to the prompt without rewriting it
- **Private by design** — a separate `secret_note.json` for things you never want repeated, with an optional injection switch
- **Zero dependencies** — nothing to `pip install` to run it; the standard library `urllib` talks to the models

## Who it's for

- **People using several AI tools** — one persona file, pasted into ChatGPT, Claude, a coding agent or a local model, so every tool starts from the same picture of you.
- **Anyone who keeps retyping "my background is…"** — the 12 dimensions cover identity, goals, constraints, tone, taboos and output requirements; empty answers are simply skipped.
- **Privacy-minded users** — everything stays in local JSON/TXT; only the model call you trigger touches the network.

## How it compares

| | PromptPersona | Copy-pasting a prompt | Cloud persona service |
| --- | --- | --- | --- |
| Where your data lives | local files you can read and edit | wherever you paste it | vendor servers |
| Reusable artifact | `persona.json` + `persona_system.txt` | scattered text | locked in an account |
| Model freedom | any OpenAI-compatible endpoint | any | only the vendor's models |
| UI languages | 10, including Arabic RTL | n/a | varies |
| Dependencies | none (stdlib + Tkinter) | none | account, subscription, network |
| Cost | free, MIT | free | usually metered |

### Alternatives, and when they fit better

Being honest about the neighbours saves you a download:

- **Fabric** (`danielmiessler/fabric`) — a terminal-first library of curated prompt patterns. Great if you already live in a shell and want other people's patterns; it does not interview you, so the persona is not yours.
- **PromptPerfect / prompt optimisers** — cloud services that rewrite one prompt at a time. Strong at micro-optimisation, but each prompt goes to their servers and nothing accumulates into a reusable profile.
- **LangGPT-style templates** — Markdown templates you fill in by hand. Full control, zero tooling; the downside is that hand-filled sections drift and you re-edit them for every tool.
- **Persona/system-prompt fields inside a chat UI** (Open WebUI, LibreChat, ChatGPT custom instructions) — convenient, but the prompt is trapped in that product and does not follow you to the next one.
- **A hand-kept system prompt in a gist** — free and versionable, which is exactly what `persona_system.txt` in a git repo also gives you; this tool only removes the writing work.

Where PromptPersona wins is narrow: you want a **structured, repeatable interview**, a **machine-readable output**, and the **same file working across vendors**. If you only use one chat app forever, its built-in instruction box is enough.

## Screenshots

Simplified Chinese — 12-dimension questionnaire on the left, model mounting on the right.

![PromptPersona main window](docs/screenshots/main-zh.png)

Arabic (RTL) — panels mirrored, alignment and table columns flipped.

![PromptPersona Arabic RTL layout](docs/screenshots/main-ar.png)

## Quick start

> No Python on your machine? Use the release exe above. The steps below run it from source.

1. Install **Python 3.9+** (on Windows, tick *Add python.exe to PATH*; Tkinter ships with the official installer).
2. Windows: double-click `启动.bat`. Or from a terminal:

   ```bash
   py main.py        # Windows launcher
   python3 main.py   # macOS / Linux
   ```

3. On first launch pick your interface language — it is saved to `config.json` and reused next time.
4. Fill in as many dimensions as you like (empty ones are dropped), mount a model on the right, then click **Generate persona**.
5. The result window has two tabs: the **system prompt** (one-click copy) and **model outputs** (how each model responds to that prompt).

Want a single-file exe? Double-click `打包exe.bat` → `dist\PromptPersona.exe`.

## Interface languages

| Code | Language | Notes |
| --- | --- | --- |
| `zh` | 简体中文 | default |
| `zh-tw` | 繁體中文 | |
| `en` | English | |
| `ja` | 日本語 | |
| `ko` | 한국어 | |
| `fr` | Français | |
| `ru` | Русский | |
| `es` | Español | |
| `de` | Deutsch | |
| `ar` | العربية | right-to-left, mirrored layout |

Every string and all 12 questions are translated by hand. A test enforces that **all ten locales share exactly the same key set and none is empty** — a missing translation fails CI.

## Connect a model

Both paths speak the OpenAI-compatible protocol (`POST {base_url}/chat/completions`):

- **Auto-discovery** — an 8-entry built-in catalog (GPT-4o, DeepSeek, Qwen, Kimi, Gemini, OpenRouter, Groq, local Ollama), filtered by the current UI language
- **Manual entry** — name / base URL / API key / model ID / local path; the base URL must start with `http(s)://`

Local model example:

```
Base URL : http://127.0.0.1:11434/v1
Model ID : qwen2.5:7b
API key  : leave empty
```

## Execution strategies

| Strategy | Behaviour | Good for |
| --- | --- | --- |
| Poll | Ask the next enabled model each run; the cursor is saved | Spreading quota / cost |
| Parallel | Ask all enabled models at once (max 8 workers), compare side by side | Picking a model, comparing style |
| Primary | Only the first enabled model | You already picked a favourite |

All requests run on background threads — the UI never freezes, and failures surface as text instead of tracebacks.

Each result carries its own numbers, so parallel mode doubles as a benchmark:

```
== DeepSeek Chat (deepseek-chat)  ·  1.8s  ·  512 tok
== Qwen-Plus (qwen-plus)  ·  3.4s  ·  498 tok
```

## Task add-ons

The same persona can behave differently for different jobs. Pick an add-on in the footer — it appends one short block to the prompt and is saved with your config:

| Add-on | What it changes |
| --- | --- |
| General | Nothing — the plain persona prompt |
| Coding | Runnable minimal implementation first, explicit assumptions, no silent exception swallowing |
| Writing | Audience first, preserve the author's voice, say what you changed and why |
| Analysis | Conclusion → evidence chain, label every number's scope and source, list counter-examples |
| Teaching | One concept at a time, concrete examples, three self-test questions at the end |

## Persona packs & run history

- **Export / import** a `.personapack` file from the footer. It contains the 12 answers, the optional private note, the generated prompt and a schema version — never your models or API keys. Importing replaces the current answers, so a pack doubles as a backup.
- **`history.jsonl`** gets one line per generation: timestamp, strategy, add-on, per-model latency, tokens and success flag. Capped at 200 records, local only, safe to delete.

## Long-term memory

The 12 questions describe who you are; memory records what changes week to week — a new project, a standing preference, something the assistant must never do. Entries live in `memory.json`:

- add them from the footer (**长期记忆**) or the CLI; tag them (identity / preference / project / taboo) and pin the ones that must always win
- up to 40 entries reach the prompt with pinned ones first; older ones are summarised as a single line, so the prompt cannot grow without bound (the file itself is capped at 200)
- duplicates are ignored, and memories are exported inside `.personapack` together with the answers and the note

## Profile coverage

The questionnaire header shows `完整度 8/12`. The prompt records which dimensions are still empty and tells the model to confirm instead of guessing. `python -m app.cli status` prints the same picture in a terminal.

## Prompt budget & client export

ChatGPT's custom instructions accept a limited number of characters — **1,500 on Free / Go, 5,000 on Plus and above** — and a full profile with memories, note and an add-on easily passes 1,500. PromptPersona measures this for you:

- the prompt tab in the result window shows `提示词 1,234 字符 · ChatGPT 免费版上限 1500 字符` under the text; when it is over, the line turns into `超出 ChatGPT 免费版上限 234 字符` and a **精简到 1500 字符** button appears
- compacting follows a fixed, predictable order and reports what it did: drop empty-dimension hints → keep pinned memories only → drop the task add-on → drop the private note → drop the opening line. Answers are never truncated
- `python -m app.cli prompt --format chatgpt` splits the same prompt into the two custom-instruction fields (*What would you like ChatGPT to know about you?* — profile, memory, note; *How would you like ChatGPT to respond?* — response rules, add-on) with each box's character count and the combined total against the budget
- `python -m app.cli check` prints where the characters go and warns about duplicate answers, answers over 120 characters, memories cut by the 40-entry prompt limit, and an over-budget prompt

```bash
python -m app.cli prompt --format chatgpt --fit --out chatgpt.md   # 两栏 + 自动精简
python -m app.cli check --client chatgpt                           # 字数体检，超限退出码 3
python -m app.cli check --client chatgpt-plus --json               # Plus 及以上按 5,000 字符算
```

## Command line

The GUI is optional. `app/cli.py` uses the same storage and prompt builder, so a script can produce the same artifacts without opening a window:

```bash
# system prompt from the questionnaire answers in config.json
python -m app.cli prompt --addon coding --out prompt.txt

# Markdown with a paste-instructions header for a specific client
python -m app.cli prompt --format md --client claude --out prompt.md

# ChatGPT custom instructions: two boxes, compacted to fit the 1,500-character limit
python -m app.cli prompt --format chatgpt --fit --out chatgpt.md

# where do the characters go? warns and exits 3 when over budget
python -m app.cli check --client chatgpt
python -m app.cli check --client chatgpt-plus --json

# export the current answers, then compare two packs
python -m app.cli pack --out me.personapack
python -m app.cli diff before.personapack after.personapack

# what did my runs cost?
python -m app.cli history --limit 50

# long-term memory: add, inspect, import from a pack
python -m app.cli memory add "我在广州做前端" --tag 身份 --pin
python -m app.cli memory list
python -m app.cli memory import --pack me.personapack

# coverage, missing dimensions, memory and model counts in one screen
python -m app.cli status
```

| Command | Reads | Writes / prints |
| --- | --- | --- |
| `prompt` | `persona.json`, or the answers in `config.json`, or `--pack`; `memory.json` unless `--no-memory` | prompt on stdout, or `--out FILE`; `--format md` adds a client header, `--format chatgpt` splits into the two custom-instruction boxes; `--client`/`--budget` set the character budget, `--fit` compacts to it |
| `check` | same sources as `prompt` | characters vs budget, per-section breakdown, coverage, memory usage, warnings; `--fit` checks the compacted version, `--json` for scripts; exits `3` when a warning (e.g. over budget) is reported |
| `pack` | answers + note in `config.json`, `memory.json` | a `.personapack` at `--out` |
| `diff` | two packs | `+` added, `-` removed, `~` changed dimensions (Chinese labels) |
| `history` | `history.jsonl` | runs, success rate, average latency, total tokens, last N runs |
| `memory add/list/rm/import` | `memory.json`, a `--pack` for import | the updated `memory.json` |
| `status` | persona or answers, `memory.json`, `config.json` | coverage, missing dimensions, memory count, models, add-on |

Global flags: `--dir` points at another data directory, `--version` prints the version. Exit code is `2` when an input is missing or a pack is invalid, and `3` when a budget check reports a warning, so it is safe to use in scripts.

Client budgets used by `--client` / `--budget`: `chatgpt` = 1,500 characters (Free / Go custom instructions), `chatgpt-plus` = 5,000 (Plus and above), `generic` / `claude` / `ollama` = no limit. `--budget N` overrides whichever client was chosen.

## Generated files

| File | Contents | Commit to git? |
| --- | --- | --- |
| `config.json` | language, strategy, add-on, models (including API keys), answers | **No** — already in `.gitignore` |
| `persona.json` | the persona with Chinese dimension keys | No — personal data |
| `secret_note.json` | private note + whether to inject it | No |
| `persona_system.txt` | the final system prompt | No |
| `history.jsonl` | last 200 runs: latency, tokens, success per model | No |
| `memory.json` | long-term memory entries (text, tag, pin, timestamp) | No — personal data |
| `*.personapack` | exported pack you explicitly saved, now including memories | No |

When run from source these live in the project root; in a packaged exe they sit next to the executable (`storage.app_dir()` handles the difference). JSON is written atomically (temp file + `os.replace`), so a crash mid-write cannot corrupt your config.

`persona.json` keeps stable keys, so you can edit it by hand or diff two versions:

```json
{
  "dim1": "广州的产品运营，白天上班、晚上折腾 AI 工具",
  "dim3": "先给结论，再给步骤，少寒暄",
  "dim6": "晚上 9 点后回消息慢，周末不处理工作",
  "dim10": "不要用营销腔，不要替我编数据"
}
```

Keys map to the 12 dimensions (`dim1` identity & background, `dim2` language & region, `dim3` communication style … `dim12` anything else); missing dimensions are omitted rather than stored as empty strings.

## Project layout

```
.
├── main.py                  # entry point: DPI awareness, crash log fallback
├── app/
│   ├── ui.py                # Tkinter UI, result window, RTL handling
│   ├── cli.py               # headless prompt / pack / diff / history commands
│   ├── i18n.py              # 10 locales, 12 questions, fixed Chinese labels
│   ├── models.py            # catalog, validation, dedupe, ordering
│   ├── persona.py           # persona + system-prompt builder, packs, Markdown
│   ├── budget.py            # prompt character budget, ChatGPT two-box export, compaction, lint
│   ├── memory.py            # long-term memory: dedupe, pinning, prompt selection
│   ├── providers.py         # OpenAI-compatible calls, 3 strategies, metering
│   └── storage.py           # atomic JSON/TXT storage with defaults
├── tests/test_core.py       # 42 core tests, incl. a local stub server
├── tests/test_cli.py        # 23 CLI, diff, history, memory, budget flag and Markdown tests
├── tests/test_memory.py     # 23 memory store, prompt injection and pack tests
├── tests/test_budget.py     # 17 character counting, ChatGPT split, fit ladder and lint tests
├── docs/                    # landing page + screenshots (GitHub Pages source)
├── 启动.bat / 运行测试.bat / 打包exe.bat
├── pyproject.toml           # tooling only (ruff); the app itself has no deps
├── CHANGELOG.md / CONTRIBUTING.md / SECURITY.md
└── .github/                 # CI, tag-triggered exe build, dependabot, issue forms
```

## Development & tests

```bash
py -m compileall -q app main.py tests
py -m unittest discover -s tests -v
```

Windows users can double-click `运行测试.bat`. The suite needs no display and covers:

- locale key parity, placeholder rendering, RTL detection
- persona keeps only non-empty dimensions, uses Chinese labels, honours the note toggle
- task add-ons append their block, unknown values fall back to general
- pack round-trip keeps filled dimensions only and never carries credentials
- catalog filtering, field validation, duplicate detection, reordering
- config default merging, corrupted-JSON fallback, atomic writes
- a local HTTP stub emulating OpenAI responses: success, HTTP error, non-JSON body, token usage
- poll cursor advance, parallel result merging, primary-only selection
- history append, 200-record cap, broken-line tolerance
- long-term memory: whitespace normalisation, case-insensitive dedupe, pin ordering, cap, pack merge, prompt selection and the omitted-count line
- profile coverage: filled/missing counts, and the extra "ask before assuming" rule only when dimensions are missing
- prompt budget: character counting, section splitting, ChatGPT two-box export, the fixed compaction ladder (hints → pinned memory → add-on → note → opening line), answers never truncated, and the profile lint warnings
- CLI: prompt from config / pack / persona, Markdown header, ChatGPT format, `--budget`/`--fit` warnings and exit codes, `check` text and JSON output, pack diff, history summary, memory add/list/rm/import, status, exit code 2 on bad input

### Add a locale

1. Add an entry to `LANGS` in `app/i18n.py` (`code` / `label` / `rtl`);
2. Fill every key in `STRINGS` (including `q1..q12`);
3. Run the tests — key parity is enforced.

### Add a built-in model

Append one entry to `CATALOG` in `app/models.py`: `name` / `base_url` / `model` / `langs` (use the real locale codes).

## Build a Windows exe

```bash
py -m pip install pyinstaller
py -m PyInstaller --noconfirm --clean --onefile --windowed --name PromptPersona main.py
```

Or just double-click `打包exe.bat` (it installs PyInstaller if missing).
`--onefile` extracts on first start, so the first launch takes a second or two. If your antivirus complains, switch to `--onedir`.

Pushing a `v*` tag makes `.github/workflows/build-exe.yml` build the exe on a Windows runner, publish it to a GitHub Release together with `SHA256SUMS.txt`, and print the hash in the release notes.

## Privacy & security

- Answers, notes and API keys are stored **only** in local files; the code contains no reporting logic
- Network calls happen only when you click *test connection* or *generate*, and only to the base URL you entered
- `config.json`, `persona*.json` and `secret_note.json` are git-ignored by default — double-check before sharing a fork
- Found a vulnerability? Please use [SECURITY.md](SECURITY.md) — private advisories only, not public issues

## FAQ

**Nothing happens when I double-click.** Check `startup-error.log` next to the app for the full traceback.

**"py" is not recognized.** Install Python and reopen the terminal, or edit `启动.bat` to call `python` instead.

**Connection test fails.** Make sure the base URL ends with `/v1` (e.g. `https://api.deepseek.com/v1`) and that the key has quota; for local models start Ollama first.

**The UI did not change language.** Switching rebuilds the window and keeps your answers; if it misbehaves, delete `config.json` and relaunch.

**My prompt is longer than ChatGPT's 1,500-character limit.** Open the result window — the line under the prompt shows the count and a **精简到 1500 字符** button appears when it is over. The CLI equivalents are `python -m app.cli prompt --format chatgpt --fit` and `python -m app.cli check --client chatgpt` (Plus and above: `--client chatgpt-plus`, 5,000 characters).

## Roadmap

- GUI view of what changed between two `.personapack` files *(CLI `diff` ships in 1.2)*
- A/B view — run the same answers with two add-ons side by side
- Memory suggestions — propose entries from `history.jsonl` and the private note

## Contributing

Bug reports and pull requests are welcome — [CONTRIBUTING.md](CONTRIBUTING.md) explains the two-minute loop (run the tests, keep locales in parity), and [CHANGELOG.md](CHANGELOG.md) records what changed.

## License

[MIT](LICENSE)

---

### 中文简介

PromptPersona 是一个完全本地的用户画像生成器：填 12 道题，得到稳定中文标签的 `persona.json` 与可直接粘贴的系统提示词。
十种界面语言（含阿拉伯语 RTL）、OpenAI 兼容模型挂载、轮询/并行/单模型优先三种策略，纯标准库 + Tkinter，双击 `启动.bat` 即可运行。
1.1 起，每次调用都会记录耗时与 token（本地 `history.jsonl`），画像可导出为单个 `.personapack` 文件，并可挂载编程/写作/分析/教学四种任务适配。
1.2 起提供无界面命令行 `python -m app.cli`：`prompt` 生成提示词（可导出带客户端用法头的 Markdown）、`pack` 导出画像包、`diff` 比较两个画像包、`history` 汇总运行成本。
1.3 起加入长期记忆（`memory.json`，可打标签、置顶，随画像包一起导出）与画像完整度（`完整度 8/12`，缺的维度会让 AI 先确认而不是替你假设），命令行新增 `memory` 与 `status`。
1.4 起加入提示词字数预算：对照 ChatGPT 自定义指令的字符上限（免费版 / Go 1,500 字符，Plus 及以上 5,000 字符），结果窗口直接显示字数并支持一键精简（依次去掉未填写提示 → 只留置顶记忆 → 去掉任务适配 → 去掉私密备注 → 去掉开场白，绝不截断回答）；命令行新增 `--format chatgpt`（拆成 ChatGPT 两栏自定义指令）与 `check` 体检命令。
