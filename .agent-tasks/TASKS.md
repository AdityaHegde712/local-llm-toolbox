# TASKS.md - Task Ledger

## Current Status
- Active Task: None (Task 29 complete)
- Total Tasks: 28
- Completed Tasks: 28/28

---

### Task 1: Ollama HTTP Client (`src/ollama_client.py`) & Tests
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/ollama_client.py`, `tests/test_ollama_client.py`
- **Acceptance Criteria**:
  1. `OllamaClient` initializes with default base URL `http://127.0.0.1:11434`. [x]
  2. `list_models()` queries `GET /api/tags` and returns a list of model name strings. [x]
  3. `list_models()` returns an empty list and diagnostics when connection fails (Ollama offline). [x]
  4. `generate(model, prompt, system_prompt)` sends `POST /api/generate` with `stream: false` and returns string response. [x]
  5. Raises custom exception `OllamaConnectionError` or `OllamaAPIError` with informative messages on failure. [x]
  6. Strict TDD: Unit tests cover success and error scenarios with mocked HTTP responses. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Self-Review Pass: `[x]`
  - Security Sweep: `[x]` (URL validation / exception wrapping)
  - Working-Run Verification: `[x]` (16/16 unit tests passing)

---

### Task 2: Task Manager & Storage (`src/task_manager.py`) & Tests
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/task_manager.py`, `tests/test_task_manager.py`
- **Acceptance Criteria**:
  1. Default built-in tasks initialized: "Summarize" and "Generation". [x]
  2. "Summarize" task has prompt instructing concise, high-signal summary of input text. [x]
  3. "Generation" task handles empty input gracefully using system prompt. [x]
  4. `list_tasks()` returns list of task dictionaries (`name`, `description`, `system_prompt`, `is_builtin`). [x]
  5. `add_task(name, description, system_prompt)` saves custom task to `tasks.json` and returns updated task dict. [x]
  6. Custom tasks persist across re-instantiation of `TaskManager`. [x]
  7. Strict TDD: Unit tests cover default tasks, adding custom tasks, persistence to file, and JSON schema/corruption handling. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Self-Review Pass: `[x]`
  - Security Sweep: `[x]` (File write / JSON deserialization fallback)
  - Working-Run Verification: `[x]` (13/13 unit tests passing, 29/29 overall suite passing)

---

### Task 3: CLI Runner (`src/cli.py`) & Tests
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/cli.py`, `tests/test_cli.py`
- **Acceptance Criteria**:
  1. `python -m src.cli --list-tasks` prints formatted list of available tasks. [x]
  2. `python -m src.cli --list-models` prints models discovered from Ollama. [x]
  3. `python -m src.cli --task summarize --input "sample text"` executes task and prints output. [x]
  4. `python -m src.cli --task generation --prompt "Custom prompt"` executes generation task. [x]
  5. Supports `--add-task --name "..." --system-prompt "..." --desc "..."`. [x]
  6. Strict TDD: Tests cover all CLI flag pathways and exit codes. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Self-Review Pass: `[x]`
  - Security Sweep: `[x]` (CLI argument parsing / input validation)
  - Working-Run Verification: `[x]` (20/20 unit tests passing, 49/49 overall suite passing)

---

### Task 4: API Bridge & HTML/JS Frontend (`src/api_bridge.py`, `src/web/index.html`)
- **Status**: `[x]`
- **Owner**: `developer` (`frontend-engineering`)
- **Files**: `src/api_bridge.py`, `src/web/index.html`, `tests/test_api_bridge.py`
- **Acceptance Criteria**:
  1. `ApiBridge` class exposes methods for `get_models()`, `get_tasks()`, `add_task()`, `delete_task()`, `run_task()`. [x]
  2. Single self-contained `index.html` with dark theme (`#121212`, `#e0e0e0` text). [x]
  3. Tab 1 ("Run Task"):
     - Model selection dropdown with Refresh button. [x]
     - Task selection dropdown. [x]
     - Viewable / editable System Prompt textarea (ephemeral tweak). [x]
     - Expandable long-text input textarea. [x]
     - Run Task button with loading status indicator. [x]
     - Output textarea with Copy to Clipboard button. [x]
  4. Tab 2 ("Extend Tasks"):
     - List of existing tasks. [x]
     - Form to add new task (Name, Description, System Prompt) calling `add_task`. [x]
     - On creation, immediately updates task dropdown in Tab 1. [x]
  5. Responsive layout with no horizontal scrollbars. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Self-Review Pass: `[x]`
  - Security Sweep: `[x]` (XSS prevention / safe DOM updates)
  - Working-Run Verification: `[x]` (18/18 unit tests passing, 67/67 overall suite passing)

