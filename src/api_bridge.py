"""API bridge exposing backend LLM and Task management capabilities to pywebview."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from src.ollama_client import OllamaClient, OllamaError
from src.task_manager import TaskManager

logger = logging.getLogger(__name__)


class ApiBridge:
    """Bridge interface between pywebview JavaScript frontend and Python backend services.

    Methods on this class are directly invokable from JavaScript via `window.pywebview.api`.
    """

    def __init__(
        self,
        ollama_client: Optional[OllamaClient] = None,
        task_manager: Optional[TaskManager] = None,
    ) -> None:
        """Initialize ApiBridge with OllamaClient and TaskManager.

        Args:
            ollama_client: Optional injected OllamaClient. Defaults to a new OllamaClient().
            task_manager: Optional injected TaskManager. Defaults to a new TaskManager().
        """
        self.ollama_client = ollama_client if ollama_client is not None else OllamaClient()
        self.task_manager = task_manager if task_manager is not None else TaskManager()

    def get_models(self) -> Dict[str, Any]:
        """Fetch available models from local Ollama daemon.

        Returns:
            Dictionary containing:
                - 'models': List of model name strings.
                - 'default': Recommended default model string ('llama3.2' fallback).
                - 'error': Optional error diagnostic message if Ollama is unreachable.
        """
        try:
            models = self.ollama_client.list_models()
            default_model = models[0] if models else "llama3.2"
            return {
                "models": models,
                "default": default_model,
                "error": self.ollama_client.last_error,
            }
        except Exception as exc:
            logger.warning("Unexpected error during get_models: %s", exc)
            return {
                "models": [],
                "default": "llama3.2",
                "error": str(exc),
            }

    def get_tasks(self) -> List[Dict[str, Any]]:
        """Retrieve all registered tasks (built-in and custom).

        Returns:
            List of task dictionaries with name, description, system_prompt, and is_builtin.
        """
        return self.task_manager.list_tasks()

    def add_task(self, name: str, description: str, system_prompt: str) -> Dict[str, Any]:
        """Register a new custom task persisted in tasks.json.

        Args:
            name: Unique name for the task.
            description: Brief description of the task.
            system_prompt: Base system prompt instructing the LLM.

        Returns:
            Dictionary with 'success' (bool), 'task' (dict or None), and 'error' (str or None).
        """
        try:
            created_task = self.task_manager.add_task(
                name=name,
                description=description,
                system_prompt=system_prompt,
            )
            return {
                "success": True,
                "task": created_task,
                "error": None,
            }
        except Exception as exc:
            logger.warning("Failed to add task '%s': %s", name, exc)
            return {
                "success": False,
                "task": None,
                "error": str(exc),
            }

    def delete_task(self, name: str) -> Dict[str, Any]:
        """Delete an existing custom task by name.

        Args:
            name: Name of the custom task to remove.

        Returns:
            Dictionary with 'success' (bool) and 'error' (str or None).
        """
        try:
            deleted = self.task_manager.delete_task(name)
            if deleted:
                return {"success": True, "error": None}
            return {"success": False, "error": f"Task '{name}' not found."}
        except Exception as exc:
            logger.warning("Failed to delete task '%s': %s", name, exc)
            return {"success": False, "error": str(exc)}

    def run_task(
        self,
        task_name: str,
        model: str = "",
        system_prompt: str = "",
        input_text: str = "",
    ) -> Dict[str, Any]:
        """Execute an LLM task with ephemeral prompt overrides and input text.

        Args:
            task_name: Name of the task to execute.
            model: Target Ollama model name (auto-detected if empty).
            system_prompt: Ephemeral system prompt override. Falls back to base task prompt if empty.
            input_text: User prompt or text input.

        Returns:
            Dictionary with 'success' (bool), 'output' (str), and 'error' (str or None).
        """
        task = self.task_manager.get_task(task_name)
        if not task:
            return {
                "success": False,
                "output": "",
                "error": f"Task '{task_name}' not found.",
            }

        # Check required input for Summarize task
        if task_name.strip().lower() == "summarize":
            if not input_text or not input_text.strip():
                return {
                    "success": False,
                    "output": "",
                    "error": "Input text cannot be blank for Summarize task.",
                }

        # Ephemeral system prompt resolution
        effective_system_prompt = (
            system_prompt if (system_prompt and system_prompt.strip()) else task.get("system_prompt", "")
        )

        # Model selection: explicit -> first available -> "llama3.2" fallback
        selected_model = model.strip() if model else ""
        if not selected_model:
            available_models = self.ollama_client.list_models()
            selected_model = available_models[0] if available_models else "llama3.2"

        prompt_payload = input_text if input_text is not None else ""

        try:
            output = self.ollama_client.generate(
                model=selected_model,
                prompt=prompt_payload,
                system_prompt=effective_system_prompt,
            )
            return {
                "success": True,
                "output": output,
                "error": None,
            }
        except OllamaError as exc:
            logger.warning("Ollama execution failed for task '%s': %s", task_name, exc)
            return {
                "success": False,
                "output": "",
                "error": str(exc),
            }
        except Exception as exc:
            logger.exception("Unexpected error executing task '%s': %s", task_name, exc)
            return {
                "success": False,
                "output": "",
                "error": f"Execution error: {exc}",
            }
