# Bug Log (BUGLOG.md)

This log records confirmed behavioral defects observed during working-run verification or user testing.

---

## Bug B-001: Desktop Launcher Fails with ModuleNotFoundError on Direct Script Execution

- **Date**: 2026-11-21
- **Severity**: High (Application Launch Blocker)
- **Component**: App Launcher (`src/app.py`, `run.bat`)

### Observed Behavior
When double-clicking `run.bat` or executing `python src/app.py` directly from the terminal, the application failed immediately with:
`ModuleNotFoundError: No module named 'src'`
Additionally, `run.bat` silently closed its terminal window on error because it lacked error trapping and pause handling, preventing users from seeing the diagnostic traceback.

### Design Vulnerability
1. **Module vs. Script Pathing**: Executing `python src/app.py` directly populates `sys.path[0]` with the script's immediate directory (`src/`), rather than the project root directory. Subsequent absolute package imports such as `from src.api_bridge import ApiBridge` failed because `src` was not resolvable as a top-level package.
2. **Missing Failure Visibility in Batch Script**: `run.bat` invoked the script without checking `%ERRORLEVEL%` and without a terminal pause, causing the command window to exit instantly on failure.

### Structural Resolution
1. **sys.path Root Anchoring in `src/app.py`**:
   Resolved `PROJECT_ROOT` using `Path(__file__).resolve().parent.parent` and prepended it to `sys.path` prior to importing application modules.
2. **Module Execution & Error Trapping in `run.bat`**:
   Updated launcher commands to invoke Python with `-m src.app` (module mode) and added `%ERRORLEVEL%` validation with a user-facing error message and `pause` instruction on failure.
3. **Headless Execution Support**:
   Added a `--headless` / `--dry-run` flag check in `main()` to permit automated subprocess regression testing without opening GUI display windows.

### Design Heuristic
Always anchor `sys.path` to the canonical project root in standalone script entrypoints when package-relative imports (`from src...`) are used, or strictly execute entrypoints as modules via `python -m <module>`. Shell wrappers must always trap exit codes and preserve console output during failures.

### Code Diff
```diff
--- a/src/app.py
+++ b/src/app.py
@@ -1,7 +1,14 @@
 """src/app.py - Desktop Application Entrypoint using Pywebview.
 """
 from pathlib import Path
+import sys
 from typing import Optional, Union
+
+# Ensure project root is in sys.path when executed directly as a script
+PROJECT_ROOT = Path(__file__).resolve().parent.parent
+if str(PROJECT_ROOT) not in sys.path:
+    sys.path.insert(0, str(PROJECT_ROOT))
+
 import webview
 
 from src.api_bridge import ApiBridge
--- a/run.bat
+++ b/run.bat
@@ -4,7 +4,12 @@ cd /d "%~dp0"
 
 where.exe pythonw >nul 2>nul
 if %ERRORLEVEL% EQU 0 (
-    pythonw src/app.py %*
+    pythonw -m src.app %*
 ) else (
-    python src/app.py %*
+    python -m src.app %*
+)
+if %ERRORLEVEL% NEQ 0 (
+    echo.
+    echo [ERROR] Application failed with code %ERRORLEVEL%.
+    pause
 )
```

---

## Bug B-002: Terminal Window Remains Open on Start Menu Launch

- **Date**: 2026-11-29
- **Severity**: Medium (Desktop UX Defect)
- **Component**: App Launcher (`run.bat`)

### Observed Behavior
Launching from Start Menu keeps the spawning cmd.exe terminal window open alongside the GUI app window.

### Design Vulnerability
run.bat invoked `pythonw -m src.app` synchronously, blocking cmd.exe until the GUI process exits.

### Structural Resolution
Switched pythonw invocation in run.bat to `start "" pythonw -m src.app %*` followed by `exit /b 0` so the terminal detaches and closes immediately while the GUI stays open.

### Design Heuristic
Always launch GUI apps with `start "" pythonw` in Windows batch wrappers so the spawning console exits immediately.

### Code Diff
```diff
--- a/run.bat
+++ b/run.bat
@@ -4,7 +4,8 @@ cd /d "%~dp0"
 
 where.exe pythonw >nul 2>nul
 if %ERRORLEVEL% EQU 0 (
-    pythonw -m src.app %*
+    start "" pythonw -m src.app %*
+    exit /b 0
 ) else (
     python -m src.app %*
 )
```
