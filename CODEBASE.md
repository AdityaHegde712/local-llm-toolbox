# CODEBASE.md - Local LLM Toolbox (GeneralLLM)

## 1. System Architecture & Topology

Local LLM Toolbox (`GeneralLLM`) is a lightweight, dark-themed Windows desktop app providing local Ollama workflows, on-device voice transcription (TinyASR `int4`), and local developer utilities with CLI-first backend parity.

```mermaid
graph TD
    User([User]) -->|Click Start Menu Shortcut| Shortcut["General LLM.lnk"]
    Shortcut --> RunBat["run.bat (detached pythonw)"]
    RunBat --> App["src/app.py (Pywebview + Ollama/TinyASR preload)"]
    App --> WebUI["src/web/index.html (4 Tabs, Dark Flat UI)"]
    WebUI -->|window.pywebview.api| Bridge["src/api_bridge.py"]
    Bridge --> TaskMgr["src/task_manager.py (tasks.json)"]
    Bridge --> OllamaClient["src/ollama_client.py (stdlib urllib, proxy bypass)"]
    Bridge --> OcrApi["src/ocr_api_client.py (optional .env API)"]
    Bridge --> Scripts["src/script_runner.py (TOOL_REGISTRY)"]
    Bridge --> Voice["src/voice_engine.py (TinyASR int4 + Silero VAD + ffmpeg)"]
    Bridge --> VoiceCleanup["src/voice_cleanup.py (Ollama / Cloud API)"]
    Scripts --> Search["src/semantic_search.py (all-minilm + cache)"]
    Scripts --> Icons["src/icon_extractor.py (pefile RT_GROUP_ICON)"]
    Scripts --> Cleaner["src/text_cleaner.py (strip_cli_bars)"]
    OllamaClient -->|HTTP 127.0.0.1:11434| OllamaDaemon["Local Ollama Server"]
    CLI["src/cli.py (Headless Parity)"] --> Bridge
    CLI --> Scripts
```

---

## 2. Component Directory

