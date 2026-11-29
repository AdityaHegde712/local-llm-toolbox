"""Task Manager module for managing built-in and persistent custom LLM tasks."""

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)

BUILTIN_TASKS: List[Dict[str, Any]] = [
    {
        "name": "Summarize",
        "description": "Concise, structured, high-signal summary of input text.",
        "system_prompt": (
            "You are an expert summarizer. Provide a concise, structured, and high-signal "
            "summary of the provided text. Identify key arguments, insights, and actionable "
            "takeaways clearly."
        ),
        "is_builtin": True,
    },
    {
        "name": "Generation",
        "description": "Creative and direct general-purpose text generation without mandatory input text.",
        "system_prompt": (
            "You are a versatile, creative, and precise AI assistant. Follow user instructions "
            "directly, reason step-by-step when appropriate, and produce clear, comprehensive, "
            "and high-quality responses."
        ),
        "is_builtin": True,
    },
    {
        "name": "OCR",
        "description": "Extract text and structure from an image formatted cleanly as Markdown.",
        "system_prompt": (
            "You are a precise OCR assistant. Transcribe all visible text from the provided image "
            "accurately without hallucinating or inventing content. Preserve document structure, "
            "including headings, paragraphs, lists, and tables, and output clean, valid Markdown."
        ),
        "is_builtin": True,
    },
]


class TaskManager:
    """Manages built-in and persistent custom tasks."""

    def __init__(self, storage_path: Optional[Union[str, Path]] = None) -> None:
        """Initialize TaskManager with storage path.

        Args:
            storage_path: Path to tasks.json for custom task persistence.
                          Defaults to 'tasks.json' in current working directory.
        """
        self.storage_path = Path(storage_path) if storage_path is not None else Path("tasks.json")
        self._builtin_tasks: List[Dict[str, Any]] = copy.deepcopy(BUILTIN_TASKS)
        self._custom_tasks: List[Dict[str, Any]] = self._load_custom_tasks()

    def _load_custom_tasks(self) -> List[Dict[str, Any]]:
        """Load custom tasks from the JSON storage file."""
        if not self.storage_path.exists():
            return []

        try:
            raw_text = self.storage_path.read_text(encoding="utf-8")
            data = json.loads(raw_text)
            if not isinstance(data, list):
                logger.warning(
                    "Corrupted tasks storage at %s: root JSON is not a list.",
                    self.storage_path,
                )
                return []

            valid_tasks: List[Dict[str, Any]] = []
            for item in data:
                if (
                    isinstance(item, dict)
                    and isinstance(item.get("name"), str)
                    and isinstance(item.get("description"), str)
                    and isinstance(item.get("system_prompt"), str)
                ):
                    valid_tasks.append(
                        {
                            "name": item["name"],
                            "description": item["description"],
                            "system_prompt": item["system_prompt"],
                            "is_builtin": False,
                        }
                    )
                else:
                    logger.warning("Skipping invalid task record in %s: %s", self.storage_path, item)
            return valid_tasks

        except (json.JSONDecodeError, OSError) as exc:
            logger.warning(
                "Failed to parse tasks storage file %s (%s). Falling back to empty custom tasks.",
                self.storage_path,
                exc,
            )
            return []

    def _save_custom_tasks(self) -> None:
        """Persist custom tasks to the JSON storage file."""
        if self.storage_path.parent:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {
                "name": task["name"],
                "description": task["description"],
                "system_prompt": task["system_prompt"],
                "is_builtin": False,
            }
            for task in self._custom_tasks
        ]
        self.storage_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def list_tasks(self) -> List[Dict[str, Any]]:
        """Return a list of all available tasks (built-in and custom)."""
        all_tasks = self._builtin_tasks + self._custom_tasks
        return copy.deepcopy(all_tasks)

    def get_task(self, name: str) -> Optional[Dict[str, Any]]:
        """Retrieve a task by case-insensitive name match.

        Args:
            name: Task name to find.

        Returns:
            Matching task dict or None.
        """
        lookup = name.strip().lower()
        for task in self._builtin_tasks + self._custom_tasks:
            if task["name"].lower() == lookup:
                return copy.deepcopy(task)
        return None

    def add_task(self, name: str, description: str, system_prompt: str) -> Dict[str, Any]:
        """Create and persist a custom task.

        Args:
            name: Unique name of the task.
            description: Short summary of what the task does.
            system_prompt: Base system prompt for the task.

        Returns:
            The created task dictionary.

        Raises:
            ValueError: If name or system_prompt is empty, or task name already exists.
        """
        clean_name = name.strip()
        clean_desc = description.strip()
        clean_prompt = system_prompt.strip()

        if not clean_name:
            raise ValueError("Task name cannot be empty.")
        if not clean_prompt:
            raise ValueError("System prompt cannot be empty.")

        if self.get_task(clean_name) is not None:
            raise ValueError(f"Task with name '{clean_name}' already exists.")

        new_task: Dict[str, Any] = {
            "name": clean_name,
            "description": clean_desc,
            "system_prompt": clean_prompt,
            "is_builtin": False,
        }

        self._custom_tasks.append(new_task)
        self._save_custom_tasks()
        return copy.deepcopy(new_task)

    def delete_task(self, name: str) -> bool:
        """Delete a custom task by name and update persistent storage.

        Args:
            name: Name of the task to delete.

        Returns:
            True if custom task was found and deleted, False if not found.

        Raises:
            ValueError: If attempting to delete a built-in task.
        """
        lookup = name.strip().lower()

        # Check if attempting to delete a built-in task
        for task in self._builtin_tasks:
            if task["name"].lower() == lookup:
                raise ValueError(f"Cannot delete built-in task '{task['name']}'.")

        # Find and remove custom task
        for index, task in enumerate(self._custom_tasks):
            if task["name"].lower() == lookup:
                del self._custom_tasks[index]
                self._save_custom_tasks()
                return True

        return False
