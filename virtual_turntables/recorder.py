"""
Grabador de sesiones de DJ (Mix Recorder) en tiempo real.
Guarda la mezcla Master (incluyendo platos, micrófono y sampler) en formato WAV.
"""
import os
import time
import threading
import queue
import numpy as np
import soundfile as sf
from typing import Optional


class SessionRecorder:
    """Graba el flujo Master estéreo en un archivo WAV sin bloquear el hilo de audio."""

    def __init__(self, sample_rate: int = 44100):
        self.sample_rate = sample_rate
        self.is_recording = False
        self.file_path: Optional[str] = None
        self._file: Optional[sf.SoundFile] = None
        self._queue: queue.Queue = queue.Queue(maxsize=200)
        self._thread: Optional[threading.Thread] = None
        self._start_time: float = 0.0

    def start(self, output_dir: str) -> str:
        """Inicia la grabación en un archivo WAV con marca de tiempo."""
        if self.is_recording:
            return self.file_path or ""

        os.makedirs(output_dir, exist_ok=True)
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        self.file_path = os.path.join(output_dir, f"VTT_Mix_{timestamp}.wav")

        self._file = sf.SoundFile(
            self.file_path, mode="w", samplerate=self.sample_rate, channels=2, subtype="PCM_16"
        )
        self.is_recording = True
        self._start_time = time.time()
        self._thread = threading.Thread(target=self._write_loop, daemon=True)
        self._thread.start()
        return self.file_path

    def write_block(self, block: np.ndarray) -> None:
        """Encola un bloque de audio para escritura en disco."""
        if not self.is_recording or block is None:
            return
        try:
            self._queue.put_nowait(block.copy())
        except queue.Full:
            pass

    def _write_loop(self) -> None:
        while self.is_recording or not self._queue.empty():
            try:
                chunk = self._queue.get(timeout=0.2)
                if chunk is None:
                    break
                if self._file is not None:
                    self._file.write(chunk)
            except queue.Empty:
                continue
            except Exception:
                break

        if self._file is not None:
            try:
                self._file.close()
            except Exception:
                pass
            self._file = None

    def stop(self) -> Optional[str]:
        """Detiene la grabación y cierra el archivo."""
        if not self.is_recording:
            return None
        self.is_recording = False
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        return self.file_path

    def get_elapsed_seconds(self) -> float:
        if self.is_recording:
            return time.time() - self._start_time
        return 0.0
