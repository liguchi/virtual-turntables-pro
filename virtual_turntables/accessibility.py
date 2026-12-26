"""
Módulo de accesibilidad y soporte para lectores de pantalla (NVDA, JAWS, Narrador de Windows)
y avisos sonoros para Virtual Turntables.
"""
import sys
import os
import winsound
import ctypes
import threading
from typing import Optional


class AccessibleSpeaker:
    """Emite anuncios y notificaciones para usuarios de lectores de pantalla y DJs."""

    def __init__(self):
        self._nvda_client = None
        self._sapi_voice = None
        self._init_nvda()
        self._init_sapi()

    def _init_nvda(self) -> None:
        """Intenta localizar e inicializar la DLL cliente de NVDA."""
        workspace_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        meipass = getattr(sys, "_MEIPASS", "")
        possible_paths = [
            os.path.join(workspace_dir, "nvdaControllerClient64.dll"),
            os.path.join(meipass, "nvdaControllerClient64.dll"),
            os.path.join(exe_dir, "nvdaControllerClient64.dll"),
            r"C:\Program Files\TAccess-portable\_internal\bin\nvdaControllerClient64.dll",
            "nvdaControllerClient64.dll"
        ]
        for p in possible_paths:
            if os.path.exists(p):
                try:
                    client = ctypes.cdll.LoadLibrary(p)
                    client.nvdaController_testIfRunning.restype = ctypes.c_long
                    client.nvdaController_speakText.argtypes = [ctypes.c_wchar_p]
                    client.nvdaController_speakText.restype = ctypes.c_long
                    if client.nvdaController_testIfRunning() == 0:
                        self._nvda_client = client
                        break
                except Exception:
                    pass

    def _init_sapi(self) -> None:
        """Intenta inicializar el sintetizador SAPI de Windows en caso de no haber NVDA."""
        try:
            import win32com.client
            self._sapi_voice = win32com.client.Dispatch("SAPI.SpVoice")
        except Exception:
            self._sapi_voice = None

    def speak(self, text: str, interrupt: bool = True) -> None:
        """Habla el texto dado a través de NVDA o SAPI."""
        if not text:
            return

        # 1. Probar NVDA
        if self._nvda_client:
            try:
                if self._nvda_client.nvdaController_testIfRunning() == 0:
                    if interrupt:
                        try:
                            self._nvda_client.nvdaController_cancelSpeech()
                        except Exception:
                            pass
                    self._nvda_client.nvdaController_speakText(text)
                    return
            except Exception:
                pass

        # 2. Probar SAPI
        if self._sapi_voice:
            try:
                flags = 1 if interrupt else 0  # SVSFlagsAsync = 1
                threading.Thread(target=self._sapi_voice.Speak, args=(text, flags), daemon=True).start()
                return
            except Exception:
                pass

    def play_cue_beep(self) -> None:
        """Emite un pitido sutil para indicar fijación o salto a punto Cue."""
        threading.Thread(target=lambda: winsound.Beep(880, 50), daemon=True).start()

    def play_loop_beep(self, pitch_high: bool = True) -> None:
        """Emite un pitido indicando fijación de Loop In o Loop Out."""
        freq = 1200 if pitch_high else 600
        threading.Thread(target=lambda: winsound.Beep(freq, 40), daemon=True).start()

    def play_center_click(self) -> None:
        """Emite un clic sutil indicando que el Pitch o Crossfader está en el centro (0%)."""
        threading.Thread(target=lambda: winsound.Beep(1760, 30), daemon=True).start()


# Instancia global para fácil acceso
speaker = AccessibleSpeaker()
