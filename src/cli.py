"""Command-line interface (CLI) for General LLM.

Provides command-line capabilities for listing tasks and models, executing
built-in and custom tasks with ephemeral system prompt overrides, and adding
new custom tasks.
"""

from __future__ import annotations

import argparse
import base64
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from src import script_runner
from src.api_bridge import ApiBridge
from src.ocr_api_client import OCRApiClient
from src.ollama_client import OllamaClient, OllamaError
from src.script_runner import ScriptToolError
from src.task_manager import TaskManager
from src.voice_cleanup import VoiceCleanupError, clean_transcript
from src.voice_engine import VoiceEngine


def build_parser() -> argparse.ArgumentParser:
    """Construct and return the command-line argument parser.

    Returns:
        Configured argparse.ArgumentParser instance.
    """
    parser = argparse.ArgumentParser(
        prog="General LLM CLI",
        description="Command-line interface for General LLM task runner and model management.",
    )
    parser.add_argument(
        "--list-tasks",
        action="store_true",
        help="List all available tasks (built-in and custom).",
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="List installed Ollama models.",
    )
    parser.add_argument(
        "--task",
        type=str,
        default=None,
        help="Name of the task to execute (e.g. 'summarize', 'generation').",
    )
    parser.add_argument(
        "--input",
        "--prompt",
        dest="input_text",
        type=str,
        default=None,
        help="Input text or prompt for task execution.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Model name to run with Ollama (defaults to first available or 'llama3.2').",
    )
    parser.add_argument(
        "--system-prompt",
        type=str,
        default=None,
        help="Ephemeral system prompt override for task execution or prompt for --add-task.",
    )
    parser.add_argument(
        "--add-task",
        action="store_true",
        help="Add a new custom task.",
    )
    parser.add_argument(
        "--name",
        type=str,
        default=None,
        help="Name of the new task (required with --add-task).",
    )
    parser.add_argument(
        "--desc",
        "--description",
        dest="desc",
        type=str,
        default="",
        help="Description of the new task.",
    )
    parser.add_argument(
        "--image",
        type=str,
        default=None,
        help="Optional path to an image file for multimodal or OCR tasks.",
    )
    parser.add_argument(
        "--ocr-provider",
        choices=["ollama", "api"],
        default="ollama",
        help="OCR backend provider when running the OCR task (default: ollama).",
    )
    parser.add_argument(
        "--list-scripts",
        action="store_true",
        help="List all registered local script tools.",
    )
    parser.add_argument(
        "--script",
        type=str,
        default=None,
        help="ID of the local script tool to execute (e.g. 'docx_to_md').",
    )
    parser.add_argument(
        "--file",
        type=str,
        default=None,
        help="Path to input file for --script execution.",
    )
    parser.add_argument(
        "--dir",
        dest="directory",
        type=str,
        default=None,
        help="Target directory path for --script semantic_search.",
    )
    parser.add_argument(
        "--query",
        type=str,
        default=None,
        help="Search query string for --script semantic_search.",
    )
    parser.add_argument(
        "--top-k",
        dest="top_k",
        type=int,
        default=3,
        help="Maximum number of results for --script semantic_search (default: 3).",
    )
    parser.add_argument(
        "--exe",
        dest="exe",
        type=str,
        default=None,
        help="Path to Windows .exe file for --script exe_icon_extractor.",
    )
    parser.add_argument(
        "--min-size",
        dest="min_size",
        type=int,
        default=100,
        help="Minimum icon width/height threshold in pixels (default: 100).",
    )
    parser.add_argument(
        "--text",
        dest="text",
        type=str,
        default=None,
        help="Raw text input for --script strip_cli_bars (reads stdin if omitted and piped).",
    )
    parser.add_argument(
        "--transcribe",
        dest="transcribe",
        type=str,
        default=None,
        help="Path to an audio file to transcribe offline using TinyASR.",
    )
    parser.add_argument(
        "--cleanup-transcript",
        dest="cleanup_transcript",
        type=str,
        default=None,
        help="Raw transcript text to clean up via local Ollama or cloud API.",
    )
    parser.add_argument(
        "--cleanup-provider",
        dest="cleanup_provider",
        choices=["ollama", "api"],
        default="ollama",
        help="LLM backend provider for --cleanup-transcript (default: ollama).",
    )
    return parser


def handle_list_tasks(task_manager: TaskManager) -> int:
    """Print formatted list of all available tasks.

    Args:
        task_manager: TaskManager instance.

    Returns:
        Exit code 0.
    """
    tasks = task_manager.list_tasks()
    print("Available tasks:")
    for task in tasks:
        tag = "[built-in]" if task.get("is_builtin") else "[custom]"
        name = task.get("name", "Unknown")
        desc = task.get("description", "")
        print(f"  - {name} {tag}: {desc}")
    return 0


