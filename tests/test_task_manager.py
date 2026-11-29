"""Tests for TaskManager in src.task_manager."""

import json
from pathlib import Path
import pytest

from src.task_manager import TaskManager


def test_default_builtin_tasks(tmp_path: Path) -> None:
    """Verifies default built-in tasks ('Summarize', 'Generation', and 'OCR') are present."""
    storage_file = tmp_path / "tasks.json"
    tm = TaskManager(storage_path=storage_file)
    tasks = tm.list_tasks()

    task_names = [t["name"] for t in tasks]
    assert "Summarize" in task_names
    assert "Generation" in task_names
    assert "OCR" in task_names

    summarize = tm.get_task("Summarize")
    assert summarize is not None
    assert summarize["is_builtin"] is True
    assert "summary" in summarize["system_prompt"].lower()
    assert len(summarize["description"]) > 0

    generation = tm.get_task("Generation")
    assert generation is not None
    assert generation["is_builtin"] is True
    assert len(generation["system_prompt"]) > 0
    assert len(generation["description"]) > 0

    ocr = tm.get_task("OCR")
    assert ocr is not None
    assert ocr["is_builtin"] is True
    assert ocr["description"] == "Extract text and structure from an image formatted cleanly as Markdown."
    assert "markdown" in ocr["system_prompt"].lower()
    assert "hallucinat" in ocr["system_prompt"].lower()


def test_task_attributes_structure(tmp_path: Path) -> None:
    """Each task must contain name, description, system_prompt, and is_builtin."""
    tm = TaskManager(storage_path=tmp_path / "tasks.json")
    required_keys = {"name", "description", "system_prompt", "is_builtin"}
    for task in tm.list_tasks():
        assert required_keys.issubset(task.keys())
        assert isinstance(task["name"], str)
        assert isinstance(task["description"], str)
        assert isinstance(task["system_prompt"], str)
        assert isinstance(task["is_builtin"], bool)


def test_get_task_case_insensitive(tmp_path: Path) -> None:
    """get_task retrieves tasks case-insensitively and returns None if not found."""
    tm = TaskManager(storage_path=tmp_path / "tasks.json")

    assert tm.get_task("summarize") is not None
    assert tm.get_task("SUMMARIZE") is not None
    assert tm.get_task("SuMmArIzE")["name"] == "Summarize"

    assert tm.get_task("generation") is not None
    assert tm.get_task("NonExistentTask") is None


def test_get_task_and_list_tasks_immutability(tmp_path: Path) -> None:
    """Modifying dict returned by get_task or list_tasks does not mutate internal state."""
    tm = TaskManager(storage_path=tmp_path / "tasks.json")
    task = tm.get_task("Summarize")
    assert task is not None
    task["system_prompt"] = "HACKED_PROMPT"

    task_fresh = tm.get_task("Summarize")
    assert task_fresh["system_prompt"] != "HACKED_PROMPT"


def test_add_task_success(tmp_path: Path) -> None:
    """Adding a custom task sets is_builtin=False, saves to storage, and returns task dict."""
    storage_file = tmp_path / "tasks.json"
    tm = TaskManager(storage_path=storage_file)

    created = tm.add_task(
        name="Proofread",
        description="Proofread text for grammatical errors.",
        system_prompt="Check grammar and style thoroughly.",
    )

    assert created["name"] == "Proofread"
    assert created["description"] == "Proofread text for grammatical errors."
    assert created["system_prompt"] == "Check grammar and style thoroughly."
    assert created["is_builtin"] is False

    # Listed in tasks
    retrieved = tm.get_task("proofread")
    assert retrieved is not None
    assert retrieved["name"] == "Proofread"
    assert retrieved["is_builtin"] is False

    # Check file exists and contains the custom task
    assert storage_file.exists()
    content = json.loads(storage_file.read_text(encoding="utf-8"))
    assert any(t["name"] == "Proofread" for t in content)


def test_add_task_validation(tmp_path: Path) -> None:
    """add_task rejects empty names, empty prompts, and duplicate names."""
    tm = TaskManager(storage_path=tmp_path / "tasks.json")

    # Empty name
    with pytest.raises(ValueError, match="Task name cannot be empty"):
        tm.add_task(name="", description="desc", system_prompt="prompt")

    with pytest.raises(ValueError, match="Task name cannot be empty"):
        tm.add_task(name="   ", description="desc", system_prompt="prompt")

    # Empty system prompt
    with pytest.raises(ValueError, match="System prompt cannot be empty"):
        tm.add_task(name="ValidName", description="desc", system_prompt="")

    with pytest.raises(ValueError, match="System prompt cannot be empty"):
        tm.add_task(name="ValidName", description="desc", system_prompt="   ")

    # Duplicate of built-in task (case-insensitive)
    with pytest.raises(ValueError, match="already exists"):
        tm.add_task(name="summarize", description="desc", system_prompt="prompt")

    with pytest.raises(ValueError, match="already exists"):
        tm.add_task(name="Generation", description="desc", system_prompt="prompt")

    # Add custom task then duplicate it
    tm.add_task(name="Custom1", description="desc", system_prompt="prompt")
    with pytest.raises(ValueError, match="already exists"):
        tm.add_task(name="custom1", description="desc 2", system_prompt="prompt 2")