---

### Task 5: Desktop App Launcher & Start Menu Integration
- **Status**: `[x]`
- **Owner**: `developer` (`devops-iac`)
- **Files**: `src/app.py`, `run.bat`, `scripts/install_shortcut.ps1`, `tests/test_launcher.py`
- **Acceptance Criteria**:
  1. `src/app.py` initializes `pywebview` window targeting `src/web/index.html` with `ApiBridge`. [x]
  2. Window opens with dark background, minimum dimensions (800x600, default 960x720), title "General LLM". [x]
  3. `run.bat` provides 1-click startup using python/pythonw. [x]
  4. `scripts/install_shortcut.ps1` creates Start Menu shortcut (`General LLM.lnk`) in `$env:APPDATA\Microsoft\Windows\Start Menu\Programs\`. [x]
  5. Script reports exact shortcut path and validates existence. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Self-Review Pass: `[x]`
  - Security Sweep: `[x]` (PowerShell execution / path safety)
  - Working-Run Verification: `[x]` (6/6 unit tests passing, 73/73 overall suite passing)

---

### Task 6: Working-Run Verification & End-to-End Walkthrough
- **Status**: `[x]`
- **Owner**: Primary Orchestrator
- **Files**: Full project
- **Acceptance Criteria**:
  1. End-to-end verification of model discovery, task execution, prompt tweaking, task addition, and shortcut creation.
  2. Document working run evidence.
- **Quality Gates**:
  - Working-run Verification: `[x]`

---

### Task 7: Production Readiness Review & Codebase Curation
- **Status**: `[x]`
- **Owner**: Primary Orchestrator (`production-readiness-review`, `codebase-curator`)
- **Files**: `CODEBASE.md`, `PRODUCTION_READINESS_REVIEW.md`
- **Acceptance Criteria**:
  1. Production readiness audit passed.
  2. Comprehensive `CODEBASE.md` created.
- **Quality Gates**:
  - Review Pass: `[x]`

---

### Task 8: Bug Fix B-001 (Launcher `sys.path` Anchoring & `run.bat` Error Trapping)
- **Status**: `[x]`
- **Owner**: `developer`
- **Files**: `src/app.py`, `run.bat`, `tests/test_launcher.py`, `docs/BUGLOG.md`
- **Acceptance Criteria**:
  1. Regression test in `tests/test_launcher.py` verifies direct script execution without `ModuleNotFoundError`. [x]
  2. `src/app.py` resolves project root via `pathlib.Path` and inserts into `sys.path` before imports. [x]
  3. `run.bat` switches execution to `python -m src.app %*` and traps `%ERRORLEVEL%` with pause. [x]
  4. `docs/BUGLOG.md` updated with B-001 entry. [x]
  5. All 74 unit tests passing. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (74/74 passing)

---

### Task 9: Timeout Fix & Multimodal Ollama Support (`src/ollama_client.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/ollama_client.py`, `tests/test_ollama_client.py`
- **Acceptance Criteria**:
  1. Default `timeout` in `OllamaClient.__init__` increased from `30.0` to `180.0` seconds (fixes `qwen2.5vl` cold-load timeouts). [x]
  2. `OllamaClient.generate()` accepts optional `images: list[str] | None = None`. [x]
  3. When `images` is provided and non-empty, payload includes `"images": images`. When omitted/None, `"images"` key is omitted to preserve backward compatibility. [x]
  4. Strict TDD: Unit tests verify `timeout=180.0` default and `images` payload inclusion/omission. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (18/18 unit tests passing, 77/77 overall suite passing)

---

### Task 10: Built-in `OCR` Task & External OCR API Client (`src/task_manager.py`, `src/ocr_api_client.py`, `.env.example`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/task_manager.py`, `src/ocr_api_client.py`, `.env.example`, `tests/test_task_manager.py`, `tests/test_ocr_api_client.py`
- **Acceptance Criteria**:
  1. `TaskManager` adds built-in `"OCR"` task (`is_builtin=True`) instructing clean Markdown-formatted text/table extraction. [x]
  2. `src/ocr_api_client.py` implements `OCRApiClient` using stdlib `urllib.request` for OpenAI-compatible `/v1/chat/completions` vision requests (`OCR_API_BASE_URL`, `OCR_API_KEY`, `OCR_API_MODEL`). [x]
  3. `.env.example` created with placeholder variables (`OCR_API_BASE_URL`, `OCR_API_KEY`, `OCR_API_MODEL`). Never touch `.env`. [x]
  4. Strict TDD: Unit tests cover built-in OCR task and `OCRApiClient` success/missing-config/error paths. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (10/10 new OCR API client tests + 13/13 task manager tests passing, 87/87 overall suite passing)

