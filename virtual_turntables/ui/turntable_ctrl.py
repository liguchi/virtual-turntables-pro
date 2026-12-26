"""
Control interactivo de Giradiscos / Plato de Vinilo Virtual (TurntableControl).
Emula un tocadiscos analógico con vinilo giratorio realista a 33 RPM, indicador de aguja/brazo,
scratch interactivo con el ratón y barra inferior con visualizador de forma de onda.
"""
import wx
import time
import math
import numpy as np
from typing import Optional

from ..audio_engine import DeckAudio, TrackData


class TurntableControl(wx.Panel):
    """Control de giradiscos con vinilo animado, scratching y visualizador de onda."""

    def __init__(self, parent, deck: DeckAudio, label_color: wx.Colour, id=wx.ID_ANY, size=(340, 380)):
        super().__init__(parent, id, size=size, style=wx.NO_BORDER)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)

        self.deck = deck
        self.label_color = label_color
        self.angle: float = 0.0  # Ángulo de rotación actual en radianes
        self.last_anim_time = time.time()

        # Estado del scratch con ratón
        self.is_dragging_vinyl = False
        self.last_mouse_angle = 0.0
        self.last_mouse_time = time.time()

        # Dimensiones de la forma de onda inferior
        self.waveform_height = 42

        # Timer de animación (40 FPS = 25ms)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.OnTimer, self.timer)
        self.Bind(wx.EVT_WINDOW_DESTROY, self.OnDestroy)
        self.timer.Start(25)

    def OnDestroy(self, event):
        if hasattr(self, 'timer') and self.timer.IsRunning():
            self.timer.Stop()
        event.Skip()

        # Eventos de ratón
        self.Bind(wx.EVT_PAINT, self.OnPaint)
        self.Bind(wx.EVT_SIZE, self.OnSize)
        self.Bind(wx.EVT_LEFT_DOWN, self.OnLeftDown)
        self.Bind(wx.EVT_LEFT_UP, self.OnLeftUp)
        self.Bind(wx.EVT_MOTION, self.OnMotion)
        self.Bind(wx.EVT_MOUSEWHEEL, self.OnMouseWheel)

    def OnTimer(self, event):
        """Actualiza la rotación del disco en función de la velocidad del motor de audio."""
        now = time.time()
        dt = now - self.last_anim_time
        self.last_anim_time = now

        if self.deck.track is not None:
            if self.deck.is_scratching:
                # La rotación la gobierna el movimiento del ratón
                pass
            elif self.deck.state == DeckAudio.STATE_PLAYING or self.deck.is_cue_holding:
                # 33 1/3 RPM = 33.333 rev / 60 seg = 0.5555 rev/seg = 3.4906 rad/seg
                speed_multiplier = 1.0 + self.deck.pitch + self.deck.pitch_bend
                angular_speed = (33.333 / 60.0) * (2 * math.pi) * speed_multiplier
                self.angle = (self.angle + angular_speed * dt) % (2 * math.pi)

        self.Refresh(False)

    def OnSize(self, event):
        self.Refresh(False)
        event.Skip()

    def _get_platter_geometry(self):
        """Calcula el centro y radio del plato giradiscos."""
        w, h = self.GetClientSize()
        avail_h = h - self.waveform_height - 10
        center_x = w / 2.0
        center_y = avail_h / 2.0 + 5
        radius = min(w / 2.0 - 15, avail_h / 2.0 - 10)
        return center_x, center_y, max(20.0, radius)

    def _is_inside_vinyl(self, x: float, y: float) -> bool:
        """Determina si un punto está dentro del área del vinilo."""
        cx, cy, r = self._get_platter_geometry()
        dist = math.hypot(x - cx, y - cy)
        return dist <= r

    def _is_inside_waveform(self, x: float, y: float) -> bool:
        """Determina si un punto está en la barra de forma de onda."""
        w, h = self.GetClientSize()
        wf_y = h - self.waveform_height - 6
        return 6 <= x <= (w - 6) and wf_y <= y <= (wf_y + self.waveform_height)

    def OnLeftDown(self, event):
        x, y = event.GetPosition()
        cx, cy, r = self._get_platter_geometry()

        if self._is_inside_vinyl(x, y):
            # Iniciar scratch interactivo
            self.is_dragging_vinyl = True
            self.last_mouse_angle = math.atan2(y - cy, x - cx)
            self.last_mouse_time = time.time()
            self.deck.start_scratch()
            self.CaptureMouse()
        elif self._is_inside_waveform(x, y):
            # Saltar posición (Seek) en la forma de onda
            w, _ = self.GetClientSize()
            wf_w = w - 12
            rel_x = max(0.0, min(1.0, (x - 6) / float(wf_w)))
            self.deck.seek_percent(rel_x)

    def OnMotion(self, event):
        x, y = event.GetPosition()
        cx, cy, r = self._get_platter_geometry()

        if self.is_dragging_vinyl and event.Dragging() and event.LeftIsDown():
            now = time.time()
            dt = max(0.005, now - self.last_mouse_time)
            cur_angle = math.atan2(y - cy, x - cx)

            # Diferencia angular normalizada (-pi a +pi)
            d_angle = cur_angle - self.last_mouse_angle
            while d_angle > math.pi:
                d_angle -= 2 * math.pi
            while d_angle < -math.pi:
                d_angle += 2 * math.pi

            self.angle = (self.angle + d_angle) % (2 * math.pi)

            # Velocidad angular relativa a 33 RPM (rad/s a factor de velocidad)
            ang_vel = d_angle / dt
            normal_rpm_ang = (33.333 / 60.0) * (2 * math.pi)
            scratch_factor = ang_vel / normal_rpm_ang

            # Limitar velocidad máxima de scratch para realismo
            scratch_factor = max(-8.0, min(8.0, scratch_factor))
            self.deck.update_scratch(scratch_factor)

            self.last_mouse_angle = cur_angle
            self.last_mouse_time = now
            self.Refresh(False)

        elif self._is_inside_waveform(x, y) and event.Dragging() and event.LeftIsDown():
            w, _ = self.GetClientSize()
            wf_w = w - 12
            rel_x = max(0.0, min(1.0, (x - 6) / float(wf_w)))
            self.deck.seek_percent(rel_x)

    def OnLeftUp(self, event):
        if self.is_dragging_vinyl:
            self.is_dragging_vinyl = False
            self.deck.end_scratch()
            if self.HasCapture():
                self.ReleaseMouse()
            self.Refresh(False)

    def OnMouseWheel(self, event):
        """La rueda del ratón empuja o frena el plato levemente (Pitch Bend)."""
        rot = event.GetWheelRotation()
        if rot > 0:
            self.deck.pitch_bend = 0.05
        elif rot < 0:
            self.deck.pitch_bend = -0.05
        else:
            self.deck.pitch_bend = 0.0

        wx.CallLater(200, self._clear_wheel_nudge)
        event.Skip()

    def _clear_wheel_nudge(self):
        self.deck.pitch_bend = 0.0

    def OnPaint(self, event):
        dc = wx.AutoBufferedPaintDC(self)
        gc = wx.GraphicsContext.Create(dc)
        if not gc:
            return

        w, h = self.GetClientSize()
        cx, cy, r = self._get_platter_geometry()

        # 1. Base metálica oscura del plato
        gc.SetBrush(wx.Brush(wx.Colour(24, 25, 28)))
        gc.SetPen(wx.Pen(wx.Colour(45, 48, 54), 2))
        gc.DrawRoundedRectangle(4, 4, w - 8, h - self.waveform_height - 14, 8)

        # 2. Borde exterior del plato giratorio (aluminio pulido)
        gc.SetBrush(wx.Brush(wx.Colour(120, 125, 130)))
        gc.SetPen(wx.Pen(wx.Colour(70, 72, 75), 1))
        gc.DrawEllipse(cx - r - 6, cy - r - 6, (r + 6) * 2, (r + 6) * 2)

        # Puntos estroboscópicos del plato (estilo Technics SL-1200)
        num_dots = 32
        gc.SetBrush(wx.Brush(wx.Colour(200, 205, 210)))
        gc.SetPen(wx.TRANSPARENT_PEN)
        dot_r = r + 3
        for i in range(num_dots):
            d_th = self.angle + (i * 2 * math.pi / num_dots)
            dx = cx + dot_r * math.cos(d_th)
            dy = cy + dot_r * math.sin(d_th)
            gc.DrawEllipse(dx - 1.5, dy - 1.5, 3, 3)

        # 3. Superficie del disco de vinilo (Negro profundo reflectante)
        gc.SetBrush(wx.Brush(wx.Colour(14, 14, 16)))
        gc.SetPen(wx.Pen(wx.Colour(30, 30, 32), 1))
        gc.DrawEllipse(cx - r, cy - r, r * 2, r * 2)

        # Surcos concéntricos del vinilo
        for step in (0.92, 0.82, 0.72, 0.62, 0.50):
            sub_r = r * step
            gc.SetBrush(wx.TRANSPARENT_BRUSH)
            gc.SetPen(wx.Pen(wx.Colour(28, 29, 34), 1))
            gc.DrawEllipse(cx - sub_r, cy - sub_r, sub_r * 2, sub_r * 2)

        # Brillo reflejado en el vinilo (efecto de luz en cuña angular)
        gc.PushState()
        gc.Translate(cx, cy)
        gc.Rotate(self.angle * 0.5)
        shine_brush = gc.CreateRadialGradientBrush(0, 0, 0, 0, r, wx.Colour(255, 255, 255, 22), wx.Colour(0, 0, 0, 0))
        gc.SetBrush(shine_brush)
        gc.SetPen(wx.TRANSPARENT_PEN)
        path = gc.CreatePath()
        path.MoveToPoint(0, 0)
        path.AddArc(0, 0, r, -math.pi / 6, math.pi / 6, True)
        path.CloseSubpath()
        gc.DrawPath(path)
        path2 = gc.CreatePath()
        path2.MoveToPoint(0, 0)
        path2.AddArc(0, 0, r, math.pi * 5 / 6, math.pi * 7 / 6, True)
        path2.CloseSubpath()
        gc.DrawPath(path2)
        gc.PopState()

        # 4. Etiqueta central de papel (Gira con la canción)
        label_r = r * 0.36
        gc.PushState()
        gc.Translate(cx, cy)
        gc.Rotate(self.angle)

        gc.SetBrush(wx.Brush(self.label_color))
        gc.SetPen(wx.Pen(wx.Colour(230, 230, 230), 2))
        gc.DrawEllipse(-label_r, -label_r, label_r * 2, label_r * 2)

        # Círculo interior de la etiqueta
        gc.SetBrush(wx.Brush(wx.Colour(245, 245, 245)))
        gc.SetPen(wx.Pen(wx.Colour(60, 60, 60), 1))
        gc.DrawEllipse(-label_r * 0.6, -label_r * 0.6, label_r * 1.2, label_r * 1.2)

        # Texto de la etiqueta central
        gc.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD), wx.Colour(30, 30, 30))
        gc.DrawText(self.deck.name[:7], -16, -10)
        gc.SetFont(wx.Font(6, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL), wx.Colour(80, 80, 80))
        gc.DrawText("33 RPM", -13, 2)

        # Marcador visual de aguja / revolución (Línea indicadora para contar vueltas)
        gc.SetPen(wx.Pen(wx.Colour(255, 255, 255), 2))
        gc.StrokeLine(0, -label_r, 0, -r * 0.95)

        gc.PopState()

        # 5. Eje central cromado (Spindle)
        gc.SetBrush(wx.Brush(wx.Colour(220, 225, 230)))
        gc.SetPen(wx.Pen(wx.Colour(100, 105, 110), 1))
        gc.DrawEllipse(cx - 5, cy - 5, 10, 10)

        # 6. Brazo fonocaptor (Tonearm) y aguja
        self._draw_tonearm(gc, cx, cy, r, w)

        # 7. Barra de forma de onda (Waveform Display)
        self._draw_waveform(gc, w, h)

    def _draw_tonearm(self, gc, cx, cy, r, w):
        """Dibuja el brazo fonocaptor en la esquina superior derecha."""
        pivot_x = cx + r + 8
        pivot_y = cy - r + 15

        # Base del pivote
        gc.SetBrush(wx.Brush(wx.Colour(60, 63, 68)))
        gc.SetPen(wx.Pen(wx.Colour(160, 165, 170), 2))
        gc.DrawEllipse(pivot_x - 10, pivot_y - 10, 20, 20)

        # Posición del brazo sobre el vinilo según el avance de la canción
        elapsed, duration = self.deck.get_current_time()
        prog = (elapsed / duration) if duration > 0 else 0.0
        prog = max(0.0, min(1.0, prog))

        # La aguja viaja desde el borde exterior (r * 0.88) hacia el centro (r * 0.40)
        needle_radius = r * (0.88 - prog * 0.45)
        needle_angle = -math.pi * 0.72  # Apunta al cuadrante superior izquierdo

        target_x = cx + needle_radius * math.cos(needle_angle)
        target_y = cy + needle_radius * math.sin(needle_angle)

        # Tubo del brazo (S-shape estilizado o recto plateado)
        gc.SetPen(wx.Pen(wx.Colour(210, 215, 220), 3))
        gc.StrokeLine(pivot_x, pivot_y, target_x, target_y)

        # Portacápsula y aguja (Headshell)
        gc.SetBrush(wx.Brush(wx.Colour(20, 20, 22)))
        gc.SetPen(wx.Pen(wx.Colour(230, 50, 50), 1))  # Cápsula roja deportiva
        gc.DrawRoundedRectangle(target_x - 4, target_y - 6, 8, 12, 2)

    def _draw_waveform(self, gc, w, h):
        """Dibuja la barra de progreso con la forma de onda de la pista."""
        wf_x = 6
        wf_y = h - self.waveform_height - 6
        wf_w = w - 12
        wf_h = self.waveform_height

        # Contenedor de la forma de onda
        gc.SetBrush(wx.Brush(wx.Colour(16, 17, 20)))
        gc.SetPen(wx.Pen(wx.Colour(38, 40, 46), 1))
        gc.DrawRoundedRectangle(wf_x, wf_y, wf_w, wf_h, 4)

        if self.deck.track is None:
            # Sin pista cargada
            gc.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_ITALIC, wx.FONTWEIGHT_NORMAL), wx.Colour(100, 105, 115))
            gc.DrawText("Sin pista cargada - Arrastra un archivo o selecciónalo", wf_x + 15, wf_y + wf_h / 2 - 6)
            return

        peaks = self.deck.track.waveform_peaks
        num_peaks = len(peaks)
        if num_peaks == 0:
            return

        elapsed, duration = self.deck.get_current_time()
        prog = (elapsed / duration) if duration > 0 else 0.0
        prog = max(0.0, min(1.0, prog))
        playhead_x = wf_x + prog * wf_w
        mid_y = wf_y + wf_h / 2.0

        # Dibujar picos de onda
        step = wf_w / float(num_peaks)
        for i in range(num_peaks):
            px = wf_x + i * step
            peak_h = peaks[i] * (wf_h / 2.0 - 4)

            # Color brillante para la parte ya reproducida, más suave para la restante
            if px <= playhead_x:
                gc.SetPen(wx.Pen(self.label_color.ChangeLightness(120), 1))
            else:
                gc.SetPen(wx.Pen(wx.Colour(55, 75, 95), 1))

            gc.StrokeLine(px, mid_y - peak_h, px, mid_y + peak_h)

        # Resaltar región de bucle (Loop) si está activo
        if self.deck.loop_in is not None and duration > 0:
            lin_sec = self.deck.loop_in / float(self.deck.track.sr)
            lout_sec = (self.deck.loop_out / float(self.deck.track.sr)) if self.deck.loop_out else duration
            lx1 = wf_x + (lin_sec / duration) * wf_w
            lx2 = wf_x + (lout_sec / duration) * wf_w

            loop_color = wx.Colour(40, 220, 80, 50) if self.deck.is_looping else wx.Colour(120, 120, 120, 40)
            gc.SetBrush(wx.Brush(loop_color))
            gc.SetPen(wx.Pen(wx.Colour(40, 220, 80), 1))
            gc.DrawRectangle(lx1, wf_y + 1, max(2.0, lx2 - lx1), wf_h - 2)

        # Marcador del punto CUE principal
        if duration > 0 and self.deck.cue_pos > 0:
            cue_sec = self.deck.cue_pos / float(self.deck.track.sr)
            cue_x = wf_x + (cue_sec / duration) * wf_w
            gc.SetBrush(wx.Brush(wx.Colour(255, 160, 20)))
            gc.SetPen(wx.TRANSPARENT_PEN)
            triangle = gc.CreatePath()
            triangle.MoveToPoint(cue_x - 4, wf_y)
            triangle.AddLineToPoint(cue_x + 4, wf_y)
            triangle.AddLineToPoint(cue_x, wf_y + 6)
            triangle.CloseSubpath()
            gc.DrawPath(triangle)

        # Cursor Playhead blanco iluminado
        gc.SetPen(wx.Pen(wx.Colour(255, 255, 255), 2))
        gc.StrokeLine(playhead_x, wf_y, playhead_x, wf_y + wf_h)