def handle_list_models(ollama_client: OllamaClient) -> int:
    """Query and print available models or diagnostic message.

    Args:
        ollama_client: OllamaClient instance.

    Returns:
        Exit code 0.
    """
    models = ollama_client.list_models()
    if models:
        print("Available models:")
        for model in models:
            print(f"  - {model}")
    else:
        err = ollama_client.last_error or "Ollama daemon unreachable or no models installed."
        print(f"No models found. Ollama may be unreachable: {err}")
    return 0


def handle_add_task(
    task_manager: TaskManager,
    name: Optional[str],
    desc: str,
    system_prompt: Optional[str],
) -> int:
    """Add a new custom task to the task repository.

    Args:
        task_manager: TaskManager instance.
        name: Name for the custom task.
        desc: Description of the task.
        system_prompt: Base system prompt for the task.

    Returns:
        0 on success, 1 on validation or storage error.
    """
    if not name or not name.strip():
        sys.stderr.write("Error: --name is required when adding a task.\n")
        return 1

    if not system_prompt or not system_prompt.strip():
        sys.stderr.write("Error: --system-prompt is required when adding a task.\n")
        return 1

    try:
        created_task = task_manager.add_task(
            name=name.strip(),
            description=desc.strip() if desc else "",
            system_prompt=system_prompt.strip(),
        )
        print(f"Successfully added task '{created_task['name']}'.")
        return 0
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


def handle_run_task(
    task_manager: TaskManager,
    ollama_client: OllamaClient,
    task_name: str,
    input_text: Optional[str],
    model: Optional[str],
    system_prompt_override: Optional[str],
    image_path: Optional[str] = None,
    ocr_provider: str = "ollama",
    ocr_api_client: Optional[OCRApiClient] = None,
) -> int:
    """Execute a task using ApiBridge (routing to OllamaClient or OCRApiClient).

    Args:
        task_manager: TaskManager instance.
        ollama_client: OllamaClient instance.
        task_name: Name of the task to execute.
        input_text: Text input or user prompt.
        model: Model name override or None for auto-selection.
        system_prompt_override: Ephemeral system prompt override.
        image_path: Optional path to an image file.
        ocr_provider: OCR backend provider ('ollama' or 'api').
        ocr_api_client: Optional OCRApiClient instance.

    Returns:
        0 on success, 1 on validation, connection, or execution error.
    """
    image_base64 = ""
    if image_path:
        img_file = Path(image_path)
        if not img_file.is_file():
            sys.stderr.write(f"Error: Image file not found: {image_path}\n")
            return 1
        try:
            image_base64 = base64.b64encode(img_file.read_bytes()).decode("ascii")
        except OSError as exc:
            sys.stderr.write(f"Error: Failed to read image file '{image_path}': {exc}\n")
            return 1

    bridge = ApiBridge(
        ollama_client=ollama_client,
        task_manager=task_manager,
        ocr_api_client=ocr_api_client if ocr_api_client is not None else OCRApiClient(),
    )
    result = bridge.run_task(
        task_name=task_name,
        model=model or "",
        system_prompt=system_prompt_override or "",
        input_text=input_text or "",
        image_base64=image_base64,
        ocr_provider=ocr_provider,
    )
    if not result.get("success"):
        sys.stderr.write(f"Error: {result.get('error', 'Task execution failed.')}\n")
        return 1

    print(result.get("output", ""))
    return 0


def handle_list_scripts() -> int:
    """Print formatted list of all registered local script tools.

    Returns:
        Exit code 0.
    """
    tools = script_runner.list_tools()
    print("Available script tools:")
    for tool in tools:
        tool_id = tool.get("id", "unknown")
        name = tool.get("name", "Unknown")
        desc = tool.get("description", "")
        print(f"  - {tool_id} ({name}): {desc}")
    return 0


