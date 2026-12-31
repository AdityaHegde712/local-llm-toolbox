"""src/app.py - Desktop Application Entrypoint using Pywebview.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Optional, Union

# Ensure project root is in sys.path when executed directly as a script
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import webview

from src.api_bridge import ApiBridge
from src.ollama_client import OllamaClient


def get_html_path() -> Path:
    """Return the absolute path to the web UI index.html file."""
    return Path(__file__).resolve().parent / "web" / "index.html"


def resolve_ollama_app_path() -> Optional[Path]:
    """Resolve the path to the Ollama desktop/CLI executable.

    Checks in order:
    1. ``OLLAMA_APP_PATH`` environment variable (if non-empty and exists).
    2. ``%LOCALAPPDATA%\\Programs\\Ollama\\ollama app.exe`` (if exists).
    3. ``shutil.which("ollama")`` (if found on PATH).

    Returns:
        Resolved ``Path`` to the executable, or ``None`` if not found.
    """
    env_path = os.environ.get("OLLAMA_APP_PATH", "").strip()
    if env_path:
        candidate = Path(env_path)
        if candidate.exists():
            return candidate

    local_appdata = os.environ.get("LOCALAPPDATA", "").strip()
    if local_appdata:
        candidate = Path(local_appdata) / "Programs" / "Ollama" / "ollama app.exe"
        if candidate.exists():
            return candidate

    which_path = shutil.which("ollama")
    if which_path:
        return Path(which_path)

    return None


def ensure_ollama_running(
    client: Optional[OllamaClient] = None,
    timeout_seconds: float = 4.0,
    poll_interval: float = 0.4,
) -> bool:
    """Ensure the local Ollama daemon is reachable, launching it detached if offline.

    Args:
        client: Optional ``OllamaClient`` instance; defaults to ``OllamaClient(timeout=1.5)``.
        timeout_seconds: Maximum seconds to poll for readiness after spawning.
        poll_interval: Seconds to sleep between readiness polls.

    Returns:
        ``True`` if Ollama is reachable (immediately or after launch), ``False`` otherwise.
    """
    active_client = client if client is not None else OllamaClient(timeout=1.5)
    active_client.list_models()
    if active_client.last_error is None:
        return True

    exe_path = resolve_ollama_app_path()
    if exe_path is None:
        return False

    creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    try:
        subprocess.Popen(
            [str(exe_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creation_flags,
        )
    except OSError:
        return False

    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        time.sleep(poll_interval)
        active_client.list_models()
        if active_client.last_error is None:
            return True

    return False


def create_app_window(
    api_bridge: Optional[ApiBridge] = None,
    html_path: Optional[Union[str, Path]] = None,
) -> webview.Window:
    """Create and configure the desktop application window.

    Args:
        api_bridge: Optional ApiBridge instance; defaults to new ApiBridge().
        html_path: Optional path to index.html; defaults to bundled UI path.

    Returns:
        Configured webview.Window instance.
    """
    bridge = api_bridge if api_bridge is not None else ApiBridge()
    resolved_path = Path(html_path) if html_path is not None else get_html_path()

    window = webview.create_window(
        title="General LLM",
        url=str(resolved_path.resolve()),
        js_api=bridge,
        width=960,
        height=720,
        min_size=(800, 600),
        background_color="#121212",
    )
    return window


def main() -> None:
    """Application entrypoint: ensures Ollama is running, creates window, and starts webview."""
    is_headless = "--headless" in sys.argv or "--dry-run" in sys.argv
    if is_headless:
        create_app_window()
        return
    ensure_ollama_running()
    bridge = ApiBridge()
    bridge.voice_engine.start_background_load()
    create_app_window(api_bridge=bridge)
    webview.start()


if __name__ == "__main__":
    main()
