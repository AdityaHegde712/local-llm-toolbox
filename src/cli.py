"""Command-line interface (CLI) for General LLM.

Provides command-line capabilities for listing tasks and models, executing
built-in and custom tasks with ephemeral system prompt overrides, and adding
new custom tasks.
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional, Sequence

from src.ollama_client import OllamaClient, OllamaError
from src.task_manager import TaskManager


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
) -> int:
    """Execute a task using OllamaClient.

    Args:
        task_manager: TaskManager instance.
        ollama_client: OllamaClient instance.
        task_name: Name of the task to execute.
        input_text: Text input or user prompt.
        model: Model name override or None for auto-selection.
        system_prompt_override: Ephemeral system prompt override.

    Returns:
        0 on success, 1 on validation, connection, or execution error.
    """
    task = task_manager.get_task(task_name)
    if not task:
        sys.stderr.write(f"Error: Task '{task_name}' not found.\n")
        return 1

    # Validation: Summarize task strictly requires input
    if task_name.strip().lower() == "summarize":
        if input_text is None or not input_text.strip():
            sys.stderr.write("Error: Task 'summarize' requires input text via --input.\n")
            return 1

    prompt = input_text if input_text is not None else ""
    effective_system_prompt = (
        system_prompt_override if system_prompt_override is not None else task.get("system_prompt", "")
    )

    # Model resolution: explicit model -> auto-detect first model -> fallback "llama3.2"
    selected_model = model
    if not selected_model:
        available_models = ollama_client.list_models()
        if available_models:
            selected_model = available_models[0]
        else:
            selected_model = "llama3.2"

    try:
        response = ollama_client.generate(
            model=selected_model,
            prompt=prompt,
            system_prompt=effective_system_prompt,
        )
        print(response)
        return 0
    except OllamaError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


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
        )

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
