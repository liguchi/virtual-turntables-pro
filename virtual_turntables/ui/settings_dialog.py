"""
Diálogo de Configuración de Audio y Dispositivos de Salida (AudioSettingsDialog).
Permite seleccionar la tarjeta de sonido, frecuencia de muestreo y tamaño de buffer/latencia.
"""
import wx
import sounddevice as sd
from typing import List, Tuple, Optional


class AudioSettingsDialog(wx.Dialog):
    """Diálogo para configurar el hardware de audio y latencia."""

    def __init__(self, parent, current_device_id: Optional[int], current_sr: int, current_blocksize: int):
        super().__init__(parent, title="Configuración de Audio y Tarjeta de Sonido", size=(480, 320))
        self.CenterOnParent()

        self.selected_device_id = current_device_id
        self.selected_sr = current_sr
        self.selected_blocksize = current_blocksize

        self.devices_list: List[Tuple[int, str]] = []
        self._enumerate_devices()
        self._create_ui()

    def _enumerate_devices(self):
        """Obtiene la lista de dispositivos de salida disponibles."""
        try:
            devs = sd.query_devices()
            for idx, dev in enumerate(devs):
                if dev['max_output_channels'] > 0:
                    name = f"[{idx}] {dev['name']} ({dev['hostapi']}) - {dev['max_output_channels']} ch"
                    self.devices_list.append((idx, name))
        except Exception as e:
            print(f"Error enumerando dispositivos: {e}")

    def _create_ui(self):
        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        # 1. Dispositivo de salida de audio
        lbl_dev = wx.StaticText(panel, label="Dispositivo de salida principal (Master / Monitores):")
        lbl_dev.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        sizer.Add(lbl_dev, 0, wx.ALL, 8)

        dev_names = [d[1] for d in self.devices_list]
        self.combo_device = wx.Choice(panel, choices=dev_names)

        # Seleccionar dispositivo actual
        cur_sel = 0
        if self.selected_device_id is not None:
            for idx, (dev_id, _) in enumerate(self.devices_list):
                if dev_id == self.selected_device_id:
                    cur_sel = idx
                    break
        elif self.devices_list:
            default_out = sd.default.device[1]
            for idx, (dev_id, _) in enumerate(self.devices_list):
                if dev_id == default_out:
                    cur_sel = idx
                    break

        if dev_names:
            self.combo_device.SetSelection(cur_sel)

        sizer.Add(self.combo_device, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # 2. Frecuencia de muestreo (Sample Rate)
        sr_sizer = wx.BoxSizer(wx.HORIZONTAL)
        lbl_sr = wx.StaticText(panel, label="Frecuencia de muestreo:")
        self.choice_sr = wx.Choice(panel, choices=["44100 Hz (Estándar DJ)", "48000 Hz (Estudio / Video)"])
        self.choice_sr.SetSelection(0 if self.selected_sr == 44100 else 1)
        sr_sizer.Add(lbl_sr, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
        sr_sizer.Add(self.choice_sr, 1, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(sr_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # 3. Tamaño de búfer (Latencia)
        bs_sizer = wx.BoxSizer(wx.HORIZONTAL)
        lbl_bs = wx.StaticText(panel, label="Tamaño de búfer (Latencia):")
        buffers = [
            ("256 muestras (~5.8 ms - Ultra baja latencia)", 256),
            ("512 muestras (~11.6 ms - Recomendado DJ)", 512),
            ("1024 muestras (~23.2 ms - Alta estabilidad)", 1024)
        ]
        self.choice_bs = wx.Choice(panel, choices=[b[0] for b in buffers])
        sel_b = 1
        for idx, (_, bs_val) in enumerate(buffers):
            if bs_val == self.selected_blocksize:
                sel_b = idx
                break
        self.choice_bs.SetSelection(sel_b)
        bs_sizer.Add(lbl_bs, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
        bs_sizer.Add(self.choice_bs, 1, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(bs_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

        # Nota informativa sobre tarjetas multicanal (ej: SSL 2+)
        lbl_note = wx.StaticText(panel, label="Nota: Si tu interfaz de audio tiene 4 canales de salida (como SSL 2+),\n"
                                              "las salidas 1-2 serán Master y las salidas 3-4 serán auriculares (PFL Cue).")
        lbl_note.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_ITALIC, wx.FONTWEIGHT_NORMAL))
        lbl_note.SetForegroundColour(wx.Colour(100, 110, 120))
        sizer.Add(lbl_note, 0, wx.ALL, 8)

        # Botones Aceptar / Cancelar
        btn_sizer = wx.StdDialogButtonSizer()
        btn_ok = wx.Button(panel, wx.ID_OK, label="Aceptar")
        btn_cancel = wx.Button(panel, wx.ID_CANCEL, label="Cancelar")
        btn_ok.SetDefault()
        btn_sizer.AddButton(btn_ok)
        btn_sizer.AddButton(btn_cancel)
        btn_sizer.Realize()

        btn_ok.Bind(wx.EVT_BUTTON, self.OnOK)

        sizer.AddStretchSpacer()
        sizer.Add(btn_sizer, 0, wx.ALIGN_RIGHT | wx.ALL, 10)

        panel.SetSizer(sizer)

    def OnOK(self, event):
        sel_dev_idx = self.combo_device.GetSelection()
        if sel_dev_idx != wx.NOT_FOUND and sel_dev_idx < len(self.devices_list):
            self.selected_device_id = self.devices_list[sel_dev_idx][0]

        sr_sel = self.choice_sr.GetSelection()
        self.selected_sr = 44100 if sr_sel == 0 else 48000

        bs_sel = self.choice_bs.GetSelection()
        bs_map = [256, 512, 1024]
        self.selected_blocksize = bs_map[bs_sel] if bs_sel < len(bs_map) else 512

        self.EndModal(wx.ID_OK)
