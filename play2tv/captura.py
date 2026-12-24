"""La pantalla de este PC como señal: imagen por el portal del sistema (o X11) y sonido del altavoz."""
import os
import secrets
import shutil
import subprocess

from . import listas
from .i18n import T
from .listas import Fallo

FPS = 30
SONIDO = ["-f", "pulse", "-i", "@DEFAULT_MONITOR@"]
PORTAL = ("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")
CAST = "org.freedesktop.portal.ScreenCast"


def _permiso():
    return os.path.join(os.path.dirname(listas.CONFIG), "pantalla")


def olvidar():
    """La próxima vez, el sistema volverá a preguntar qué pantalla o ventana se comparte."""
    try:
        os.remove(_permiso())
    except FileNotFoundError:
        pass


class Captura:
    def __init__(self):
        self.x11 = not os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY")
        self.sesion, self.tamano = None, None
        self.sonido = self._hay_sonido()
        if not self.x11:
            if not shutil.which("gst-launch-1.0"):
                raise Fallo(T("Para emitir la pantalla faltan paquetes. Instálalos con: ")
                            + "sudo apt install gstreamer1.0-tools gstreamer1.0-pipewire gstreamer1.0-plugins-base")
            self._pedir()

    @staticmethod
    def _hay_sonido():
        try:
            return not subprocess.run(["ffmpeg", "-nostdin", "-v", "quiet", *SONIDO, "-t", "0.1", "-f", "null", "-"],
                                      stdin=subprocess.DEVNULL, timeout=5).returncode
        except (OSError, subprocess.TimeoutExpired):
            return False

    # ---------- portal (Wayland) ----------
    def _pedir(self):
        """Abre el diálogo del sistema para elegir pantalla o ventana y espera la respuesta."""
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        contexto = GLib.MainContext.new()  # propio: esto corre fuera del hilo de la ventana
        contexto.push_thread_default()
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            V = GLib.Variant
            r = self._respuesta(contexto, "CreateSession", "(a{sv})", (),
                                {"session_handle_token": V("s", "p2t" + secrets.token_hex(8))}, 15)
            self.sesion = r["session_handle"]
            op = {"types": V("u", 1 | 2), "cursor_mode": V("u", 2), "persist_mode": V("u", 2)}
            try:
                with open(_permiso(), encoding="utf-8") as f:
                    op["restore_token"] = V("s", f.read().strip())
            except OSError:
                pass
            self._respuesta(contexto, "SelectSources", "(oa{sv})", (self.sesion,), op, 15)
            r = self._respuesta(contexto, "Start", "(osa{sv})", (self.sesion, ""), {}, 120)
            self.nodo, datos = r["streams"][0]
            self.tamano = datos.get("size")
            if r.get("restore_token"):
                os.makedirs(os.path.dirname(_permiso()), exist_ok=True)
                with open(os.open(_permiso(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
                          encoding="utf-8") as f:
                    f.write(r["restore_token"])
        except GLib.Error:
            self.cerrar()
            raise Fallo(T("Este escritorio no permite compartir la pantalla")) from None
        except (Fallo, OSError):
            self.cerrar()
            raise
        finally:
            contexto.pop_thread_default()

    def _llamar(self, metodo, args, objeto=PORTAL[1], interfaz=CAST):
        return self.bus.call_sync(PORTAL[0], objeto, interfaz, metodo, args, None,
                                  self.Gio.DBusCallFlags.NONE, 10_000, None)

    def _respuesta(self, contexto, metodo, firma, args, opciones, espera):
        """El portal contesta con una señal en un objeto cuyo nombre se puede calcular antes."""
        ficha = "p2t" + secrets.token_hex(8)
        ruta = f'{PORTAL[1]}/request/{self.bus.get_unique_name()[1:].replace(".", "_")}/{ficha}'
        llega = []
        sub = self.bus.signal_subscribe(PORTAL[0], "org.freedesktop.portal.Request", "Response", ruta, None,
                                        self.Gio.DBusSignalFlags.NONE, lambda *a: llega.append(a[5].unpack()))
        fin = self.GLib.timeout_source_new_seconds(espera)
        fin.set_callback(lambda *_: llega.append((2, {})))
        fin.attach(contexto)
        try:
            opciones = {**opciones, "handle_token": self.GLib.Variant("s", ficha)}
            self._llamar(metodo, self.GLib.Variant(firma, (*args, opciones)))
            while not llega:
                contexto.iteration(True)
        finally:
            fin.destroy()
            self.bus.signal_unsubscribe(sub)
        codigo, datos = llega[0]
        if codigo:
            raise Fallo(T("No has dado permiso para compartir la pantalla"))
        return datos

    def _enchufe(self):
        r, fds = self.bus.call_with_unix_fd_list_sync(
            *PORTAL, CAST, "OpenPipeWireRemote", self.GLib.Variant("(oa{sv})", (self.sesion, {})), None,
            self.Gio.DBusCallFlags.NONE, 10_000, None, None)
        return fds.get(r.unpack()[0])

    # ---------- uso ----------
    def medidas(self, ancho, alto, ajuste=""):
        """Lo que ocupa la pantalla en ese hueco: dentro de él, sobrando para recortar o estirada."""
        if self.tamano and all(self.tamano) and ajuste != "estirar":
            k = (max if ajuste == "recortar" else min)(ancho / self.tamano[0], alto / self.tamano[1])
            ancho, alto = self.tamano[0] * k, self.tamano[1] * k
        return max(2, round(ancho / 2) * 2), max(2, round(alto / 2) * 2)

    def entrada(self, ancho, alto, ajuste=""):
        """Opciones de ffmpeg para leer la imagen."""
        if self.x11:
            return ["-f", "x11grab", "-framerate", str(FPS), "-i", os.environ["DISPLAY"]]
        w, h = self.medidas(ancho, alto, ajuste)
        # A ritmo fijo: marcarlas con la hora de llegada repetía unas imágenes y perdía otras.
        return ["-thread_queue_size", "8", "-f", "rawvideo", "-pix_fmt", "yuv420p",
                "-video_size", f"{w}x{h}", "-framerate", str(FPS), "-i", "pipe:0"]

    def orden(self, ancho, alto, ajuste, origen):
        # compositor mantiene el ritmo con la pantalla quieta y aguanta que una ventana cambie de tamaño
        w, h = self.medidas(ancho, alto, ajuste)
        return ["gst-launch-1.0", "-q", "compositor", "name=c", "background=black", "latency=50000000",
                f"sink_0::width={w}", f"sink_0::height={h}",
                "sink_0::sizing-policy=" + ("none" if ajuste == "estirar" else "keep-aspect-ratio"), "!",
                f"video/x-raw,format=I420,width={w},height={h},pixel-aspect-ratio=1/1,framerate={FPS}/1", "!",
                "fdsink", "fd=1", "sync=false",
                "pipewiresrc", *origen, "do-timestamp=true", "always-copy=true", "!",
                "queue", "leaky=downstream", "max-size-buffers=2", "!", "videoconvert", "!", "c.sink_0"]

    def lanzar(self, ancho, alto, ajuste=""):
        """Proceso que escribe la imagen en su salida, o None si ffmpeg la lee solo."""
        if self.x11:
            return None
        try:
            fd = self._enchufe()
        except self.GLib.Error:
            raise Fallo(T("Se ha dejado de compartir la pantalla")) from None
        try:
            return subprocess.Popen(self.orden(ancho, alto, ajuste, [f"fd={fd}", f"path={self.nodo}"]), pass_fds=(fd,),
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        finally:
            os.close(fd)

    def cerrar(self):
        if self.sesion:
            try:
                self._llamar("Close", None, self.sesion, "org.freedesktop.portal.Session")
            except self.GLib.Error:
                pass  # ya la había cerrado el sistema
            self.sesion = None
