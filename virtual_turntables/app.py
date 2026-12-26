"""
Punto de entrada de la aplicación wxPython Virtual Turntables Pro.
"""
import sys
import os
import wx

# Asegurar rutas de importación
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from virtual_turntables.ui.main_frame import MainFrame


class VirtualTurntablesApp(wx.App):
    """Aplicación principal de Virtual Turntables."""

    def OnInit(self) -> bool:
        self.SetAppName("VirtualTurntablesPro")
        frame = MainFrame()
        self.SetTopWindow(frame)
        frame.Show(True)
        return True


def main():
    app = VirtualTurntablesApp(False)
    app.MainLoop()


if __name__ == "__main__":
    main()
