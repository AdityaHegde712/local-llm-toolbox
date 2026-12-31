# DECISIONS.md - Architectural & Technical Decisions

## D-001: Desktop UI Technology (Pywebview + HTML/CSS/JS)
- **Status**: Locked
- **Context**: Need a lightweight desktop UI with expandable text areas, dropdowns, tabs, and dark mode support.
- **Decision**: Use `pywebview` with a single self-contained HTML/CSS/JS file (`src/web/index.html`).
- **Rationale**: Minimal footprint compared to Electron/Tauri; allows modern dark theme (`#121212`) and responsive CSS flexbox/grid without complex build tools or node_modules; runs natively on Windows using WebView2.
- **Rejected Alternatives**:
  - *CustomTkinter*: Clunky text-wrapping, limited tab customization, non-standard styling.
  - *Electron / Tauri*: Overkill for a walking skeleton; introduces Node.js toolchain overhead.
  - *Local Browser Tab (FastAPI)*: Lacks native desktop application feeling; user requested clicking an icon in Start Menu to open an app.

## D-002: Ollama Communication Protocol (Stdlib urllib.request)
- **Status**: Locked
- **Context**: Need reliable communication with local Ollama daemon (`http://127.0.0.1:11434`).
- **Decision**: Implement `src/ollama_client.py` using Python's standard library `urllib.request` and `json`.
- **Rationale**: Zero external HTTP dependencies (avoids requests/httpx version conflicts); simple synchronous single-pass calls with clear timeout and connection error diagnostics.
- **Rejected Alternatives**:
  - *Ollama official Python SDK*: Extra dependency with complex async/sync wrapper layers.
  - *Streaming SSE*: User decision profile explicitly prefers single-pass pipelines over streaming unless strictly required.

## D-003: Model Auto-Discovery with Graceful Fallback
- **Status**: Locked
- **Context**: The app should auto-detect installed models and allow dropdown selection.
- **Decision**: Query `GET /api/tags` on app startup and provide a manual refresh button. If Ollama is offline or returns empty tags, fallback to a sensible default (e.g., `llama3.2`) with clear user notice.
- **Rationale**: Eliminates hardcoded model failures while keeping the app resilient if Ollama is starting up.

## D-004: Task Management & Ephemeral Prompt Tweaking
- **Status**: Locked
- **Context**: App must provide "Summarize" and "Generation" tasks by default, allow prompt editing per execution without overwriting base tasks, and allow adding new persistent tasks via an "Extend Tasks" tab.
- **Decision**:
  - Base tasks defined with default system prompts.
  - Custom tasks persisted to `tasks.json`.
  - When a task is selected in the UI, its base system prompt populates an editable textarea. The value in this textarea is passed into the run request. Modifying this textarea does NOT overwrite the task's base definition.
  - New tasks created in the "Extend Tasks" tab are written to `tasks.json` and immediately available in the dropdown.
- **Rationale**: Meets user requirement: "each task associated with a base system prompt that can be viewed and tweaked on the frontend (but not persistently). Another tab or something to extend the list of tasks the LLM can do via the user creating a new system prompt".

## D-005: Start Menu Shortcut Deployment
- **Status**: Locked
- **Context**: User wants to click an icon in the Windows Start Menu.
- **Decision**: Provide a PowerShell script `scripts/install_shortcut.ps1` that uses Windows WScript.Shell COM object to place a `.lnk` file in `$env:APPDATA\Microsoft\Windows\Start Menu\Programs\General LLM.lnk` targeting `run.bat`.
- **Rationale**: Native Windows standard; does not require administrative elevation; clean uninstall/reinstall.

## D-006: CLI-First Backend Parity
- **Status**: Locked
- **Context**: User Decision Profile requires CLI-First parity for all backend capabilities.
- **Decision**: Implement `src/cli.py` exposing full task execution, model listing, and task listing via command line.
- **Rationale**: Enables deterministic automated verification and headless execution without GUI dependencies.

## D-007: Script vs Module Execution Path Anchoring & Batch Error Trapping
- **Status**: Locked
- **Context**: When executed directly via `python src/app.py` or double-clicking `run.bat`, Python sets `sys.path[0]` to `src/`, causing absolute package imports (`from src...`) to fail with `ModuleNotFoundError`.
- **Decision**: Prepend `PROJECT_ROOT` to `sys.path` in `src/app.py` before package imports, configure `run.bat` to launch via `python -m src.app %*`, and trap `%ERRORLEVEL%` with a console pause on failure.
- **Rationale**: Dual-defense mechanism ensuring both direct script execution and batch file invocation succeed, while preserving crash diagnostics for users.

## D-008: Multimodal Timeout & Pluggable OCR Architecture
- **Status**: Locked
- **Context**: `qwen2.5vl` models timed out at 30s during cold-load, and user requested a Markdown OCR task supporting both local Ollama vision and optional external API.
- **Decision**:
  - Increase `OllamaClient` default timeout to `180.0` seconds.
  - Extend `OllamaClient.generate()` with optional `images: list[str] | None` (base64) for `/api/generate`.
  - Add `src/ocr_api_client.py` (stdlib `urllib.request`) for OpenAI-compatible vision endpoints configured via `.env.example` (`OCR_API_BASE_URL`, `OCR_API_KEY`, `OCR_API_MODEL`).
  - Add built-in `OCR` task in `TaskManager` enforcing Markdown output.

