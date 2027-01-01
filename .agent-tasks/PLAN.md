# PLAN.md - General LLM Desktop Application (Walking Skeleton)

## System Architecture Overview
A lightweight, local Windows desktop application interfacing with a local GPU-accelerated Ollama server.
- **Frontend**: Self-contained HTML5/CSS/JavaScript interface rendered in a native desktop window via `pywebview`. Dark theme (`#121212`), tokenized styling, hairline borders.
- **Backend Bridge**: Python API bridge exposing task execution, model auto-detection, and task customization methods to JavaScript via `window.pywebview.api`.
- **LLM Engine**: Python Ollama client calling `http://127.0.0.1:11434/api/tags` and `http://127.0.0.1:11434/api/generate` using stdlib `urllib.request` (no heavy HTTP dependencies).
- **Task Store**: Built-in default tasks ("Summarize", "Generation") merged with user-defined custom tasks persisted in `tasks.json`.
- **System Prompt Interaction**: System prompts display in the UI and allow ephemeral, run-time modification without corrupting base task definitions.
- **CLI Parity**: Headless command-line interface (`src/cli.py`) for automated testing and headless execution.
- **OS Integration**: Automated PowerShell script (`scripts/install_shortcut.ps1`) creating a Windows Start Menu shortcut (`.lnk`).

```
+-------------------------------------------------------------+
|                     Windows Start Menu                      |
|           [ General LLM Shortcut (.lnk) -> run.bat ]        |
+------------------------------+------------------------------+
                               |
                               v
+-------------------------------------------------------------+
|            Pywebview Native Desktop Window (GUI)            |
|  +-------------------------------------------------------+  |
|  | Tab 1: Run Task                                       |  |
|  |   - Model Selection Dropdown (Auto-detected)          |  |
|  |   - Task Selection Dropdown (Summarize / Generation)  |  |
|  |   - System Prompt View / Ephemeral Tweak Area         |  |
|  |   - Expandable Long-Text Input Box                    |  |
|  |   - Run Button -> Output Box + Copy                   |  |
|  +-------------------------------------------------------+  |
|  | Tab 2: Extend Tasks                                   |  |
|  |   - Create New Task (Name, Description, Prompt)       |  |
|  +-------------------------------------------------------+  |
+------------------------------+------------------------------+
                               | (pywebview JS API Bridge)
                               v
+-------------------------------------------------------------+
|                       Python Backend                        |
|  - src/app.py (Desktop Entrypoint & Webview Host)           |
|  - src/api_bridge.py (JS API bridge)                        |
|  - src/task_manager.py (Tasks + JSON persistence)           |
|  - src/ollama_client.py (Ollama HTTP client)                |
|  - src/cli.py (CLI-First Parity Runner)                     |
+------------------------------+------------------------------+
                               | HTTP (localhost:11434)
                               v
+-------------------------------------------------------------+
|               Local Ollama Server (GPU-backed)              |
|        Models: /api/tags | Generation: /api/generate        |
+-------------------------------------------------------------+
```

## Active Execution Phase
**Complete (Shipped & Hardened)**

## Phased Execution Roadmap

### Phase 1: Discovery & Requirements [x]
- [x] Requirement discovery completed via structured questionnaire.
- [x] Prior art reviewed (CustomTkinter vs Pywebview Ollama wrappers).
- [x] Stack locked: Python + Pywebview + Ollama local REST API + Start Menu shortcut.

### Phase 2: Core Engine & CLI Parity [x]
- [x] Task 1: Ollama HTTP client (`src/ollama_client.py`) & spec tests (commit `b59bbfe`).
- [x] Task 2: Task Manager & Storage (`src/task_manager.py`) & spec tests (commit `556eee3`).
- [x] Task 3: Headless CLI Runner (`src/cli.py`) & CLI integration tests (commit `e053fc5`).
- **Exit Criteria Met**: 49/49 unit and CLI integration tests pass in 0.12s. Ollama client handles offline connection failures gracefully. Tasks load and save to JSON. CLI execution verified.

### Phase 3: Frontend & Native Desktop Integration [x]
- [x] Task 4: Pywebview API Bridge (`src/api_bridge.py`) & UI (`src/web/index.html`) (commit `dc1f220`).
- [x] Task 5: Desktop App Entrypoint (`src/app.py`), `run.bat`, and Start Menu installer (`scripts/install_shortcut.ps1`) (commit `9d2fc1a`).
- **Exit Criteria Met**: Pywebview window entrypoint configured with ApiBridge; UI executes Ollama tasks; custom tasks save to `tasks.json`; Start Menu shortcut script creates valid `.lnk`; 73/73 tests passing.

### Phase 4: Working-Run Verification & End-to-End Walkthrough [x]
- [x] Task 6: Live system verification with running/mocked Ollama; test task creation, ephemeral prompt tweaking, and shortcut installation.
- **Exit Criteria Met**: End-to-end working run verified; CLI routes tested; Windows Start Menu shortcut verified on disk at `%APPDATA%\Microsoft\Windows\Start Menu\Programs\General LLM.lnk`.

### Phase 5: Production Readiness & Codebase Curation [x]
- [x] Task 7: Initial production-readiness audit (archived at `.agent-tasks/archived/PRODUCTION_READINESS_REVIEW.md`) and `CODEBASE.md` (kept current).
- **Exit Criteria Met**: Walking-skeleton audit completed and archived; `CODEBASE.md` updated for post-v1 features.

---

## Shipped Post-v1 Additions (Tasks 8–29)
- [x] **Launcher Fixes (`B-001`, `B-002`)**: `pathlib`-anchored `sys.path` in `src/app.py`, detached `start "" pythonw` in `run.bat`, and auto-start `ollama app.exe` on startup (D-007, D-011).
- [x] **Non-Guardrailed Local Model**: Pulled `dolphin3:8b` via Ollama for uncensored summarization and short generation.
- [x] **Vision & OCR Task (Markdown Output)**: Increased `OllamaClient` timeout to `180s`, added multimodal `images` support, built-in `OCR` task, `src/ocr_api_client.py` (`.env.example`), CLI `--image`/`--ocr-provider`, and drag/drop/paste UI (D-008).
- [x] **Scripts Tab & Utilities**: Extensible `src/script_runner.py` registry with `docx_to_md` (Pandoc 3.10, D-009), `semantic_search` (`all-minilm` embeddings + cache + `keep_alive="30m"`, loopback proxy bypass, D-010, D-011), `exe_icon_extractor` (`pefile`, D-011), and `strip_cli_bars` (flush-left outside fenced code blocks, Task 23–25).
- [x] **Voice Tab (TinyASR `int4` + Silero VAD)**: Background-loaded `onnx-asr` (`istupakov/tinyasr-onnx`, `en-es-it-pt`, `int4`, CPU), Start/Stop toggle, `ffmpeg`-backed MP3 upload, dual Copy boxes, and optional cleanup LLM (`Local Ollama` or `Cloud API`) (D-012, Tasks 26–29).
- [x] **Public Repo Published**: Renamed default branch to `main`, added `README.md`, `requirements.txt`, MIT `LICENSE`, and pushed initial release to `https://github.com/AdityaHegde712/local-llm-toolbox.git`. (Voice tab commits `0ef61e1`..`4702111` + this docs/handoff update are local on `main` awaiting push.)
