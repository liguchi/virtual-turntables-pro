"""
Panel de Control de Emisión de Radio y Micrófono (BroadcastPanel).
Contiene los controles para:
- Transmisión en vivo por radio (Icecast / Servidor Local) con contador de tiempo y oyentes.
- Activación de Micrófono (On Air / Muted), Push-to-Talk y Auto-Ducking (Talkover).
- Vúmetro de nivel de voz del micrófono y copia rápida de la URL de escucha.
"""
import wx
import time
from typing import Callable, Optional

from ..audio_engine import DJAudioEngine
from ..accessibility import speaker
from .vu_meter import VUMeterCtrl


class BroadcastPanel(wx.Panel):
    """Barra horizontal de radio en streaming y micrófono en vivo."""

    def __init__(self, parent, engine: DJAudioEngine, on_open_settings: Callable[[], None], id=wx.ID_ANY):
        super().__init__(parent, id)
        self.engine = engine
        self.on_open_settings = on_open_settings

        self.SetBackgroundColour(wx.Colour(20, 21, 24))

        self._create_ui()

        # Timer para actualizar estado de emisión, tiempo y vúmetro de micrófono (20 FPS = 50ms)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.OnTimer, self.timer)
        self.Bind(wx.EVT_WINDOW_DESTROY, self.OnDestroy)
        self.timer.Start(50)

    def OnDestroy(self, event):
        if hasattr(self, 'timer') and self.timer.IsRunning():
            self.timer.Stop()
        event.Skip()

    def _create_ui(self):
        outer_sizer = wx.BoxSizer(wx.VERTICAL)
        main_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # ==============================================================
        # 1. SECCIÓN DE MICRÓFONO & TALKOVER (Lado Izquierdo)
        # ==============================================================
        mic_box = wx.BoxSizer(wx.HORIZONTAL)

        lbl_mic_sec = wx.StaticText(self, label="MIC / VOZ:")
        lbl_mic_sec.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_mic_sec.SetForegroundColour(wx.Colour(200, 70, 70))
        mic_box.Add(lbl_mic_sec, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 6)

        # Botón Mic On / Off (F4)
        self.btn_mic = wx.Button(self, label="🎤 MIC OFF", size=(100, 32))
        self.btn_mic.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_mic.SetBackgroundColour(wx.Colour(45, 48, 52))
        self.btn_mic.SetForegroundColour(wx.Colour(220, 225, 230))
        self.btn_mic.SetToolTip("Activar o silenciar el micrófono (Tecla F4)")
        self.btn_mic.Bind(wx.EVT_BUTTON, self.OnToggleMic)
        mic_box.Add(self.btn_mic, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)

        # Botón Push-To-Talk (T)
        self.btn_ptt = wx.Button(self, label="TALK (PTT)", size=(85, 32))
        self.btn_ptt.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_ptt.SetToolTip("Mantener pulsado para hablar (Tecla T)")
        self.btn_ptt.Bind(wx.EVT_LEFT_DOWN, self.OnPTTDown)
        self.btn_ptt.Bind(wx.EVT_LEFT_UP, self.OnPTTUp)
        mic_box.Add(self.btn_ptt, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)

        # Botón Auto-Ducking / Talkover
        self.btn_talkover = wx.ToggleButton(self, label="TALKOVER", size=(80, 32))
        self.btn_talkover.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_talkover.SetValue(True)
        self.btn_talkover.SetBackgroundColour(wx.Colour(30, 80, 110))
        self.btn_talkover.SetToolTip("Atenúa la música automáticamente al hablar")
        self.btn_talkover.Bind(wx.EVT_TOGGLEBUTTON, self.OnToggleTalkover)
        mic_box.Add(self.btn_talkover, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)

        # Deslizador de ganancia de micrófono
        lbl_gain = wx.StaticText(self, label="VOL")
        lbl_gain.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_gain.SetForegroundColour(wx.Colour(160, 165, 175))
        self.slider_mic_gain = wx.Slider(self, value=100, minValue=0, maxValue=150, style=wx.SL_HORIZONTAL, size=(70, 22))
        self.slider_mic_gain.SetToolTip("Volumen de entrada del micrófono")
        self.slider_mic_gain.Bind(wx.EVT_SLIDER, self.OnMicGainSlider)

        mic_box.Add(lbl_gain, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        mic_box.Add(self.slider_mic_gain, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)

        # Vúmetro de micrófono
        self.vu_mic = VUMeterCtrl(self, size=(18, 30))
        mic_box.Add(self.vu_mic, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)

        main_sizer.Add(mic_box, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 2)

        # Separador visual vertical
        sep = wx.StaticLine(self, style=wx.LI_VERTICAL, size=(2, 34))
        main_sizer.Add(sep, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)

        # ==============================================================
        # 2. SECCIÓN DE EMISIÓN DE RADIO EN STREAMING (Lado Derecho)
        # ==============================================================
        radio_box = wx.BoxSizer(wx.HORIZONTAL)

        # Botón grande de Emisión (F9)
        self.btn_broadcast = wx.Button(self, label="● EN VIVO (F9)", size=(125, 34))
        self.btn_broadcast.SetFont(wx.Font(10, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_broadcast.SetBackgroundColour(wx.Colour(50, 55, 60))
        self.btn_broadcast.SetForegroundColour(wx.Colour(230, 235, 240))
        self.btn_broadcast.SetToolTip("Iniciar o detener la transmisión de radio en streaming (Tecla F9)")
        self.btn_broadcast.Bind(wx.EVT_BUTTON, self.OnToggleBroadcast)
        radio_box.Add(self.btn_broadcast, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)

        # Pantalla informativa de estado y oyentes
        info_panel = wx.Panel(self)
        info_panel.SetBackgroundColour(wx.Colour(12, 13, 15))
        info_sizer = wx.BoxSizer(wx.VERTICAL)

        self.lbl_status = wx.StaticText(info_panel, label="⚪ RADIO: DESCONECTADO")
        self.lbl_status.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.lbl_status.SetForegroundColour(wx.Colour(160, 165, 175))

        self.lbl_details = wx.StaticText(info_panel, label="00:00:00 | 0 oyentes")
        self.lbl_details.SetFont(wx.Font(8, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        self.lbl_details.SetForegroundColour(wx.Colour(130, 190, 140))

        info_sizer.Add(self.lbl_status, 0, wx.LEFT | wx.RIGHT | wx.TOP, 2)
        info_sizer.Add(self.lbl_details, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 2)
        info_panel.SetSizer(info_sizer)

        radio_box.Add(info_panel, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)

        # Botón para copiar enlace de escucha de la radio
        self.btn_copy_url = wx.Button(self, label="🔗 Copiar URL", size=(90, 28))
        self.btn_copy_url.SetToolTip("Copiar enlace de streaming para que los oyentes escuchen tu sesión")
        self.btn_copy_url.Bind(wx.EVT_BUTTON, self.OnCopyURL)
        radio_box.Add(self.btn_copy_url, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)

        # Botón para abrir configuración de radio
        self.btn_settings = wx.Button(self, label="⚙ Radio...", size=(80, 28))
        self.btn_settings.SetToolTip("Configurar servidor Icecast o servidor local")
        self.btn_settings.Bind(wx.EVT_BUTTON, lambda e: self.on_open_settings())
        radio_box.Add(self.btn_settings, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)

        main_sizer.Add(radio_box, 1, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 2)

        outer_sizer.Add(main_sizer, 0, wx.EXPAND)

        # ==============================================================
        # 3. FILA INFERIOR: GRABADOR (REC), AUTO-DJ Y SAMPLER (PADS 1-4)
        # ==============================================================
        tools_sizer = wx.BoxSizer(wx.HORIZONTAL)

        self.btn_rec = wx.Button(self, label="⏺ REC MIX", size=(92, 26))
        self.btn_rec.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_rec.SetBackgroundColour(wx.Colour(50, 52, 58))
        self.btn_rec.SetForegroundColour(wx.Colour(230, 235, 240))
        self.btn_rec.SetToolTip("Grabar la mezcla completa en archivo WAV")
        self.btn_rec.Bind(wx.EVT_BUTTON, self.OnToggleRecord)
        tools_sizer.Add(self.btn_rec, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 6)

        self.auto_dj_enabled = False
        self.btn_autodj = wx.ToggleButton(self, label="AUTO-DJ", size=(80, 26))
        self.btn_autodj.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_autodj.SetToolTip("Al terminar un plato, inicia automáticamente el otro con crossfade")
        self.btn_autodj.Bind(wx.EVT_TOGGLEBUTTON, self.OnToggleAutoDJ)
        tools_sizer.Add(self.btn_autodj, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)

        lbl_pads = wx.StaticText(self, label="JINGLES:")
        lbl_pads.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_pads.SetForegroundColour(wx.Colour(160, 175, 190))
        tools_sizer.Add(lbl_pads, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)

        self.pad_buttons = {}
        for pid in range(1, 5):
            btn_pad = wx.Button(self, label=f"[{pid}] Vacío", size=(105, 26))
            btn_pad.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
            btn_pad.SetToolTip(f"Clic izquierdo: Disparar Pad {pid} (Tecla {pid}) | Clic derecho: Cargar audio")
            btn_pad.Bind(wx.EVT_BUTTON, lambda e, p=pid: self.trigger_pad(p))
            btn_pad.Bind(wx.EVT_RIGHT_DOWN, lambda e, p=pid: self.load_pad_dialog(p))
            self.pad_buttons[pid] = btn_pad
            tools_sizer.Add(btn_pad, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)

        outer_sizer.Add(tools_sizer, 0, wx.EXPAND | wx.TOP | wx.BOTTOM, 3)

        self.SetSizer(outer_sizer)

    def OnToggleMic(self, event):
        is_open = self.engine.mic.toggle_mic()
        self._update_mic_ui(is_open)
        speaker.speak("Micrófono al aire" if is_open else "Micrófono cerrado")

    def OnToggleRecord(self, event):
        if self.engine.recorder.is_recording:
            path = self.engine.recorder.stop()
            self.btn_rec.SetLabel("⏺ REC MIX")
            self.btn_rec.SetBackgroundColour(wx.Colour(50, 52, 58))
            self.btn_rec.Refresh()
            speaker.speak("Grabación detenida y guardada")
            if path:
                wx.MessageBox(f"Sesión guardada en:\n{path}", "Grabación Finalizada", wx.OK | wx.ICON_INFORMATION)
        else:
            import os
            rec_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "recordings")
            self.engine.recorder.start(rec_dir)
            self.btn_rec.SetLabel("⏹ REC 00:00")
            self.btn_rec.SetBackgroundColour(wx.Colour(200, 30, 30))
            self.btn_rec.Refresh()
            speaker.speak("Grabación de sesión iniciada")

    def OnToggleAutoDJ(self, event):
        self.auto_dj_enabled = self.btn_autodj.GetValue()
        self.btn_autodj.SetBackgroundColour(wx.Colour(40, 130, 70) if self.auto_dj_enabled else wx.NullColour)
        self.btn_autodj.Refresh()
        speaker.speak("Auto DJ activado" if self.auto_dj_enabled else "Auto DJ desactivado")

    def trigger_pad(self, pad_id: int):
        if not self.engine.sampler.trigger(pad_id):
            self.load_pad_dialog(pad_id)

    def load_pad_dialog(self, pad_id: int):
        wildcard = "Archivos de audio (*.wav;*.mp3;*.flac;*.ogg)|*.wav;*.mp3;*.flac;*.ogg|Todos (*.*)|*.*"
        dlg = wx.FileDialog(self, f"Cargar Jingle / Efecto en Pad {pad_id}", wildcard=wildcard, style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        if dlg.ShowModal() == wx.ID_OK:
            path = dlg.GetPath()
            try:
                name = self.engine.sampler.load_pad(pad_id, path)
                short_name = name[:10] + ".." if len(name) > 10 else name
                self.pad_buttons[pad_id].SetLabel(f"[{pad_id}] {short_name}")
                speaker.speak(f"Pad {pad_id} cargado: {name}")
            except Exception as e:
                wx.MessageBox(f"Error al cargar pad: {e}", "Error", wx.OK | wx.ICON_ERROR)
        dlg.Destroy()

    def OnPTTDown(self, event):
        self.engine.mic.set_mic_open(True)
        self._update_mic_ui(True)
        speaker.speak("Hablando por micrófono")

    def OnPTTUp(self, event):
        self.engine.mic.set_mic_open(False)
        self._update_mic_ui(False)

    def OnToggleTalkover(self, event):
        val = self.btn_talkover.GetValue()
        self.engine.mic.talkover_enabled = val
        self.btn_talkover.SetBackgroundColour(wx.Colour(30, 80, 110) if val else wx.NullColour)
        speaker.speak("Atenuación automática activada" if val else "Atenuación automática desactivada")
        self.btn_talkover.Refresh()

    def OnMicGainSlider(self, event):
        val = self.slider_mic_gain.GetValue()
        self.engine.mic.volume = val / 100.0

    def _update_mic_ui(self, is_open: bool):
        if is_open:
            self.btn_mic.SetLabel("🔴 MIC ON AIR")
            self.btn_mic.SetBackgroundColour(wx.Colour(210, 35, 35))
            self.btn_mic.SetForegroundColour(wx.Colour(255, 255, 255))
        else:
            self.btn_mic.SetLabel("🎤 MIC OFF")
            self.btn_mic.SetBackgroundColour(wx.Colour(45, 48, 52))
            self.btn_mic.SetForegroundColour(wx.Colour(220, 225, 230))
        self.btn_mic.Refresh()

    def OnToggleBroadcast(self, event):
        if self.engine.broadcaster.is_broadcasting():
            self.engine.broadcaster.stop_broadcast()
            self._update_broadcast_ui(False)
            speaker.speak("Emisión de radio detenida.")
        else:
            ok, msg, urls = self.engine.broadcaster.start_broadcast()
            if ok:
                self._update_broadcast_ui(True)
                url_str = urls[0] if urls else ""
                speaker.speak(f"Radio transmitiendo en vivo en {url_str}")
            else:
                wx.MessageBox(f"No se pudo iniciar la emisión de radio:\n{msg}", "Error de Emisión", wx.OK | wx.ICON_ERROR)
                speaker.speak(f"Error al iniciar emisión: {msg}")

    def _update_broadcast_ui(self, is_broadcasting: bool):
        if is_broadcasting:
            self.btn_broadcast.SetLabel("■ DETENER (F9)")
            self.btn_broadcast.SetBackgroundColour(wx.Colour(220, 30, 30))
            self.btn_broadcast.SetForegroundColour(wx.Colour(255, 255, 255))
            self.lbl_status.SetLabel("🔴 RADIO: EN VIVO")
            self.lbl_status.SetForegroundColour(wx.Colour(255, 60, 60))
        else:
            self.btn_broadcast.SetLabel("● EN VIVO (F9)")
            self.btn_broadcast.SetBackgroundColour(wx.Colour(50, 55, 60))
            self.btn_broadcast.SetForegroundColour(wx.Colour(230, 235, 240))
            self.lbl_status.SetLabel("⚪ RADIO: DESCONECTADO")
            self.lbl_status.SetForegroundColour(wx.Colour(160, 165, 175))
            self.lbl_details.SetLabel("00:00:00 | 0 oyentes")
        self.btn_broadcast.Refresh()

    def OnCopyURL(self, event):
        urls = self.engine.broadcaster.get_stream_urls()
        if not urls:
            urls = [f"http://localhost:{self.engine.broadcaster.local_port}{self.engine.broadcaster.local_mount}"]

        # Preferir IP de red si hay más de una
        best_url = urls[-1]
        if wx.TheClipboard.Open():
            wx.TheClipboard.SetData(wx.TextDataObject(best_url))
            wx.TheClipboard.Close()
            speaker.speak(f"Enlace de radio copiado al portapapeles: {best_url}")
            wx.MessageBox(f"Enlace de transmisión copiado al portapapeles:\n\n{best_url}\n\nCompártelo con tus oyentes para que escuchen en vivo.", "URL Copiada", wx.OK | wx.ICON_INFORMATION)
        else:
            wx.MessageBox(f"Enlace de escucha:\n{best_url}", "URL de Transmisión", wx.OK | wx.ICON_INFORMATION)

    def OnTimer(self, event):
        # Actualizar vúmetro de micrófono
        self.vu_mic.set_levels(self.engine.mic.mic_peak, self.engine.mic.mic_peak)

        # Actualizar datos de radio en tiempo real
        if self.engine.recorder.is_recording:
            rec_sec = int(self.engine.recorder.get_elapsed_seconds())
            self.btn_rec.SetLabel(f"⏹ {rec_sec // 60:02d}:{rec_sec % 60:02d}")

        if self.engine.broadcaster.is_broadcasting():
            uptime_sec = int(self.engine.broadcaster.get_uptime_seconds())
            hrs = uptime_sec // 3600
            mins = (uptime_sec % 3600) // 60
            secs = uptime_sec % 60
            time_str = f"{hrs:02d}:{mins:02d}:{secs:02d}"

            listeners = self.engine.broadcaster.get_listener_count()
            self.lbl_details.SetLabel(f"{time_str} | {listeners} oyentes")
            self.lbl_status.SetLabel("🔴 RADIO: EN VIVO")
            self.lbl_status.SetForegroundColour(wx.Colour(255, 60, 60))
