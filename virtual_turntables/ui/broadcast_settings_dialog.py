"""
Diálogo de Configuración de Emisión de Radio y Micrófono (BroadcastSettingsDialog).
Permite configurar servidores Icecast/Locales, calidad MP3, tarjeta de entrada de micrófono
y parámetros de Talkover / Auto-Ducking.
"""
import wx
from typing import List, Tuple

from ..audio_engine import DJAudioEngine
from ..mic_capture import MicCapture


class BroadcastSettingsDialog(wx.Dialog):
    """Diálogo de opciones avanzadas para transmisión y micrófono."""

    def __init__(self, parent, engine: DJAudioEngine):
        super().__init__(parent, title="Configuración de Radio y Micrófono", size=(520, 440))
        self.CenterOnParent()
        self.engine = engine
        self.broadcaster = engine.broadcaster
        self.mic = engine.mic

        self._create_ui()

    def _create_ui(self):
        panel = wx.Panel(self)
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        notebook = wx.Notebook(panel)

        # ==============================================================
        # PESTAÑA 1: SERVIDOR DE RADIO
        # ==============================================================
        tab_radio = wx.Panel(notebook)
        radio_sizer = wx.BoxSizer(wx.VERTICAL)

        # Modo de servidor
        lbl_mode = wx.StaticText(tab_radio, label="Modalidad de Emisión:")
        lbl_mode.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        radio_sizer.Add(lbl_mode, 0, wx.ALL, 6)

        self.radio_mode_local = wx.RadioButton(tab_radio, label="Servidor HTTP Local Integrado (Transmisión directa por IP / Red)", style=wx.RB_GROUP)
        self.radio_mode_icecast = wx.RadioButton(tab_radio, label="Servidor Remoto Icecast 2 / Shoutcast")
        if self.broadcaster.mode == "icecast":
            self.radio_mode_icecast.SetValue(True)
        else:
            self.radio_mode_local.SetValue(True)

        radio_sizer.Add(self.radio_mode_local, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 4)
        radio_sizer.Add(self.radio_mode_icecast, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Opciones Servidor Local
        box_local = wx.StaticBoxSizer(wx.VERTICAL, tab_radio, "Servidor Local Integrado")
        grid_local = wx.FlexGridSizer(rows=2, cols=2, vgap=4, hgap=6)
        grid_local.Add(wx.StaticText(box_local.GetStaticBox(), label="Puerto Local:"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.txt_local_port = wx.TextCtrl(box_local.GetStaticBox(), value=str(self.broadcaster.local_port), size=(70, 22))
        grid_local.Add(self.txt_local_port, 0)

        grid_local.Add(wx.StaticText(box_local.GetStaticBox(), label="Punto de Montaje:"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.txt_local_mount = wx.TextCtrl(box_local.GetStaticBox(), value=self.broadcaster.local_mount, size=(160, 22))
        grid_local.Add(self.txt_local_mount, 1, wx.EXPAND)
        box_local.Add(grid_local, 0, wx.ALL, 4)
        radio_sizer.Add(box_local, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        # Opciones Icecast Remoto
        box_icecast = wx.StaticBoxSizer(wx.VERTICAL, tab_radio, "Servidor Remoto Icecast 2")
        grid_ice = wx.FlexGridSizer(rows=4, cols=2, vgap=4, hgap=6)

        grid_ice.Add(wx.StaticText(box_icecast.GetStaticBox(), label="Servidor / Host:"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.txt_ice_host = wx.TextCtrl(box_icecast.GetStaticBox(), value=self.broadcaster.icecast_host, size=(200, 22))
        grid_ice.Add(self.txt_ice_host, 1, wx.EXPAND)

        grid_ice.Add(wx.StaticText(box_icecast.GetStaticBox(), label="Puerto:"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.txt_ice_port = wx.TextCtrl(box_icecast.GetStaticBox(), value=str(self.broadcaster.icecast_port), size=(70, 22))
        grid_ice.Add(self.txt_ice_port, 0)

        grid_ice.Add(wx.StaticText(box_icecast.GetStaticBox(), label="Punto de Montaje:"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.txt_ice_mount = wx.TextCtrl(box_icecast.GetStaticBox(), value=self.broadcaster.icecast_mount, size=(160, 22))
        grid_ice.Add(self.txt_ice_mount, 1, wx.EXPAND)

        grid_ice.Add(wx.StaticText(box_icecast.GetStaticBox(), label="Contraseña (Source):"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.txt_ice_pass = wx.TextCtrl(box_icecast.GetStaticBox(), value=self.broadcaster.icecast_password, style=wx.TE_PASSWORD, size=(160, 22))
        grid_ice.Add(self.txt_ice_pass, 1, wx.EXPAND)

        box_icecast.Add(grid_ice, 0, wx.ALL, 4)
        radio_sizer.Add(box_icecast, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        # Calidad de codificación MP3
        bitrate_sizer = wx.BoxSizer(wx.HORIZONTAL)
        lbl_br = wx.StaticText(tab_radio, label="Calidad de audio (Bitrate MP3):")
        self.choice_bitrate = wx.Choice(tab_radio, choices=[
            "64 kbps (Bajo consumo de datos)",
            "128 kbps (Estándar recomendado)",
            "192 kbps (Alta fidelidad)",
            "256 kbps (Muy alta fidelidad)",
            "320 kbps (Máxima calidad de estudio)"
        ])
        br_map = {64: 0, 128: 1, 192: 2, 256: 3, 320: 4}
        self.choice_bitrate.SetSelection(br_map.get(self.broadcaster.bitrate, 1))
        bitrate_sizer.Add(lbl_br, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        bitrate_sizer.Add(self.choice_bitrate, 1, wx.ALIGN_CENTER_VERTICAL)
        radio_sizer.Add(bitrate_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        tab_radio.SetSizer(radio_sizer)
        notebook.AddPage(tab_radio, "Servidor de Radio")

        # ==============================================================
        # PESTAÑA 2: CONFIGURACIÓN DE MICRÓFONO
        # ==============================================================
        tab_mic = wx.Panel(notebook)
        mic_sizer = wx.BoxSizer(wx.VERTICAL)

        lbl_mic_dev = wx.StaticText(tab_mic, label="Dispositivo de entrada de Micrófono:")
        lbl_mic_dev.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        mic_sizer.Add(lbl_mic_dev, 0, wx.ALL, 6)

        self.input_devices: List[Tuple[int, str]] = MicCapture.get_input_devices()
        dev_names = [d[1] for d in self.input_devices]
        self.combo_mic_dev = wx.Choice(tab_mic, choices=dev_names)

        cur_sel = 0
        if self.mic.device_id is not None:
            for idx, (d_id, _) in enumerate(self.input_devices):
                if d_id == self.mic.device_id:
                    cur_sel = idx
                    break
        if dev_names:
            self.combo_mic_dev.SetSelection(cur_sel)

        mic_sizer.Add(self.combo_mic_dev, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Parámetros de Auto-Ducking (Talkover)
        box_duck = wx.StaticBoxSizer(wx.VERTICAL, tab_mic, "Atenuación Automática de Música (Auto-Ducking)")
        duck_grid = wx.FlexGridSizer(rows=2, cols=2, vgap=8, hgap=8)

        duck_grid.Add(wx.StaticText(box_duck.GetStaticBox(), label="Nivel de atenuación al hablar:"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.choice_duck_level = wx.Choice(box_duck.GetStaticBox(), choices=[
            "-6 dB (Música baja suavemente)",
            "-10 dB (Recomendado estándar de radio)",
            "-16 dB (Voz muy predominante)",
            "-24 dB (Casi silencio de música)"
        ])
        # Mapear target
        t = self.mic.ducking_target
        if t >= 0.45:
            d_sel = 0
        elif t >= 0.25:
            d_sel = 1
        elif t >= 0.12:
            d_sel = 2
        else:
            d_sel = 3
        self.choice_duck_level.SetSelection(d_sel)
        duck_grid.Add(self.choice_duck_level, 1, wx.EXPAND)

        box_duck.Add(duck_grid, 0, wx.ALL, 4)
        mic_sizer.Add(box_duck, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Monitoreo en auriculares
        self.chk_monitor_mic = wx.CheckBox(tab_mic, label="Escuchar mi propia voz por los auriculares (Pre-escucha)")
        self.chk_monitor_mic.SetValue(self.mic.monitor_in_headphones)
        self.chk_monitor_mic.SetToolTip("Si usas altavoces manténlo desactivado para evitar acoples de retroalimentación")
        mic_sizer.Add(self.chk_monitor_mic, 0, wx.ALL, 6)

        tab_mic.SetSizer(mic_sizer)
        notebook.AddPage(tab_mic, "Micrófono & Talkover")

        main_sizer.Add(notebook, 1, wx.EXPAND | wx.ALL, 6)

        # Botones Aceptar / Cancelar
        btn_sizer = wx.StdDialogButtonSizer()
        btn_ok = wx.Button(panel, wx.ID_OK, label="Guardar")
        btn_cancel = wx.Button(panel, wx.ID_CANCEL, label="Cancelar")
        btn_ok.SetDefault()
        btn_sizer.AddButton(btn_ok)
        btn_sizer.AddButton(btn_cancel)
        btn_sizer.Realize()

        btn_ok.Bind(wx.EVT_BUTTON, self.OnSave)

        main_sizer.Add(btn_sizer, 0, wx.ALIGN_RIGHT | wx.ALL, 8)
        panel.SetSizer(main_sizer)

    def OnSave(self, event):
        # 1. Guardar configuración de radio
        if self.radio_mode_icecast.GetValue():
            self.broadcaster.mode = "icecast"
        else:
            self.broadcaster.mode = "local"

        try:
            self.broadcaster.local_port = int(self.txt_local_port.GetValue().strip())
        except Exception:
            self.broadcaster.local_port = 8000

        self.broadcaster.local_mount = self.txt_local_mount.GetValue().strip()

        self.broadcaster.icecast_host = self.txt_ice_host.GetValue().strip()
        try:
            self.broadcaster.icecast_port = int(self.txt_ice_port.GetValue().strip())
        except Exception:
            self.broadcaster.icecast_port = 8000

        self.broadcaster.icecast_mount = self.txt_ice_mount.GetValue().strip()
        self.broadcaster.icecast_password = self.txt_ice_pass.GetValue()

        br_values = [64, 128, 192, 256, 320]
        sel_br = self.choice_bitrate.GetSelection()
        chosen_br = br_values[sel_br] if sel_br < len(br_values) else 128
        self.broadcaster.bitrate = chosen_br
        self.engine.encoder.reset(bitrate=chosen_br)

        # 2. Guardar configuración de micrófono
        sel_mic_idx = self.combo_mic_dev.GetSelection()
        if sel_mic_idx != wx.NOT_FOUND and sel_mic_idx < len(self.input_devices):
            new_dev_id = self.input_devices[sel_mic_idx][0]
            if new_dev_id != self.mic.device_id:
                self.mic.start(new_dev_id)

        duck_targets = [0.50, 0.30, 0.15, 0.05]
        sel_d = self.choice_duck_level.GetSelection()
        self.mic.ducking_target = duck_targets[sel_d] if sel_d < len(duck_targets) else 0.30

        self.mic.monitor_in_headphones = self.chk_monitor_mic.GetValue()

        self.EndModal(wx.ID_OK)