def handle_run_script(
    tool_id: str,
    file_path: Optional[str],
    directory: Optional[str] = None,
    query: Optional[str] = None,
    top_k: int = 3,
    exe_path: Optional[str] = None,
    min_size: int = 100,
    text: Optional[str] = None,
) -> int:
    """Execute a local script tool against a file path, directory search, .exe file, or text.

    Args:
        tool_id: Registered script tool ID.
        file_path: Path to input file (for file-based scripts).
        directory: Target directory path (for semantic_search).
        query: Search query string (for semantic_search).
        top_k: Maximum number of matches to return (for semantic_search).
        exe_path: Path to Windows .exe file (for exe_icon_extractor).
        min_size: Minimum icon dimension threshold (for exe_icon_extractor).
        text: Raw text input (for strip_cli_bars).

    Returns:
        0 on success, 1 on validation or execution error.
    """
    normalized_id = tool_id.strip().lower()
    if normalized_id == "strip_cli_bars":
        if text is not None:
            payload = text
        elif not sys.stdin.isatty():
            payload = sys.stdin.read()
        else:
            sys.stderr.write(
                "Error: --text or piped stdin is required when running --script strip_cli_bars.\n"
            )
            return 1
        try:
            output = script_runner.run_tool(tool_id=tool_id, text=payload)
        except ScriptToolError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 1
        print(output)
        return 0

    if normalized_id == "semantic_search":
        if not directory or not directory.strip():
            sys.stderr.write("Error: --dir is required when running --script semantic_search.\n")
            return 1
        if not query or not query.strip():
            sys.stderr.write("Error: --query is required when running --script semantic_search.\n")
            return 1
        try:
            output = script_runner.run_tool(
                tool_id=tool_id,
                directory=directory,
                query=query,
                top_k=top_k,
            )
        except ScriptToolError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 1
        print(output)
        return 0

    if normalized_id == "exe_icon_extractor":
        if not exe_path or not exe_path.strip():
            sys.stderr.write(
                "Error: --exe is required when running --script exe_icon_extractor.\n"
            )
            return 1
        try:
            output = script_runner.run_tool(
                tool_id=tool_id,
                exe_path=exe_path,
                min_size=min_size,
            )
        except ScriptToolError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 1
        print(output)
        return 0

    if not file_path or not file_path.strip():
        sys.stderr.write("Error: --file is required when running --script.\n")
        return 1

    target_file = Path(file_path)
    if not target_file.is_file():
        sys.stderr.write(f"Error: File not found: {file_path}\n")
        return 1

    try:
        output = script_runner.run_tool(tool_id=tool_id, file_path=file_path)
    except ScriptToolError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    print(output)
    return 0


def handle_transcribe(audio_path: str) -> int:
    """Transcribe an audio file offline via VoiceEngine and print the transcript."""
    target = Path(audio_path)
    if not target.is_file():
        sys.stderr.write(f"Error: Audio file not found: {audio_path}\n")
        return 1

    try:
        engine = VoiceEngine()
        transcript = engine.transcribe_file(str(target))
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    print(transcript)
    return 0


def handle_cleanup_transcript(
    text: str,
    provider: str,
    model: Optional[str],
    system_prompt: Optional[str],
    ollama_client: OllamaClient,
) -> int:
    """Clean up a raw transcript via local Ollama or cloud API."""
    try:
        cleaned = clean_transcript(
            text=text,
            provider=provider,
            model=model or "",
            system_prompt=system_prompt or "",
            ollama_client=ollama_client,
        )
    except VoiceCleanupError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    print(cleaned)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point for General LLM command-line runner.

    Args:
        argv: Optional command-line arguments sequence. Defaults to sys.argv[1:].

    Returns:
        Exit code integer (0 for success, non-zero for failure).
    """
    parser = build_parser()
    args_list = list(argv) if argv is not None else sys.argv[1:]

    if not args_list:
        parser.print_help()
        return 0

    args = parser.parse_args(args_list)

    task_manager = TaskManager()
    ollama_client = OllamaClient()

    if args.list_tasks:
        return handle_list_tasks(task_manager)

    if args.list_models:
        return handle_list_models(ollama_client)

    if args.list_scripts:
        return handle_list_scripts()

    if args.transcribe is not None:
        return handle_transcribe(args.transcribe)

    if args.cleanup_transcript is not None:
        return handle_cleanup_transcript(
            text=args.cleanup_transcript,
            provider=args.cleanup_provider,
            model=args.model,
            system_prompt=args.system_prompt,
            ollama_client=ollama_client,
        )

    if args.script:
        return handle_run_script(
            tool_id=args.script,
            file_path=args.file,
            directory=args.directory,
            query=args.query,
            top_k=args.top_k,
            exe_path=args.exe,
            min_size=args.min_size,
            text=args.text,
        )

    if args.add_task:
        return handle_add_task(
            task_manager=task_manager,
            name=args.name,
            desc=args.desc,
            system_prompt=args.system_prompt,
        )

    if args.task:
        return handle_run_task(
            task_manager=task_manager,
            ollama_client=ollama_client,
            task_name=args.task,
            input_text=args.input_text,
            model=args.model,
            system_prompt_override=args.system_prompt,
            image_path=args.image,
            ocr_provider=args.ocr_provider,
            ocr_api_client=OCRApiClient(),
        )

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
