"""
Módulo de captura y control de micrófono en vivo para Virtual Turntables Pro.
Gestiona captura por InputStream de SoundDevice, ganancia, vúmetro de voz,
modo Push-to-Talk y atenuación automática de la música (Auto-Ducking / Talkover).
"""
import threading
import queue
import numpy as np
import sounddevice as sd
from typing import Optional, List, Tuple, Dict, Any


class MicCapture:
    """Captura de audio de micrófono en tiempo real con Talkover/Auto-Ducking."""

    def __init__(self, sample_rate: int = 44100, blocksize: int = 512):
        self.sample_rate = sample_rate
        self.blocksize = blocksize

        self.device_id: Optional[int] = None
        self.is_mic_open: bool = False
        self.is_push_to_talk: bool = False
        self.monitor_in_headphones: bool = False

        # Volumen y ganancia
        self.volume: float = 1.0  # 0.0 a 2.0
        self.gain_db: float = 0.0  # -12 dB a +18 dB

        # Puerta de ruido (Noise Gate)
        self.gate_enabled: bool = True
        self.gate_threshold: float = 0.015

        # Auto-Ducking / Talkover
        self.talkover_enabled: bool = True
        self.ducking_target: float = 0.30  # Atenúa la música al 30% (-10.5 dB)
        self.current_duck_factor: float = 1.0
        self.duck_speed_down: float = 0.15  # Velocidad de atenuación rápida (attack)
        self.duck_speed_up: float = 0.04    # Velocidad de recuperación suave (release)

        # Medidor pico (VU)
        self.mic_peak: float = 0.0

        self._stream: Optional[sd.InputStream] = None
        self._queue = queue.Queue(maxsize=30)
        self._lock = threading.Lock()
        self._in_channels = 1
        self.is_running = False

    def start(self, device_id: Optional[int] = None) -> bool:
        """Inicia la captura desde el dispositivo de micrófono especificado."""
        self.stop()
        with self._lock:
            self.device_id = device_id
            try:
                dev_info = sd.query_devices(self.device_id, "input") if self.device_id is not None else sd.query_devices(kind="input")
                max_ch = dev_info.get("max_input_channels", 1)
                self._in_channels = 2 if max_ch >= 2 else 1
            except Exception:
                self._in_channels = 1

            def _callback(indata, frames, time_info, status):
                if not self.is_mic_open:
                    self.mic_peak *= 0.8
                    return

                # Convertir a estéreo float32 si la entrada es mono
                if self._in_channels == 1:
                    chunk = np.column_stack((indata[:, 0], indata[:, 0]))
                else:
                    chunk = indata[:, :2].copy()

                # Calcular pico antes de encolar
                pk = float(np.max(np.abs(chunk))) if frames > 0 else 0.0
                self.mic_peak = max(pk, self.mic_peak * 0.85)

                if self._queue.full():
                    try:
                        self._queue.get_nowait()
                    except queue.Empty:
                        pass
                try:
                    self._queue.put_nowait(chunk.astype(np.float32))
                except Exception:
                    pass

            try:
                self._stream = sd.InputStream(
                    samplerate=self.sample_rate,
                    device=self.device_id,
                    channels=self._in_channels,
                    blocksize=self.blocksize,
                    dtype="float32",
                    callback=_callback,
                )
                self._stream.start()
                self.is_running = True
                return True
            except Exception as e:
                print(f"Error al iniciar captura de micrófono: {e}")
                self._stream = None
                self.is_running = False
                return False

    def stop(self) -> None:
        """Detiene la captura de micrófono."""
        self.is_running = False
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self._flush_queue()

    def toggle_mic(self) -> bool:
        """Alterna el micrófono entre abierto y silenciado."""
        self.is_mic_open = not self.is_mic_open
        if not self.is_mic_open:
            self._flush_queue()
        return self.is_mic_open

    def set_mic_open(self, state: bool) -> None:
        self.is_mic_open = state
        if not self.is_mic_open:
            self._flush_queue()

    def _flush_queue(self) -> None:
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def read_chunk(self, num_frames: int) -> Tuple[np.ndarray, float]:
        """
        Lee el bloque actual de micrófono procesado (frames, 2) y el factor de atenuación actual de la música.
        """
        # Actualizar atenuación automática (Auto-Ducking)
        if self.talkover_enabled and self.is_mic_open:
            target = self.ducking_target
            # Rampa rápida hacia abajo (bajar música)
            self.current_duck_factor += (target - self.current_duck_factor) * self.duck_speed_down
        else:
            target = 1.0
            # Rampa suave hacia arriba (subir música)
            self.current_duck_factor += (target - self.current_duck_factor) * self.duck_speed_up

        duck_factor = self.current_duck_factor

        if not self.is_mic_open:
            self.mic_peak *= 0.8
            return np.zeros((num_frames, 2), dtype=np.float32), duck_factor

        try:
            chunk = self._queue.get_nowait()
            if len(chunk) < num_frames:
                chunk = np.pad(chunk, ((0, num_frames - len(chunk)), (0, 0)))
            elif len(chunk) > num_frames:
                chunk = chunk[:num_frames]
        except queue.Empty:
            chunk = np.zeros((num_frames, 2), dtype=np.float32)

        # Aplicar ganancia y volumen
        gain_mult = 10.0 ** (self.gain_db / 20.0)
        processed_mic = chunk * (self.volume * gain_mult)

        # Puerta de ruido (Noise Gate) para reducir ruido de fondo en silencio
        raw_pk = float(np.max(np.abs(processed_mic))) if num_frames > 0 else 0.0
        if self.gate_enabled and raw_pk < self.gate_threshold:
            processed_mic = processed_mic * 0.1

        # Actualizar medidor pico tras amplificación
        pk = float(np.max(np.abs(processed_mic))) if num_frames > 0 else 0.0
        self.mic_peak = max(pk, self.mic_peak * 0.85)

        return processed_mic.astype(np.float32), duck_factor

    @staticmethod
    def get_input_devices() -> List[Tuple[int, str]]:
        """Retorna una lista de dispositivos de entrada disponibles."""
        res = []
        try:
            devs = sd.query_devices()
            for idx, dev in enumerate(devs):
                if dev.get("max_input_channels", 0) > 0:
                    name = f"[{idx}] {dev['name']} ({dev['hostapi']})"
                    res.append((idx, name))
        except Exception:
            pass
        return res