---

### Task 11: Bridge & CLI Multimodal/OCR Support (`src/api_bridge.py`, `src/cli.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/api_bridge.py`, `src/cli.py`, `tests/test_api_bridge.py`, `tests/test_cli.py`
- **Acceptance Criteria**:
  1. `ApiBridge.run_task()` accepts optional `image_base64: str = ""` and `ocr_provider: str = "ollama"`. [x]
  2. For `"OCR"` task, requires non-empty `image_base64`; routes to `OllamaClient.generate(..., images=[image_base64])` when `ocr_provider == "ollama"`, or `OCRApiClient.extract_markdown(...)` when `ocr_provider == "api"`. [x]
  3. `src/cli.py` adds `--image <path>` (reads file, strips/encodes base64) and `--ocr-provider` (`ollama` | `api`). [x]
  4. Strict TDD: Unit tests cover both providers, missing image validation, and CLI `--image` flag. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (12 new tests + 87 existing tests = 99/99 passing)

---

### Task 12: Frontend Image Upload/Paste & OCR Provider Toggle (`src/web/index.html`)
- **Status**: `[x]`
- **Owner**: `developer` (`frontend-engineering`)
- **Files**: `src/web/index.html`, `tests/test_api_bridge.py`
- **Acceptance Criteria**:
  1. When `"OCR"` task is selected, display Image Input section supporting file picker, drag-and-drop, and `Ctrl+V` clipboard paste, with thumbnail preview and Clear button. [x]
  2. Display OCR Provider dropdown (`Local Ollama (Vision)` vs `External OCR API (.env)`). [x]
  3. Pass base64 image string (without `data:image/...;base64,` prefix) and selected `ocr_provider` to `api.run_task(...)`. [x]
  4. Dark theme (`#121212`) preserved with zero horizontal overflow. [x]
- **Quality Gates**:
  - Working-Run Verification: `[x]`

---

### Task 16: Ollama Embeddings & Directory Semantic Search (`src/ollama_client.py`, `src/semantic_search.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/ollama_client.py`, `src/semantic_search.py`, `tests/test_ollama_client.py`, `tests/test_semantic_search.py`
- **Acceptance Criteria**:
  1. `OllamaClient.embed(model: str, texts: list[str]) -> list[list[float]]` posts to `/api/embed` and returns embedding vectors, raising `OllamaConnectionError` / `OllamaAPIError` on failure. [x]
  2. `src/semantic_search.py` implements `list_directory_entries`, `normalize_entry_name`, `cosine_similarity`, `search_directory(directory, query, top_k=3, model="all-minilm")`, and `format_results_markdown`. [x]
  3. Strict TDD: Unit tests cover `/api/embed`, identifier normalization, cosine math, lexical boost, and missing directory errors. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (30/30 new tests passing, 152/152 overall suite passing)

---

