"""
Generador de pistas de demostración para Virtual Turntables.
Sintetiza dos pistas rítmicas de DJ a 128 BPM para mezclar inmediatamente.
"""
import os
import numpy as np
import soundfile as sf


def generate_demo_tracks(output_dir: str):
    """Genera dos pistas de audio demostrativas a 128 BPM en formato WAV."""
    os.makedirs(output_dir, exist_ok=True)
    file_a = os.path.join(output_dir, "Demo_Deck_A_House_128BPM.wav")
    file_b = os.path.join(output_dir, "Demo_Deck_B_Electro_128BPM.wav")

    sr = 44100
    bpm = 128.0
    sec_per_beat = 60.0 / bpm
    bars = 16  # 16 compases = 64 beats (~30 segundos en bucle perfecto)
    total_beats = bars * 4
    total_samples = int(total_beats * sec_per_beat * sr)
    t = np.linspace(0, total_beats * sec_per_beat, total_samples, False)

    # ------------------ PISTA A: House Groove ------------------
    if not os.path.exists(file_a):
        track_a_l = np.zeros(total_samples, dtype=np.float32)
        track_a_r = np.zeros(total_samples, dtype=np.float32)

        # Kick drum en cada beat (cuatro por compás)
        for beat in range(total_beats):
            start = int(beat * sec_per_beat * sr)
            kick_len = int(0.25 * sr)
            if start + kick_len > total_samples:
                break
            tk = np.linspace(0, 0.25, kick_len, False)
            freq = 150.0 * np.exp(-tk * 25.0) + 45.0
            kick = np.sin(2 * np.pi * freq * tk) * np.exp(-tk * 14.0) * 0.8
            track_a_l[start:start + kick_len] += kick
            track_a_r[start:start + kick_len] += kick

        # Hi-Hat a contratiempo (en los offbeats: beat + 0.5)
        for beat in range(total_beats):
            start = int((beat + 0.5) * sec_per_beat * sr)
            hat_len = int(0.12 * sr)
            if start + hat_len > total_samples:
                break
            th = np.linspace(0, 0.12, hat_len, False)
            hat = (np.random.rand(hat_len).astype(np.float32) * 2 - 1) * np.exp(-th * 30.0) * 0.25
            track_a_l[start:start + hat_len] += hat * 0.8
            track_a_r[start:start + hat_len] += hat * 1.2

        # Clap en beats 2 y 4 (índices 1 y 3)
        for beat in range(total_beats):
            if beat % 2 == 1:
                start = int(beat * sec_per_beat * sr)
                clap_len = int(0.18 * sr)
                if start + clap_len > total_samples:
                    break
                tc = np.linspace(0, 0.18, clap_len, False)
                noise = (np.random.rand(clap_len).astype(np.float32) * 2 - 1) * np.exp(-tc * 20.0) * 0.35
                track_a_l[start:start + clap_len] += noise
                track_a_r[start:start + clap_len] += noise

        # Bassline sincopada (Fm groove: Fa, Lab, Sib, Do)
        notes = [43.65, 43.65, 51.91, 43.65, 58.27, 43.65, 65.41, 51.91]
        step_len = sec_per_beat / 2.0
        for step in range(total_beats * 2):
            note_freq = notes[step % len(notes)]
            start = int(step * step_len * sr)
            dur = int(step_len * 0.85 * sr)
            if start + dur > total_samples:
                break
            tb = np.linspace(0, dur / sr, dur, False)
            # Onda de bajo con armónicos
            bass = (np.sin(2 * np.pi * note_freq * tb) * 0.6 +
                    np.sin(2 * np.pi * note_freq * 2 * tb) * 0.3) * np.exp(-tb * 3.5) * 0.4
            track_a_l[start:start + dur] += bass
            track_a_r[start:start + dur] += bass

        # Normalizar
        max_val = np.max(np.abs(np.vstack([track_a_l, track_a_r]))) + 1e-6
        audio_a = (np.vstack([track_a_l, track_a_r]).T / max_val * 0.85).astype(np.float32)
        sf.write(file_a, audio_a, sr)

    # ------------------ PISTA B: Electro Funk Beat ------------------
    if not os.path.exists(file_b):
        track_b_l = np.zeros(total_samples, dtype=np.float32)
        track_b_r = np.zeros(total_samples, dtype=np.float32)

        # Breakbeat Kick pattern: 1, 1.75, 2.5
        kick_steps = [0.0, 1.75, 2.5]
        for bar in range(bars):
            for ks in kick_steps:
                start = int((bar * 4 + ks) * sec_per_beat * sr)
                k_len = int(0.22 * sr)
                if start + k_len > total_samples:
                    break
                tk = np.linspace(0, 0.22, k_len, False)
                freq = 160.0 * np.exp(-tk * 28.0) + 50.0
                kick = np.sin(2 * np.pi * freq * tk) * np.exp(-tk * 15.0) * 0.85
                track_b_l[start:start + k_len] += kick
                track_b_r[start:start + k_len] += kick

        # Snare acústico cortante en 2 y 4
        for beat in range(total_beats):
            if beat % 2 == 1:
                start = int(beat * sec_per_beat * sr)
                s_len = int(0.25 * sr)
                if start + s_len > total_samples:
                    break
                ts = np.linspace(0, 0.25, s_len, False)
                tone = np.sin(2 * np.pi * 180 * ts) * np.exp(-ts * 20.0) * 0.4
                noise = (np.random.rand(s_len).astype(np.float32) * 2 - 1) * np.exp(-ts * 18.0) * 0.35
                track_b_l[start:start + s_len] += (tone + noise)
                track_b_r[start:start + s_len] += (tone + noise)

        # Sintetizador Lead / Chords (Stabs rítmicos)
        chord_freqs = [[220.0, 261.63, 329.63], [246.94, 293.66, 369.99]]
        for beat in range(total_beats):
            if beat % 4 in (0, 2, 3):
                start = int((beat + 0.25) * sec_per_beat * sr)
                dur = int(0.18 * sr)
                if start + dur > total_samples:
                    break
                tch = np.linspace(0, 0.18, dur, False)
                ch = chord_freqs[(beat // 8) % 2]
                chord_sig = sum(np.sin(2 * np.pi * f * tch) for f in ch) / len(ch)
                env = np.exp(-tch * 12.0) * 0.4
                track_b_l[start:start + dur] += (chord_sig * env * 1.2).astype(np.float32)
                track_b_r[start:start + dur] += (chord_sig * env * 0.8).astype(np.float32)

        # Shaker continuo en semicorcheas (1/16 notes)
        step16 = sec_per_beat / 4.0
        for s in range(total_beats * 4):
            start = int(s * step16 * sr)
            dur = int(0.06 * sr)
            if start + dur > total_samples:
                break
            tsh = np.linspace(0, 0.06, dur, False)
            sh = (np.random.rand(dur).astype(np.float32) * 2 - 1) * np.exp(-tsh * 45.0) * 0.12
            track_b_l[start:start + dur] += sh
            track_b_r[start:start + dur] += sh

        max_val = np.max(np.abs(np.vstack([track_b_l, track_b_r]))) + 1e-6
        audio_b = (np.vstack([track_b_l, track_b_r]).T / max_val * 0.85).astype(np.float32)
        sf.write(file_b, audio_b, sr)

    return file_a, file_b
