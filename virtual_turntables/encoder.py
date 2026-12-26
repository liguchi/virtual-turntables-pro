"""
Codificador MP3 en tiempo real utilizando lameenc para Virtual Turntables Pro.
Convierte bloques de audio PCM en búferes MP3 para transmisión por radio en streaming.
"""
import threading
import numpy as np
import lameenc


class Mp3Encoder:
    """Codificador de audio PCM a flujo MP3 continuo para radio por internet."""

    def __init__(self, bitrate: int = 128, sample_rate: int = 44100, channels: int = 2):
        self.bitrate = bitrate
        self.sample_rate = sample_rate
        self.channels = channels
        self._lock = threading.Lock()
        self._encoder = None
        self._init_encoder()

    def _init_encoder(self) -> None:
        """Inicializa una nueva instancia de codificación LAME."""
        enc = lameenc.Encoder()
        enc.set_bit_rate(self.bitrate)
        enc.set_in_sample_rate(self.sample_rate)
        enc.set_channels(self.channels)
        enc.set_quality(2)  # 2 = muy alta calidad y rendimiento óptimo en tiempo real
        self._encoder = enc

    def encode(self, pcm_data: np.ndarray) -> bytes:
        """
        Codifica un bloque de muestras float32 (rango -1.0 a 1.0) a bytes MP3.
        Acepta una matriz NumPy estéreo (frames, 2).
        """
        if pcm_data is None or len(pcm_data) == 0:
            return b""

        with self._lock:
            # Convertir a int16 entrelazado
            clipped = np.clip(pcm_data * 32767.0, -32768.0, 32767.0).astype(np.int16)
            int16_bytes = clipped.tobytes()

            try:
                return self._encoder.encode(int16_bytes)
            except Exception as e:
                print(f"Error al codificar MP3: {e}")
                return b""

    def flush(self) -> bytes:
        """Extrae los últimos bytes acumulados en el búfer interno."""
        with self._lock:
            try:
                return self._encoder.flush()
            except Exception:
                return b""

    def reset(self, bitrate: int = None, sample_rate: int = None) -> None:
        """Reinicia el codificador con nuevos parámetros de bitrate o frecuencia."""
        with self._lock:
            if bitrate:
                self.bitrate = bitrate
            if sample_rate:
                self.sample_rate = sample_rate
            self._init_encoder()