### Task 17: Scripts Registry, Native Folder Picker & CLI Parity (`src/script_runner.py`, `src/api_bridge.py`, `src/cli.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/script_runner.py`, `src/api_bridge.py`, `src/cli.py`, `tests/test_script_runner.py`, `tests/test_api_bridge.py`, `tests/test_cli.py`
- **Acceptance Criteria**:
  1. Register `semantic_search` in `src/script_runner.py` (`TOOL_REGISTRY`) returning formatted Markdown results. [x]
  2. Add `ApiBridge.pick_directory()` using pywebview `FOLDER_DIALOG` and extend `run_script_tool` to accept `directory`, `query`, `top_k`. [x]
  3. Add `--dir`, `--query`, `--top-k` flags to `src/cli.py` for `--script semantic_search`. [x]
  4. Strict TDD: Unit tests cover registry, bridge, folder picker, and CLI. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (15 new tests + 152 existing = 167/167 overall suite passing)

---

### Task 18: Frontend Directory Semantic Search UI in Scripts Tab (`src/web/index.html`)
- **Status**: `[x]`
- **Owner**: `developer` (`frontend-engineering`)
- **Files**: `src/web/index.html`, `tests/test_api_bridge.py`
- **Acceptance Criteria**:
  1. Switching `#scriptToolSelect` between `docx_to_md` and `semantic_search` toggles between the `.docx` dropzone (`#scriptFileSection`) and the Directory Search panel (`#scriptDirSection`, `#scriptDirInput`, `#browseDirBtn`, `#scriptQueryInput`, `#scriptTopKSelect`). [x]
  2. Clicking `#browseDirBtn` invokes `api.pick_directory()` and populates `#scriptDirInput`. [x]
  3. Running `semantic_search` displays Markdown-formatted top matches in `#scriptOutputArea` and `initMockApi()` supports `semantic_search` and `pick_directory()`. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (1 new test + 167 existing = 168/168 overall suite passing)

---

### Task 13: Extensible Script Runner & Pandoc DOCX-to-MD (`src/script_runner.py`, `tests/test_script_runner.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/script_runner.py`, `tests/test_script_runner.py`
- **Acceptance Criteria**:
  1. `ScriptToolError`, `TOOL_REGISTRY`, and `list_tools()` implemented with `docx_to_md` metadata. [x]
  2. `resolve_pandoc_path()` checks `PANDOC_PATH`, `LOCALAPPDATA\Pandoc\pandoc.exe`, `shutil.which("pandoc")`, or raises `ScriptToolError`. [x]
  3. `convert_docx_to_md()` supports `file_path` and `file_base64` (stripping `data:...;base64,` prefix, decoding into `TemporaryDirectory`), runs Pandoc (`-f docx -t gfm --wrap=none`), and raises `ScriptToolError` on invalid input or non-zero exit. [x]
  4. `run_tool()` dispatches `docx_to_md` case-insensitively and raises `ScriptToolError` for unknown `tool_id`. [x]
  5. Strict TDD: 12 unit tests in `tests/test_script_runner.py` written first and passing. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (12/12 new tests passing, 112/112 overall suite passing)

---

### Task 14: Bridge & CLI Parity for Script Tools (`src/api_bridge.py`, `src/cli.py`, `tests/test_api_bridge.py`, `tests/test_cli.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/api_bridge.py`, `src/cli.py`, `tests/test_api_bridge.py`, `tests/test_cli.py`
- **Acceptance Criteria**:
  1. `ApiBridge.get_script_tools()` returns `script_runner.list_tools()`. [x]
  2. `ApiBridge.run_script_tool(tool_id, file_base64, filename)` invokes `script_runner.run_tool(...)`, returns `{"success": True, "output": ..., "error": None}`, and catches `ScriptToolError` / unexpected exceptions. [x]
  3. `src/cli.py` adds `--list-scripts`, `--script <tool_id>`, and `--file <path>` flags with validation and exit code 0/1 handling. [x]
  4. Strict TDD: 9 new tests in `tests/test_api_bridge.py` and `tests/test_cli.py` written first and passing. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (9/9 new tests passing, 121/121 overall suite passing)

---

