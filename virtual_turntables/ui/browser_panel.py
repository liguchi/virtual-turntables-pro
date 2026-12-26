"""
Panel del Explorador de Pistas y Biblioteca Musical (BrowserPanel).
Permite explorar carpetas del sistema, listar canciones de audio (WAV, MP3, FLAC, OGG),
buscar por título, y cargar instantáneamente en el Plato A o en el Plato B.
"""
import os
import wx
import soundfile as sf
from typing import List, Dict, Callable

from ..accessibility import speaker


class BrowserPanel(wx.Panel):
    """Explorador de archivos de música con lista de canciones y botones de carga rápida."""

    def __init__(self, parent, on_load_deck_a: Callable[[str], None], on_load_deck_b: Callable[[str], None], id=wx.ID_ANY):
        super().__init__(parent, id)
        self.on_load_deck_a = on_load_deck_a
        self.on_load_deck_b = on_load_deck_b

        self.current_folder = ""
        self.tracks_data: List[Dict[str, str]] = []

        self.SetBackgroundColour(wx.Colour(22, 24, 27))
        self._create_ui()

    def _create_ui(self):
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Barra superior de navegación de carpetas y búsqueda
        top_sizer = wx.BoxSizer(wx.HORIZONTAL)

        self.btn_choose_dir = wx.Button(self, label="📁 Carpeta de Música...", size=(140, 26))
        self.btn_choose_dir.SetToolTip("Seleccionar carpeta que contenga archivos de audio")
        self.btn_choose_dir.Bind(wx.EVT_BUTTON, self.OnChooseDirectory)

        self.lbl_current_dir = wx.StaticText(self, label="", style=wx.ST_ELLIPSIZE_START)
        self.lbl_current_dir.SetForegroundColour(wx.Colour(160, 175, 190))
        self.lbl_current_dir.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))

        lbl_search = wx.StaticText(self, label="Buscar:")
        lbl_search.SetForegroundColour(wx.Colour(180, 185, 190))
        self.txt_search = wx.TextCtrl(self, size=(160, 24))
        self.txt_search.SetToolTip("Escribe para filtrar pistas por nombre")
        self.txt_search.Bind(wx.EVT_TEXT, self.OnSearchText)

        top_sizer.Add(self.btn_choose_dir, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        top_sizer.Add(self.lbl_current_dir, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
        top_sizer.Add(lbl_search, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        top_sizer.Add(self.txt_search, 0, wx.ALIGN_CENTER_VERTICAL)
        main_sizer.Add(top_sizer, 0, wx.EXPAND | wx.ALL, 5)

        # Lista de canciones (ListCtrl con estilo reporte)
        self.list_ctrl = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.BORDER_SUNKEN)
        self.list_ctrl.InsertColumn(0, "Título / Nombre de Archivo", width=320)
        self.list_ctrl.InsertColumn(1, "Duración", width=90)
        self.list_ctrl.InsertColumn(2, "Formato", width=80)
        self.list_ctrl.InsertColumn(3, "Ruta Completa", width=400)

        self.list_ctrl.SetBackgroundColour(wx.Colour(16, 18, 20))
        self.list_ctrl.SetForegroundColour(wx.Colour(230, 235, 245))

        self.list_ctrl.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.OnItemActivated)
        self.list_ctrl.Bind(wx.EVT_LIST_ITEM_RIGHT_CLICK, self.OnItemRightClick)
        main_sizer.Add(self.list_ctrl, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 5)

        # Barra inferior con botones para cargar en Plato A o Plato B
        bottom_sizer = wx.BoxSizer(wx.HORIZONTAL)

        self.btn_load_a = wx.Button(self, label="◄ Cargar en Plato A", size=(160, 28))
        self.btn_load_a.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_load_a.SetBackgroundColour(wx.Colour(20, 80, 110))
        self.btn_load_a.SetForegroundColour(wx.Colour(255, 255, 255))
        self.btn_load_a.Bind(wx.EVT_BUTTON, self.OnLoadA)

        self.btn_load_b = wx.Button(self, label="Cargar en Plato B ►", size=(160, 28))
        self.btn_load_b.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        self.btn_load_b.SetBackgroundColour(wx.Colour(140, 60, 20))
        self.btn_load_b.SetForegroundColour(wx.Colour(255, 255, 255))
        self.btn_load_b.Bind(wx.EVT_BUTTON, self.OnLoadB)

        self.lbl_track_count = wx.StaticText(self, label="0 pistas")
        self.lbl_track_count.SetForegroundColour(wx.Colour(140, 150, 160))

        bottom_sizer.Add(self.btn_load_a, 0, wx.RIGHT, 8)
        bottom_sizer.Add(self.btn_load_b, 0, wx.RIGHT, 12)
        bottom_sizer.AddStretchSpacer()
        bottom_sizer.Add(self.lbl_track_count, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        main_sizer.Add(bottom_sizer, 0, wx.EXPAND | wx.ALL, 6)

        self.SetSizer(main_sizer)

    def load_directory(self, folder_path: str):
        """Escanea una carpeta y carga todos los archivos de audio en la lista."""
        if not os.path.exists(folder_path):
            return

        self.current_folder = folder_path
        self.lbl_current_dir.SetLabel(folder_path)
        self.tracks_data.clear()

        valid_exts = {".wav", ".mp3", ".flac", ".ogg", ".aiff"}
        try:
            for root, _, files in os.walk(folder_path):
                for f in files:
                    ext = os.path.splitext(f)[1].lower()
                    if ext in valid_exts:
                        full_path = os.path.join(root, f)
                        # Obtener info básica rápidamente
                        try:
                            info = sf.info(full_path)
                            mins = int(info.duration // 60)
                            secs = int(info.duration % 60)
                            dur_str = f"{mins:02d}:{secs:02d}"
                        except Exception:
                            dur_str = "--:--"

                        self.tracks_data.append({
                            "name": f,
                            "path": full_path,
                            "duration": dur_str,
                            "format": ext.upper()[1:]
                        })
        except Exception as e:
            print(f"Error al escanear directorio: {e}")

        self._populate_list(self.tracks_data)
        count = len(self.tracks_data)
        self.lbl_track_count.SetLabel(f"{count} pistas encontradas")
        speaker.speak(f"{count} pistas encontradas en la carpeta")

    def _populate_list(self, items: List[Dict[str, str]]):
        """Rellena el control de lista con las pistas."""
        self.list_ctrl.DeleteAllItems()
        for idx, item in enumerate(items):
            self.list_ctrl.InsertItem(idx, item["name"])
            self.list_ctrl.SetItem(idx, 1, item["duration"])
            self.list_ctrl.SetItem(idx, 2, item["format"])
            self.list_ctrl.SetItem(idx, 3, item["path"])

    def _get_selected_track_path(self) -> str:
        """Devuelve la ruta del archivo seleccionado en la lista."""
        idx = self.list_ctrl.GetFirstSelected()
        if idx == -1:
            return ""
        return self.list_ctrl.GetItem(idx, 3).GetText()

    def OnChooseDirectory(self, event):
        dlg = wx.DirDialog(self, "Seleccionar carpeta de música", defaultPath=self.current_folder or os.getcwd(),
                           style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST)
        if dlg.ShowModal() == wx.ID_OK:
            path = dlg.GetPath()
            self.load_directory(path)
        dlg.Destroy()

    def OnSearchText(self, event):
        query = self.txt_search.GetValue().strip().lower()
        if not query:
            self._populate_list(self.tracks_data)
            return
        filtered = [t for t in self.tracks_data if query in t["name"].lower()]
        self._populate_list(filtered)

    def OnItemActivated(self, event):
        """Doble clic carga por defecto en Plato A."""
        path = self._get_selected_track_path()
        if path:
            self.on_load_deck_a(path)

    def OnItemRightClick(self, event):
        """Menú contextual con clic derecho sobre una pista."""
        menu = wx.Menu()
        item_a = menu.Append(wx.ID_ANY, "Cargar en Plato A (Deck 1)")
        item_b = menu.Append(wx.ID_ANY, "Cargar en Plato B (Deck 2)")

        self.Bind(wx.EVT_MENU, lambda e: self.OnLoadA(None), item_a)
        self.Bind(wx.EVT_MENU, lambda e: self.OnLoadB(None), item_b)

        self.PopupMenu(menu)
        menu.Destroy()

    def OnLoadA(self, event):
        path = self._get_selected_track_path()
        if path:
            self.on_load_deck_a(path)
        else:
            speaker.speak("Selecciona primero una pista de la lista")

    def OnLoadB(self, event):
        path = self._get_selected_track_path()
        if path:
            self.on_load_deck_b(path)
        else:
            speaker.speak("Selecciona primero una pista de la lista")
