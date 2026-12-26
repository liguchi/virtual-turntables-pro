"""
Panel de la Mesa de Mezclas Central (MixerPanel) para Virtual Turntables.
Incluye faders de canal A y B, ecualizador de 3 bandas (Graves, Medios, Agudos) con botones KILL,
ganancia (Gain), pre-escucha (PFL Cue), vúmetros LED estéreo, volumen Master y el Crossfader horizontal.
"""
import wx
from typing import Callable, Optional

from ..audio_engine import DJAudioEngine, DeckAudio
from ..accessibility import speaker
from .vu_meter import VUMeterCtrl


class MixerPanel(wx.Panel):
    """Mesa de mezclas de dos canales con ecualización, medidores y crossfader."""

    def __init__(self, parent, engine: DJAudioEngine, id=wx.ID_ANY):
        super().__init__(parent, id)
        self.engine = engine
        self.deck_a = engine.deck_a
        self.deck_b = engine.deck_b

        self.SetBackgroundColour(wx.Colour(20, 22, 25))

        self._create_ui()

        # Timer para actualizar vúmetros en tiempo real (30 FPS = 33ms)
        self.vu_timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.OnUpdateVUMeters, self.vu_timer)
        self.Bind(wx.EVT_WINDOW_DESTROY, self.OnDestroy)
        self.vu_timer.Start(33)

    def OnDestroy(self, event):
        if hasattr(self, 'vu_timer') and self.vu_timer.IsRunning():
            self.vu_timer.Stop()
        event.Skip()

    def _create_ui(self):
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # 1. Cabecera del Mezclador
        header_lbl = wx.StaticText(self, label="— DJ MIXER & CROSSFADER —", style=wx.ALIGN_CENTER_HORIZONTAL)
        header_lbl.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        header_lbl.SetForegroundColour(wx.Colour(140, 150, 165))
        main_sizer.Add(header_lbl, 0, wx.EXPAND | wx.TOP | wx.BOTTOM, 4)

        # 2. Canales A, Sección Central (Master/Monitores) y Canal B
        channels_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Canal A (Izquierdo)
        self.strip_a = self._create_channel_strip(self.deck_a, wx.Colour(0, 190, 220))
        channels_sizer.Add(self.strip_a, 1, wx.EXPAND | wx.RIGHT, 4)

        # Sección Central (Master, Auriculares y Curva)
        master_strip = self._create_master_section()
        channels_sizer.Add(master_strip, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 4)

        # Canal B (Derecho)
        self.strip_b = self._create_channel_strip(self.deck_b, wx.Colour(255, 120, 30))
        channels_sizer.Add(self.strip_b, 1, wx.EXPAND | wx.LEFT, 4)

        main_sizer.Add(channels_sizer, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)

        # 3. Sección inferior: Crossfader Horizontal
        crossfader_box = wx.BoxSizer(wx.VERTICAL)

        cf_labels_sizer = wx.BoxSizer(wx.HORIZONTAL)
        lbl_a = wx.StaticText(self, label="◄ PLATO A")
        lbl_a.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_a.SetForegroundColour(wx.Colour(0, 190, 220))

        lbl_center = wx.StaticText(self, label="▲ CENTRO")
        lbl_center.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        lbl_center.SetForegroundColour(wx.Colour(120, 130, 140))

        lbl_b = wx.StaticText(self, label="PLATO B ►")
        lbl_b.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_b.SetForegroundColour(wx.Colour(255, 120, 30))

        cf_labels_sizer.Add(lbl_a, 0, wx.LEFT, 8)
        cf_labels_sizer.AddStretchSpacer()
        cf_labels_sizer.Add(lbl_center, 0)
        cf_labels_sizer.AddStretchSpacer()
        cf_labels_sizer.Add(lbl_b, 0, wx.RIGHT, 8)
        crossfader_box.Add(cf_labels_sizer, 0, wx.EXPAND | wx.TOP, 4)

        # Deslizador horizontal del Crossfader (-100 a +100)
        self.slider_crossfader = wx.Slider(self, value=0, minValue=-100, maxValue=100,
                                           style=wx.SL_HORIZONTAL, size=(240, 28))
        self.slider_crossfader.SetToolTip("Crossfader: Mezcla entre Plato A y Plato B (Flechas Izq/Der)")
        self.slider_crossfader.Bind(wx.EVT_SLIDER, self.OnCrossfaderSlider)
        crossfader_box.Add(self.slider_crossfader, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        main_sizer.Add(crossfader_box, 0, wx.EXPAND | wx.ALL, 4)

        self.SetSizer(main_sizer)

    def _create_channel_strip(self, deck: DeckAudio, accent_color: wx.Colour) -> wx.Panel:
        """Crea la tira de controles de un canal (Gain, EQ 3 bandas, Kill, Fader, VU)."""
        panel = wx.Panel(self)
        panel.SetBackgroundColour(wx.Colour(24, 26, 30))
        sizer = wx.BoxSizer(wx.VERTICAL)

        # Nombre de canal
        lbl = wx.StaticText(panel, label=deck.name.split()[0].upper(), style=wx.ALIGN_CENTER_HORIZONTAL)
        lbl.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl.SetForegroundColour(accent_color)
        sizer.Add(lbl, 0, wx.EXPAND | wx.TOP, 4)

        # Ganancia (Trim) -12dB a +12dB
        gain_sizer = wx.BoxSizer(wx.HORIZONTAL)
        lbl_gain = wx.StaticText(panel, label="GAIN")
        lbl_gain.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_gain.SetForegroundColour(wx.Colour(160, 165, 175))
        slider_gain = wx.Slider(panel, value=0, minValue=-12, maxValue=12, style=wx.SL_HORIZONTAL, size=(60, 20))
        slider_gain.Bind(wx.EVT_SLIDER, lambda e, d=deck, s=slider_gain: self._on_gain(d, s))
        gain_sizer.Add(lbl_gain, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        gain_sizer.Add(slider_gain, 1, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(gain_sizer, 0, wx.EXPAND | wx.ALL, 3)

        # Ecualizador de 3 bandas (HIGH, MID, LOW) + Botones KILL
        for band_name, default_val, is_high in [("HIGH", 0, True), ("MID", 0, False), ("LOW", 0, False)]:
            eq_sizer = wx.BoxSizer(wx.HORIZONTAL)
            lbl_eq = wx.StaticText(panel, label=band_name, size=(30, -1))
            lbl_eq.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
            lbl_eq.SetForegroundColour(wx.Colour(170, 180, 190))

            slider_eq = wx.Slider(panel, value=0, minValue=-24, maxValue=6, style=wx.SL_HORIZONTAL, size=(60, 20))
            btn_kill = wx.ToggleButton(panel, label="KILL", size=(34, 18))
            btn_kill.SetFont(wx.Font(6, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))

            # Conexión de eventos
            if band_name == "HIGH":
                slider_eq.Bind(wx.EVT_SLIDER, lambda e, d=deck, s=slider_eq: self._on_eq(d, 'high', s))
                btn_kill.Bind(wx.EVT_TOGGLEBUTTON, lambda e, d=deck, b=btn_kill: self._on_kill(d, 'high', b))
            elif band_name == "MID":
                slider_eq.Bind(wx.EVT_SLIDER, lambda e, d=deck, s=slider_eq: self._on_eq(d, 'mid', s))
                btn_kill.Bind(wx.EVT_TOGGLEBUTTON, lambda e, d=deck, b=btn_kill: self._on_kill(d, 'mid', b))
            else:
                slider_eq.Bind(wx.EVT_SLIDER, lambda e, d=deck, s=slider_eq: self._on_eq(d, 'low', s))
                btn_kill.Bind(wx.EVT_TOGGLEBUTTON, lambda e, d=deck, b=btn_kill: self._on_kill(d, 'low', b))

            eq_sizer.Add(lbl_eq, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
            eq_sizer.Add(slider_eq, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
            eq_sizer.Add(btn_kill, 0, wx.ALIGN_CENTER_VERTICAL)
            sizer.Add(eq_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 2)

        # Botón PFL (Pre-escucha en auriculares)
        btn_pfl = wx.ToggleButton(panel, label="🎧 CUE", size=(70, 24))
        btn_pfl.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        btn_pfl.Bind(wx.EVT_TOGGLEBUTTON, lambda e, d=deck, b=btn_pfl: self._on_pfl(d, b))
        sizer.Add(btn_pfl, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP | wx.BOTTOM, 4)

        # Filtro DJ (LPF <-> HPF)
        flt_sizer = wx.BoxSizer(wx.HORIZONTAL)
        lbl_flt = wx.StaticText(panel, label="FLT", size=(24, -1))
        lbl_flt.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_flt.SetForegroundColour(wx.Colour(100, 190, 255))
        slider_flt = wx.Slider(panel, value=0, minValue=-100, maxValue=100, style=wx.SL_HORIZONTAL, size=(70, 20))
        slider_flt.SetToolTip("Filtro DJ: Izquierda = Graves (LPF), Centro = Neutro, Derecha = Agudos (HPF)")
        slider_flt.Bind(wx.EVT_SLIDER, lambda e, d=deck, s=slider_flt: self._on_filter(d, s))
        flt_sizer.Add(lbl_flt, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        flt_sizer.Add(slider_flt, 1, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(flt_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 4)

        # Fader de volumen de canal + Vúmetro estéreo
        fader_vu_sizer = wx.BoxSizer(wx.HORIZONTAL)

        slider_vol = wx.Slider(panel, value=100, minValue=0, maxValue=100,
                               style=wx.SL_VERTICAL | wx.SL_INVERSE, size=(32, 130))
        slider_vol.SetToolTip(f"Volumen de canal {deck.name}")
        slider_vol.Bind(wx.EVT_SLIDER, lambda e, d=deck, s=slider_vol: self._on_volume(d, s))

        vu_meter = VUMeterCtrl(panel, size=(24, 130))
        if deck == self.deck_a:
            self.vu_a = vu_meter
        else:
            self.vu_b = vu_meter

        fader_vu_sizer.Add(slider_vol, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        fader_vu_sizer.Add(vu_meter, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(fader_vu_sizer, 1, wx.EXPAND | wx.ALL, 4)

        panel.SetSizer(sizer)
        return panel

    def _create_master_section(self) -> wx.Panel:
        """Crea la sección central de volumen Master, vúmetro general y curva de corte."""
        panel = wx.Panel(self)
        panel.SetBackgroundColour(wx.Colour(18, 20, 22))
        sizer = wx.BoxSizer(wx.VERTICAL)

        lbl = wx.StaticText(panel, label="MASTER", style=wx.ALIGN_CENTER_HORIZONTAL)
        lbl.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl.SetForegroundColour(wx.Colour(240, 240, 240))
        sizer.Add(lbl, 0, wx.EXPAND | wx.TOP, 4)

        # Vúmetro Master estéreo
        self.vu_master = VUMeterCtrl(panel, size=(26, 95))
        sizer.Add(self.vu_master, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.ALL, 4)

        # Fader / Slider Master
        slider_master = wx.Slider(panel, value=100, minValue=0, maxValue=125,
                                  style=wx.SL_VERTICAL | wx.SL_INVERSE, size=(28, 80))
        slider_master.SetToolTip("Volumen Master General")
        slider_master.Bind(wx.EVT_SLIDER, self.OnMasterVolume)
        sizer.Add(slider_master, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 4)

        # Selector de curva de crossfader
        lbl_curve = wx.StaticText(panel, label="CURVE")
        lbl_curve.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        lbl_curve.SetForegroundColour(wx.Colour(130, 140, 150))
        sizer.Add(lbl_curve, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 2)

        curves = ["Smooth", "Linear", "Cut"]
        self.choice_curve = wx.Choice(panel, choices=curves, size=(66, 22))
        self.choice_curve.SetSelection(0)
        self.choice_curve.Bind(wx.EVT_CHOICE, self.OnCurveChanged)
        sizer.Add(self.choice_curve, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 4)

        panel.SetSizer(sizer)
        return panel

    def _on_gain(self, deck: DeckAudio, slider: wx.Slider):
        deck.gain_db = float(slider.GetValue())

    def _on_eq(self, deck: DeckAudio, band: str, slider: wx.Slider):
        val = float(slider.GetValue())
        if band == 'high':
            deck.eq_high_db = val
        elif band == 'mid':
            deck.eq_mid_db = val
        elif band == 'low':
            deck.eq_low_db = val

    def _on_kill(self, deck: DeckAudio, band: str, btn: wx.ToggleButton):
        state = btn.GetValue()
        if band == 'high':
            deck.kill_high = state
            btn.SetBackgroundColour(wx.Colour(200, 40, 40) if state else wx.NullColour)
            speaker.speak(f"{deck.name}: Agudos {'cortados' if state else 'activos'}")
        elif band == 'mid':
            deck.kill_mid = state
            btn.SetBackgroundColour(wx.Colour(200, 40, 40) if state else wx.NullColour)
            speaker.speak(f"{deck.name}: Medios {'cortados' if state else 'activos'}")
        elif band == 'low':
            deck.kill_low = state
            btn.SetBackgroundColour(wx.Colour(200, 40, 40) if state else wx.NullColour)
            speaker.speak(f"{deck.name}: Graves {'cortados' if state else 'activos'}")
        btn.Refresh()

    def _on_pfl(self, deck: DeckAudio, btn: wx.ToggleButton):
        deck.pfl_cue = btn.GetValue()
        btn.SetBackgroundColour(wx.Colour(40, 140, 220) if deck.pfl_cue else wx.NullColour)
        speaker.speak(f"{deck.name}: Pre-escucha en auriculares {'activada' if deck.pfl_cue else 'desactivada'}")
        btn.Refresh()

    def _on_volume(self, deck: DeckAudio, slider: wx.Slider):
        deck.volume = slider.GetValue() / 100.0

    def _on_filter(self, deck: DeckAudio, slider: wx.Slider):
        val = slider.GetValue()
        deck.filter_val = val / 100.0
        if abs(val) < 4:
            deck.filter_val = 0.0
            speaker.play_center_click()

    def OnMasterVolume(self, event):
        val = event.GetEventObject().GetValue()
        self.engine.master_volume = val / 100.0

    def OnCurveChanged(self, event):
        sel = self.choice_curve.GetStringSelection()
        if sel == "Smooth":
            self.engine.crossfader_curve = DJAudioEngine.CURVE_SMOOTH
        elif sel == "Linear":
            self.engine.crossfader_curve = DJAudioEngine.CURVE_LINEAR
        else:
            self.engine.crossfader_curve = DJAudioEngine.CURVE_CUT
        speaker.speak(f"Curva de crossfader: {sel}")

    def OnCrossfaderSlider(self, event):
        val = self.slider_crossfader.GetValue()  # -100 a +100
        norm_val = val / 100.0
        self.engine.set_crossfader(norm_val)

        if abs(val) < 3:
            speaker.play_center_click()

    def OnUpdateVUMeters(self, event):
        """Actualiza las barras LED de los canales y la salida Master."""
        self.vu_a.set_levels(self.deck_a.peak_l, self.deck_a.peak_r)
        self.vu_b.set_levels(self.deck_b.peak_l, self.deck_b.peak_r)
        self.vu_master.set_levels(self.engine.master_peak_l, self.engine.master_peak_r)