### Task 15: Frontend "Scripts" Tab UI (`src/web/index.html`, `tests/test_api_bridge.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`frontend-engineering`)
- **Files**: `src/web/index.html`, `tests/test_api_bridge.py`
- **Acceptance Criteria**:
  1. Added 3rd top navigation tab button (`data-tab="scripts-tab"`) and `#scripts-tab` panel in `src/web/index.html` preserving dark theme (`#121212`), `#e0e0e0` text, `#2d2d2d` borders, `type="button"` on all buttons, and zero horizontal overflow. [x]
  2. Added Tool Selector (`#scriptToolSelect`, `#scriptToolDesc`), File Selector / Dropzone (`#scriptDropzone`, `#scriptFileInput`, `#scriptFileInfo`, `#clearScriptFileBtn`) with dynamic `accept` attribute and `FileReader.readAsDataURL`, Run Script button (`#runScriptBtn`) with `#scriptStatusIndicator` & `#scriptErrorBanner`, and `#scriptOutputArea` with `#copyScriptOutputBtn`. [x]
  3. Updated `initMockApi()` with `get_script_tools()` and `run_script_tool(...)`, and called `loadScriptTools()` during `DOMContentLoaded`. [x]
  4. Added `test_frontend_html_contains_scripts_tab_and_bridge_calls` in `tests/test_api_bridge.py`. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (1/1 new test passing, 122/122 overall suite passing)

---

### Task 19: Auto-Start Ollama App on Startup (`src/app.py`, `tests/test_launcher.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/app.py`, `tests/test_launcher.py`
- **Acceptance Criteria**:
  1. `resolve_ollama_app_path() -> Optional[Path]` resolves `OLLAMA_APP_PATH` env var -> `%LOCALAPPDATA%\Programs\Ollama\ollama app.exe` -> `shutil.which("ollama")`. [x]
  2. `ensure_ollama_running(client=None, timeout_seconds=4.0) -> bool` checks if Ollama is reachable; if not, launches `ollama app.exe` detached (`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`) and polls `/api/tags` briefly until ready or timeout expires. Never crashes startup if Ollama exe is missing. [x]
  3. `main()` invokes `ensure_ollama_running()` before `webview.start()` (skipped on `--headless`). [x]
  4. Strict TDD: Unit tests cover already-running short-circuit, detached launch + poll, and missing-exe graceful fallback. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (18/18 launcher tests passing, 179/179 overall suite passing)

---

### Task 20: Semantic Search Speedup — Embedding Cache & `keep_alive` (`src/ollama_client.py`, `src/semantic_search.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/ollama_client.py`, `src/semantic_search.py`, `tests/test_ollama_client.py`, `tests/test_semantic_search.py`
- **Acceptance Criteria**:
  1. `OllamaClient.embed(..., keep_alive: Optional[str] = None)` includes `"keep_alive": keep_alive` in `/api/embed` payload when provided. [x]
  2. `src/semantic_search.py` caches entry embeddings per `(model, normalized_name)` in memory (with `clear_embedding_cache()` helper for tests) so repeat searches only embed uncached entries + the query. [x]
  3. `search_directory()` passes `keep_alive="30m"` so `all-minilm` stays loaded between searches. [x]
  4. Strict TDD: Unit tests verify cache hit avoids re-embedding entries and `keep_alive` is forwarded. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (7 new tests + 179 existing = 186/186 overall suite passing)

---

### Task 21: EXE Icon Extractor Engine & CLI/Bridge Parity (`src/icon_extractor.py`, `src/script_runner.py`, `src/api_bridge.py`, `src/cli.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/icon_extractor.py`, `src/script_runner.py`, `src/api_bridge.py`, `src/cli.py`, `tests/test_icon_extractor.py`, `tests/test_script_runner.py`, `tests/test_api_bridge.py`, `tests/test_cli.py`
- **Acceptance Criteria**:
  1. `src/icon_extractor.py` parses `RT_GROUP_ICON` and `RT_ICON` via `pefile`, writing `.ico` files to `<exe_parent>/<exe_stem>_icon/` for sizes `>= min_size` (default `100`, with fallback to largest available icon if none meet `min_size`, plus a combined multi-size `_all.ico`). [x]
  2. Register `exe_icon_extractor` in `src/script_runner.py` (`input_mode: "exe_file"`). [x]
  3. Add `ApiBridge.pick_file(file_types)` and extend `run_script_tool` with `exe_path` and `min_size`. [x]
  4. Add `--exe` and `--min-size` flags to `src/cli.py` for `--script exe_icon_extractor`. [x]
  5. Strict TDD: Unit tests cover PE icon parsing, output directory naming, `min_size` filtering & fallback, bridge, and CLI. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (18 new tests + 186 existing = 204/204 overall suite passing)

