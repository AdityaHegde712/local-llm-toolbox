# Local LLM Toolbox

A lightweight, dark-themed Windows desktop app for local Ollama workflows and everyday developer utilities, with full CLI parity and zero Electron bloat.

## Features

- **Run Task**
  - **Auto-detected Ollama models** (`GET /api/tags`) with refresh and offline fallback.
  - **Built-in tasks**: `Summarize`, `Generation`, and `OCR` (Markdown output).
  - **Ephemeral system prompt editing**: view and tweak any task's system prompt for a single run without altering the saved definition.
  - **Multimodal OCR**: upload, drag-and-drop, or paste (`Ctrl+V`) images using local Ollama vision models (e.g., `qwen2.5vl:3b`) or an optional OpenAI-compatible external API.
  - **Auto-start Ollama**: launches `ollama app.exe` detached on startup if the server is not already running.
- **Extend Tasks**
  - Add and delete custom LLM tasks with persistent storage in `tasks.json`.
- **Scripts (Local Utilities)**
  - **DOCX to Markdown**: converts `.docx` files to GitHub-Flavored Markdown via Pandoc (images ignored).
  - **Directory Semantic Search**: ranks `ls -a` directory contents against 1-2 word queries using `all-minilm` embeddings, cosine similarity, lexical boosting, and an in-memory embedding cache (`keep_alive="30m"`).
  - **EXE Icon Extractor**: extracts `.ico` files (`>=100px` default + multi-size `_all.ico`, with largest-icon fallback) into `<exe_dir>/<exe_name>_icon/`.
  - **Strip CLI Bars**: removes leading box-drawing bars (`┃`, `│`, etc.) and leading whitespace outside fenced code blocks when copying text from CLI tools.

## Requirements

- **Windows 10/11** (uses WebView2 via `pywebview`)
- **Python 3.10+**
- **[Ollama](https://ollama.com/)** installed locally (recommended models below)
- **[Pandoc](https://pandoc.org/)** (optional, required only for `DOCX to Markdown`)

```powershell
# Recommended local models (fits 8 GB VRAM)
ollama pull dolphin3:8b       # Uncensored general/summarization
ollama pull qwen2.5vl:3b      # Local vision / OCR
ollama pull all-minilm        # Fast 45 MB directory semantic search embeddings
```

## Quick Start

```powershell
git clone https://github.com/AdityaHegde712/local-llm-toolbox.git
cd local-llm-toolbox
pip install -r requirements.txt

# Optional: create a Windows Start Menu shortcut
powershell -ExecutionPolicy Bypass -File scripts\install_shortcut.ps1

# Launch the desktop window (detached, closes terminal automatically)
.\run.bat
```

## Optional: External OCR API

To use an OpenAI-compatible cloud vision endpoint for the `OCR` task instead of local Ollama:

```powershell
copy .env.example .env
```

Fill in `OCR_API_BASE_URL`, `OCR_API_KEY`, and `OCR_API_MODEL` in `.env` (gitignored), then select **External OCR API (.env)** in the UI or pass `--ocr-provider api` on the CLI.

## CLI Usage

Every backend feature is usable headlessly via `python -m src.cli`:

```powershell
python -m src.cli --list-tasks
python -m src.cli --list-models
python -m src.cli --task summarize --model dolphin3:8b --input "Your text here"
python -m src.cli --task ocr --model qwen2.5vl:3b --image path\to\image.png
python -m src.cli --list-scripts
python -m src.cli --script docx_to_md --file path\to\doc.docx
python -m src.cli --script semantic_search --dir path\to\folder --query "auth config" --top-k 3
python -m src.cli --script exe_icon_extractor --exe path\to\app.exe --min-size 100
python -m src.cli --script strip_cli_bars --text "┃   Hello"
```

## Testing

```powershell
python -m pytest
```

## Architecture

See [CODEBASE.md](CODEBASE.md) for the component diagram, invariants, and module breakdown.