## D-009: Scripts Utility Tab & Pandoc DOCX-to-Markdown Engine
- **Status**: Locked
- **Context**: User requested a generalized "Scripts" tab starting with `.docx` to Markdown conversion (ignoring images). `pandoc 3.10` is already installed locally (`%LOCALAPPDATA%\Pandoc\pandoc.exe`).
- **Decision**:
  - Implement an extensible `src/script_runner.py` registry (`list_tools()`, `run_tool()`), starting with `docx_to_md`.
  - Invoke `pandoc -f docx -t gfm --wrap=none` via `subprocess.run` resolved through a Tool Path Resolution Chain (`PANDOC_PATH` env var -> `%LOCALAPPDATA%\Pandoc\pandoc.exe` -> `shutil.which("pandoc")`).
  - Expose `get_script_tools()` and `run_script_tool()` on `ApiBridge`, plus `--list-scripts` / `--script` / `--file` on `src/cli.py`.
- **Rejected Alternatives**: Custom `python-docx` parser (misses nested tables/lists/footnotes, adds dependency); `markitdown` (requires installing extra Python packages when Pandoc 3.10 is already present).

## D-010: Directory Semantic Search via Ollama Embeddings (`all-minilm`)
- **Status**: Locked
- **Context**: User requested semantic search over `ls -a` directory contents for 1-2 word queries, integrated into the Scripts tab.
- **Decision**:
  - Add `OllamaClient.embed(model, texts)` calling `POST /api/embed`.
  - Implement `src/semantic_search.py` using `all-minilm` (46 MB) embeddings + pure-Python cosine similarity + identifier-normalized token/substring boost (`camelCase`/`snake_case`/`kebab-case` splitting) to return top-K matches without filename hallucination.
  - Register `semantic_search` in `src/script_runner.py` (`TOOL_REGISTRY`) with `ApiBridge.pick_directory()` native folder dialog and `--dir` / `--query` CLI parity.
- **Rejected Alternatives**: Tiny generative LLM selecting filenames directly (2/5 — risks filename hallucination, slower, scales poorly on large directories).

## D-011: Auto-Start Ollama, Embedding Cache, and PE EXE Icon Extractor
- **Status**: Locked
- **Context**: User requested (1) auto-launching `ollama app.exe` on app startup, (2) faster repeat semantic searches, and (3) an `.exe` icon extractor exporting `.ico` files to `<exe_dir>/<exe_stem>_icon/`.
- **Decision**:
  - **Ollama Auto-Start**: In `src/app.py`, check if Ollama is reachable; if not, resolve `ollama app.exe` (`OLLAMA_APP_PATH` -> `%LOCALAPPDATA%\Programs\Ollama\ollama app.exe` -> `PATH`) and launch detached (`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`), polling briefly before UI load.
  - **Semantic Search Speedup**: Cache per-entry embeddings in `src/semantic_search.py` keyed by `(model, normalized_name)` and pass `keep_alive="30m"` to `OllamaClient.embed()`, reducing repeat queries to a single query embedding.
  - **EXE Icon Extractor**: Implement `src/icon_extractor.py` using installed `pefile` (`RT_GROUP_ICON` / `RT_ICON` parsing), exporting individual `.ico` files (`>= min_size`, default `100px`, with largest-icon fallback) plus a combined multi-size `.ico` into `<exe_parent>/<exe_stem>_icon/`.

## D-012: Voice Tab — TinyASR (`int4` ONNX) + Silero VAD + Dual-Box Cleanup
- **Status**: Locked
- **Context**: User wants a Voice tab for dictating bug reports using Telegram's TinyASR (`int4`), loaded in the background on startup with an explicit Start/Stop Listening toggle and Silero VAD silence gating, plus an optional grammar/filler cleanup LLM step.
- **Decision**:
  - Use `onnx-asr[cpu,hub]` + `sounddevice` + Silero VAD on CPU (since native `tinyasr` PyPI lacks Windows wheels; zero VRAM contention with Ollama).
  - Checkpoint: `istupakov/tinyasr-onnx`, subfolder `en-es-it-pt`, quantization `int4` (44.9 MiB), language `en`.
  - Load model in a daemon background thread on app startup so the UI opens immediately with a live status pill (`Loading TinyASR...` -> `Ready` -> `Listening`).
  - Dual-box UI: Box 1 = raw plaintext transcript (+ Copy/Clear), Box 2 = optional cleaned output (+ Copy) with editable cleanup system prompt and selectable provider (`Local Ollama` or `Cloud API (.env)` reusing OpenAI-compatible env vars).
- **Rejected Alternatives**: Always-on mic capture (2/5 — wastes CPU, interferes with calls, risks accidental capture); native `tinyasr` PyPI package (requires Rust build on Windows).
