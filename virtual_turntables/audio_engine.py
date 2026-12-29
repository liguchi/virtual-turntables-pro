"""
Motor de audio en tiempo real para Virtual Turntables Pro.
Maneja reproducción simultánea de dos platos (Deck A y Deck B), cambio de velocidad/pitch,
pitch bend, scratching analógico, puntos cue, bucles (looping), ecualización de 3 bandas,
crossfader con múltiples curvas y ruteo a salidas de audio mediante SoundDevice y NumPy.
"""
import os
import math
import threading
import numpy as np
import soundfile as sf
import sounddevice as sd
from scipy import signal
from typing import Optional, Tuple, Dict, Any

from .bpm_detector import estimate_bpm
from .encoder import Mp3Encoder
from .broadcaster import BroadcastManager
from .mic_capture import MicCapture
from .recorder import SessionRecorder
from .sampler import SamplerEngine


class TrackData:
    """Contiene los datos de audio en memoria y metadatos de una canción."""

    def __init__(self, file_path: str):
        self.file_path = file_path
        self.filename = os.path.basename(file_path)
        self.title = os.path.splitext(self.filename)[0]
        self.artist = "Desconocido"

        # Cargar audio en memoria como float32 stereo
        data, sr = sf.read(file_path, dtype='float32')
        if data.ndim == 1:
            data = np.column_stack([data, data])
        elif data.shape[1] > 2:
            data = data[:, :2]

        self.data: np.ndarray = data
        self.sr: int = sr
        self.num_samples: int = len(data)
        self.duration: float = self.num_samples / float(sr)

        # Detectar BPM en un hilo o de inmediato
        mono = np.mean(data, axis=1)
        self.bpm: float = estimate_bpm(mono, sr)

        # Precalcular forma de onda reducida (peaks) para dibujo ultra-rápido en la interfaz
        self.waveform_peaks = self._compute_waveform_peaks(mono, target_points=800)

        # Auto-Gain: normalización suave por RMS objetivo (~0.18)
        rms = float(np.sqrt(np.mean(mono ** 2) + 1e-9))
        self.auto_gain: float = max(0.4, min(2.0, 0.18 / rms)) if rms > 1e-4 else 1.0

    def _compute_waveform_peaks(self, mono: np.ndarray, target_points: int = 800) -> np.ndarray:
        """Calcula una versión simplificada de la forma de onda para la visualización gráfica."""
        if len(mono) == 0:
            return np.zeros(target_points, dtype=np.float32)
        chunk_size = max(1, len(mono) // target_points)
        num_chunks = len(mono) // chunk_size
        chunks = mono[:num_chunks * chunk_size].reshape((num_chunks, chunk_size))
        peaks = np.max(np.abs(chunks), axis=1)
        # Normalizar
        max_p = np.max(peaks) if np.max(peaks) > 0 else 1.0
        peaks = peaks / max_p
        if len(peaks) < target_points:
            peaks = np.pad(peaks, (0, target_points - len(peaks)), mode='edge')
        return peaks[:target_points].astype(np.float32)


class EQFilter:
    """Ecualizador de 3 bandas (Graves, Medios, Agudos) de fase estable en tiempo real."""

    def __init__(self, sr: int = 44100):
        self.sr = sr
        # Puntos de corte estándar para DJ: Graves < 300 Hz, Medios 300-3000 Hz, Agudos > 3000 Hz
        nyq = sr / 2.0
        self.b_low, self.a_low = signal.butter(2, min(0.99, 300.0 / nyq), btype='low')
        self.b_high, self.a_high = signal.butter(2, min(0.99, 3000.0 / nyq), btype='high')
        self.b_mid, self.a_mid = signal.butter(2, [min(0.98, 300.0 / nyq), min(0.99, 3000.0 / nyq)], btype='band')

        self.reset_state()

    def reset_state(self):
        """Reinicia los buffers de retardo del filtro IIR."""
        self.zi_low = np.zeros((max(len(self.a_low), len(self.b_low)) - 1, 2), dtype=np.float32)
        self.zi_mid = np.zeros((max(len(self.a_mid), len(self.b_mid)) - 1, 2), dtype=np.float32)
        self.zi_high = np.zeros((max(len(self.a_high), len(self.b_high)) - 1, 2), dtype=np.float32)

    def process(self, x: np.ndarray, g_low: float, g_mid: float, g_high: float) -> np.ndarray:
        """Aplica el filtrado de 3 bandas sobre el bloque de audio estéreo (frames, 2)."""
        if x.shape[0] == 0:
            return x

        # Si las tres ganancias son exactamente 1.0, el bypass ahorra CPU
        if abs(g_low - 1.0) < 1e-3 and abs(g_mid - 1.0) < 1e-3 and abs(g_high - 1.0) < 1e-3:
            return x

        low, self.zi_low = signal.lfilter(self.b_low, self.a_low, x, axis=0, zi=self.zi_low)
        mid, self.zi_mid = signal.lfilter(self.b_mid, self.a_mid, x, axis=0, zi=self.zi_mid)
        high, self.zi_high = signal.lfilter(self.b_high, self.a_high, x, axis=0, zi=self.zi_high)

        out = low * g_low + mid * g_mid + high * g_high
        return out.astype(np.float32)


class DeckAudio:
    """Controlador de reproducción para un plato individual (Deck A o Deck B)."""

    STATE_STOPPED = 0
    STATE_PLAYING = 1
    STATE_PAUSED = 2

    def __init__(self, name: str, out_sr: int = 44100):
        self.name = name
        self.out_sr = out_sr
        self.track: Optional[TrackData] = None

        self.state = self.STATE_STOPPED
        self.pos: float = 0.0  # Posición de lectura en muestras float
        self.cue_pos: float = 0.0  # Punto CUE principal
        self.hot_cues: Dict[int, float] = {}  # Cues rápidos 1, 2, 3
        self.is_cue_holding = False  # Reproduciendo temporalmente al presionar CUE

        # Parámetros de velocidad / Pitch
        self.pitch: float = 0.0  # Rango ej: -0.16 a +0.16 (0.0 = velocidad normal 100%)
        self.pitch_bend: float = 0.0  # Empuje/frenado momentáneo (nudge)
        self.pitch_range: float = 0.16  # Rango configurable (±8%, ±16%, ±50%)

        # Scratch interactivo con vinilo
        self.is_scratching = False
        self.scratch_speed = 0.0
        self.target_scratch_speed = 0.0
        self.was_playing_before_scratch = False

        # Bucles (Looping)
        self.loop_in: Optional[float] = None
        self.loop_out: Optional[float] = None
        self.is_looping = False

        # Mezclador de canal
        self.volume: float = 1.0  # Fader vertical (0.0 a 1.0)
        self.gain_db: float = 0.0  # Ganancia/Trim (-12 dB a +12 dB)
        self.eq_low_db: float = 0.0  # EQ Graves (-24 dB a +6 dB)
        self.eq_mid_db: float = 0.0  # EQ Medios (-24 dB a +6 dB)
        self.eq_high_db: float = 0.0  # EQ Agudos (-24 dB a +6 dB)
        self.kill_low: bool = False
        self.kill_mid: bool = False
        self.kill_high: bool = False
        self.pfl_cue: bool = False  # Pre-escucha de auriculares

        # Medidor de picos (VU meter)
        self.peak_l: float = 0.0
        self.peak_r: float = 0.0

        # Filtro EQ
        self.eq_filter = EQFilter(self.out_sr)
        self.filter_val: float = 0.0  # -1.0 (LPF) a +1.0 (HPF), 0.0 = Bypass
        self._lpf_zi = np.zeros((1, 2), dtype=np.float32)
        self._hpf_zi = np.zeros((1, 2), dtype=np.float32)
        self.lock = threading.Lock()

    def load_track(self, track: TrackData):
        """Carga una nueva pista en este plato."""
        with self.lock:
            self.track = track
            self.pos = 0.0
            self.cue_pos = 0.0
            self.hot_cues.clear()
            self.loop_in = None
            self.loop_out = None
            self.is_looping = False
            self.state = self.STATE_STOPPED
            self.eq_filter.reset_state()
            self.is_scratching = False

    def play(self):
        """Inicia la reproducción."""
        with self.lock:
            if self.track is not None:
                self.state = self.STATE_PLAYING

    def pause(self):
        """Pone en pausa la reproducción."""
        with self.lock:
            if self.state == self.STATE_PLAYING:
                self.state = self.STATE_PAUSED

    def toggle_play_pause(self):
        """Alterna entre Play y Pause."""
        if self.state == self.STATE_PLAYING:
            self.pause()
        else:
            self.play()

    def stop(self):
        """Detiene la reproducción y vuelve al punto Cue."""
        with self.lock:
            self.state = self.STATE_STOPPED
            self.pos = self.cue_pos

    def cue_down(self):
        """
        Acción al presionar botón CUE:
        - Si está reproduciendo: salta al punto CUE, detiene reproducción y suena mientras se presiona.
        - Si está pausado: define el punto CUE en la posición actual.
        """
        with self.lock:
            if self.track is None:
                return

            if self.state == self.STATE_PLAYING:
                self.state = self.STATE_PAUSED
                self.pos = self.cue_pos
                self.is_cue_holding = True
            elif self.state in (self.STATE_PAUSED, self.STATE_STOPPED):
                self.cue_pos = self.pos
                self.is_cue_holding = True

    def cue_up(self):
        """Al soltar el botón CUE, regresa al punto Cue y detiene si estaba en cue-hold."""
        with self.lock:
            if self.is_cue_holding:
                self.is_cue_holding = False
                self.pos = self.cue_pos

    def set_hot_cue(self, number: int):
        """Guarda un punto Hot Cue (1, 2 o 3)."""
        with self.lock:
            self.hot_cues[number] = self.pos

    def jump_hot_cue(self, number: int):
        """Salta de inmediato a un punto Hot Cue guardado."""
        with self.lock:
            if number in self.hot_cues:
                self.pos = self.hot_cues[number]

    def set_loop_in(self):
        """Fija el punto de entrada del bucle en la posición actual."""
        with self.lock:
            self.loop_in = self.pos
            if self.loop_out is not None and self.loop_out <= self.loop_in:
                self.loop_out = None

    def set_loop_out(self):
        """Fija el punto de salida del bucle y activa el bucle de inmediato."""
        with self.lock:
            if self.loop_in is not None and self.pos > self.loop_in:
                self.loop_out = self.pos
                self.is_looping = True

    def toggle_loop(self):
        """Activa o desactiva la repetición del bucle guardado (Reloop / Exit)."""
        with self.lock:
            if self.loop_in is not None and self.loop_out is not None:
                self.is_looping = not self.is_looping
                if self.is_looping and (self.pos < self.loop_in or self.pos > self.loop_out):
                    self.pos = self.loop_in

    def auto_loop(self, beats: float):
        """Crea un bucle automático de un número exacto de pulsos musicales (ej: 1, 2, 4, 8 beats)."""
        with self.lock:
            if self.track is None:
                return
            bpm = self.track.bpm if self.track.bpm > 0 else 120.0
            sec_per_beat = 60.0 / bpm
            loop_samples = int(beats * sec_per_beat * self.track.sr)
            self.loop_in = self.pos
            self.loop_out = min(float(self.track.num_samples), self.pos + loop_samples)
            self.is_looping = True

    def seek_percent(self, percent: float):
        """Salta a un porcentaje de la canción (0.0 a 1.0)."""
        with self.lock:
            if self.track:
                self.pos = max(0.0, min(float(self.track.num_samples - 1), percent * self.track.num_samples))

    def start_scratch(self):
        """Inicia el agarre del vinilo con el cursor del ratón."""
        with self.lock:
            self.was_playing_before_scratch = (self.state == self.STATE_PLAYING)
            self.is_scratching = True
            self.scratch_speed = 0.0
            self.target_scratch_speed = 0.0

    def update_scratch(self, speed_factor: float):
        """Actualiza la velocidad angular del scratch en tiempo real."""
        with self.lock:
            self.target_scratch_speed = speed_factor

    def end_scratch(self):
        """Suelta el vinilo del ratón."""
        with self.lock:
            self.is_scratching = False
            self.scratch_speed = 0.0
            self.target_scratch_speed = 0.0
            if not self.was_playing_before_scratch:
                self.state = self.STATE_PAUSED

    def get_current_time(self) -> Tuple[float, float]:
        """Devuelve (tiempo_transcurrido_en_segundos, duracion_total)."""
        if self.track is None:
            return 0.0, 0.0
        elapsed = self.pos / float(self.track.sr)
        return elapsed, self.track.duration

    def get_effective_bpm(self) -> float:
        """Devuelve el BPM actual considerando la alteración de Pitch."""
        if self.track is None:
            return 0.0
        return self.track.bpm * (1.0 + self.pitch + self.pitch_bend)

    def process_block(self, num_frames: int) -> np.ndarray:
        """Genera y procesa un bloque de muestras de audio estéreo (num_frames, 2)."""
        out = np.zeros((num_frames, 2), dtype=np.float32)

        if self.track is None:
            self.peak_l = self.peak_l * 0.8
            self.peak_r = self.peak_r * 0.8
            return out

        with self.lock:
            is_active = (self.state == self.STATE_PLAYING or self.is_cue_holding or self.is_scratching)
            if not is_active:
                # Decaimiento del medidor VU
                self.peak_l *= 0.8
                self.peak_r *= 0.8
                return out

            # Determinar velocidad de reproducción (Rate)
            if self.is_scratching:
                # Inercia / suavizado del scratch
                self.scratch_speed += (self.target_scratch_speed - self.scratch_speed) * 0.4
                rate = self.scratch_speed * (self.track.sr / float(self.out_sr))
                # Si está casi detenido en scratch, evitar sonido
                if abs(rate) < 0.001:
                    self.peak_l *= 0.8
                    self.peak_r *= 0.8
                    return out
            else:
                base_speed = 1.0 + self.pitch + self.pitch_bend
                rate = base_speed * (self.track.sr / float(self.out_sr))

            # Calcular índices fraccionarios para interpolación lineal de muestras
            indices = self.pos + np.arange(num_frames, dtype=np.float64) * rate

            # Manejo de bucles (Looping)
            if self.is_looping and self.loop_in is not None and self.loop_out is not None:
                loop_len = self.loop_out - self.loop_in
                if loop_len > 100:
                    indices = np.where(indices >= self.loop_out,
                                       self.loop_in + np.fmod(indices - self.loop_in, loop_len),
                                       indices)

            # Límite con final o inicio de la pista
            max_idx = self.track.num_samples - 2
            valid_mask = (indices >= 0) & (indices <= max_idx)

            if np.any(valid_mask):
                valid_indices = indices[valid_mask]
                idx_floor = np.floor(valid_indices).astype(np.int64)
                frac = (valid_indices - idx_floor)[:, np.newaxis].astype(np.float32)

                s0 = self.track.data[idx_floor]
                s1 = self.track.data[idx_floor + 1]
                interpolated = s0 + frac * (s1 - s0)

                out[valid_mask] = interpolated

            # Actualizar la posición del cabezal
            next_pos = self.pos + num_frames * rate
            if self.is_looping and self.loop_in is not None and self.loop_out is not None:
                loop_len = self.loop_out - self.loop_in
                if next_pos >= self.loop_out:
                    next_pos = self.loop_in + math.fmod(next_pos - self.loop_in, loop_len)
            elif next_pos >= self.track.num_samples:
                next_pos = float(self.track.num_samples - 1)
                self.state = self.STATE_STOPPED
            elif next_pos < 0:
                next_pos = 0.0

            self.pos = next_pos

            # Factores de ganancia y ecualizador
            g_low = 0.0 if self.kill_low else (10.0 ** (self.eq_low_db / 20.0))
            g_mid = 0.0 if self.kill_mid else (10.0 ** (self.eq_mid_db / 20.0))
            g_high = 0.0 if self.kill_high else (10.0 ** (self.eq_high_db / 20.0))
            trim = 10.0 ** (self.gain_db / 20.0)

            # Aplicar EQ
            processed = self.eq_filter.process(out, g_low, g_mid, g_high)

            # Aplicar Filtro DJ (LPF < 0, HPF > 0) usando lfilter en C
            if self.filter_val < -0.02:
                cutoff = max(0.02, 1.0 + self.filter_val * 0.96)
                alpha = cutoff ** 2
                b = np.array([alpha], dtype=np.float32)
                a = np.array([1.0, -(1.0 - alpha)], dtype=np.float32)
                processed, self._lpf_zi = signal.lfilter(b, a, processed, axis=0, zi=self._lpf_zi)
                processed = processed.astype(np.float32)
            elif self.filter_val > 0.02:
                alpha = max(0.05, 1.0 - self.filter_val * 0.85)
                b = np.array([alpha, -alpha], dtype=np.float32)
                a = np.array([1.0, -alpha], dtype=np.float32)
                processed, self._hpf_zi = signal.lfilter(b, a, processed, axis=0, zi=self._hpf_zi)
                processed = processed.astype(np.float32)

            # Aplicar fader de volumen de canal, trim y Auto-Gain
            auto_g = getattr(self.track, 'auto_gain', 1.0)
            final_out = processed * (self.volume * trim * auto_g)

            # Calcular niveles VU pico con decaimiento suave
            pk_l = float(np.max(np.abs(final_out[:, 0]))) if num_frames > 0 else 0.0
            pk_r = float(np.max(np.abs(final_out[:, 1]))) if num_frames > 0 else 0.0
            self.peak_l = max(pk_l, self.peak_l * 0.85)
            self.peak_r = max(pk_r, self.peak_r * 0.85)

            return final_out


class DJAudioEngine:
    """
    Mesa de mezclas principal que gestiona Deck A y Deck B, Crossfader, salida Master
    y salida de monitor/auriculares (PFL).
    """

    CURVE_SMOOTH = "smooth"  # Potencia constante (sin/cos)
    CURVE_LINEAR = "linear"  # Lineal clásica
    CURVE_CUT = "cut"        # Curva de corte rápido para scratch

    def __init__(self, sr: int = 44100, blocksize: int = 512):
        self.sr = sr
        self.blocksize = blocksize

        self.deck_a = DeckAudio("Plato A (Deck 1)", self.sr)
        self.deck_b = DeckAudio("Plato B (Deck 2)", self.sr)

        # Crossfader: -1.0 (Deck A 100%), 0.0 (Centro), +1.0 (Deck B 100%)
        self.crossfader_pos: float = 0.0
        self.crossfader_curve = self.CURVE_SMOOTH

        # Master & Monitor
        self.master_volume: float = 1.0  # 0.0 a 1.5
        self.headphone_volume: float = 1.0
        self.headphone_mix: float = 0.0  # 0.0 = Solo CUE, 1.0 = Solo Master

        self.master_peak_l: float = 0.0
        self.master_peak_r: float = 0.0

        # Micrófono, Emisión de Radio, Grabador y Sampler
        self.mic = MicCapture(sample_rate=self.sr, blocksize=self.blocksize)
        self.broadcaster = BroadcastManager()
        self.encoder = Mp3Encoder(bitrate=128, sample_rate=self.sr, channels=2)
        self.recorder = SessionRecorder(sample_rate=self.sr)
        self.sampler = SamplerEngine(sample_rate=self.sr)

        self.output_device_id: Optional[int] = None
        self.stream: Optional[sd.OutputStream] = None
        self.is_running = False
        self.lock = threading.Lock()

    def start(self, device_id: Optional[int] = None):
        """Inicia el stream de audio con SoundDevice e inicializa el micrófono."""
        self.stop()
        self.output_device_id = device_id
        try:
            # Comprobar número de canales de salida soportados
            dev_info = sd.query_devices(device_id, 'output') if device_id is not None else sd.query_devices(kind='output')
            channels = min(4, dev_info['max_output_channels'])
            if channels < 2:
                channels = 2

            self.stream = sd.OutputStream(
                samplerate=self.sr,
                blocksize=self.blocksize,
                device=device_id,
                channels=channels,
                dtype='float32',
                callback=self._audio_callback
            )
            self.stream.start()
            self.is_running = True

            # Iniciar micrófono de fondo
            self.mic.sample_rate = self.sr
            self.mic.blocksize = self.blocksize
            self.mic.start(self.mic.device_id)

        except Exception as e:
            print(f"Error al iniciar audio stream: {e}")
            self.is_running = False

    def stop(self):
        """Detiene y cierra el stream de audio, grabación, emisión y micrófono."""
        self.recorder.stop()
        self.broadcaster.stop_broadcast()
        self.mic.stop()
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        self.is_running = False

    def set_crossfader(self, pos: float):
        """Fija la posición del crossfader entre -1.0 y +1.0."""
        self.crossfader_pos = max(-1.0, min(1.0, pos))

    def _get_crossfader_gains(self) -> Tuple[float, float]:
        """Calcula las ganancias de Deck A y Deck B según la posición y la curva elegida."""
        x = self.crossfader_pos  # -1.0 a +1.0

        if self.crossfader_curve == self.CURVE_SMOOTH:
            # Curva de potencia constante (3dB dip al centro para suma acústica perfecta)
            angle = (x + 1.0) * (math.pi / 4.0)  # 0 a pi/2
            gain_a = math.cos(angle)
            gain_b = math.sin(angle)
        elif self.crossfader_curve == self.CURVE_LINEAR:
            # Curva lineal
            gain_a = max(0.0, min(1.0, 1.0 - x)) if x > 0 else 1.0
            gain_b = max(0.0, min(1.0, 1.0 + x)) if x < 0 else 1.0
        else:  # CURVE_CUT (Scratch rápida)
            gain_a = 1.0 if x < 0.85 else (1.0 - (x - 0.85) / 0.15)
            gain_b = 1.0 if x > -0.85 else ((x + 1.0) / 0.15)

        return float(gain_a), float(gain_b)

    def _audio_callback(self, outdata: np.ndarray, frames: int, time_info, status):
        """Callback en tiempo real de SoundDevice invocado por el hardware de audio."""
        if status:
            pass  # Buffer under/overflow

        # Generar bloques de Deck A y Deck B
        audio_a = self.deck_a.process_block(frames)
        audio_b = self.deck_b.process_block(frames)

        # Ganancias de crossfader
        gain_a, gain_b = self._get_crossfader_gains()

        # Leer micrófono y factor de auto-ducking (atenuación automática de música)
        mic_audio, duck_factor = self.mic.read_chunk(frames)

        # Mezcla musical de los platos con atenuación de Talkover
        music_mix = (audio_a * gain_a + audio_b * gain_b) * (self.master_volume * duck_factor)

        # Mezcla de Sampler / Jingles
        sampler_mix = self.sampler.process_block(frames) * self.master_volume

        # Mezcla Master final (Música atenuada + Sampler + Micrófono)
        master_mix = np.tanh(music_mix + sampler_mix + mic_audio)

        # Grabación de sesión en WAV (si está activa)
        if self.recorder.is_recording:
            self.recorder.write_block(master_mix)

        # Transmisión por radio en streaming (si la emisión está activa)
        if self.broadcaster.is_broadcasting():
            mp3_bytes = self.encoder.encode(master_mix)
            if mp3_bytes:
                self.broadcaster.send_mp3_chunk(mp3_bytes)

        # Mezcla para auriculares (PFL / Pre-escucha)
        pfl_mix = np.zeros_like(master_mix)
        pfl_active = False
        if self.deck_a.pfl_cue:
            pfl_mix += audio_a
            pfl_active = True
        if self.deck_b.pfl_cue:
            pfl_mix += audio_b
            pfl_active = True

        if not pfl_active:
            pfl_mix = master_mix
        else:
            # Mezcla entre Cue y Master en auriculares
            pfl_mix = pfl_mix * (1.0 - self.headphone_mix) + master_mix * self.headphone_mix

        # Opcional: monitorear micrófono en auriculares
        if self.mic.monitor_in_headphones and self.mic.is_mic_open:
            pfl_mix += mic_audio

        pfl_mix = np.tanh(pfl_mix * self.headphone_volume)

        # Ruteo a los canales de la tarjeta de sonido
        num_channels = outdata.shape[1]
        if num_channels >= 4:
            # Salida 1/2 = Master, Salida 3/4 = Pre-escucha / Auriculares
            outdata[:, 0:2] = master_mix
            outdata[:, 2:4] = pfl_mix
        else:
            # Salida estéreo estándar
            outdata[:, 0:2] = master_mix

        # Actualizar niveles pico de la salida Master
        pk_l = float(np.max(np.abs(master_mix[:, 0]))) if frames > 0 else 0.0
        pk_r = float(np.max(np.abs(master_mix[:, 1]))) if frames > 0 else 0.0
        self.master_peak_l = max(pk_l, self.master_peak_l * 0.85)
        self.master_peak_r = max(pk_r, self.master_peak_r * 0.85)