def test_custom_tasks_persistence(tmp_path: Path) -> None:
    """Custom tasks persist across re-instantiation of TaskManager."""
    storage_file = tmp_path / "tasks.json"
    tm1 = TaskManager(storage_path=storage_file)
    tm1.add_task(
        name="CodeReview",
        description="Review code for clean architecture.",
        system_prompt="Review the provided code.",
    )

    # Re-instantiate
    tm2 = TaskManager(storage_path=storage_file)
    task = tm2.get_task("codereview")
    assert task is not None
    assert task["name"] == "CodeReview"
    assert task["is_builtin"] is False

    # Built-ins still present
    assert tm2.get_task("Summarize") is not None
    assert tm2.get_task("Generation") is not None


def test_delete_custom_task(tmp_path: Path) -> None:
    """Deleting a custom task removes it from memory and storage."""
    storage_file = tmp_path / "tasks.json"
    tm = TaskManager(storage_path=storage_file)
    tm.add_task("TempTask", "Temp desc", "Temp prompt")

    assert tm.get_task("temptask") is not None

    deleted = tm.delete_task("temptask")
    assert deleted is True
    assert tm.get_task("temptask") is None

    # Check persistence after deletion
    tm2 = TaskManager(storage_path=storage_file)
    assert tm2.get_task("temptask") is None

    # Deleting non-existent task returns False
    assert tm.delete_task("NonExistent") is False


def test_delete_builtin_task_raises_error(tmp_path: Path) -> None:
    """Attempting to delete a built-in task raises ValueError and keeps the task intact."""
    tm = TaskManager(storage_path=tmp_path / "tasks.json")

    with pytest.raises(ValueError, match="Cannot delete built-in task"):
        tm.delete_task("Summarize")

    with pytest.raises(ValueError, match="Cannot delete built-in task"):
        tm.delete_task("generation")

    with pytest.raises(ValueError, match="Cannot delete built-in task"):
        tm.delete_task("ocr")

    assert tm.get_task("Summarize") is not None
    assert tm.get_task("Generation") is not None
    assert tm.get_task("OCR") is not None


def test_corrupted_json_handling(tmp_path: Path) -> None:
    """Corrupted JSON in tasks.json falls back gracefully without crashing."""
    storage_file = tmp_path / "tasks.json"
    storage_file.write_text("{this is not valid json!}", encoding="utf-8")

    tm = TaskManager(storage_path=storage_file)
    tasks = tm.list_tasks()

    # Built-ins must still be accessible
    assert len(tasks) == 3
    assert tm.get_task("Summarize") is not None
    assert tm.get_task("Generation") is not None
    assert tm.get_task("OCR") is not None

    # Can safely add tasks and repair/overwrite storage
    tm.add_task("NewTask", "Desc", "Prompt")
    assert tm.get_task("NewTask") is not None


def test_corrupted_non_list_json_handling(tmp_path: Path) -> None:
    """JSON that is not a list of valid task dicts falls back gracefully."""
    storage_file = tmp_path / "tasks.json"
    storage_file.write_text(json.dumps({"unexpected": "structure"}), encoding="utf-8")

    tm = TaskManager(storage_path=storage_file)
    assert tm.get_task("Summarize") is not None
    assert len(tm.list_tasks()) == 3


def test_corrupted_records_within_list(tmp_path: Path) -> None:
    """Non-dict items or dicts missing required keys are skipped without crashing."""
    storage_file = tmp_path / "tasks.json"
    corrupted_data = [
        123,
        "a string",
        {"name": "Incomplete"},
        {"name": "NoPrompt", "description": "desc"},
        {"name": "ValidTask", "description": "desc", "system_prompt": "prompt"},
    ]
    storage_file.write_text(json.dumps(corrupted_data), encoding="utf-8")

    tm = TaskManager(storage_path=storage_file)
    tasks = tm.list_tasks()
    task_names = [t["name"] for t in tasks]

    assert "ValidTask" in task_names
    assert "Incomplete" not in task_names
    assert "NoPrompt" not in task_names
    assert len(tasks) == 4  # Summarize, Generation, OCR, ValidTask


def test_storage_parent_directory_creation(tmp_path: Path) -> None:
    """TaskManager automatically creates parent directories when saving."""
    nested_storage = tmp_path / "subdir" / "deep" / "custom_tasks.json"
    tm = TaskManager(storage_path=nested_storage)
    tm.add_task("DeepTask", "Deep desc", "Deep prompt")

    assert nested_storage.exists()
    assert tm.get_task("DeepTask") is not None

