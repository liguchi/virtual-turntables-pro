"""
Módulo de transmisión y emisión de radio para Virtual Turntables Pro.
Permite emitir la sesión de DJ en vivo mediante:
1. Servidor HTTP Local Integrado: Los oyentes en la red local o internet se conectan directamente.
2. Emisor Icecast 2 / Shoutcast: Conexión remota a servidores de radio online profesionales.
"""
import socket
import base64
import threading
import queue
import time
import urllib.request
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from typing import Set, Tuple, List, Optional, Dict, Any


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """Servidor HTTP multihilo para no bloquear nuevos oyentes durante la transmisión."""
    daemon_threads = True
    allow_reuse_address = True


class LocalHttpBroadcaster:
    """
    Servidor de radio HTTP integrado en la aplicación.
    Permite transmitir la mezcla a cualquier navegador web, VLC, Winamp o teléfono móvil.
    """

    def __init__(self, port: int = 8000, mount_point: str = "/stream.mp3"):
        self.port = port
        self.mount_point = mount_point if mount_point.startswith("/") else f"/{mount_point}"
        self.is_running = False
        self._server: Optional[ThreadedHTTPServer] = None
        self._server_thread: Optional[threading.Thread] = None
        self._listeners_lock = threading.Lock()
        self._listeners: Set[queue.Queue] = set()
        self._total_bytes_sent = 0
        self._start_time: Optional[float] = None

    def start(self) -> None:
        """Inicia el servidor HTTP de transmisión."""
        if self.is_running:
            return

        broadcaster_self = self

        class StreamHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass  # Silenciar registros estándar

            def do_GET(self):
                clean_path = self.path.split("?")[0]
                if clean_path not in (broadcaster_self.mount_point, "/", "/stream", "/en_vivo.mp3"):
                    self.send_error(404, "Punto de emisión no encontrado")
                    return

                # Cabeceras de transmisión de flujo continuo de audio MP3
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Server", "VirtualTurntablesRadio/1.0")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.send_header("Pragma", "no-cache")
                self.send_header("Expires", "0")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Connection", "close")
                self.end_headers()

                client_queue = queue.Queue(maxsize=150)
                with broadcaster_self._listeners_lock:
                    broadcaster_self._listeners.add(client_queue)

                try:
                    while broadcaster_self.is_running:
                        try:
                            chunk = client_queue.get(timeout=1.0)
                            if chunk is None:
                                break
                            self.wfile.write(chunk)
                            self.wfile.flush()
                        except queue.Empty:
                            continue
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                            break
                finally:
                    with broadcaster_self._listeners_lock:
                        broadcaster_self._listeners.discard(client_queue)

        try:
            self._server = ThreadedHTTPServer(("0.0.0.0", self.port), StreamHandler)
            self.is_running = True
            self._start_time = time.time()
            self._server_thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._server_thread.start()
        except Exception as e:
            self.is_running = False
            raise RuntimeError(f"No se pudo iniciar el servidor en el puerto {self.port}: {e}")

    def send_chunk(self, chunk: bytes) -> None:
        """Distribuye un bloque MP3 a todos los oyentes conectados."""
        if not self.is_running or not chunk:
            return

        self._total_bytes_sent += len(chunk)
        with self._listeners_lock:
            for q in list(self._listeners):
                try:
                    if q.full():
                        try:
                            q.get_nowait()
                        except queue.Empty:
                            pass
                    q.put_nowait(chunk)
                except Exception:
                    pass

    def stop(self) -> None:
        """Detiene el servidor y desconecta a los oyentes."""
        self.is_running = False
        with self._listeners_lock:
            for q in self._listeners:
                try:
                    q.put_nowait(None)
                except Exception:
                    pass
            self._listeners.clear()

        if self._server:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None

    def get_listener_count(self) -> int:
        with self._listeners_lock:
            return len(self._listeners)

    def get_uptime_seconds(self) -> float:
        if self.is_running and self._start_time:
            return time.time() - self._start_time
        return 0.0

    def get_stream_urls(self) -> List[str]:
        """Obtiene las direcciones IP locales y URL de escucha."""
        urls = [f"http://localhost:{self.port}{self.mount_point}"]
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
            if local_ip and local_ip != "127.0.0.1":
                urls.append(f"http://{local_ip}:{self.port}{self.mount_point}")
        except Exception:
            pass
        return urls


