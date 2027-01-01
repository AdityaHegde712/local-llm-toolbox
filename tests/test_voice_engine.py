"""Unit tests for VoiceEngine."""

from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from src.voice_engine import (
    DEFAULT_CLEANUP_PROMPT,
    DEFAULT_LANGUAGE,
    DEFAULT_QUANTIZATION,
    DEFAULT_REPO_ID,
    DEFAULT_SAMPLE_RATE,
    DEFAULT_SUBFOLDER,
    VoiceEngine,
    decode_audio_to_float32,
    resolve_ffmpeg_path,
)


class FakeAsrModel:
    """Fake ASR model recording recognize calls."""

    def __init__(self, responses: list[Any] | None = None) -> None:
        self.responses = list(responses or ["hello world"])
        self.calls: list[tuple[Any, dict[str, Any]]] = []

    def recognize(self, audio: Any, **kwargs: Any) -> Any:
        self.calls.append((audio, kwargs))
        if not self.responses:
            return ""
        if len(self.responses) == 1:
            return self.responses[0]
        return self.responses.pop(0)


class FakeVadModel:
    """Fake VAD model returning configured (start_s, end_s) segments."""

    def __init__(
        self,
        segments: list[tuple[float, float]] | None = None,
        *,
        one_shot: bool = False,
    ) -> None:
        self.segments = list(segments) if segments is not None else []
        self.one_shot = one_shot
        self.calls: list[tuple[np.ndarray, dict[str, Any]]] = []

    def segment(self, audio: np.ndarray, **kwargs: Any) -> list[tuple[float, float]]:
        self.calls.append((audio, kwargs))
        result = list(self.segments)
        if self.one_shot:
            self.segments = []
        return result


class FakeStream:
    """Fake sounddevice.InputStream-compatible object."""

    def __init__(
        self,
        samplerate: int,
        channels: int,
        dtype: str,
        blocksize: int,
        callback: Callable[[np.ndarray, int, Any, Any], None],
    ) -> None:
        self.samplerate = samplerate
        self.channels = channels
        self.dtype = dtype
        self.blocksize = blocksize
        self.callback = callback
        self.started = False
        self.stopped = False
        self.closed = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.closed = True

    def emit(self, samples: np.ndarray) -> None:
        self.callback(samples, len(samples), None, None)


class FakeTextResult:
    """Fake recognition result object exposing a .text attribute."""

    def __init__(self, text: str) -> None:
        self.text = text


