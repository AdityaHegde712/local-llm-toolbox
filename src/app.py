"""src/app.py - Desktop Application Entrypoint using Pywebview.
"""
from pathlib import Path
import sys
from typing import Optional, Union

# Ensure project root is in sys.path when executed directly as a script
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import webview

from src.api_bridge import ApiBridge


def get_html_path() -> Path:
    """Return the absolute path to the web UI index.html file."""
    return Path(__file__).resolve().parent / "web" / "index.html"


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
    """Application entrypoint: creates window and starts webview event loop."""
    create_app_window()
    if "--headless" in sys.argv or "--dry-run" in sys.argv:
        return
    webview.start()


if __name__ == "__main__":
    main()
