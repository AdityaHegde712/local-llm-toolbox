# Project Handoff

> Schema version: 1

## Handoff metadata

- **Project:** `C:\Users\hifia\Projects\GeneralLLM`
- **Last updated:** `2026-12-31 21:34 -08:00`
- **Status:** `Complete`
- **Evidence boundary:** Verified via read-only Git checks (`git status`, `git log`, `git rev-list`, `git remote`), `python -m pytest -q`, file-existence checks, and inspection of `CODEBASE.md`, `README.md`, `requirements.txt`, `.env.example`, `.agent-tasks/PLAN.md`, `.agent-tasks/DECISIONS.md`, `.agent-tasks/TASKS.md`, and `docs/BUGLOG.md`. `.env` and `.agent-tasks/archived/PRODUCTION_READINESS_REVIEW.md` were not read.

## Mission and scope

- **Goal:** Provide a lightweight, dark-themed Windows desktop app (`GeneralLLM` / `local-llm-toolbox`) for local Ollama workflows, on-device TinyASR voice-to-text bug reports, and everyday developer utilities with headless CLI parity.
- **In scope:** Local Python/`pywebview` desktop app (`src/`), CLI runner (`src/cli.py`), automated test suite (`tests/`), Windows launcher (`run.bat`, `scripts/install_shortcut.ps1`), and repository documentation.
- **Out of scope:** Electron/Tauri rewrites, inspecting/modifying `.env` files, or reading archived audit contents.

## Current state

- **Workspace-confirmed:** Working tree on `main` is clean with zero uncommitted changes (`## main...origin/main [ahead 5]`).
- **Workspace-confirmed:** Local `main` is **5 commits ahead** of `origin/main` (`git rev-list --left-right --count origin/main...HEAD` -> `0	5`). The 4 Voice tab commits (`0ef61e1` through `4702111`) plus the docs/archive commit (`27c6ddd`) have not yet been pushed to `https://github.com/AdityaHegde712/local-llm-toolbox.git`.
- **Workspace-confirmed:** All **264 tests pass** (`python -m pytest -q` -> `264 passed in 9.71s`).
- **Workspace-confirmed:** Windows Start Menu shortcut exists at `%APPDATA%\Microsoft\Windows\Start Menu\Programs\General LLM.lnk`.
- **Workspace-confirmed:** `.agent-tasks/archived/PRODUCTION_READINESS_REVIEW.md` exists at its archived path (contents intentionally not inspected).
- **Owner-confirmed:** Development will continue in the **t3 code** environment.
- **Owner-confirmed:** The user continues referring to the app as **GeneralLLM** (GitHub repo name: `local-llm-toolbox`).

## Completed work