---

### Task 22: Frontend Scripts Tab EXE Icon Extractor UI (`src/web/index.html`, `tests/test_api_bridge.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`frontend-engineering`)
- **Files**: `src/web/index.html`, `tests/test_api_bridge.py`
- **Acceptance Criteria**:
  1. Add `#scriptExeSection` (shown when `input_mode === "exe_file"`) with `#scriptExeInput`, `#browseExeBtn` (`api.pick_file(...)`), and `#scriptMinSizeSelect` (`100`, `128`, `0` for All sizes). [x]
  2. Update `initMockApi()` and add HTML test in `tests/test_api_bridge.py`. [x]
- **Quality Gates**:
  - Working-Run Verification: `[x]` (1 new test + 204 existing = 205/205 overall suite passing)

---

### Task 23: Strip CLI Bars Text Cleaner Tool (`src/text_cleaner.py`, `src/script_runner.py`, `src/api_bridge.py`, `src/cli.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/text_cleaner.py`, `src/script_runner.py`, `src/api_bridge.py`, `src/cli.py`, `tests/test_text_cleaner.py`, `tests/test_script_runner.py`, `tests/test_api_bridge.py`, `tests/test_cli.py`
- **Acceptance Criteria**:
  1. `src/text_cleaner.py` implements `strip_cli_bars(text: str) -> str` removing leading box-drawing vertical bars (`┃`, `│`, `▏`, `▎`, `▍`, `▌`, `┆`, `┇`, `┊`, `┋`), turning bar-only lines into `""`, dedenting bar-lines while preserving nested indentation, keeping non-bar lines intact, preserving LF line breaks, and returning `""` for empty input. [x]
  2. Register `strip_cli_bars` in `src/script_runner.py` (`input_mode: "text"`) and dispatch in `run_tool(..., text="")`. [x]
  3. Update `ApiBridge.run_script_tool(..., text="")` to forward `text` while preserving backward compatibility. [x]
  4. Add `--text` flag and non-TTY stdin support in `src/cli.py` for `--script strip_cli_bars`. [x]
  5. Strict TDD: Unit tests written first covering `strip_cli_bars`, registry/dispatch, bridge forwarding, and CLI `--text`/stdin/error paths. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (12 new tests + 205 existing = 217/217 overall suite passing)

---

### Task 24: Frontend Scripts Tab Text Cleaner UI (`src/web/index.html`, `tests/test_api_bridge.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`frontend-engineering`)
- **Files**: `src/web/index.html`, `tests/test_api_bridge.py`
- **Acceptance Criteria**:
  1. Add `#scriptTextSection` (shown when `input_mode === "text"` or `id === "strip_cli_bars"`) with `#scriptTextInput` (`rows="10"`) and `#clearScriptTextBtn` (`type="button"`). [x]
  2. Update `onScriptToolChange()` to toggle `#scriptDirSection`, `#scriptExeSection`, `#scriptTextSection`, and `#scriptFileSection` exclusively. [x]
  3. Update `runScriptBtn` handler to validate non-empty text and call `api.run_script_tool(toolId, '', '', '', '', 3, '', 100, textVal)`. [x]
  4. Update `initMockApi()` to include `strip_cli_bars` and handle `text` mode in `run_script_tool(...)`. [x]
  5. Add `test_frontend_html_contains_text_cleaner_ui_and_bridge_calls` in `tests/test_api_bridge.py`. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (1 new test + 217 existing = 218/218 overall suite passing)

---

### Task 26: Voice Engine (`src/voice_engine.py`, `tests/test_voice_engine.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/voice_engine.py`, `tests/test_voice_engine.py`
- **Acceptance Criteria**:
  1. `VoiceEngine` wraps `onnx_asr` (`istupakov/tinyasr-onnx`, `en-es-it-pt`, `int4`, `CPUExecutionProvider`) + `silero` VAD + `sounddevice` 16kHz mono stream. [x]
  2. Background daemon loading (`start_background_load()`), Start/Stop Listening with VAD silence gating and flush-on-stop, transcript buffer (`get_state`, `clear_transcript`), and `transcribe_file`. [x]
  3. Strict TDD with mocked loader and audio stream. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (9/9 unit tests passing)

