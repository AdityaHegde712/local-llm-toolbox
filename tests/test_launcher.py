"""tests/test_launcher.py - Unit tests for Desktop App Launcher and OS Integration.
"""
from pathlib import Path
import subprocess
import sys
from unittest.mock import MagicMock, patch
import pytest

from src.api_bridge import ApiBridge


def test_app_create_app_window_parameters():
    """Verify create_app_window initializes webview with required configuration."""
    from src.app import create_app_window, get_html_path

    html_path = get_html_path()
    assert html_path.exists(), f"Frontend HTML file does not exist at {html_path}"
    assert html_path.name == "index.html"

    with patch("src.app.webview.create_window") as mock_create_window:
        mock_window = MagicMock()
        mock_create_window.return_value = mock_window

        window = create_app_window()

        mock_create_window.assert_called_once()
        _, kwargs = mock_create_window.call_args

        assert kwargs.get("title") == "General LLM"
        assert kwargs.get("url") == str(html_path.resolve())
        assert isinstance(kwargs.get("js_api"), ApiBridge)
        assert kwargs.get("width") == 960
        assert kwargs.get("height") == 720
        assert kwargs.get("min_size") == (800, 600)
        assert kwargs.get("background_color") == "#121212"
        assert window == mock_window


def test_app_create_app_window_dependency_injection():
    """Verify custom bridge and html_path can be injected into create_app_window."""
    from src.app import create_app_window

    custom_bridge = MagicMock(spec=ApiBridge)
    custom_path = Path("custom/path/index.html")

    with patch("src.app.webview.create_window") as mock_create_window:
        create_app_window(api_bridge=custom_bridge, html_path=custom_path)
        _, kwargs = mock_create_window.call_args

        assert kwargs.get("js_api") is custom_bridge
        assert kwargs.get("url") == str(custom_path.resolve())


def test_app_main_entrypoint():
    """Verify main() creates the window and starts the webview event loop."""
    from src.app import main

    with patch("src.app.create_app_window") as mock_create_win, \
         patch("src.app.webview.start") as mock_start:
        mock_window = MagicMock()
        mock_create_win.return_value = mock_window

        main()

        mock_create_win.assert_called_once()
        mock_start.assert_called_once()


def test_run_bat_structure():
    """Verify run.bat exists, changes to project root, and launches src.app."""
    project_root = Path(__file__).resolve().parent.parent
    run_bat = project_root / "run.bat"

    assert run_bat.exists(), "run.bat must exist in project root"
    content = run_bat.read_text(encoding="utf-8").strip()

    assert "@echo off" in content.lower()
    assert "%~dp0" in content, "run.bat should switch directory using %~dp0"
    assert "src.app" in content or "src/app.py" in content or "src\\app.py" in content
    assert "python" in content.lower()
    assert "[ERROR]" in content, "run.bat should provide error messaging"
    assert "pause" in content.lower(), "run.bat should pause on failure to display error"


def test_run_bat_detaches_pythonw_regression():
    """Verify run.bat launches pythonw detached and exits immediately.

    Regression test for defect B-002: launching from Start Menu kept the spawning
    cmd.exe window open because pythonw -m src.app was invoked synchronously.
    """
    project_root = Path(__file__).resolve().parent.parent
    run_bat = project_root / "run.bat"
    content = run_bat.read_text(encoding="utf-8")

    assert 'start "" pythonw -m src.app %*' in content, (
        "run.bat must launch pythonw detached using 'start \"\" pythonw -m src.app %*'"
    )
    assert "exit /b 0" in content.lower(), (
        "run.bat must exit immediately with 'exit /b 0' after detaching pythonw"
    )


