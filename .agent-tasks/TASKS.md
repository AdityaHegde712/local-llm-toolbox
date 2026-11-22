# TASKS.md - Task Ledger

## Current Status
- Active Task: Completed (All tasks delivered)
- Total Tasks: 7
- Completed Tasks: 7/7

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