---

### Task 27: Transcript Cleanup Client, Bridge, Startup Hook & CLI Parity
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`)
- **Files**: `src/voice_cleanup.py`, `src/api_bridge.py`, `src/app.py`, `src/cli.py`, `.env.example`, `tests/test_voice_cleanup.py`, `tests/test_api_bridge.py`, `tests/test_cli.py`, `tests/test_launcher.py`
- **Acceptance Criteria**:
  1. `clean_transcript(...)` supports `"ollama"` (`OllamaClient`) and `"api"` (OpenAI-compatible `CLEANUP_API_*` with `OCR_API_*` fallback from env/`.env`). [x]
  2. `ApiBridge` exposes `get_voice_state`, `start_voice_listening`, `stop_voice_listening`, `clear_voice_transcript`, `get_default_cleanup_prompt`, `cleanup_voice_transcript`. [x]
  3. `src/app.py:main()` starts background TinyASR load before opening window (skipped in `--headless`/`--dry-run`). [x]
  4. `src/cli.py` adds `--transcribe` and `--cleanup-transcript` / `--cleanup-provider`. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (23 new tests; 251/251 overall suite passing)

---

### Task 28: Frontend Voice Tab UI (`src/web/index.html`, `tests/test_api_bridge.py`)
- **Status**: `[x]`
- **Owner**: `developer` (`frontend-engineering`)
- **Files**: `src/web/index.html`, `tests/test_api_bridge.py`
- **Acceptance Criteria**:
  1. Add top-level **Voice** tab with live status badge (`Loading TinyASR...` / `Ready` / `Listening...` / `Error`) and **Start / Stop Listening** toggle button. [x]
  2. Dual text boxes: Box 1 raw plaintext transcript (`Copy` + `Clear`), Box 2 cleaned output (`Copy`). [x]
  3. Optional LLM cleanup controls: provider dropdown (`Local Ollama` / `Cloud API (.env)`), collapsible/editable cleanup system prompt, **Clean Up Transcript** button. [x]
  4. Light polling only while loading or listening; preserves manual edits. [x]
- **Quality Gates**:
  - Working-Run Verification: `[x]` (1 new test + 251 existing = 252/252 overall suite passing)

---

### Task 29: MP3 Audio File Upload & Transcription in Voice Tab
- **Status**: `[x]`
- **Owner**: `developer` (`backend-engineering`, `frontend-engineering`)
- **Files**: `src/voice_engine.py`, `src/api_bridge.py`, `src/web/index.html`, `tests/test_voice_engine.py`, `tests/test_api_bridge.py`
- **Acceptance Criteria**:
  1. Added `resolve_ffmpeg_path()` (`FFMPEG_PATH` -> WinGet Links -> `shutil.which("ffmpeg")`) and `decode_audio_to_float32()` in `src/voice_engine.py`. [x]
  2. Updated `VoiceEngine.transcribe_file()` to validate existence, load models synchronously, decode non-`.wav` audio (e.g. `.mp3`) via ffmpeg + Silero VAD segmentation, and preserve `.wav` direct recognition behavior. [x]
  3. Added `ApiBridge.transcribe_voice_file(file_base64, filename, file_path)` stripping data-URI prefixes into a `TemporaryDirectory` with sanitized suffix. [x]
  4. Added `Upload MP3` button (`#uploadVoiceMp3Btn`), hidden `#voiceMp3Input`, `FileReader.readAsDataURL` upload flow, error/empty-speech handling, and `initMockApi()` support in `src/web/index.html`. [x]
  5. Strict TDD: 12 new tests added in `tests/test_voice_engine.py` and `tests/test_api_bridge.py`. [x]
- **Quality Gates**:
  - TDD Red-Green-Refactor: `[x]`
  - Working-Run Verification: `[x]` (12 new tests + 252 existing = 264/264 overall suite passing)