class IcecastBroadcaster:
    """
    Cliente emisor fuente (Source Client) para servidores Icecast 2 y Shoutcast.
    """

    def __init__(self, host: str, port: int, mount: str, password: str,
                 bitrate: int = 128, name: str = "Virtual Turntables Live",
                 genre: str = "DJ Mix", description: str = "Live DJ Mix"):
        self.host = host.strip()
        self.port = int(port)
        self.mount = mount if mount.startswith("/") else f"/{mount}"
        self.password = password
        self.bitrate = int(bitrate)
        self.name = name
        self.genre = genre
        self.description = description

        self.is_running = False
        self._socket: Optional[socket.socket] = None
        self._queue = queue.Queue(maxsize=150)
        self._worker_thread: Optional[threading.Thread] = None
        self._total_bytes_sent = 0
        self._start_time: Optional[float] = None
        self._last_error = ""

    def start(self) -> None:
        """Conecta con el servidor Icecast y establece el canal SOURCE."""
        if self.is_running:
            return

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(8.0)

        try:
            sock.connect((self.host, self.port))

            auth_str = f"source:{self.password}"
            b64_auth = base64.b64encode(auth_str.encode("utf-8")).decode("ascii")

            request = (
                f"SOURCE {self.mount} ICE/1.0\r\n"
                f"Authorization: Basic {b64_auth}\r\n"
                f"Content-Type: audio/mpeg\r\n"
                f"ice-name: {self.name}\r\n"
                f"ice-description: {self.description}\r\n"
                f"ice-genre: {self.genre}\r\n"
                f"ice-bitrate: {self.bitrate}\r\n"
                f"ice-public: 0\r\n"
                f"ice-audio-info: bitrate={self.bitrate};samplerate=44100;channels=2\r\n"
                f"\r\n"
            )

            sock.sendall(request.encode("utf-8"))

            response = b""
            while b"\r\n\r\n" not in response and len(response) < 4096:
                chunk = sock.recv(1024)
                if not chunk:
                    break
                response += chunk

            resp_text = response.decode("latin1", errors="replace")
            if "200" not in resp_text:
                if "401" in resp_text:
                    raise RuntimeError("Contraseña de Icecast incorrecta (Error 401)")
                elif "403" in resp_text:
                    raise RuntimeError("Acceso denegado o punto de montaje en uso (Error 403)")
                else:
                    first_line = resp_text.splitlines()[0] if resp_text else "Sin respuesta"
                    raise RuntimeError(f"Error del servidor Icecast: {first_line}")

            self._socket = sock
            self.is_running = True
            self._start_time = time.time()
            self._worker_thread = threading.Thread(target=self._send_loop, daemon=True)
            self._worker_thread.start()

        except Exception as e:
            sock.close()
            self.is_running = False
            self._last_error = str(e)
            raise e

    def _send_loop(self) -> None:
        """Bucle en segundo plano para enviar bloques MP3 sin bloquear el audio."""
        while self.is_running:
            try:
                chunk = self._queue.get(timeout=0.5)
                if chunk is None:
                    break
                if self._socket:
                    self._socket.sendall(chunk)
                    self._total_bytes_sent += len(chunk)
            except queue.Empty:
                continue
            except Exception as e:
                self._last_error = str(e)
                self.is_running = False
                break

    def send_chunk(self, mp3_data: bytes) -> None:
        if not self.is_running or not mp3_data:
            return

        try:
            if self._queue.full():
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    pass
            self._queue.put_nowait(mp3_data)
        except Exception:
            pass

    def stop(self) -> None:
        self.is_running = False
        try:
            self._queue.put_nowait(None)
        except Exception:
            pass

        if self._socket:
            try:
                self._socket.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None

    def get_listener_count(self) -> int:
        return 0

    def get_uptime_seconds(self) -> float:
        if self.is_running and self._start_time:
            return time.time() - self._start_time
        return 0.0

    def get_stream_urls(self) -> List[str]:
        return [f"http://{self.host}:{self.port}{self.mount}"]

    def update_metadata(self, song_title: str) -> None:
        """Actualiza el título de la canción en Icecast vía HTTP GET admin request."""
        if not self.is_running:
            return

        def _do_update():
            try:
                auth_str = f"source:{self.password}"
                b64_auth = base64.b64encode(auth_str.encode("utf-8")).decode("ascii")
                encoded_song = urllib.parse.quote_plus(song_title)
                url = f"http://{self.host}:{self.port}/admin/metadata?mount={self.mount}&mode=updinfo&song={encoded_song}"
                req = urllib.request.Request(url, headers={"Authorization": f"Basic {b64_auth}"})
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    resp.read()
            except Exception:
                pass

        threading.Thread(target=_do_update, daemon=True).start()


