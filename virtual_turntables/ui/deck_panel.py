"""
Panel individual de plato (DeckPanel) para Virtual Turntables.
Integra el giradiscos con vinilo animado, transportes (Play, Cue, Stop), fader de pitch,
botones de pitch bend (nudge), detector y tap de BPM, sincronización (SYNC),
controles de bucle (Looping), hot cues y pantalla LCD de tiempo.
"""
import wx
import os
import time
from typing import Optional, Callable

from ..audio_engine import DeckAudio, TrackData
from ..bpm_detector import TapTempoTracker, calculate_pitch_to_match
from ..accessibility import speaker
from .turntable_ctrl import TurntableControl


class AudioFileDropTarget(wx.FileDropTarget):
    """Permite arrastrar archivos de audio desde Windows directamente sobre el plato."""

    def __init__(self, on_drop_file: Callable[[str], None]):
        super().__init__()
        self.on_drop_file = on_drop_file

    def OnDropFiles(self, x, y, filenames):
        if filenames:
            self.on_drop_file(filenames[0])
        return True


class DeckPanel(wx.Panel):
    """Panel de control completo para un plato individual (Deck A o Deck B)."""

    def __init__(self, parent, deck: DeckAudio, deck_color: wx.Colour,
                 get_other_deck_bpm: Optional[Callable[[], float]] = None,
                 id=wx.ID_ANY):
        super().__init__(parent, id)
        self.deck = deck
        self.deck_color = deck_color
        self.get_other_deck_bpm = get_other_deck_bpm

        self.tap_tracker = TapTempoTracker()
        self.show_remaining_time = False
        self._warned_30s = False
        self._warned_15s = False

        self.SetBackgroundColour(wx.Colour(28, 30, 34))

        self._create_ui()
        self.SetDropTarget(AudioFileDropTarget(self.load_audio_file))

        # Timer para actualizar pantallas numéricas (10 Hz = 100ms)
        self.ui_timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.OnUpdateUI, self.ui_timer)
        self.Bind(wx.EVT_WINDOW_DESTROY, self.OnDestroy)
        self.ui_timer.Start(100)

    def OnDestroy(self, event):
        if hasattr(self, 'ui_timer') and self.ui_timer.IsRunning():
            self.ui_timer.Stop()
        event.Skip()

    def _create_ui(self):
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # 1. Cabecera del Plato (Título + Botón Abrir)
        header_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.lbl_deck_title = wx.StaticText(self, label=f" {self.deck.name.upper()} ")
        self.lbl_deck_title.SetFont(wx.Font(11, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.lbl_deck_title.SetForegroundColour(self.deck_color)

        self.btn_load = wx.Button(self, label="Cargar Pista...", size=(100, 24))
        self.btn_load.SetToolTip("Cargar un archivo de audio (MP3, WAV, FLAC, OGG)")
        self.btn_load.Bind(wx.EVT_BUTTON, self.OnLoadFile)

        header_sizer.Add(self.lbl_deck_title, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 3)
        header_sizer.AddStretchSpacer()
        header_sizer.Add(self.btn_load, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        main_sizer.Add(header_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 4)

        # 2. Información de la pista actual
        self.lbl_track_title = wx.StaticText(self, label="Sin pista cargada", style=wx.ST_ELLIPSIZE_END)
        self.lbl_track_title.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.lbl_track_title.SetForegroundColour(wx.Colour(230, 235, 240))
        main_sizer.Add(self.lbl_track_title, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 5)

        # 3. Pantalla LCD digital (Tiempo y BPM)
        lcd_box = wx.BoxSizer(wx.HORIZONTAL)
        lcd_panel = wx.Panel(self)
        lcd_panel.SetBackgroundColour(wx.Colour(12, 14, 16))
        lcd_inner_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Tiempo transcurrido / restante en estilo digital LCD
        self.lbl_time = wx.StaticText(lcd_panel, label="00:00.0", size=(95, 26))
        self.lbl_time.SetFont(wx.Font(14, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.lbl_time.SetForegroundColour(wx.Colour(50, 240, 160))
        self.lbl_time.SetToolTip("Haz clic para alternar entre tiempo transcurrido y restante")
        self.lbl_time.Bind(wx.EVT_LEFT_DOWN, self.OnToggleTimeDisplay)

        self.lbl_time_mode = wx.StaticText(lcd_panel, label="ELAPSED")
        self.lbl_time_mode.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.lbl_time_mode.SetForegroundColour(wx.Colour(120, 140, 130))

        # Indicador de BPM
        self.lbl_bpm = wx.StaticText(lcd_panel, label="120.0 BPM", size=(85, 26))
        self.lbl_bpm.SetFont(wx.Font(12, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.lbl_bpm.SetForegroundColour(wx.Colour(255, 190, 40))

        lcd_inner_sizer.Add(self.lbl_time, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
        lcd_inner_sizer.Add(self.lbl_time_mode, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 2)
        lcd_inner_sizer.AddStretchSpacer()
        lcd_inner_sizer.Add(self.lbl_bpm, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        lcd_panel.SetSizer(lcd_inner_sizer)
        main_sizer.Add(lcd_panel, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 5)

        # 4. Sección central: Giradiscos + Controles de Pitch
        center_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Giradiscos interactivo
        self.turntable = TurntableControl(self, self.deck, self.deck_color, size=(300, 320))
        center_sizer.Add(self.turntable, 1, wx.EXPAND | wx.RIGHT, 6)

        # Columna de Pitch (Fader vertical + Nudge + Sync)
        pitch_sizer = wx.BoxSizer(wx.VERTICAL)

        self.btn_sync = wx.Button(self, label="SYNC", size=(52, 28))
        self.btn_sync.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_sync.SetBackgroundColour(wx.Colour(30, 90, 150))
        self.btn_sync.SetForegroundColour(wx.Colour(255, 255, 255))
        self.btn_sync.SetToolTip("Sincronizar BPM con el otro plato")
        self.btn_sync.Bind(wx.EVT_BUTTON, self.OnSyncBPM)
        pitch_sizer.Add(self.btn_sync, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 4)

        # Botón Pitch Bend (+)
        self.btn_bend_plus = wx.Button(self, label="+", size=(40, 24))
        self.btn_bend_plus.SetToolTip("Empujar plato / Acelerar temporalmente (+)")
        self.btn_bend_plus.Bind(wx.EVT_LEFT_DOWN, lambda e: self._on_bend(0.06, e))
        self.btn_bend_plus.Bind(wx.EVT_LEFT_UP, lambda e: self._on_bend(0.0, e))
        self.btn_bend_plus.Bind(wx.EVT_LEAVE_WINDOW, lambda e: self._on_bend(0.0, e))
        pitch_sizer.Add(self.btn_bend_plus, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 2)

        # Deslizador vertical de Pitch (-16% a +16%)
        # wx.Slider trabaja en enteros; mapeamos -160 a +160 (pasos de 0.1%)
        self.slider_pitch = wx.Slider(self, value=0, minValue=-160, maxValue=160,
                                      style=wx.SL_VERTICAL | wx.SL_INVERSE, size=(32, 140))
        self.slider_pitch.SetToolTip("Fader de Pitch / Velocidad")
        self.slider_pitch.Bind(wx.EVT_SLIDER, self.OnPitchSlider)
        pitch_sizer.Add(self.slider_pitch, 1, wx.ALIGN_CENTER_HORIZONTAL | wx.ALL, 2)

        # Botón Pitch Bend (-)
        self.btn_bend_minus = wx.Button(self, label="-", size=(40, 24))
        self.btn_bend_minus.SetToolTip("Frenar plato / Desacelerar temporalmente (-)")
        self.btn_bend_minus.Bind(wx.EVT_LEFT_DOWN, lambda e: self._on_bend(-0.06, e))
        self.btn_bend_minus.Bind(wx.EVT_LEFT_UP, lambda e: self._on_bend(0.0, e))
        self.btn_bend_minus.Bind(wx.EVT_LEAVE_WINDOW, lambda e: self._on_bend(0.0, e))
        pitch_sizer.Add(self.btn_bend_minus, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 2)

        # Lectura de porcentaje de pitch
        self.lbl_pitch_val = wx.StaticText(self, label="0.0%", size=(48, 16), style=wx.ALIGN_CENTER_HORIZONTAL)
        self.lbl_pitch_val.SetFont(wx.Font(8, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.lbl_pitch_val.SetForegroundColour(wx.Colour(200, 210, 220))
        pitch_sizer.Add(self.lbl_pitch_val, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 2)

        # Botón Reset 0%
        self.btn_pitch_reset = wx.Button(self, label="0%", size=(40, 22))
        self.btn_pitch_reset.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        self.btn_pitch_reset.SetToolTip("Restablecer velocidad a 0.0% (Original)")
        self.btn_pitch_reset.Bind(wx.EVT_BUTTON, self.OnResetPitch)
        pitch_sizer.Add(self.btn_pitch_reset, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 2)

        center_sizer.Add(pitch_sizer, 0, wx.EXPAND)
        main_sizer.Add(center_sizer, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)

        # 5. Botones de Transporte principales (PLAY, CUE, STOP)
        transport_sizer = wx.BoxSizer(wx.HORIZONTAL)

        self.btn_play = wx.Button(self, label="▶ PLAY", size=(85, 36))
        self.btn_play.SetFont(wx.Font(10, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_play.SetBackgroundColour(wx.Colour(35, 120, 50))
        self.btn_play.SetForegroundColour(wx.Colour(255, 255, 255))
        self.btn_play.SetToolTip("Iniciar o pausar reproducción (Espacio o Enter)")
        self.btn_play.Bind(wx.EVT_BUTTON, self.OnPlayPause)

        self.btn_cue = wx.Button(self, label="● CUE", size=(80, 36))
        self.btn_cue.SetFont(wx.Font(10, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_cue.SetBackgroundColour(wx.Colour(160, 90, 20))
        self.btn_cue.SetForegroundColour(wx.Colour(255, 255, 255))
        self.btn_cue.SetToolTip("Fijar o saltar al punto Cue")
        self.btn_cue.Bind(wx.EVT_LEFT_DOWN, self.OnCueDown)
        self.btn_cue.Bind(wx.EVT_LEFT_UP, self.OnCueUp)

        self.btn_stop = wx.Button(self, label="■ STOP", size=(70, 36))
        self.btn_stop.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_stop.SetToolTip("Detener reproducción y volver al punto Cue")
        self.btn_stop.Bind(wx.EVT_BUTTON, self.OnStop)

        self.btn_tap = wx.Button(self, label="TAP", size=(52, 36))
        self.btn_tap.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_tap.SetToolTip("Pulsar rítmicamente para calcular BPM manualmente")
        self.btn_tap.Bind(wx.EVT_BUTTON, self.OnTapTempo)

        transport_sizer.Add(self.btn_play, 0, wx.RIGHT, 4)
        transport_sizer.Add(self.btn_cue, 0, wx.RIGHT, 4)
        transport_sizer.Add(self.btn_stop, 0, wx.RIGHT, 4)
        transport_sizer.AddStretchSpacer()
        transport_sizer.Add(self.btn_tap, 0, wx.LEFT, 2)
        main_sizer.Add(transport_sizer, 0, wx.EXPAND | wx.ALL, 6)

        # 6. Panel inferior: Bucles (Looping) y Hot Cues
        loop_sizer = wx.BoxSizer(wx.HORIZONTAL)

        lbl_loop = wx.StaticText(self, label="LOOP:")
        lbl_loop.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_loop.SetForegroundColour(wx.Colour(160, 170, 180))

        self.btn_loop_in = wx.Button(self, label="IN", size=(38, 24))
        self.btn_loop_in.SetToolTip("Marcar inicio del bucle")
        self.btn_loop_in.Bind(wx.EVT_BUTTON, self.OnLoopIn)

        self.btn_loop_out = wx.Button(self, label="OUT", size=(42, 24))
        self.btn_loop_out.SetToolTip("Marcar fin del bucle y activar repetición")
        self.btn_loop_out.Bind(wx.EVT_BUTTON, self.OnLoopOut)

        self.btn_reloop = wx.Button(self, label="EXIT", size=(45, 24))
        self.btn_reloop.SetToolTip("Activar o salir del bucle (Reloop)")
        self.btn_reloop.Bind(wx.EVT_BUTTON, self.OnReloop)

        # Bucles rápidos de 1, 2, 4, 8 beats
        self.btn_loop_1 = wx.Button(self, label="1b", size=(32, 24))
        self.btn_loop_1.Bind(wx.EVT_BUTTON, lambda e: self.OnAutoLoop(1.0))
        self.btn_loop_4 = wx.Button(self, label="4b", size=(32, 24))
        self.btn_loop_4.Bind(wx.EVT_BUTTON, lambda e: self.OnAutoLoop(4.0))
        self.btn_loop_8 = wx.Button(self, label="8b", size=(32, 24))
        self.btn_loop_8.Bind(wx.EVT_BUTTON, lambda e: self.OnAutoLoop(8.0))

        # Hot Cues 1, 2, 3
        lbl_cues = wx.StaticText(self, label="CUES:")
        lbl_cues.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_cues.SetForegroundColour(wx.Colour(160, 170, 180))

        self.btn_cue1 = wx.Button(self, label="1", size=(26, 24))
        self.btn_cue1.Bind(wx.EVT_BUTTON, lambda e: self.OnHotCue(1))
        self.btn_cue2 = wx.Button(self, label="2", size=(26, 24))
        self.btn_cue2.Bind(wx.EVT_BUTTON, lambda e: self.OnHotCue(2))
        self.btn_cue3 = wx.Button(self, label="3", size=(26, 24))
        self.btn_cue3.Bind(wx.EVT_BUTTON, lambda e: self.OnHotCue(3))

        loop_sizer.Add(lbl_loop, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 3)
        loop_sizer.Add(self.btn_loop_in, 0, wx.RIGHT, 2)
        loop_sizer.Add(self.btn_loop_out, 0, wx.RIGHT, 2)
        loop_sizer.Add(self.btn_reloop, 0, wx.RIGHT, 5)
        loop_sizer.Add(self.btn_loop_1, 0, wx.RIGHT, 2)
        loop_sizer.Add(self.btn_loop_4, 0, wx.RIGHT, 2)
        loop_sizer.Add(self.btn_loop_8, 0, wx.RIGHT, 8)
        loop_sizer.AddStretchSpacer()
        loop_sizer.Add(lbl_cues, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 3)
        loop_sizer.Add(self.btn_cue1, 0, wx.RIGHT, 2)
        loop_sizer.Add(self.btn_cue2, 0, wx.RIGHT, 2)
        loop_sizer.Add(self.btn_cue3, 0)

        main_sizer.Add(loop_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.SetSizer(main_sizer)

    def load_audio_file(self, file_path: str):
        """Carga una pista de audio en este plato."""
        try:
            track = TrackData(file_path)
            self.deck.load_track(track)
            self._warned_30s = False
            self._warned_15s = False
            self.lbl_track_title.SetLabel(track.title)
            self.lbl_bpm.SetLabel(f"{track.bpm:.1f} BPM")
            self._log_history(track.title)
            speaker.speak(f"{self.deck.name}: Cargada pista {track.title}, {track.bpm:.1f} BPM")
            self.Refresh()
        except Exception as e:
            wx.MessageBox(f"Error al cargar archivo de audio:\n{e}", "Error de Carga", wx.OK | wx.ICON_ERROR)

    def _log_history(self, title: str) -> None:
        """Registra la pista cargada en el historial de emisión."""
        try:
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            hist_path = os.path.join(base_dir, "session_history.log")
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            with open(hist_path, "a", encoding="utf-8") as f:
                f.write(f"[{ts}] {self.deck.name}: {title}\n")
        except Exception:
            pass

    def OnLoadFile(self, event):
        wildcard = "Archivos de audio (*.wav;*.mp3;*.flac;*.ogg;*.aiff)|*.wav;*.mp3;*.flac;*.ogg;*.aiff|Todos los archivos (*.*)|*.*"
        dlg = wx.FileDialog(self, f"Cargar pista en {self.deck.name}", wildcard=wildcard, style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        if dlg.ShowModal() == wx.ID_OK:
            path = dlg.GetPath()
            self.load_audio_file(path)
        dlg.Destroy()

    def OnPlayPause(self, event):
        self.deck.toggle_play_pause()
        state_str = "Reproduciendo" if self.deck.state == DeckAudio.STATE_PLAYING else "Pausado"
        speaker.speak(f"{self.deck.name}: {state_str}")
        self._update_play_button_appearance()

    def _update_play_button_appearance(self):
        if self.deck.state == DeckAudio.STATE_PLAYING:
            self.btn_play.SetLabel("⏸ PAUSE")
            self.btn_play.SetBackgroundColour(wx.Colour(50, 180, 80))
        else:
            self.btn_play.SetLabel("▶ PLAY")
            self.btn_play.SetBackgroundColour(wx.Colour(35, 120, 50))
        self.btn_play.Refresh()

    def OnCueDown(self, event):
        self.deck.cue_down()
        speaker.play_cue_beep()

    def OnCueUp(self, event):
        self.deck.cue_up()

    def OnStop(self, event):
        self.deck.stop()
        self._update_play_button_appearance()
        speaker.speak(f"{self.deck.name}: Detenido")

    def _on_bend(self, amount: float, event):
        self.deck.pitch_bend = amount
        event.Skip()

    def OnPitchSlider(self, event):
        # Mapear -160..+160 a -0.16..+0.16
        val = self.slider_pitch.GetValue()
        pitch_factor = val / 1000.0  # -0.16 a +0.16
        self.deck.pitch = pitch_factor
        pct = pitch_factor * 100.0
        self.lbl_pitch_val.SetLabel(f"{pct:+.1f}%")
        eff_bpm = self.deck.get_effective_bpm()
        if eff_bpm > 0:
            self.lbl_bpm.SetLabel(f"{eff_bpm:.1f} BPM")
        if abs(val) < 2:
            speaker.play_center_click()

    def nudge_pitch_step(self, delta_slider: int):
        """Ajusta el pitch en pasos finos (1 paso = 0.1%)."""
        cur = self.slider_pitch.GetValue()
        new_val = max(-160, min(160, cur + delta_slider))
        self.slider_pitch.SetValue(new_val)
        self.OnPitchSlider(None)

    def OnResetPitch(self, event):
        self.slider_pitch.SetValue(0)
        self.deck.pitch = 0.0
        self.lbl_pitch_val.SetLabel("0.0%")
        speaker.play_center_click()
        speaker.speak(f"{self.deck.name}: Pitch a cero por ciento")

    def OnSyncBPM(self, event):
        """Sincroniza los BPM de este plato con el plato opuesto."""
        if self.get_other_deck_bpm is None or self.deck.track is None:
            return

        other_bpm = self.get_other_deck_bpm()
        if other_bpm <= 0:
            speaker.speak("El otro plato no tiene BPM detectado")
            return

        target_pitch = calculate_pitch_to_match(self.deck.track.bpm, other_bpm)
        target_pitch = max(-self.deck.pitch_range, min(self.deck.pitch_range, target_pitch))

        self.deck.pitch = target_pitch
        slider_val = int(target_pitch * 1000.0)
        self.slider_pitch.SetValue(slider_val)
        self.lbl_pitch_val.SetLabel(f"{target_pitch * 100.0:+.1f}%")
        speaker.speak(f"{self.deck.name} sincronizado a {other_bpm:.1f} BPM")

    def OnTapTempo(self, event):
        bpm = self.tap_tracker.tap()
        if bpm:
            if self.deck.track:
                self.deck.track.bpm = bpm
            self.lbl_bpm.SetLabel(f"{bpm:.1f} BPM")
            speaker.speak(f"Tap: {bpm:.1f} BPM")

    def OnToggleTimeDisplay(self, event):
        self.show_remaining_time = not self.show_remaining_time
        self.lbl_time_mode.SetLabel("REMAIN" if self.show_remaining_time else "ELAPSED")

    def OnLoopIn(self, event):
        self.deck.set_loop_in()
        speaker.play_loop_beep(pitch_high=False)

    def OnLoopOut(self, event):
        self.deck.set_loop_out()
        speaker.play_loop_beep(pitch_high=True)
        self.btn_reloop.SetLabel("LOOP ON")

    def OnReloop(self, event):
        self.deck.toggle_loop()
        self.btn_reloop.SetLabel("LOOP ON" if self.deck.is_looping else "EXIT")
        speaker.speak(f"{self.deck.name}: Bucle {'activado' if self.deck.is_looping else 'desactivado'}")

    def OnAutoLoop(self, beats: float):
        self.deck.auto_loop(beats)
        self.btn_reloop.SetLabel("LOOP ON")
        speaker.speak(f"{self.deck.name}: Bucle de {beats:g} tiempos")

    def OnHotCue(self, number: int):
        if number in self.deck.hot_cues:
            self.deck.jump_hot_cue(number)
            speaker.speak(f"{self.deck.name}: Salto a Cue {number}")
        else:
            self.deck.set_hot_cue(number)
            speaker.speak(f"{self.deck.name}: Guardado Cue {number}")

    def OnUpdateUI(self, event):
        """Actualización periódica de tiempos y estados."""
        elapsed, duration = self.deck.get_current_time()
        if self.show_remaining_time:
            display_sec = max(0.0, duration - elapsed)
            prefix = "-"
        else:
            display_sec = elapsed
            prefix = ""

        mins = int(display_sec // 60)
        secs = display_sec % 60.0
        self.lbl_time.SetLabel(f"{prefix}{mins:02d}:{secs:04.1f}")

        # Efectivo BPM
        eff_bpm = self.deck.get_effective_bpm()
        if eff_bpm > 0:
            self.lbl_bpm.SetLabel(f"{eff_bpm:.1f} BPM")

        # Anuncio accesible de fin de pista (30s y 15s restantes)
        if self.deck.state == DeckAudio.STATE_PLAYING and duration > 45.0:
            rem = duration - elapsed
            if 29.0 <= rem <= 30.2 and not self._warned_30s:
                self._warned_30s = True
                speaker.speak(f"{self.deck.name}: 30 segundos restantes", interrupt=False)
            elif 14.0 <= rem <= 15.2 and not self._warned_15s:
                self._warned_15s = True
                speaker.speak(f"{self.deck.name}: 15 segundos restantes", interrupt=False)

        self._update_play_button_appearance()