def test_direct_script_execution_regression():
    """Verify executing src/app.py directly does not fail with ModuleNotFoundError.

    Regression test for defect B-001: when launched directly via 'python src/app.py',
    sys.path[0] is set to src/, causing 'from src.api_bridge' to raise ModuleNotFoundError.
    """
    project_root = Path(__file__).resolve().parent.parent
    app_path = project_root / "src" / "app.py"

    cmd = [sys.executable, str(app_path), "--headless"]
    result = subprocess.run(
        cmd,
        cwd=str(project_root),
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert "ModuleNotFoundError: No module named 'src'" not in result.stderr
    assert result.returncode == 0, f"Script failed with output: {result.stdout}\n{result.stderr}"


def test_install_shortcut_ps1_script_content():
    """Verify scripts/install_shortcut.ps1 defines required COM object and paths."""
    project_root = Path(__file__).resolve().parent.parent
    script_path = project_root / "scripts" / "install_shortcut.ps1"

    assert script_path.exists(), "scripts/install_shortcut.ps1 must exist"
    content = script_path.read_text(encoding="utf-8")

    assert "WScript.Shell" in content
    assert "Start Menu" in content
    assert "General LLM.lnk" in content
    assert "TargetPath" in content
    assert "WorkingDirectory" in content
    assert "Description" in content
    assert "General LLM Desktop Assistant" in content


def test_install_shortcut_ps1_execution(tmp_path):
    """Verify executing scripts/install_shortcut.ps1 actually creates a valid .lnk file."""
    project_root = Path(__file__).resolve().parent.parent
    script_path = project_root / "scripts" / "install_shortcut.ps1"

    # Run PowerShell script pointing to tmp_path as ShortcutDirectory
    cmd = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", str(script_path),
        "-ShortcutDirectory", str(tmp_path),
        "-ProjectRoot", str(project_root)
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    assert result.returncode == 0, f"PowerShell failed: {result.stderr}\nOutput: {result.stdout}"

    created_lnk = tmp_path / "General LLM.lnk"
    assert created_lnk.exists(), f"Shortcut file was not created: {created_lnk}"
    assert created_lnk.stat().st_size > 0


def test_resolve_ollama_app_path_env_var(tmp_path, monkeypatch):
    """Verify resolve_ollama_app_path prioritizes OLLAMA_APP_PATH when it exists."""
    from src.app import resolve_ollama_app_path

    custom_exe = tmp_path / "custom_ollama.exe"
    custom_exe.write_text("dummy", encoding="utf-8")

    monkeypatch.setenv("OLLAMA_APP_PATH", str(custom_exe))
    assert resolve_ollama_app_path() == custom_exe

    # Non-existent env var path should fall through
    monkeypatch.setenv("OLLAMA_APP_PATH", str(tmp_path / "missing.exe"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_local"))
    with patch("src.app.shutil.which", return_value=None):
        assert resolve_ollama_app_path() is None


def test_resolve_ollama_app_path_localappdata(tmp_path, monkeypatch):
    """Verify resolve_ollama_app_path checks %LOCALAPPDATA%/Programs/Ollama/ollama app.exe."""
    from src.app import resolve_ollama_app_path

    monkeypatch.delenv("OLLAMA_APP_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    exe_path = tmp_path / "Programs" / "Ollama" / "ollama app.exe"
    exe_path.parent.mkdir(parents=True, exist_ok=True)
    exe_path.write_text("dummy", encoding="utf-8")

    assert resolve_ollama_app_path() == exe_path


def test_resolve_ollama_app_path_shutil_which(tmp_path, monkeypatch):
    """Verify resolve_ollama_app_path falls back to shutil.which('ollama')."""
    from src.app import resolve_ollama_app_path

    monkeypatch.delenv("OLLAMA_APP_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    which_exe = str(tmp_path / "ollama.exe")

    with patch("src.app.shutil.which", return_value=which_exe) as mock_which:
        result = resolve_ollama_app_path()
        mock_which.assert_called_once_with("ollama")
        assert result == Path(which_exe)


def test_resolve_ollama_app_path_none_fallback(tmp_path, monkeypatch):
    """Verify resolve_ollama_app_path returns None when no executable is found."""
    from src.app import resolve_ollama_app_path

    monkeypatch.delenv("OLLAMA_APP_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    with patch("src.app.shutil.which", return_value=None):
        assert resolve_ollama_app_path() is None


def test_ensure_ollama_running_already_online():
    """Verify ensure_ollama_running returns True immediately without spawning when online."""
    from src.app import ensure_ollama_running

    mock_client = MagicMock()
    mock_client.last_error = None
    mock_client.list_models.return_value = ["llama3.2:latest"]

    with patch("src.app.subprocess.Popen") as mock_popen:
        result = ensure_ollama_running(client=mock_client)

        assert result is True
        mock_client.list_models.assert_called_once()
        mock_popen.assert_not_called()


def test_ensure_ollama_running_spawns_and_polls_until_ready(tmp_path):
    """Verify ensure_ollama_running spawns detached Popen and polls until last_error is None."""
    from src.app import ensure_ollama_running

    exe_path = tmp_path / "ollama app.exe"
    mock_client = MagicMock()
    call_count = 0

    def list_models_side_effect():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            mock_client.last_error = "Connection refused"
            return []
        mock_client.last_error = None
        return ["llama3.2:latest"]

    mock_client.list_models.side_effect = list_models_side_effect

    expected_flags = (
        getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    )

    with patch("src.app.resolve_ollama_app_path", return_value=exe_path), \
         patch("src.app.subprocess.Popen") as mock_popen, \
         patch("src.app.time.sleep") as mock_sleep:
        result = ensure_ollama_running(
            client=mock_client,
            timeout_seconds=2.0,
            poll_interval=0.1,
        )

        assert result is True
        mock_popen.assert_called_once_with(
            [str(exe_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=expected_flags,
        )
        assert mock_client.list_models.call_count == 3
        assert mock_sleep.call_count >= 1


def test_ensure_ollama_running_returns_false_when_exe_missing():
    """Verify ensure_ollama_running returns False gracefully when executable is not found."""
    from src.app import ensure_ollama_running

    mock_client = MagicMock()
    mock_client.last_error = "Connection refused"
    mock_client.list_models.return_value = []

    with patch("src.app.resolve_ollama_app_path", return_value=None), \
         patch("src.app.subprocess.Popen") as mock_popen:
        result = ensure_ollama_running(client=mock_client)

        assert result is False
        mock_popen.assert_not_called()


def test_ensure_ollama_running_returns_false_on_timeout(tmp_path):
    """Verify ensure_ollama_running returns False without raising if timeout expires."""
    from src.app import ensure_ollama_running

    exe_path = tmp_path / "ollama app.exe"
    mock_client = MagicMock()
    mock_client.last_error = "Still starting"
    mock_client.list_models.return_value = []

    with patch("src.app.resolve_ollama_app_path", return_value=exe_path), \
         patch("src.app.subprocess.Popen") as mock_popen:
        result = ensure_ollama_running(
            client=mock_client,
            timeout_seconds=0.05,
            poll_interval=0.01,
        )

        assert result is False
        mock_popen.assert_called_once()


def test_app_main_calls_ensure_ollama_running(monkeypatch):
    """Verify main() calls ensure_ollama_running before create_app_window and webview.start."""
    from src.app import main

    monkeypatch.setattr(sys, "argv", ["src/app.py"])

    with patch("src.app.ensure_ollama_running") as mock_ensure, \
         patch("src.app.create_app_window") as mock_create_win, \
         patch("src.app.webview.start") as mock_start:
        main()

        mock_ensure.assert_called_once()
        mock_create_win.assert_called_once()
        mock_start.assert_called_once()


def test_app_main_skips_ensure_ollama_running_in_headless(monkeypatch):
    """Verify main() skips ensure_ollama_running and webview.start when --headless is passed."""
    from src.app import main

    monkeypatch.setattr(sys, "argv", ["src/app.py", "--headless"])

    with patch("src.app.ensure_ollama_running") as mock_ensure, \
         patch("src.app.create_app_window") as mock_create_win, \
         patch("src.app.webview.start") as mock_start:
        main()

        mock_ensure.assert_not_called()
        mock_create_win.assert_called_once()
        mock_start.assert_not_called()


def test_app_main_starts_background_voice_load_and_injects_bridge(monkeypatch):
    """Verify main() creates ApiBridge, starts TinyASR background load, and passes bridge to window."""
    from src.app import main

    monkeypatch.setattr(sys, "argv", ["src/app.py"])
    mock_bridge = MagicMock(spec=ApiBridge)
    mock_bridge.voice_engine = MagicMock()

    with patch("src.app.ensure_ollama_running") as mock_ensure, \
         patch("src.app.ApiBridge", return_value=mock_bridge) as mock_bridge_cls, \
         patch("src.app.create_app_window") as mock_create_win, \
         patch("src.app.webview.start") as mock_start:
        main()

        mock_ensure.assert_called_once()
        mock_bridge_cls.assert_called_once()
        mock_bridge.voice_engine.start_background_load.assert_called_once()
        mock_create_win.assert_called_once_with(api_bridge=mock_bridge)
        mock_start.assert_called_once()


def test_app_main_skips_voice_background_load_in_dry_run(monkeypatch):
    """Verify main() skips Ollama check, voice load, and webview.start in --dry-run mode."""
    from src.app import main

    monkeypatch.setattr(sys, "argv", ["src/app.py", "--dry-run"])

    with patch("src.app.ensure_ollama_running") as mock_ensure, \
         patch("src.app.ApiBridge") as mock_bridge_cls, \
         patch("src.app.create_app_window") as mock_create_win, \
         patch("src.app.webview.start") as mock_start:
        main()

        mock_ensure.assert_not_called()
        mock_bridge_cls.assert_not_called()
        mock_create_win.assert_called_once_with()
        mock_start.assert_not_called()

