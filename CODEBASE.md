# CODEBASE.md - General LLM Desktop Application

## 1. System Architecture & Topology

General LLM is a lightweight, local Windows desktop application providing a task-driven interface for GPU-accelerated local LLMs running via Ollama.

```mermaid
graph TD
    User([User]) -->|Click Start Menu Shortcut| Shortcut[General LLM.lnk]
    Shortcut --> RunBat[run.bat]
    RunBat --> App[src/app.py - Pywebview Window]
    App --> WebUI[src/web/index.html - Dark Flat UI]
    WebUI -->|window.pywebview.api| Bridge[src/api_bridge.py]
    Bridge --> TaskMgr[src/task_manager.py]
    Bridge --> OllamaClient[src/ollama_client.py]
    TaskMgr --> TaskFile[(tasks.json - Custom Tasks)]
    OllamaClient -->|HTTP 127.0.0.1:11434| OllamaDaemon[Local Ollama Server]

    UserCLI([Terminal User]) --> CLI[src/cli.py]
    CLI --> TaskMgr
    CLI --> OllamaClient
```

---

## 2. Component Directory

| Component | Path | Responsibility |
| :--- | :--- | :--- |
| **Desktop Launcher** | `src/app.py` | Initializes `pywebview` window (960x720, dark `#121212`), binds `ApiBridge`. |
| **Frontend UI** | `src/web/index.html` | Self-contained single-page UI with "Run Task" and "Extend Tasks" tabs. |
| **API Bridge** | `src/api_bridge.py` | Exposes task execution, model auto-discovery, and task management to JS. |
| **Task Manager** | `src/task_manager.py` | Manages built-in tasks (`Summarize`, `Generation`) and persistent custom tasks in `tasks.json`. |
| **Ollama Client** | `src/ollama_client.py` | Standard-library HTTP client for model tags (`/api/tags`) and generation (`/api/generate`). |
| **CLI Runner** | `src/cli.py` | Complete command-line parity for testing, benchmarking, and headless execution. |
| **Shortcut Installer**| `scripts/install_shortcut.ps1`| PowerShell automation creating Windows Start Menu shortcut (`.lnk`). |
| **Batch Launcher** | `run.bat` | 1-click Windows batch file launching `pythonw` / `python src/app.py`. |

---

## 3. Key Invariants & Architectural Rules

1. **Ephemeral Prompt Mutability**: In the "Run Task" tab, the system prompt populates from the task's base prompt. The user can view and edit it freely for that execution. This does NOT mutate the base task definition.
2. **Zero-Dependency Networking**: `src/ollama_client.py` uses only Python's standard library `urllib.request` and `json`, avoiding third-party networking conflicts on Windows.
3. **CLI-First Parity**: Every capability exposed in the desktop GUI (listing models, listing tasks, adding tasks, running tasks) is available headlessly via `python -m src.cli`.
4. **Built-in Task Protection**: Built-in tasks ("Summarize", "Generation") are protected against deletion or overwrite.
5. **Dark Minimal Flat Theme**: UI strictly adheres to `#121212` background, `#1e1e1e` panels, `#2d2d2d` hairline borders, and `#e0e0e0` text.

---

## 4. Development & Testing Commands

```powershell
# Run the complete test suite (73 tests)
python -m pytest -v

# Run the desktop application
run.bat
# Or via python directly:
python src/app.py

# Install or re-install the Windows Start Menu shortcut
powershell -ExecutionPolicy Bypass -File scripts\install_shortcut.ps1

# CLI Headless Usage:
python -m src.cli --list-tasks
python -m src.cli --list-models
python -m src.cli --task summarize --input "Text to summarize here"
python -m src.cli --task generation --input "Explain quantum computing simply"
python -m src.cli --add-task --name "CodeReview" --desc "Review code" --system-prompt "You are a code reviewer."
```

---

## 5. Verification & Test Coverage Summary

- `tests/test_ollama_client.py`: 16 tests covering initialization, dynamic tags discovery, connection failure fallbacks, and generation error handling.
- `tests/test_task_manager.py`: 13 tests covering built-in templates, immutability, JSON persistence, duplicate validation, and corrupted storage resilience.
- `tests/test_cli.py`: 20 tests covering all CLI flags, aliases, model auto-resolution, ephemeral prompt overrides, and exit codes.
- `tests/test_api_bridge.py`: 18 tests covering all JavaScript bridge methods, validation, and error translation.
- `tests/test_launcher.py`: 6 tests verifying window configuration, `run.bat` syntax, and PowerShell Start Menu shortcut generation.
- **Total**: 73 tests, 100% pass rate.
