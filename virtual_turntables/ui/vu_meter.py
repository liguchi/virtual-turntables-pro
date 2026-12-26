"""
Control personalizado de Vúmetro estéreo estilo consola de DJ vintage / moderna.
Muestra barras LED segmentadas (Verde, Ámbar, Rojo de saturación) con decaimiento suave.
"""
import wx
import math


class VUMeterCtrl(wx.Panel):
    """Vúmetro estéreo dual de LEDs verticales."""

    def __init__(self, parent, id=wx.ID_ANY, size=(32, 140), style=wx.NO_BORDER):
        super().__init__(parent, id, size=size, style=style)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)

        self.num_leds = 14
        self.level_l = 0.0  # 0.0 a 1.2
        self.level_r = 0.0
        self.peak_l = 0.0
        self.peak_r = 0.0

        self.Bind(wx.EVT_PAINT, self.OnPaint)
        self.Bind(wx.EVT_SIZE, self.OnSize)

    def set_levels(self, left: float, right: float):
        """Actualiza los niveles de audio pico actuales (0.0 a 1.0+)."""
        self.level_l = max(0.0, min(1.2, left))
        self.level_r = max(0.0, min(1.2, right))
        self.peak_l = max(self.level_l, self.peak_l * 0.95)
        self.peak_r = max(self.level_r, self.peak_r * 0.95)
        self.Refresh(False)

    def OnSize(self, event):
        self.Refresh(False)
        event.Skip()

    def OnPaint(self, event):
        dc = wx.AutoBufferedPaintDC(self)
        gc = wx.GraphicsContext.Create(dc)
        if not gc:
            return

        w, h = self.GetClientSize()

        # Fondo oscuro de la carcasa del medidor
        gc.SetBrush(wx.Brush(wx.Colour(18, 18, 20)))
        gc.SetPen(wx.Pen(wx.Colour(35, 35, 40), 1))
        gc.DrawRoundedRectangle(0, 0, w, h, 3)

        # Dimensiones de las barras izquierda y derecha
        margin_x = 4
        margin_y = 6
        spacing = 3
        bar_w = (w - margin_x * 2 - spacing) / 2.0
        bar_h = h - margin_y * 2

        led_spacing = 2
        led_h = (bar_h - (self.num_leds - 1) * led_spacing) / self.num_leds

        # Dibujar canal izquierdo y derecho
        for ch_idx, lvl, pk in [(0, self.level_l, self.peak_l), (1, self.level_r, self.peak_r)]:
            x = margin_x + ch_idx * (bar_w + spacing)

            for i in range(self.num_leds):
                # i = 0 es el LED inferior, i = num_leds-1 es el superior (pico)
                y = margin_y + (self.num_leds - 1 - i) * (led_h + led_spacing)
                led_threshold = (i + 1) / float(self.num_leds)

                is_lit = (lvl >= (i / float(self.num_leds)))
                is_peak = (abs(pk - led_threshold) < (1.0 / self.num_leds))

                # Color del LED según altura
                if i >= self.num_leds - 2:
                    # Zona Roja (Overload / Clip)
                    color_on = wx.Colour(255, 40, 40)
                    color_off = wx.Colour(60, 15, 15)
                elif i >= self.num_leds - 5:
                    # Zona Ámbar / Amarilla (-6dB a 0dB)
                    color_on = wx.Colour(255, 200, 20)
                    color_off = wx.Colour(60, 50, 10)
                else:
                    # Zona Verde Normal
                    color_on = wx.Colour(40, 225, 60)
                    color_off = wx.Colour(15, 50, 20)

                if is_lit or is_peak:
                    gc.SetBrush(wx.Brush(color_on))
                    gc.SetPen(wx.Pen(color_on.ChangeLightness(120), 1))
                else:
                    gc.SetBrush(wx.Brush(color_off))
                    gc.SetPen(wx.TRANSPARENT_PEN)

                gc.DrawRoundedRectangle(x, y, bar_w, led_h, 1)
