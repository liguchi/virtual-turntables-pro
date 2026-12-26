"""
Módulo de detección de tempo (BPM), Tap Tempo y sincronización rítmica (Beat Sync).
"""
import time
import numpy as np
from typing import Optional, List


def estimate_bpm(audio_mono: np.ndarray, sr: int = 44100, min_bpm: float = 70.0, max_bpm: float = 175.0) -> float:
    """
    Analiza la pista de audio y calcula el tempo en BPM mediante flujo espectral/energético
    y autocorrelación rítmica.
    """
    if len(audio_mono) < sr * 2:
        return 120.0

    # Analizar una muestra representativa (hasta 45 segundos del centro de la pista)
    mid_point = len(audio_mono) // 2
    sample_len = min(len(audio_mono), sr * 45)
    start_pos = max(0, mid_point - sample_len // 2)
    chunk = audio_mono[start_pos:start_pos + sample_len]

    # Calcular envolvente de energía (muestreo a ~200 Hz)
    hop = max(1, int(sr / 200))
    num_frames = len(chunk) // hop
    if num_frames < 200:
        return 120.0

    frames = chunk[:num_frames * hop].reshape((num_frames, hop))
    energy = np.sqrt(np.mean(frames**2, axis=1) + 1e-9)

    # Flujo de inicio de transitorios (diferencia positiva rectificada)
    flux = np.diff(energy)
    flux = np.maximum(0, flux)

    # Autocorrelación de la señal de transitorios
    corr = np.correlate(flux, flux, mode='full')
    corr = corr[len(flux) - 1:]

    env_sr = sr / hop
    min_lag = int(60.0 / max_bpm * env_sr)
    max_lag = int(60.0 / min_bpm * env_sr)

    if max_lag >= len(corr):
        max_lag = len(corr) - 1
    if min_lag >= max_lag:
        return 120.0

    search_corr = corr[min_lag:max_lag]
    best_lag = min_lag + int(np.argmax(search_corr))

    bpm = 60.0 * env_sr / best_lag

    # Normalizar si el tempo calculado cae en armónicos de medio tiempo o doble tiempo
    while bpm < min_bpm and bpm > 0:
        bpm *= 2.0
    while bpm > max_bpm:
        bpm /= 2.0

    return round(float(bpm), 1)


class TapTempoTracker:
    """Calculador manual de BPM mediante pulsaciones rítmicas (Tap Tempo)."""

    def __init__(self, timeout: float = 2.0, max_taps: int = 8):
        self.timeout = timeout
        self.max_taps = max_taps
        self.taps: List[float] = []

    def tap(self) -> Optional[float]:
        """Registra una pulsación y devuelve el BPM actual estimado si hay suficientes pulsaciones."""
        now = time.time()
        if self.taps and (now - self.taps[-1]) > self.timeout:
            self.taps.clear()

        self.taps.append(now)
        if len(self.taps) > self.max_taps:
            self.taps.pop(0)

        if len(self.taps) < 3:
            return None

        # Intervalos entre pulsaciones sucesivas
        intervals = [self.taps[i] - self.taps[i - 1] for i in range(1, len(self.taps))]
        avg_interval = float(np.mean(intervals))
        if avg_interval <= 0:
            return None

        bpm = 60.0 / avg_interval
        return round(bpm, 1)

    def reset(self) -> None:
        self.taps.clear()


def calculate_pitch_to_match(source_bpm: float, target_bpm: float) -> float:
    """
    Calcula el ajuste de pitch necesario para que la pista fuente iguale los BPM de la pista objetivo.
    Retorna el factor de variación de pitch (ej: +0.05 para +5.0%).
    """
    if source_bpm <= 0 or target_bpm <= 0:
        return 0.0

    # target_bpm = source_bpm * (1.0 + pitch)
    pitch_offset = (target_bpm / source_bpm) - 1.0
    return float(pitch_offset)
