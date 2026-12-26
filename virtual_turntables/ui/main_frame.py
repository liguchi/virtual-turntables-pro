"""
Ventana Principal de Virtual Turntables Pro (MainFrame).
Coordina los dos platos giradiscos (Deck A y Deck B), la mesa de mezclas central,
el explorador de canciones inferior, atajos globales de teclado, accesibilidad y menú de opciones.
"""
import os
import wx
from typing import Optional

from ..audio_engine import DJAudioEngine
from ..demo_tracks import generate_demo_tracks
from ..accessibility import speaker
from .deck_panel import DeckPanel
from .mixer_panel import MixerPanel
from .browser_panel import BrowserPanel
from .broadcast_panel import BroadcastPanel
from .settings_dialog import AudioSettingsDialog
from .broadcast_settings_dialog import BroadcastSettingsDialog


class MainFrame(wx.Frame):
    """Ventana principal del software de DJ."""

    def __init__(self):
        super().__init__(None, title="Virtual Turntables Pro - DJ Mixing Console", size=(1180, 780))
        self.SetMinSize((980, 680))
        self.Center()

        # Iniciar motor de audio
        self.engine = DJAudioEngine(sr=44100, blocksize=512)
        self.engine.start()

        # Configurar menú superior
        self._create_menu_bar()

        # Configurar interfaz de usuario con splitter
        self._create_ui()

        # Atajos globales de teclado
        self._bind_keyboard_shortcuts()

        # Cerrado limpio de la aplicación
        self.Bind(wx.EVT_CLOSE, self.OnClose)

        # Timer para Auto-DJ (comprobación cada 250ms)
        self._autodj_timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self._on_autodj_tick, self._autodj_timer)
        self._autodj_timer.Start(250)

        # Generar y cargar pistas demo si la carpeta existe o crearlas
        wx.CallAfter(self._init_demo_tracks)

    def _create_menu_bar(self):
        menubar = wx.MenuBar()

        # Menú Archivo
        menu_file = wx.Menu()
        item_load_a = menu_file.Append(wx.ID_ANY, "Cargar pista en Plato A...\tCtrl+O")
        item_load_b = menu_file.Append(wx.ID_ANY, "Cargar pista en Plato B...\tCtrl+Shift+O")
        item_open_dir = menu_file.Append(wx.ID_ANY, "Abrir carpeta de música...\tCtrl+M")
        menu_file.AppendSeparator()
        item_demo = menu_file.Append(wx.ID_ANY, "Generar pistas de demostración (Demo Tracks)")
        menu_file.AppendSeparator()
        item_exit = menu_file.Append(wx.ID_EXIT, "Salir\tAlt+F4")
        menubar.Append(menu_file, "&Archivo")

        # Menú Opciones
        menu_opts = wx.Menu()
        item_audio_cfg = menu_opts.Append(wx.ID_ANY, "Configuración de Audio y Tarjeta de Sonido...\tCtrl+P")
        item_reset_mixer = menu_opts.Append(wx.ID_ANY, "Restablecer Mezclador al centro")
        menubar.Append(menu_opts, "&Opciones")

        # Menú Radio & Micrófono
        menu_radio = wx.Menu()
        item_toggle_cast = menu_radio.Append(wx.ID_ANY, "Iniciar / Detener Emisión de Radio\tF9")
        item_toggle_mic = menu_radio.Append(wx.ID_ANY, "Activar / Silenciar Micrófono\tF4")
        item_copy_url = menu_radio.Append(wx.ID_ANY, "Copiar Enlace de Transmisión\tCtrl+L")
        menu_radio.AppendSeparator()
        item_cfg_radio = menu_radio.Append(wx.ID_ANY, "Configurar Radio y Micrófono...\tCtrl+R")
        menubar.Append(menu_radio, "&Radio & Mic")

        # Menú Accesibilidad
        menu_acc = wx.Menu()
        item_acc_status = menu_acc.Append(wx.ID_ANY, "Anunciar estado general de los platos\tF12")
        item_acc_bpm = menu_acc.Append(wx.ID_ANY, "Anunciar BPM de Plato A y B\tF11")
        item_acc_cf = menu_acc.Append(wx.ID_ANY, "Anunciar posición del Crossfader\tF10")
        menubar.Append(menu_acc, "A&ccesibilidad")

        # Menú Ayuda
        menu_help = wx.Menu()
        item_keys = menu_help.Append(wx.ID_ANY, "Guía de Atajos de Teclado\tF1")
        item_about = menu_help.Append(wx.ID_ABOUT, "Acerca de Virtual Turntables Pro")
        menubar.Append(menu_help, "A&yuda")

        self.SetMenuBar(menubar)

        # Eventos del menú
        self.Bind(wx.EVT_MENU, lambda e: self.deck_panel_a.OnLoadFile(None), item_load_a)
        self.Bind(wx.EVT_MENU, lambda e: self.deck_panel_b.OnLoadFile(None), item_load_b)
        self.Bind(wx.EVT_MENU, lambda e: self.browser_panel.OnChooseDirectory(None), item_open_dir)
        self.Bind(wx.EVT_MENU, self.OnGenerateDemoTracks, item_demo)
        self.Bind(wx.EVT_MENU, lambda e: self.Close(True), item_exit)
        self.Bind(wx.EVT_MENU, self.OnOpenAudioSettings, item_audio_cfg)
        self.Bind(wx.EVT_MENU, self.OnResetMixer, item_reset_mixer)
        self.Bind(wx.EVT_MENU, lambda e: self.broadcast_panel.OnToggleBroadcast(None), item_toggle_cast)
        self.Bind(wx.EVT_MENU, lambda e: self.broadcast_panel.OnToggleMic(None), item_toggle_mic)
        self.Bind(wx.EVT_MENU, lambda e: self.broadcast_panel.OnCopyURL(None), item_copy_url)
        self.Bind(wx.EVT_MENU, lambda e: self.OnOpenBroadcastSettings(), item_cfg_radio)
        self.Bind(wx.EVT_MENU, self.OnAnnounceStatus, item_acc_status)
        self.Bind(wx.EVT_MENU, self.OnAnnounceBPM, item_acc_bpm)
        self.Bind(wx.EVT_MENU, self.OnAnnounceCrossfader, item_acc_cf)
        self.Bind(wx.EVT_MENU, self.OnShowKeyboardHelp, item_keys)
        self.Bind(wx.EVT_MENU, self.OnAbout, item_about)

    def _create_ui(self):
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Barra superior de Emisión de Radio y Micrófono
        self.broadcast_panel = BroadcastPanel(self, self.engine, on_open_settings=self.OnOpenBroadcastSettings)
        main_sizer.Add(self.broadcast_panel, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 4)

        # Splitter vertical que separa la consola superior del explorador inferior
        self.splitter = wx.SplitterWindow(self, style=wx.SP_LIVE_UPDATE | wx.SP_3D)
        self.splitter.SetMinimumPaneSize(140)

        # Panel superior: Consola de DJ (Deck A + Mixer + Deck B)
        top_console_panel = wx.Panel(self.splitter)
        top_console_panel.SetBackgroundColour(wx.Colour(16, 17, 19))
        top_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Plato A (Azul cian)
        self.deck_panel_a = DeckPanel(
            top_console_panel,
            self.engine.deck_a,
            deck_color=wx.Colour(0, 210, 255),
            get_other_deck_bpm=lambda: self.engine.deck_b.get_effective_bpm()
        )
        top_sizer.Add(self.deck_panel_a, 1, wx.EXPAND | wx.ALL, 4)

        # Mesa de Mezclas Central
        self.mixer_panel = MixerPanel(top_console_panel, self.engine)
        top_sizer.Add(self.mixer_panel, 0, wx.EXPAND | wx.TOP | wx.BOTTOM, 4)

        # Plato B (Naranja cálido)
        self.deck_panel_b = DeckPanel(
            top_console_panel,
            self.engine.deck_b,
            deck_color=wx.Colour(255, 130, 30),
            get_other_deck_bpm=lambda: self.engine.deck_a.get_effective_bpm()
        )
        top_sizer.Add(self.deck_panel_b, 1, wx.EXPAND | wx.ALL, 4)

        top_console_panel.SetSizer(top_sizer)

        # Panel inferior: Explorador de pistas y biblioteca musical
        self.browser_panel = BrowserPanel(
            self.splitter,
            on_load_deck_a=self.deck_panel_a.load_audio_file,
            on_load_deck_b=self.deck_panel_b.load_audio_file
        )

        # Dividir proporcionalmente (480px consola superior, resto explorador)
        self.splitter.SplitHorizontally(top_console_panel, self.browser_panel, 480)

        main_sizer.Add(self.splitter, 1, wx.EXPAND)
        self.SetSizer(main_sizer)

    def _bind_keyboard_shortcuts(self):
        """Asocia eventos de teclado a las teclas rápidas de DJ."""
        self.Bind(wx.EVT_CHAR_HOOK, self.OnKeyDownHook)

    def OnKeyDownHook(self, event):
        """Maneja las pulsaciones globales de teclas para mezcla inmediata y accesible."""
        key = event.GetKeyCode()
        shift = event.ShiftDown()
        ctrl = event.ControlDown()

        # Si el usuario está escribiendo en el campo de búsqueda de texto, no interceptar letras
        focused = wx.Window.FindFocus()
        if isinstance(focused, wx.TextCtrl):
            event.Skip()
            return

        # Si el foco está en un Slider, permitir que las teclas de dirección muevan el slider
        if isinstance(focused, wx.Slider) and key in (
            wx.WXK_LEFT, wx.WXK_RIGHT, wx.WXK_UP, wx.WXK_DOWN, wx.WXK_HOME, wx.WXK_END
        ):
            event.Skip()
            return

        # Permitir Alt+F4 para cerrar la aplicación
        if event.AltDown() and key == wx.WXK_F4:
            self.Close(True)
            return

        # 1. Plato A (Izquierda)
        if key == wx.WXK_SPACE:
            self.deck_panel_a.OnPlayPause(None)
            return
        elif key == ord('Q') or key == ord('q'):
            self.deck_panel_a.OnCueDown(None)
            wx.CallLater(150, lambda: self.deck_panel_a.OnCueUp(None))
            return
        elif key == ord('A') or key == ord('a'):
            self.deck_panel_a.OnStop(None)
            return
        elif key == ord('W') or key == ord('w'):
            if shift:
                self.deck_panel_a.nudge_pitch_step(1)
            else:
                # Nudge +
                self.engine.deck_a.pitch_bend = 0.05
                wx.CallLater(150, lambda: setattr(self.engine.deck_a, 'pitch_bend', 0.0))
            return
        elif key == ord('S') or key == ord('s'):
            if shift:
                self.deck_panel_a.nudge_pitch_step(-1)
            else:
                # Nudge -
                self.engine.deck_a.pitch_bend = -0.05
                wx.CallLater(150, lambda: setattr(self.engine.deck_a, 'pitch_bend', 0.0))
            return
        elif key == wx.WXK_F7:
            self.deck_panel_a.OnSyncBPM(None)
            return

        # 2. Plato B (Derecha)
        elif key == wx.WXK_RETURN:
            self.deck_panel_b.OnPlayPause(None)
            return
        elif key == ord('P') or key == ord('p'):
            self.deck_panel_b.OnCueDown(None)
            wx.CallLater(150, lambda: self.deck_panel_b.OnCueUp(None))
            return
        elif key == ord('L') or key == ord('l'):
            self.deck_panel_b.OnStop(None)
            return
        elif key == ord('O') or key == ord('o'):
            if shift:
                self.deck_panel_b.nudge_pitch_step(1)
            else:
                # Nudge +
                self.engine.deck_b.pitch_bend = 0.05
                wx.CallLater(150, lambda: setattr(self.engine.deck_b, 'pitch_bend', 0.0))
            return
        elif key == ord('K') or key == ord('k'):
            if shift:
                self.deck_panel_b.nudge_pitch_step(-1)
            else:
                # Nudge -
                self.engine.deck_b.pitch_bend = -0.05
                wx.CallLater(150, lambda: setattr(self.engine.deck_b, 'pitch_bend', 0.0))
            return
        elif key == wx.WXK_F8:
            self.deck_panel_b.OnSyncBPM(None)
            return

        # 3. Crossfader
        elif key == wx.WXK_LEFT:
            cur = self.mixer_panel.slider_crossfader.GetValue()
            new_val = max(-100, cur - 10)
            self.mixer_panel.slider_crossfader.SetValue(new_val)
            self.engine.set_crossfader(new_val / 100.0)
            if new_val == -100:
                speaker.speak("Crossfader Plato A")
            elif new_val == 0:
                speaker.play_center_click()
            return
        elif key == wx.WXK_RIGHT:
            cur = self.mixer_panel.slider_crossfader.GetValue()
            new_val = min(100, cur + 10)
            self.mixer_panel.slider_crossfader.SetValue(new_val)
            self.engine.set_crossfader(new_val / 100.0)
            if new_val == 100:
                speaker.speak("Crossfader Plato B")
            elif new_val == 0:
                speaker.play_center_click()
            return
        elif key == ord('C') or key == ord('c') or key == wx.WXK_DOWN:
            self.mixer_panel.slider_crossfader.SetValue(0)
            self.engine.set_crossfader(0.0)
            speaker.play_center_click()
            speaker.speak("Crossfader al centro")
            return
        elif key == wx.WXK_HOME:
            self.mixer_panel.slider_crossfader.SetValue(-100)
            self.engine.set_crossfader(-1.0)
            speaker.speak("Crossfader todo Plato A")
            return
        elif key == wx.WXK_END:
            self.mixer_panel.slider_crossfader.SetValue(100)
            self.engine.set_crossfader(1.0)
            speaker.speak("Crossfader todo Plato B")
            return

        # 4. Radio y Micrófono
        elif key == wx.WXK_F9:
            self.broadcast_panel.OnToggleBroadcast(None)
            return
        elif key == wx.WXK_F4:
            self.broadcast_panel.OnToggleMic(None)
            return
        elif key == ord('T') or key == ord('t'):
            self.broadcast_panel.OnPTTDown(None)
            wx.CallLater(350, lambda: self.broadcast_panel.OnPTTUp(None))
            return
        elif key in (ord('1'), ord('2'), ord('3'), ord('4')):
            self.broadcast_panel.trigger_pad(key - ord('0'))
            return

        event.Skip()

    def _init_demo_tracks(self):
        """Genera pistas de demostración y las carga automáticamente para probar la mezcla al instante."""
        demo_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo_tracks")
        try:
            fa, fb = generate_demo_tracks(demo_dir)
            self.browser_panel.load_directory(demo_dir)
            if os.path.exists(fa):
                self.deck_panel_a.load_audio_file(fa)
            if os.path.exists(fb):
                self.deck_panel_b.load_audio_file(fb)
            speaker.speak("Virtual Turntables listo. Pistas demo cargadas en Plato A y Plato B.")
        except Exception as e:
            print(f"Error generando pistas demo: {e}")

    def OnGenerateDemoTracks(self, event):
        demo_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo_tracks")
        fa, fb = generate_demo_tracks(demo_dir)
        self.browser_panel.load_directory(demo_dir)
        wx.MessageBox("Pistas demostrativas generadas con éxito en la carpeta demo_tracks.", "Pistas Demo", wx.OK | wx.ICON_INFORMATION)

    def OnOpenAudioSettings(self, event):
        dlg = AudioSettingsDialog(self, self.engine.output_device_id, self.engine.sr, self.engine.blocksize)
        if dlg.ShowModal() == wx.ID_OK:
            self.engine.sr = dlg.selected_sr
            self.engine.blocksize = dlg.selected_blocksize
            self.engine.start(dlg.selected_device_id)
            speaker.speak("Configuración de audio actualizada.")
        dlg.Destroy()

    def OnOpenBroadcastSettings(self, event=None):
        dlg = BroadcastSettingsDialog(self, self.engine)
        if dlg.ShowModal() == wx.ID_OK:
            speaker.speak("Configuración de radio y micrófono guardada.")
        dlg.Destroy()

    def OnResetMixer(self, event):
        self.mixer_panel.slider_crossfader.SetValue(0)
        self.engine.set_crossfader(0.0)
        self.deck_panel_a.OnResetPitch(None)
        self.deck_panel_b.OnResetPitch(None)
        speaker.speak("Mezclador restablecido al centro.")

    def OnAnnounceStatus(self, event):
        state_a = "reproduciendo" if self.engine.deck_a.state == 1 else "pausado"
        state_b = "reproduciendo" if self.engine.deck_b.state == 1 else "pausado"
        cf = self.mixer_panel.slider_crossfader.GetValue()
        speaker.speak(f"Plato A {state_a}, {self.engine.deck_a.get_effective_bpm():.1f} BPM. "
                      f"Plato B {state_b}, {self.engine.deck_b.get_effective_bpm():.1f} BPM. "
                      f"Crossfader al {cf} por ciento.")

    def OnAnnounceBPM(self, event):
        bpm_a = self.engine.deck_a.get_effective_bpm()
        bpm_b = self.engine.deck_b.get_effective_bpm()
        speaker.speak(f"Plato A: {bpm_a:.1f} BPM. Plato B: {bpm_b:.1f} BPM.")

    def OnAnnounceCrossfader(self, event):
        cf = self.mixer_panel.slider_crossfader.GetValue()
        if cf == 0:
            speaker.speak("Crossfader al centro")
        elif cf < 0:
            speaker.speak(f"Crossfader inclinado a Plato A, {abs(cf)} por ciento")
        else:
            speaker.speak(f"Crossfader inclinado a Plato B, {cf} por ciento")

    def OnShowKeyboardHelp(self, event):
        msg = (
            "ATAJOS DE TECLADO PARA VIRTUAL TURNTABLES PRO:\n\n"
            "— PLATO A (Izquierda) —\n"
            "Espacio: Reproducir / Pausar\n"
            "Q: Punto Cue (fijar / saltar)\n"
            "A: Detener (Stop)\n"
            "W: Empujar plato / Pitch Bend (+)\n"
            "S: Frenar plato / Pitch Bend (-)\n"
            "F7: Sincronizar BPM con Plato B (Sync)\n\n"
            "— PLATO B (Derecha) —\n"
            "Enter: Reproducir / Pausar\n"
            "P: Punto Cue (fijar / saltar)\n"
            "L: Detener (Stop)\n"
            "O: Empujar plato / Pitch Bend (+)\n"
            "K: Frenar plato / Pitch Bend (-)\n"
            "F8: Sincronizar BPM con Plato A (Sync)\n\n"
            "— MESA DE MEZCLAS Y CROSSFADER —\n"
            "Flecha Izquierda: Mover Crossfader hacia Plato A\n"
            "Flecha Derecha: Mover Crossfader hacia Plato B\n"
            "Flecha Abajo o C: Centrar Crossfader (50/50)\n"
            "Inicio (Home): Crossfader 100% Plato A\n"
            "Fin (End): Crossfader 100% Plato B\n\n"
            "— RADIO STREAMING Y MICRÓFONO —\n"
            "F9: Iniciar / Detener emisión de radio en vivo\n"
            "F4: Activar / Silenciar micrófono (On Air)\n"
            "T: Hablar por micrófono (Push-To-Talk)\n"
            "Ctrl+L: Copiar enlace de escucha para los oyentes\n"
            "Ctrl+R: Configuración de servidor de radio y micrófono\n\n"
            "— ACCESIBILIDAD —\n"
            "F12: Anunciar estado general de los platos\n"
            "F11: Anunciar BPMs\n"
            "F10: Anunciar posición del Crossfader\n"
            "F1: Esta guía de atajos"
        )
        wx.MessageBox(msg, "Atajos de Teclado", wx.OK | wx.ICON_INFORMATION)

    def OnAbout(self, event):
        info = (
            "Virtual Turntables Pro (wxVTT)\n"
            "Versión 1.1.0 (Con Emisión de Radio y Micrófono)\n\n"
            "Inspirado en el legendario software pionero Virtual Turntables (VTT)\n"
            "creado por Carrot Innovations a finales de los años 90.\n\n"
            "Nuevas funciones añadidas:\n"
            "• Transmisión de radio en vivo (Servidor Local HTTP o Icecast 2 / Shoutcast)\n"
            "• Entrada de micrófono con vúmetro y ganancia independiente\n"
            "• Auto-Ducking / Talkover automático (la música baja cuando hablas)\n"
            "• Atajos rápidos F9 (Radio en vivo), F4 (Mic On/Off) y T (Push-to-Talk)\n"
            "• Doble plato giradiscos con vinilo animado a 33 RPM\n"
            "• Scratching interactivo bidireccional con el ratón\n"
            "• Control analógico de Pitch (-16% a +16%) y Pitch Bend (nudge)\n"
            "• Detección automática de BPM, Tap Tempo y Beat Sync\n"
            "• Ecualizador de 3 bandas (Graves, Medios, Agudos) con cortes KILL\n"
            "• Crossfader con curvas Smooth, Linear y Cut\n"
            "• Vúmetros estéreo LED reactivos en tiempo real\n"
            "• 100% accesible por teclado y compatible con lectores de pantalla (NVDA)"
        )
        wx.MessageBox(info, "Acerca de Virtual Turntables Pro", wx.OK | wx.ICON_INFORMATION)

    def _on_autodj_tick(self, event):
        """Gestiona la transición automática entre Plato A y Plato B cuando Auto-DJ está activo."""
        if not self.broadcast_panel.auto_dj_enabled:
            return

        da = self.engine.deck_a
        db = self.engine.deck_b
        ea, dura = da.get_current_time()
        eb, durb = db.get_current_time()

        # Si Plato A está sonando y le quedan < 3s, arrancar Plato B y mover crossfader a B
        if da.state == 1 and dura > 5.0 and (dura - ea) <= 3.0:
            if db.track is not None and db.state != 1:
                db.play()
            cf = self.mixer_panel.slider_crossfader.GetValue()
            if cf < 100:
                new_cf = min(100, cf + 15)
                self.mixer_panel.slider_crossfader.SetValue(new_cf)
                self.engine.set_crossfader(new_cf / 100.0)

        # Si Plato B está sonando y le quedan < 3s, arrancar Plato A y mover crossfader a A
        elif db.state == 1 and durb > 5.0 and (durb - eb) <= 3.0:
            if da.track is not None and da.state != 1:
                da.play()
            cf = self.mixer_panel.slider_crossfader.GetValue()
            if cf > -100:
                new_cf = max(-100, cf - 15)
                self.mixer_panel.slider_crossfader.SetValue(new_cf)
                self.engine.set_crossfader(new_cf / 100.0)

    def OnClose(self, event):
        # Detener timers y motor de audio limpiamente
        for t in (
            getattr(self, '_autodj_timer', None),
            getattr(self.deck_panel_a, 'ui_timer', None),
            getattr(self.deck_panel_b, 'ui_timer', None),
            getattr(self.deck_panel_a.turntable, 'timer', None),
            getattr(self.deck_panel_b.turntable, 'timer', None),
            getattr(self.mixer_panel, 'vu_timer', None),
            getattr(self.broadcast_panel, 'timer', None),
        ):
            if t is not None and t.IsRunning():
                t.Stop()
        try:
            self.engine.stop()
        except Exception:
            pass
        self.Destroy()
