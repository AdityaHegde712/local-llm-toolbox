"""Offline speech-to-text engine backed by onnx-asr (TinyASR + Silero VAD)."""

from __future__ import annotations

import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

import numpy as np

DEFAULT_REPO_ID = "istupakov/tinyasr-onnx"
DEFAULT_SUBFOLDER = "en-es-it-pt"
DEFAULT_QUANTIZATION = "int4"
DEFAULT_LANGUAGE = "en"
DEFAULT_SAMPLE_RATE = 16000
DEFAULT_CLEANUP_PROMPT = (
    "Clean up this dictated bug report transcript. Fix grammar and punctuation, "
    "remove filler words (um, uh, like, you know), and keep technical terms intact. "
    "Return only the cleaned text with no commentary."
)

_BLOCK_SIZE = 4096
_MIN_VAD_SECONDS = 0.5
_TRAILING_SILENCE_SECONDS = 0.3
_MAX_BUFFER_SECONDS = 30.0
_QUEUE_SENTINEL = object()

ModelLoader = Callable[[], tuple[Any, Any]]
StreamFactory = Callable[..., Any]


def resolve_ffmpeg_path() -> str:
    """Resolve ffmpeg executable path via env var, WinGet Links, or PATH."""
    env_path = os.environ.get("FFMPEG_PATH", "").strip()
    if env_path and Path(env_path).is_file():
        return env_path

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        winget_path = (
            Path(local_app_data) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
        )
        if winget_path.is_file():
            return str(winget_path)

    which_path = shutil.which("ffmpeg")
    if which_path:
        return which_path

    raise RuntimeError(
        "ffmpeg executable not found. Install ffmpeg or set FFMPEG_PATH."
    )


def decode_audio_to_float32(
    audio_path: str | Path,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> np.ndarray:
    """Decode an audio file to mono float32 PCM samples using ffmpeg."""
    path = Path(audio_path)
    ffmpeg_path = resolve_ffmpeg_path()
    cmd = [
        ffmpeg_path,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(path),
        "-f",
        "f32le",
        "-acodec",
        "pcm_f32le",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=False, timeout=120)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"ffmpeg failed to decode audio: {err}")
    return np.frombuffer(proc.stdout, dtype=np.float32)


def _extract_text(result: Any) -> str:
    """Normalize an onnx-asr recognition result to a stripped string."""
    if result is None:
        return ""
    if hasattr(result, "text"):
        return str(result.text).strip()
    return str(result).strip()


def _to_mono_float32(samples: Any) -> np.ndarray:
    """Convert an incoming audio chunk to a 1D float32 numpy array."""
    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim == 2:
        if arr.shape[1] == 1:
            return arr[:, 0].copy()
        return arr.mean(axis=1).astype(np.float32, copy=False)
    return arr.reshape(-1).copy()


