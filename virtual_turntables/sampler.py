"""
Módulo de Sampler / Jingles (Cartwall) para disparo rápido de cortinas y efectos.
"""
import os
import threading
import numpy as np
import soundfile as sf
from typing import Dict, Optional


class SamplerEngine:
    """Gestiona 4 pads de audio instantáneo para jingles o efectos de radio/DJ."""

    def __init__(self, sample_rate: int = 44100):
        self.sample_rate = sample_rate
        self.pads: Dict[int, np.ndarray] = {}
        self.pad_names: Dict[int, str] = {}
        self.active_pos: Dict[int, int] = {}
        self.volume: float = 0.85
        self._lock = threading.Lock()

    def load_pad(self, pad_id: int, file_path: str) -> str:
        """Carga un archivo de audio en memoria para un pad (1-4)."""
        data, sr = sf.read(file_path, dtype="float32")
        if data.ndim == 1:
            data = np.column_stack([data, data])
        elif data.shape[1] > 2:
            data = data[:, :2]

        if sr != self.sample_rate and len(data) > 0:
            target_len = int(round(len(data) * self.sample_rate / float(sr)))
            x_old = np.linspace(0, 1, len(data))
            x_new = np.linspace(0, 1, target_len)
            resampled = np.zeros((target_len, 2), dtype=np.float32)
            resampled[:, 0] = np.interp(x_new, x_old, data[:, 0])
            resampled[:, 1] = np.interp(x_new, x_old, data[:, 1])
            data = resampled

        name = os.path.splitext(os.path.basename(file_path))[0]
        with self._lock:
            self.pads[pad_id] = data.astype(np.float32)
            self.pad_names[pad_id] = name
            self.active_pos.pop(pad_id, None)
        return name

    def trigger(self, pad_id: int) -> bool:
        """Dispara o reinicia la reproducción de un pad."""
        with self._lock:
            if pad_id not in self.pads:
                return False
            self.active_pos[pad_id] = 0
            return True

    def stop_pad(self, pad_id: int) -> None:
        with self._lock:
            self.active_pos.pop(pad_id, None)

    def process_block(self, num_frames: int) -> np.ndarray:
        """Mezcla todos los pads activos en un bloque estéreo."""
        out = np.zeros((num_frames, 2), dtype=np.float32)
        with self._lock:
            finished = []
            for pad_id, pos in self.active_pos.items():
                data = self.pads.get(pad_id)
                if data is None:
                    finished.append(pad_id)
                    continue
                rem = len(data) - pos
                take = min(num_frames, rem)
                if take > 0:
                    out[:take] += data[pos:pos + take] * self.volume
                new_pos = pos + take
                if new_pos >= len(data):
                    finished.append(pad_id)
                else:
                    self.active_pos[pad_id] = new_pos
            for pid in finished:
                self.active_pos.pop(pid, None)
        return out