| Component | Path | Responsibility |
| :--- | :--- | :--- |
| **Desktop Launcher** | `src/app.py` | Anchors `PROJECT_ROOT` on `sys.path`, auto-starts `ollama app.exe` if offline, preloads TinyASR in background daemon thread, opens `pywebview` window (`960x720`, `#121212`). |
| **Frontend UI** | `src/web/index.html` | Self-contained HTML/CSS/JS SPA with 4 tabs: **Run Task**, **Extend Tasks**, **Scripts**, and **Voice**. Includes `initMockApi()` for standalone browser preview. |
| **API Bridge** | `src/api_bridge.py` | Single JS-to-Python boundary exposing model, task, OCR, script, folder/file dialog, and voice methods. |
| **Task Manager** | `src/task_manager.py` | Built-in protected tasks (`Summarize`, `Generation`, `OCR`) merged with persistent custom tasks in `tasks.json`. |
| **Ollama Client** | `src/ollama_client.py` | Stdlib `urllib.request` client (`timeout=180s`), `/api/tags`, `/api/generate` (text + multimodal `images`), `/api/embed` (`keep_alive`), and loopback proxy bypass via `ProxyHandler({})`. |
| **OCR API Client** | `src/ocr_api_client.py` | Optional OpenAI-compatible vision endpoint client configured via `OCR_API_*` in env/`.env`. |
| **Script Runner** | `src/script_runner.py` | Extensible `TOOL_REGISTRY` hosting `docx_to_md` (Pandoc), `semantic_search`, `exe_icon_extractor`, and `strip_cli_bars`. |
| **Semantic Search** | `src/semantic_search.py` | `ls -a` directory ranking via `all-minilm` embeddings, identifier splitting, cosine similarity, lexical boost, and in-memory entry embedding cache (`keep_alive="30m"`). |
| **Icon Extractor** | `src/icon_extractor.py` | Parses PE `RT_GROUP_ICON`/`RT_ICON` via `pefile`, exporting `.ico` files (`>= min_size`, default `100px`, plus `_all.ico` and largest-icon fallback) into `<exe_dir>/<exe_stem>_icon/`. |
| **Text Cleaner** | `src/text_cleaner.py` | `strip_cli_bars()` removes leading CLI box-drawing bars (`┃`, `│`, etc.) and leading whitespace outside fenced ```` ``` ```` code blocks. |
| **Voice Engine** | `src/voice_engine.py` | Wraps `onnx-asr` (`istupakov/tinyasr-onnx`, `en-es-it-pt`, `int4`, CPU), `silero` VAD, `sounddevice` (16 kHz mono), and `ffmpeg` `.mp3` decoding. |
| **Voice Cleanup** | `src/voice_cleanup.py` | Grammar/punctuation/filler-cut cleanup via local Ollama (prefers non-VL/non-embed model, `dolphin3:8b` fallback) or `CloudTextClient` (`CLEANUP_API_*`, falls back to `OCR_API_*`). |
| **CLI Runner** | `src/cli.py` | Headless CLI parity for all LLM tasks, OCR, scripts, transcription, and cleanup. |
| **Batch Launcher** | `run.bat` | Launches `pythonw -m src.app` detached (`start ""`) so the spawning console closes immediately. |
| **Shortcut Installer** | `scripts/install_shortcut.ps1` | Creates `%APPDATA%\Microsoft\Windows\Start Menu\Programs\General LLM.lnk` targeting `run.bat`. |

---

## 3. Key Invariants & Operational Rules

1. **Ephemeral Prompt Mutability**: Editing a system prompt in **Run Task** or **Voice** applies only to that run and never mutates stored base definitions.
2. **Stdlib-First Networking & Loopback Proxy Bypass**: `ollama_client.py`, `ocr_api_client.py`, and `voice_cleanup.py` use only stdlib `urllib.request`. Localhost URLs bypass `HTTP_PROXY`/`HTTPS_PROXY` via `ProxyHandler({})`.
3. **CLI-First Parity**: Backend features are callable headlessly through `python -m src.cli` without GUI dependencies.
4. **Built-in Task Protection**: `Summarize`, `Generation`, and `OCR` cannot be deleted or overwritten.
5. **External Binary Resolution Chains**: Resolve binaries as `env var -> known default install path -> PATH` (`PANDOC_PATH`, `OLLAMA_APP_PATH`, `FFMPEG_PATH`).
6. **CPU-Only Voice Inference**: TinyASR (`int4`) and Silero VAD run on `CPUExecutionProvider` to avoid VRAM contention with Ollama on 8 GB GPUs.
7. **Secrets Hygiene**: `.env` is gitignored and never inspected by agents; `.env.example` holds placeholder keys only.
8. **Dark Flat Theme**: `#121212` background, `#1e1e1e` panels, `#2d2d2d` hairline borders, `#e0e0e0` text, `type="button"` on all non-submit buttons, zero horizontal overflow.

---

## 4. Development & Testing Commands

```powershell
# Run full test suite
python -m pytest -v

# Launch desktop app (detached)
.\run.bat

# Re-install Windows Start Menu shortcut
powershell -ExecutionPolicy Bypass -File scripts\install_shortcut.ps1

# CLI Parity Examples
python -m src.cli --list-tasks
python -m src.cli --list-models
python -m src.cli --task summarize --model dolphin3:8b --input "Your text here"
python -m src.cli --task ocr --model qwen2.5vl:3b --image path\to\image.png
python -m src.cli --list-scripts
python -m src.cli --script docx_to_md --file path\to\doc.docx
python -m src.cli --script semantic_search --dir path\to\dir --query "auth config" --top-k 3
python -m src.cli --script exe_icon_extractor --exe path\to\app.exe --min-size 100
python -m src.cli --script strip_cli_bars --text "┃   Hello"
python -m src.cli --transcribe path\to\audio.mp3
python -m src.cli --cleanup-transcript "uh so basically it crashed" --cleanup-provider ollama
```

---

## 5. Archived & Historical Docs

- `.agent-tasks/PLAN.md`, `.agent-tasks/DECISIONS.md` (D-001 through D-012), `.agent-tasks/TASKS.md`: active project state and decision ledger.
- `.agent-tasks/archived/PRODUCTION_READINESS_REVIEW.md`: archived initial walking-skeleton audit (superseded by post-v1 features; kept for historical context).
- `docs/BUGLOG.md`: confirmed runtime defects (`B-001` `sys.path` anchoring, `B-002` detached `pythonw` launch) and design heuristics.