def _wait_until(predicate: Callable[[], bool], timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_default_constants() -> None:
    assert DEFAULT_REPO_ID == "istupakov/tinyasr-onnx"
    assert DEFAULT_SUBFOLDER == "en-es-it-pt"
    assert DEFAULT_QUANTIZATION == "int4"
    assert DEFAULT_LANGUAGE == "en"
    assert DEFAULT_SAMPLE_RATE == 16000
    assert isinstance(DEFAULT_CLEANUP_PROMPT, str)
    assert len(DEFAULT_CLEANUP_PROMPT.strip()) > 0


def test_initial_state_is_unloaded() -> None:
    engine = VoiceEngine(model_loader=lambda: (FakeAsrModel(), FakeVadModel()))
    state = engine.get_state()

    assert state["status"] == "unloaded"
    assert state["error"] is None
    assert state["is_listening"] is False
    assert state["transcript"] == ""
    assert state["transcript_chunks"] == []
    assert state["model"] == "TinyASR en-es-it-pt (int4)"


def test_start_background_load_transitions_to_ready() -> None:
    gate = threading.Event()
    load_calls = 0

    def loader() -> tuple[FakeAsrModel, FakeVadModel]:
        nonlocal load_calls
        load_calls += 1
        gate.wait(timeout=1.0)
        return FakeAsrModel(), FakeVadModel()

    engine = VoiceEngine(model_loader=loader)
    engine.start_background_load()
    # Second call while loading must be idempotent.
    engine.start_background_load()
    assert engine.get_state()["status"] == "loading"

    gate.set()
    assert _wait_until(lambda: engine.get_state()["status"] == "ready")
    # Calling again when already ready must also be idempotent.
    engine.start_background_load()
    assert load_calls == 1
    assert engine.get_state()["error"] is None


def test_start_background_load_sets_error_on_failure() -> None:
    def failing_loader() -> tuple[FakeAsrModel, FakeVadModel]:
        raise RuntimeError("download failed")

    engine = VoiceEngine(model_loader=failing_loader)
    engine.start_background_load()

    assert _wait_until(lambda: engine.get_state()["status"] == "error")
    state = engine.get_state()
    assert state["error"] == "download failed"
    assert state["is_listening"] is False


def test_start_listening_rejects_when_not_ready() -> None:
    engine = VoiceEngine(model_loader=lambda: (FakeAsrModel(), FakeVadModel()))
    result = engine.start_listening()

    assert result["success"] is False
    assert "unloaded" in str(result["error"])
    assert engine.get_state()["is_listening"] is False


def test_listen_vad_speech_transcribe_and_stop_flushes() -> None:
    asr = FakeAsrModel(responses=["  first sentence  "])
    vad = FakeVadModel(segments=[(0.0, 0.5)], one_shot=True)
    created_streams: list[FakeStream] = []

    def stream_factory(**kwargs: Any) -> FakeStream:
        stream = FakeStream(**kwargs)
        created_streams.append(stream)
        return stream

    engine = VoiceEngine(
        model_loader=lambda: (asr, vad),
        stream_factory=stream_factory,
    )
    engine.start_background_load()
    assert _wait_until(lambda: engine.get_state()["status"] == "ready")

    start_res = engine.start_listening()
    assert start_res == {"success": True, "error": None}
    assert engine.get_state()["is_listening"] is True
    assert len(created_streams) == 1
    stream = created_streams[0]
    assert stream.started is True
    assert stream.samplerate == 16000
    assert stream.channels == 1
    assert stream.dtype == "float32"
    assert stream.blocksize == 4096

    # Calling start_listening again while listening is a safe no-op.
    assert engine.start_listening() == {"success": True, "error": None}
    assert len(created_streams) == 1

    # Emit 1 second of audio.
    chunk = np.ones((16000, 1), dtype=np.float32) * 0.1
    stream.emit(chunk)

    stop_res = engine.stop_listening()
    assert stop_res == {"success": True, "error": None}
    assert stream.stopped is True
    assert stream.closed is True

    state = engine.get_state()
    assert state["status"] == "ready"
    assert state["is_listening"] is False
    assert state["transcript"] == "first sentence"
    assert state["transcript_chunks"] == ["first sentence"]
    assert len(asr.calls) == 1
    _, call_kwargs = asr.calls[0]
    assert call_kwargs["sample_rate"] == 16000
    assert call_kwargs["language"] == "en"


def test_silence_skips_asr_recognize() -> None:
    asr = FakeAsrModel(responses=["should not appear"])
    vad = FakeVadModel(segments=[])
    created_streams: list[FakeStream] = []

    def stream_factory(**kwargs: Any) -> FakeStream:
        stream = FakeStream(**kwargs)
        created_streams.append(stream)
        return stream

    engine = VoiceEngine(
        model_loader=lambda: (asr, vad),
        stream_factory=stream_factory,
    )
    engine.start_background_load()
    assert _wait_until(lambda: engine.get_state()["status"] == "ready")

    assert engine.start_listening()["success"] is True
    created_streams[0].emit(np.zeros((16000, 1), dtype=np.float32))
    assert engine.stop_listening()["success"] is True

    assert asr.calls == []
    assert engine.get_state()["transcript"] == ""
    assert engine.get_state()["transcript_chunks"] == []


def test_clear_transcript_empties_buffer() -> None:
    asr = FakeAsrModel(responses=[FakeTextResult("bug report")])
    vad = FakeVadModel(segments=[(0.0, 0.25)])
    created_streams: list[FakeStream] = []

    def stream_factory(**kwargs: Any) -> FakeStream:
        stream = FakeStream(**kwargs)
        created_streams.append(stream)
        return stream

    engine = VoiceEngine(
        model_loader=lambda: (asr, vad),
        stream_factory=stream_factory,
    )
    engine.start_background_load()
    assert _wait_until(lambda: engine.get_state()["status"] == "ready")

    engine.start_listening()
    created_streams[0].emit(np.ones((8000, 1), dtype=np.float32) * 0.2)
    engine.stop_listening()
    assert engine.get_state()["transcript"] == "bug report"

    engine.clear_transcript()
    state = engine.get_state()
    assert state["transcript"] == ""
    assert state["transcript_chunks"] == []


def test_transcribe_file_loads_synchronously_and_returns_text(tmp_path: Path) -> None:
    asr = FakeAsrModel(responses=["  transcribed from file  "])
    vad = FakeVadModel()
    audio_file = tmp_path / "sample.wav"
    audio_file.write_bytes(b"RIFF")

    engine = VoiceEngine(model_loader=lambda: (asr, vad))
    assert engine.get_state()["status"] == "unloaded"

    text = engine.transcribe_file(audio_file)

    assert text == "transcribed from file"
    assert engine.get_state()["status"] == "ready"
    assert len(asr.calls) == 1
    arg, kwargs = asr.calls[0]
    assert arg == str(audio_file)
    assert kwargs["language"] == "en"


def test_resolve_ffmpeg_path_prefers_env_var(tmp_path: Path) -> None:
    fake_ffmpeg = tmp_path / "custom_ffmpeg.exe"
    fake_ffmpeg.write_bytes(b"")

    with patch.dict("os.environ", {"FFMPEG_PATH": str(fake_ffmpeg)}, clear=False):
        with patch("src.voice_engine.shutil.which", return_value="C:/other/ffmpeg.exe"):
            assert resolve_ffmpeg_path() == str(fake_ffmpeg)


def test_resolve_ffmpeg_path_falls_back_to_winget_links(tmp_path: Path) -> None:
    winget_ffmpeg = tmp_path / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
    winget_ffmpeg.parent.mkdir(parents=True)
    winget_ffmpeg.write_bytes(b"")

    with patch.dict(
        "os.environ",
        {"FFMPEG_PATH": "", "LOCALAPPDATA": str(tmp_path)},
        clear=False,
    ):
        with patch("src.voice_engine.shutil.which", return_value=None):
            assert resolve_ffmpeg_path() == str(winget_ffmpeg)


def test_resolve_ffmpeg_path_falls_back_to_which(tmp_path: Path) -> None:
    with patch.dict(
        "os.environ",
        {"FFMPEG_PATH": "", "LOCALAPPDATA": str(tmp_path)},
        clear=False,
    ):
        with patch("src.voice_engine.shutil.which", return_value="C:/bin/ffmpeg.exe"):
            assert resolve_ffmpeg_path() == "C:/bin/ffmpeg.exe"


def test_resolve_ffmpeg_path_raises_when_missing(tmp_path: Path) -> None:
    with patch.dict(
        "os.environ",
        {"FFMPEG_PATH": "", "LOCALAPPDATA": str(tmp_path)},
        clear=False,
    ):
        with patch("src.voice_engine.shutil.which", return_value=None):
            with pytest.raises(RuntimeError, match="ffmpeg executable not found"):
                resolve_ffmpeg_path()


def test_decode_audio_to_float32_returns_numpy_array(tmp_path: Path) -> None:
    audio_file = tmp_path / "clip.mp3"
    audio_file.write_bytes(b"ID3")
    expected = np.array([0.0, 0.25, -0.5, 0.75], dtype=np.float32)

    completed = subprocess.CompletedProcess(
        args=["ffmpeg"],
        returncode=0,
        stdout=expected.tobytes(),
        stderr=b"",
    )
    with patch("src.voice_engine.resolve_ffmpeg_path", return_value="ffmpeg.exe"):
        with patch("src.voice_engine.subprocess.run", return_value=completed) as mock_run:
            result = decode_audio_to_float32(audio_file, sample_rate=16000)

    assert result.dtype == np.float32
    np.testing.assert_allclose(result, expected)
    cmd = mock_run.call_args[0][0]
    assert cmd[0] == "ffmpeg.exe"
    assert "-f" in cmd and "f32le" in cmd
    assert "-ac" in cmd and "1" in cmd
    assert "-ar" in cmd and "16000" in cmd
    assert "pipe:1" in cmd
    assert mock_run.call_args[1]["timeout"] == 120


def test_decode_audio_to_float32_raises_on_nonzero_exit(tmp_path: Path) -> None:
    audio_file = tmp_path / "bad.mp3"
    audio_file.write_bytes(b"bad")

    completed = subprocess.CompletedProcess(
        args=["ffmpeg"],
        returncode=1,
        stdout=b"",
        stderr=b"Invalid data found",
    )
    with patch("src.voice_engine.resolve_ffmpeg_path", return_value="ffmpeg.exe"):
        with patch("src.voice_engine.subprocess.run", return_value=completed):
            with pytest.raises(RuntimeError, match="ffmpeg failed to decode audio"):
                decode_audio_to_float32(audio_file)


def test_transcribe_file_mp3_decodes_and_segments_with_vad(tmp_path: Path) -> None:
    asr = FakeAsrModel(responses=["  first part  ", "", "second part"])
    vad = FakeVadModel(segments=[(0.0, 0.5), (0.6, 0.9), (1.0, 1.5)])
    audio_file = tmp_path / "talk.mp3"
    audio_file.write_bytes(b"ID3")
    decoded = np.linspace(-0.5, 0.5, 32000, dtype=np.float32)

    engine = VoiceEngine(model_loader=lambda: (asr, vad))
    with patch("src.voice_engine.decode_audio_to_float32", return_value=decoded) as mock_decode:
        text = engine.transcribe_file(audio_file)

    assert text == "first part second part"
    assert engine.get_state()["status"] == "ready"
    mock_decode.assert_called_once_with(audio_file, sample_rate=16000)
    assert len(vad.calls) == 1
    assert len(asr.calls) == 3
    for seg_audio, kwargs in asr.calls:
        assert isinstance(seg_audio, np.ndarray)
        assert seg_audio.dtype == np.float32
        assert kwargs["sample_rate"] == 16000
        assert kwargs["language"] == "en"


def test_transcribe_file_missing_raises_file_not_found(tmp_path: Path) -> None:
    missing = tmp_path / "nonexistent.mp3"
    engine = VoiceEngine(model_loader=lambda: (FakeAsrModel(), FakeVadModel()))

    with pytest.raises(FileNotFoundError):
        engine.transcribe_file(missing)
