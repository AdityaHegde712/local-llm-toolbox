"""API bridge exposing backend LLM and Task management capabilities to pywebview."""

from __future__ import annotations

import base64
import logging
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import webview

from src import script_runner
from src.ocr_api_client import OCRApiClient, OCRApiError
from src.ollama_client import OllamaClient, OllamaError
from src.script_runner import ScriptToolError
from src.task_manager import TaskManager
from src.voice_cleanup import (
    DEFAULT_CLEANUP_PROMPT,
    CloudTextClient,
    VoiceCleanupError,
    clean_transcript,
)
from src.voice_engine import VoiceEngine

logger = logging.getLogger(__name__)


def _strip_data_uri_prefix(image_base64: str) -> str:
    """Strip an optional data:image/...;base64, prefix and surrounding whitespace."""
    cleaned = image_base64.strip()
    if cleaned.startswith("data:image/") and ";base64," in cleaned:
        return cleaned.split(";base64,", 1)[1].strip()
    return cleaned


class ApiBridge:
    """Bridge interface between pywebview JavaScript frontend and Python backend services.

    Methods on this class are directly invokable from JavaScript via `window.pywebview.api`.
    """

    def __init__(
        self,
        ollama_client: Optional[OllamaClient] = None,
        task_manager: Optional[TaskManager] = None,
        ocr_api_client: Optional[OCRApiClient] = None,
        voice_engine: Optional[VoiceEngine] = None,
        cloud_text_client: Optional[CloudTextClient] = None,
    ) -> None:
        """Initialize ApiBridge with backend clients and voice services.

        Args:
            ollama_client: Optional injected OllamaClient. Defaults to a new OllamaClient().
            task_manager: Optional injected TaskManager. Defaults to a new TaskManager().
            ocr_api_client: Optional injected OCRApiClient. Defaults to a new OCRApiClient().
            voice_engine: Optional injected VoiceEngine. Defaults to a new VoiceEngine().
            cloud_text_client: Optional injected CloudTextClient. Defaults to a new CloudTextClient().
        """
        self.ollama_client = ollama_client if ollama_client is not None else OllamaClient()
        self.task_manager = task_manager if task_manager is not None else TaskManager()
        self.ocr_api_client = ocr_api_client if ocr_api_client is not None else OCRApiClient()
        self.voice_engine = voice_engine if voice_engine is not None else VoiceEngine()
        self.cloud_text_client = (
            cloud_text_client if cloud_text_client is not None else CloudTextClient()
        )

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
        image_base64: str = "",
        ocr_provider: str = "ollama",
    ) -> Dict[str, Any]:
        """Execute an LLM or OCR task with ephemeral prompt overrides and optional image input.

        Args:
            task_name: Name of the task to execute.
            model: Target Ollama model name (auto-detected if empty).
            system_prompt: Ephemeral system prompt override. Falls back to base task prompt if empty.
            input_text: User prompt or text input.
            image_base64: Optional base64-encoded image (raw or data URI).
            ocr_provider: OCR backend provider ('ollama' or 'api').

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

        normalized_task = task_name.strip().lower()

        # Check required input for Summarize task
        if normalized_task == "summarize":
            if not input_text or not input_text.strip():
                return {
                    "success": False,
                    "output": "",
                    "error": "Input text cannot be blank for Summarize task.",
                }

        clean_b64 = _strip_data_uri_prefix(image_base64) if image_base64 else ""
        effective_system_prompt = (
            system_prompt if (system_prompt and system_prompt.strip()) else task.get("system_prompt", "")
        )
        prompt_payload = input_text if input_text is not None else ""

        if normalized_task == "ocr":
            if not clean_b64:
                return {
                    "success": False,
                    "output": "",
                    "error": "An image is required for the OCR task.",
                }

            if (ocr_provider or "ollama").strip().lower() == "api":
                try:
                    output = self.ocr_api_client.extract_markdown(
                        image_base64=clean_b64,
                        system_prompt=effective_system_prompt,
                        user_prompt=prompt_payload,
                    )
                    return {
                        "success": True,
                        "output": output,
                        "error": None,
                    }
                except OCRApiError as exc:
                    logger.warning("External OCR API failed for task '%s': %s", task_name, exc)
                    return {
                        "success": False,
                        "output": "",
                        "error": str(exc),
                    }
                except Exception as exc:
                    logger.exception("Unexpected error executing OCR API task '%s': %s", task_name, exc)
                    return {
                        "success": False,
                        "output": "",
                        "error": f"Execution error: {exc}",
                    }

            selected_model = model.strip() if model else ""
            if not selected_model:
                available_models = self.ollama_client.list_models()
                vision_models = [
                    m for m in available_models if "vl" in m.lower() or "vision" in m.lower()
                ]
                if vision_models:
                    selected_model = vision_models[0]
                elif available_models:
                    selected_model = available_models[0]
                else:
                    selected_model = "qwen2.5vl:3b"

            prompt_payload = (
                prompt_payload if prompt_payload.strip() else "Extract all text from this image as Markdown."
            )
        else:
            # Model selection: explicit -> first available -> "llama3.2" fallback
            selected_model = model.strip() if model else ""
            if not selected_model:
                available_models = self.ollama_client.list_models()
                selected_model = available_models[0] if available_models else "llama3.2"

        try:
            generate_kwargs: Dict[str, Any] = {
                "model": selected_model,
                "prompt": prompt_payload,
                "system_prompt": effective_system_prompt,
            }
            if clean_b64:
                generate_kwargs["images"] = [clean_b64]

            output = self.ollama_client.generate(**generate_kwargs)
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

    def get_script_tools(self) -> List[Dict[str, str]]:
        """Retrieve metadata for all registered local script tools.

        Returns:
            List of script tool dictionaries with id, name, description, and accept.
        """
        return script_runner.list_tools()

    def pick_directory(self) -> Dict[str, Any]:
        """Open a native folder selection dialog using pywebview.

        Returns:
            Dictionary with 'success' (bool), 'path' (str), and 'error' (str or None).
        """
        window = webview.active_window()
        if window is None:
            return {
                "success": False,
                "path": "",
                "error": "No active window available.",
            }

        file_dialog_cls = getattr(webview, "FileDialog", None)
        folder_dialog = (
            getattr(file_dialog_cls, "FOLDER", None)
            if file_dialog_cls is not None
            else None
        )
        if folder_dialog is None:
            folder_dialog = getattr(webview, "FOLDER_DIALOG", None)

        try:
            selected = window.create_file_dialog(folder_dialog)
        except Exception as exc:
            logger.warning("Failed to open directory picker: %s", exc)
            return {
                "success": False,
                "path": "",
                "error": str(exc),
            }

        if not selected:
            return {
                "success": False,
                "path": "",
                "error": "Selection cancelled.",
            }

        return {
            "success": True,
            "path": str(selected[0]),
            "error": None,
        }

    def pick_file(self, file_types: Optional[List[str]] = None) -> Dict[str, Any]:
        """Open a native file selection dialog and return the chosen file path.

        Args:
            file_types: Optional list of file filter strings for the dialog.

        Returns:
            Dictionary with 'success' (bool), 'path' (str), and 'error' (str or None).
        """
        window = webview.active_window()
        if window is None:
            return {
                "success": False,
                "path": "",
                "error": "No active window available.",
            }

        file_dialog_cls = getattr(webview, "FileDialog", None)
        open_dialog = (
            getattr(file_dialog_cls, "OPEN", None)
            if file_dialog_cls is not None
            else None
        )
        if open_dialog is None:
            open_dialog = getattr(webview, "OPEN_DIALOG", None)

        try:
            if file_types:
                selected = window.create_file_dialog(
                    open_dialog, file_types=tuple(file_types)
                )
            else:
                selected = window.create_file_dialog(open_dialog)
        except Exception as exc:
            logger.warning("Failed to open file picker: %s", exc)
            return {
                "success": False,
                "path": "",
                "error": str(exc),
            }

        if not selected:
            return {
                "success": False,
                "path": "",
                "error": "Selection cancelled.",
            }

        return {
            "success": True,
            "path": str(selected[0]),
            "error": None,
        }

    def run_script_tool(
        self,
        tool_id: str,
        file_base64: str = "",
        filename: str = "",
        directory: str = "",
        query: str = "",
        top_k: int = 3,
        exe_path: str = "",
        min_size: int = 100,
        text: str = "",
    ) -> Dict[str, Any]:
        """Execute a registered local script tool with file, directory, exe, or text inputs.

        Args:
            tool_id: Identifier of the registered script tool.
            file_base64: Base64-encoded file payload (raw or data URI).
            filename: Original filename for extension/stem context.
            directory: Target directory path for directory-search tools.
            query: Search query string for directory-search tools.
            top_k: Maximum number of results to return for directory-search tools.
            exe_path: Path to Windows .exe file for exe_icon_extractor.
            min_size: Minimum icon dimension threshold for exe_icon_extractor.
            text: Raw text payload for text-processing tools (e.g. strip_cli_bars).

        Returns:
            Dictionary with 'success' (bool), 'output' (str), and 'error' (str or None).
        """
        try:
            normalized_id = tool_id.strip().lower()
            run_kwargs: Dict[str, Any] = {
                "tool_id": tool_id,
                "file_base64": file_base64,
                "filename": filename,
            }
            if (
                normalized_id == "semantic_search"
                or directory
                or query
                or top_k != 3
            ):
                run_kwargs["directory"] = directory
                run_kwargs["query"] = query
                run_kwargs["top_k"] = top_k

            if (
                normalized_id == "exe_icon_extractor"
                or exe_path
                or min_size != 100
            ):
                run_kwargs["exe_path"] = exe_path
                run_kwargs["min_size"] = min_size

            if normalized_id == "strip_cli_bars" or text:
                run_kwargs["text"] = text

            output = script_runner.run_tool(**run_kwargs)
            return {
                "success": True,
                "output": output,
                "error": None,
            }
        except ScriptToolError as exc:
            logger.warning("Script tool '%s' failed: %s", tool_id, exc)
            return {
                "success": False,
                "output": "",
                "error": str(exc),
            }
        except Exception as exc:
            logger.exception("Unexpected error executing script tool '%s': %s", tool_id, exc)
            return {
                "success": False,
                "output": "",
                "error": str(exc),
            }

    def get_voice_state(self) -> Dict[str, Any]:
        """Return a thread-safe snapshot of voice engine status and transcript."""
        return self.voice_engine.get_state()

    def start_voice_listening(self) -> Dict[str, Any]:
        """Start capturing microphone audio for live voice dictation."""
        return self.voice_engine.start_listening()

    def stop_voice_listening(self) -> Dict[str, Any]:
        """Stop microphone capture and flush pending audio segments."""
        return self.voice_engine.stop_listening()

    def clear_voice_transcript(self) -> Dict[str, Any]:
        """Clear accumulated voice transcript chunks."""
        self.voice_engine.clear_transcript()
        return {"success": True, "error": None}

    def transcribe_voice_file(
        self,
        file_base64: str = "",
        filename: str = "audio.mp3",
        file_path: str = "",
    ) -> Dict[str, Any]:
        """Transcribe an uploaded base64 audio payload or local audio file path."""
        cleaned_b64 = (file_base64 or "").strip()
        cleaned_path = (file_path or "").strip()

        if not cleaned_b64 and not cleaned_path:
            return {
                "success": False,
                "output": "",
                "error": "No audio file provided.",
            }

        try:
            if cleaned_b64:
                if cleaned_b64.startswith("data:") and ";base64," in cleaned_b64:
                    cleaned_b64 = cleaned_b64.split(";base64,", 1)[1].strip()
                audio_bytes = base64.b64decode(cleaned_b64)
                raw_suffix = Path(filename or "audio.mp3").suffix.lower()
                suffix = raw_suffix if raw_suffix and all(c.isalnum() or c == "." for c in raw_suffix) else ".mp3"
                with tempfile.TemporaryDirectory() as tmp_dir:
                    temp_path = Path(tmp_dir) / f"upload{suffix}"
                    temp_path.write_bytes(audio_bytes)
                    text = self.voice_engine.transcribe_file(temp_path)
            else:
                text = self.voice_engine.transcribe_file(cleaned_path)

            return {
                "success": True,
                "output": text,
                "error": None,
            }
        except Exception as exc:
            logger.warning("Failed to transcribe voice file '%s': %s", filename or cleaned_path, exc)
            return {
                "success": False,
                "output": "",
                "error": str(exc),
            }

    def get_default_cleanup_prompt(self) -> str:
        """Return the default system prompt used for transcript cleanup."""
        return DEFAULT_CLEANUP_PROMPT

    def cleanup_voice_transcript(
        self,
        text: str,
        provider: str = "ollama",
        model: str = "",
        system_prompt: str = "",
    ) -> Dict[str, Any]:
        """Clean up a raw transcript using local Ollama or external Cloud API."""
        try:
            output = clean_transcript(
                text=text,
                provider=provider,
                model=model,
                system_prompt=system_prompt,
                ollama_client=self.ollama_client,
                cloud_client=self.cloud_text_client,
            )
            return {
                "success": True,
                "output": output,
                "error": None,
            }
        except VoiceCleanupError as exc:
            logger.warning("Transcript cleanup failed: %s", exc)
            return {
                "success": False,
                "output": "",
                "error": str(exc),
            }
        except Exception as exc:
            logger.exception("Unexpected error during transcript cleanup: %s", exc)
            return {
                "success": False,
                "output": "",
                "error": str(exc),
            }
