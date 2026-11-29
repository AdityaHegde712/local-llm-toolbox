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