- **Workspace-confirmed:** **Run Task tab** — Auto-detected Ollama models (`GET /api/tags`), built-in protected tasks (`Summarize`, `Generation`, `OCR`), ephemeral per-run system prompt editing, and multimodal OCR via local Ollama vision or optional OpenAI-compatible `.env` API ([CODEBASE.md](file:///C:/Users/hifia/Projects/GeneralLLM/CODEBASE.md), [README.md](file:///C:/Users/hifia/Projects/GeneralLLM/README.md)).
- **Workspace-confirmed:** **Extend Tasks tab** — Create and delete persistent custom LLM tasks stored in `tasks.json` ([CODEBASE.md](file:///C:/Users/hifia/Projects/GeneralLLM/CODEBASE.md)).
- **Workspace-confirmed:** **Scripts tab** — Extensible `TOOL_REGISTRY` in `src/script_runner.py` with `docx_to_md` (Pandoc), `semantic_search` (`all-minilm` embeddings + in-memory cache + `keep_alive="30m"`), `exe_icon_extractor` (`pefile` `RT_GROUP_ICON`/`RT_ICON`), and `strip_cli_bars` (flush-left outside fenced code blocks) ([CODEBASE.md](file:///C:/Users/hifia/Projects/GeneralLLM/CODEBASE.md), [.agent-tasks/TASKS.md](file:///C:/Users/hifia/Projects/GeneralLLM/.agent-tasks/TASKS.md)).
- **Workspace-confirmed:** **Voice tab** (commits `0ef61e1`–`4702111`) — Background-loaded TinyASR (`istupakov/tinyasr-onnx`, `en-es-it-pt`, `int4`, CPU) with Silero VAD, Start/Stop listening toggle, `ffmpeg`-backed `.mp3` upload, dual Copy boxes (raw transcript + optional cleaned output), and selectable cleanup LLM (`Local Ollama` or `Cloud API (.env)`) ([CODEBASE.md](file:///C:/Users/hifia/Projects/GeneralLLM/CODEBASE.md), [.agent-tasks/DECISIONS.md](file:///C:/Users/hifia/Projects/GeneralLLM/.agent-tasks/DECISIONS.md)).
- **Workspace-confirmed:** **CLI parity & desktop launcher** — Headless `python -m src.cli` covers LLM tasks, OCR, scripts, transcription, and cleanup; `src/app.py` anchors `PROJECT_ROOT` on `sys.path`, auto-starts `ollama app.exe`, and preloads TinyASR; `run.bat` launches `pythonw -m src.app` detached; Start Menu shortcut installer is at `scripts/install_shortcut.ps1` ([docs/BUGLOG.md](file:///C:/Users/hifia/Projects/GeneralLLM/docs/BUGLOG.md)).
- **Workspace-confirmed:** **Docs & archive cleanup** (commit `27c6ddd`) — Updated `CODEBASE.md` and `.agent-tasks/PLAN.md`, and archived `PRODUCTION_READINESS_REVIEW.md` to `.agent-tasks/archived/PRODUCTION_READINESS_REVIEW.md`.

## In-flight work

- None. All planned tasks through Task 29 are complete and committed locally.

## Decisions to preserve

Full rationale lives in [.agent-tasks/DECISIONS.md](file:///C:/Users/hifia/Projects/GeneralLLM/.agent-tasks/DECISIONS.md) (D-001 through D-012). Key invariants:

- **Stdlib-first networking & loopback proxy bypass** — `ollama_client.py`, `ocr_api_client.py`, and `voice_cleanup.py` use only stdlib `urllib.request`; localhost URLs bypass `HTTP_PROXY`/`HTTPS_PROXY` via `ProxyHandler({})` (Workspace-confirmed: `CODEBASE.md`, D-002).
- **Ephemeral vs. persistent prompt state** — Editing a system prompt in **Run Task** or **Voice** applies only to that run; built-in tasks (`Summarize`, `Generation`, `OCR`) are protected (Workspace-confirmed: `CODEBASE.md`, D-004).
- **CLI-first parity** — Backend capabilities remain callable headlessly via `python -m src.cli` without GUI dependencies (Workspace-confirmed: `CODEBASE.md`, D-006).
- **External binary resolution chains** — Resolve as `env var -> known default install path -> PATH` (`PANDOC_PATH`, `OLLAMA_APP_PATH`, `FFMPEG_PATH`) (Workspace-confirmed: `CODEBASE.md`, D-009, D-011).
- **CPU-only TinyASR inference** — `onnx-asr` (`int4`) and Silero VAD run on `CPUExecutionProvider` to avoid VRAM contention with Ollama on 8 GB GPUs (Workspace-confirmed: `CODEBASE.md`, D-012).
- **Dark flat UI & button hygiene** — `#121212` background, `#1e1e1e` panels, `#2d2d2d` borders, `#e0e0e0` text, `type="button"` on all non-submit buttons, zero horizontal overflow (Workspace-confirmed: `CODEBASE.md`, D-001).
- **Engineering discipline** — Strict TDD (immutable test assertions), UTF-8/LF encoding, and `.env` is gitignored and never inspected by agents (Workspace-confirmed: `CODEBASE.md`).

### Key external dependencies & local models

- **Python packages** (`requirements.txt`, Workspace-confirmed): `pywebview>=5.0`, `pefile>=2023.2.7`, `onnx-asr[cpu,hub]>=0.6`, `sounddevice>=0.4`, `numpy>=1.26`, `pytest>=8.0`.
- **Ollama models** (Workspace-confirmed in `README.md`/`CODEBASE.md`): `dolphin3:8b` (general/summarization), `qwen2.5vl:3b` (vision/OCR), `all-minilm` (directory semantic search embeddings).
- **Voice ASR/VAD** (Workspace-confirmed in `CODEBASE.md`/D-012): `onnx-asr` `istupakov/tinyasr-onnx` (`en-es-it-pt`, `int4`) + `silero` VAD.
- **External CLI binaries** (Workspace-confirmed in `CODEBASE.md`/D-009): Pandoc 3.10 (optional, for `docx_to_md`), FFmpeg (for `.mp3` decoding in Voice tab).
- **Optional API env keys** (Workspace-confirmed in `.env.example`, no secret values recorded): `OCR_API_BASE_URL`, `OCR_API_KEY`, `OCR_API_MODEL`, `CLEANUP_API_BASE_URL`, `CLEANUP_API_KEY`, `CLEANUP_API_MODEL` (`CLEANUP_API_*` falls back to `OCR_API_*` if unset).

## Verification evidence

| Check | Command or manual procedure | Result | Evidence level |
| --- | --- | --- | --- |
| Git branch & cleanliness | `git status -s -b` | `## main...origin/main [ahead 5]` (clean working tree) | Workspace-confirmed |
| Ahead/behind count | `git rev-list --left-right --count origin/main...HEAD` | `0	5` (local ahead by 5 commits) | Workspace-confirmed |
| Remote URL | `git remote -v` | `origin https://github.com/AdityaHegde712/local-llm-toolbox.git` | Workspace-confirmed |
| Recent commits | `git log --oneline -10` | HEAD `27c6ddd` (docs update), preceded by `4702111`, `498489a`, `f3eb5ec`, `0ef61e1` (Voice tab), `1aec49e` (MIT License) | Workspace-confirmed |
| Test suite | `python -m pytest -q` | `264 passed in 9.71s` | Workspace-confirmed |
| Archive presence | `Test-Path ".agent-tasks\archived\PRODUCTION_READINESS_REVIEW.md"` | `True` (not read) | Workspace-confirmed |
| Start Menu shortcut | `Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\General LLM.lnk"` | `True` | Workspace-confirmed |

## Relevant files and durable state

- [CODEBASE.md](file:///C:/Users/hifia/Projects/GeneralLLM/CODEBASE.md) — Current architecture diagram, component map, invariants, and CLI examples (all 4 tabs).
- [README.md](file:///C:/Users/hifia/Projects/GeneralLLM/README.md) — Public quick-start guide and model recommendations.
- [requirements.txt](file:///C:/Users/hifia/Projects/GeneralLLM/requirements.txt) — Python dependency list.
- [.env.example](file:///C:/Users/hifia/Projects/GeneralLLM/.env.example) — Placeholder env var names for optional OCR/cleanup APIs.
- [docs/BUGLOG.md](file:///C:/Users/hifia/Projects/GeneralLLM/docs/BUGLOG.md) — Resolved launcher bugs (`B-001` `sys.path` anchoring, `B-002` detached `pythonw`).
- [.agent-tasks/PLAN.md](file:///C:/Users/hifia/Projects/GeneralLLM/.agent-tasks/PLAN.md) — Phased roadmap and shipped post-v1 additions (Tasks 8–29).
- [.agent-tasks/DECISIONS.md](file:///C:/Users/hifia/Projects/GeneralLLM/.agent-tasks/DECISIONS.md) — Architectural decision records (`D-001` through `D-012`).
- [.agent-tasks/TASKS.md](file:///C:/Users/hifia/Projects/GeneralLLM/.agent-tasks/TASKS.md) — Detailed acceptance-criteria ledger for completed tasks.
- `.agent-tasks/archived/PRODUCTION_READINESS_REVIEW.md` — Archived initial walking-skeleton audit (superseded; not read).

## Blockers, conflicts, and assumptions

- **Blockers:** None.
- **Conflicts:**
  - `README.md` currently lists only 3 tabs (**Run Task**, **Extend Tasks**, **Scripts**) and omits the newly shipped **Voice** tab, `onnx-asr`/FFmpeg requirements, and `--transcribe` / `--cleanup-transcript` CLI examples (Workspace-confirmed). `CODEBASE.md` reflects all 4 tabs.
  - `.agent-tasks/TASKS.md` numbering skips `Task 25` (jumps from `Task 24` to `Task 26`), so its header lists `28/28` completed tasks while the latest task is labeled `Task 29` (Workspace-confirmed).
- **Assumptions:** Remote `origin/main` has not diverged beyond the last fetch (no `git fetch` was performed in this read-only handoff).

## Owner-only actions

- Push the 5 local commits on `main` (`0ef61e1`..`27c6ddd`) to GitHub when ready (`git push origin main`).
- Maintain real API credentials solely in local `.env` if using external OCR/cleanup APIs.

## Deferred work

- **Update `README.md` for the Voice tab** — Document Voice tab features, FFmpeg/TinyASR notes, and `--transcribe` / `--cleanup-transcript` CLI examples when preparing the next public update.
- **Next feature work in t3 code** — No specific next feature is committed yet.

## Immediate next action

> Run `git push origin main` in `C:\Users\hifia\Projects\GeneralLLM` to publish the 4 Voice tab commits and the docs update (`27c6ddd`) to GitHub, then open the workspace in **t3 code** for the next feature.