class BroadcastManager:
    """Coordinador central de emisión de radio para Virtual Turntables."""

    MODE_LOCAL = "local"
    MODE_ICECAST = "icecast"

    def __init__(self):
        self.mode = self.MODE_LOCAL
        self.local_port = 8000
        self.local_mount = "/stream.mp3"

        self.icecast_host = "localhost"
        self.icecast_port = 8000
        self.icecast_mount = "/live.mp3"
        self.icecast_password = "hackme"
        self.icecast_name = "Virtual Turntables Pro - Live DJ Session"
        self.icecast_genre = "Electronic / DJ Mix"
        self.bitrate = 128

        self.broadcaster = None
        self.current_song_title = ""

    def start_broadcast(self) -> Tuple[bool, str, List[str]]:
        """Inicia la transmisión de radio según la configuración seleccionada."""
        self.stop_broadcast()

        try:
            if self.mode == self.MODE_ICECAST:
                bc = IcecastBroadcaster(
                    host=self.icecast_host,
                    port=self.icecast_port,
                    mount=self.icecast_mount,
                    password=self.icecast_password,
                    bitrate=self.bitrate,
                    name=self.icecast_name,
                    genre=self.icecast_genre
                )
            else:
                bc = LocalHttpBroadcaster(
                    port=self.local_port,
                    mount_point=self.local_mount
                )

            bc.start()
            self.broadcaster = bc
            urls = bc.get_stream_urls()
            return True, "Transmisión iniciada correctamente", urls

        except Exception as e:
            self.broadcaster = None
            return False, str(e), []

    def stop_broadcast(self) -> None:
        """Detiene la transmisión activa."""
        if self.broadcaster:
            self.broadcaster.stop()
            self.broadcaster = None

    def send_mp3_chunk(self, data: bytes) -> None:
        """Envía un bloque MP3 al emisor activo."""
        if self.broadcaster and self.broadcaster.is_running:
            self.broadcaster.send_chunk(data)

    def is_broadcasting(self) -> bool:
        return self.broadcaster is not None and self.broadcaster.is_running

    def get_listener_count(self) -> int:
        if self.broadcaster and self.broadcaster.is_running:
            return self.broadcaster.get_listener_count()
        return 0

    def get_uptime_seconds(self) -> float:
        if self.broadcaster and self.broadcaster.is_running:
            return self.broadcaster.get_uptime_seconds()
        return 0.0

    def get_stream_urls(self) -> List[str]:
        if self.broadcaster:
            return self.broadcaster.get_stream_urls()
        return []

    def update_metadata(self, title: str) -> None:
        """Actualiza el título actual de la canción o mezcla."""
        self.current_song_title = title
        if isinstance(self.broadcaster, IcecastBroadcaster):
            self.broadcaster.update_metadata(title)