class VoiceEngine:
    """Thread-safe offline voice dictation engine using TinyASR and Silero VAD."""

    def __init__(
        self,
        repo_id: str = DEFAULT_REPO_ID,
        subfolder: str = DEFAULT_SUBFOLDER,
        quantization: str = DEFAULT_QUANTIZATION,
        language: str = DEFAULT_LANGUAGE,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        model_loader: ModelLoader | None = None,
        stream_factory: StreamFactory | None = None,
    ) -> None:
        self.repo_id = repo_id
        self.subfolder = subfolder
        self.quantization = quantization
        self.language = language
        self.sample_rate = sample_rate
        self._model_loader = model_loader or self._default_model_loader
        self._stream_factory = stream_factory or self._default_stream_factory

        self._lock = threading.Lock()
        self.status: str = "unloaded"
        self.last_error: str | None = None
        self._asr_model: Any = None
        self._vad_model: Any = None
        self._transcript_chunks: list[str] = []

        self._load_thread: threading.Thread | None = None
        self._worker_thread: threading.Thread | None = None
        self._audio_queue: queue.Queue[Any] = queue.Queue()
        self._stream: Any = None

    def _default_model_loader(self) -> tuple[Any, Any]:
        """Lazy-import onnx_asr and load TinyASR plus Silero VAD on CPU."""
        import onnx_asr

        asr_model = onnx_asr.load_model(
            self.repo_id,
            subfolder=self.subfolder,
            quantization=self.quantization,
            providers=["CPUExecutionProvider"],
        )
        vad_model = onnx_asr.load_vad("silero", providers=["CPUExecutionProvider"])
        return asr_model, vad_model

    @staticmethod
    def _default_stream_factory(**kwargs: Any) -> Any:
        """Lazy-import sounddevice and open an InputStream."""
        import sounddevice as sd

        return sd.InputStream(**kwargs)

    def _load_models(self) -> None:
        try:
            asr_model, vad_model = self._model_loader()
        except Exception as exc:
            with self._lock:
                self.status = "error"
                self.last_error = str(exc)
            return

        with self._lock:
            self._asr_model = asr_model
            self._vad_model = vad_model
            self.status = "ready"
            self.last_error = None

    def _ensure_loaded_sync(self) -> None:
        """Ensure ASR and VAD models are loaded before synchronous operations."""
        thread_to_join: threading.Thread | None = None
        with self._lock:
            if self.status == "ready" and self._asr_model is not None:
                return
            if self.status == "loading" and self._load_thread is not None:
                thread_to_join = self._load_thread
            else:
                self.status = "loading"
                self.last_error = None

        if thread_to_join is not None:
            thread_to_join.join()
        else:
            self._load_models()

        with self._lock:
            if self.status != "ready" or self._asr_model is None:
                raise RuntimeError(self.last_error or f"Voice model unavailable (status: {self.status}).")

    def start_background_load(self) -> None:
        """Start loading ASR and VAD models on a daemon thread (idempotent)."""
        with self._lock:
            if self.status in ("loading", "ready", "listening"):
                return
            self.status = "loading"
            self.last_error = None
            thread = threading.Thread(target=self._load_models, daemon=True)
            self._load_thread = thread
        thread.start()

    def start_listening(self) -> dict[str, Any]:
        """Open the microphone stream and begin transcribing speech segments."""
        with self._lock:
            if self.status == "listening":
                return {"success": True, "error": None}
            if self.status != "ready":
                return {
                    "success": False,
                    "error": f"Voice model is not ready (status: {self.status}).",
                }
            self._audio_queue = queue.Queue()

        def _audio_callback(indata: Any, frames: int, time_info: Any, status: Any) -> None:
            del frames, time_info, status
            self._audio_queue.put(_to_mono_float32(indata))

        try:
            stream = self._stream_factory(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=_BLOCK_SIZE,
                callback=_audio_callback,
            )
            stream.start()
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)
            return {"success": False, "error": str(exc)}

        worker = threading.Thread(target=self._worker_loop, daemon=True)
        with self._lock:
            self._stream = stream
            self._worker_thread = worker
            self.status = "listening"
            self.last_error = None
        worker.start()
        return {"success": True, "error": None}

    def stop_listening(self) -> dict[str, Any]:
        """Stop the microphone stream and flush remaining buffered speech."""
        with self._lock:
            stream = self._stream
            worker = self._worker_thread
            audio_queue = self._audio_queue
            self._stream = None
            self._worker_thread = None

        if stream is not None:
            try:
                stream.stop()
            finally:
                if hasattr(stream, "close"):
                    stream.close()

        if worker is not None:
            audio_queue.put(_QUEUE_SENTINEL)
            worker.join(timeout=10.0)

        with self._lock:
            if self.status != "error":
                self.status = "ready"
        return {"success": True, "error": None}

    def _worker_loop(self) -> None:
        buffer = np.empty(0, dtype=np.float32)
        min_vad_samples = int(self.sample_rate * _MIN_VAD_SECONDS)

        while True:
            item = self._audio_queue.get()
            if item is _QUEUE_SENTINEL:
                break
            if isinstance(item, np.ndarray) and item.size > 0:
                buffer = np.concatenate([buffer, item]) if buffer.size > 0 else item

            if buffer.size >= min_vad_samples:
                buffer = self._process_buffer(buffer, flush=False)

        if buffer.size > 0:
            self._process_buffer(buffer, flush=True)

    def _process_buffer(self, buffer: np.ndarray, *, flush: bool) -> np.ndarray:
        """Run VAD over buffer and transcribe completed speech segments."""
        with self._lock:
            asr_model = self._asr_model
            vad_model = self._vad_model

        if asr_model is None or vad_model is None or buffer.size == 0:
            return np.empty(0, dtype=np.float32)

        try:
            segments = list(vad_model.segment(buffer, sample_rate=self.sample_rate))
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)
            return np.empty(0, dtype=np.float32) if flush else buffer

        trailing_samples = int(self.sample_rate * _TRAILING_SILENCE_SECONDS)
        max_samples = int(self.sample_rate * _MAX_BUFFER_SECONDS)

        if not segments:
            if flush:
                return np.empty(0, dtype=np.float32)
            # Keep a short silence tail to preserve speech onset context.
            keep = int(self.sample_rate * _MIN_VAD_SECONDS)
            return buffer[-keep:] if buffer.size > keep else buffer

        consumed = 0
        for start_s, end_s in segments:
            start_idx = max(0, int(start_s * self.sample_rate))
            end_idx = min(buffer.size, int(end_s * self.sample_rate))
            if end_idx <= start_idx:
                continue

            is_complete = flush or (end_idx <= buffer.size - trailing_samples) or (buffer.size >= max_samples)
            if not is_complete:
                return buffer[start_idx:]

            segment_audio = buffer[start_idx:end_idx]
            try:
                result = asr_model.recognize(
                    segment_audio,
                    sample_rate=self.sample_rate,
                    language=self.language,
                )
            except Exception as exc:
                with self._lock:
                    self.last_error = str(exc)
            else:
                text = _extract_text(result)
                if text:
                    with self._lock:
                        self._transcript_chunks.append(text)
            consumed = end_idx

        if flush:
            return np.empty(0, dtype=np.float32)
        return buffer[consumed:]

    def get_state(self) -> dict[str, Any]:
        """Return a thread-safe snapshot of engine status and transcript."""
        with self._lock:
            chunks = list(self._transcript_chunks)
            status = self.status
            error = self.last_error
        return {
            "status": status,
            "error": error,
            "is_listening": status == "listening",
            "transcript": " ".join(chunks),
            "transcript_chunks": chunks,
            "model": f"TinyASR {self.subfolder} ({self.quantization})",
        }

    def clear_transcript(self) -> None:
        """Clear all accumulated transcript chunks."""
        with self._lock:
            self._transcript_chunks.clear()

    def transcribe_file(self, audio_path: str | Path) -> str:
        """Synchronously load models if needed and transcribe an audio file."""
        path = Path(audio_path)
        if not path.is_file():
            raise FileNotFoundError(f"Audio file not found: {path}")

        self._ensure_loaded_sync()
        with self._lock:
            asr_model = self._asr_model
            vad_model = self._vad_model

        if path.suffix.lower() == ".wav":
            result = asr_model.recognize(str(path), language=self.language)
            return _extract_text(result)

        audio = decode_audio_to_float32(path, sample_rate=self.sample_rate)
        if audio.size == 0:
            return ""

        segments = list(vad_model.segment(audio, sample_rate=self.sample_rate))
        if not segments:
            return ""

        parts: list[str] = []
        for start_s, end_s in segments:
            start_idx = max(0, int(start_s * self.sample_rate))
            end_idx = min(audio.size, int(end_s * self.sample_rate))
            if end_idx <= start_idx:
                continue
            seg_audio = audio[start_idx:end_idx]
            result = asr_model.recognize(
                seg_audio,
                sample_rate=self.sample_rate,
                language=self.language,
            )
            text = _extract_text(result)
            if text:
                parts.append(text)
        return " ".join(parts)
