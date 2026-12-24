"""Recorre la ventana con una tele simulada. Uso: tests/ventana.sh [carpeta-de-capturas]"""
import os
import subprocess
import sys
import tempfile
import threading
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if not os.environ.get("LT_INSTALADA"):
    sys.path.insert(0, os.path.dirname(AQUI))
else:
    sys.path.insert(0, "/usr/share/play2tv")
sys.path.append(AQUI)
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import play2tv  # noqa: E402

play2tv.DONAR = "https://buy.stripe.com/test"
from play2tv import captura, dlna, listas, ventana  # noqa: E402
from tele_falsa import TeleFalsa, videos  # noqa: E402

FOTOS = sys.argv[1] if len(sys.argv) > 1 else None
falsa = TeleFalsa("Living room TV")
# Solo la simulada: estas pruebas nunca deben tocar una tele de verdad.
real = dlna.buscar_teles


def buscar(*a):
    r = [t for t in real(*a) if t["id"] == falsa.id]
    for t in r:
        t["etiqueta"] = falsa.nombre
    return r


dlna.buscar_teles = buscar
D = tempfile.mkdtemp()
videos(D)
c, mal = GLib.MainContext.default(), []


def hasta(f, t=25):
    fin = time.time() + t
    while time.time() < fin:
        while c.iteration(False):
            pass
        if f():
            return True
        time.sleep(0.02)
    return False


def ok(n, v):
    print("OK   " if v else "FALLO", n, flush=True)
    if not v:
        mal.append(n)


def foto(n):
    v.combo.set_subtitle("192.168.1.50")
    hasta(lambda: False, 0.8)
    if FOTOS:
        subprocess.run(["import", "-window", "root", os.path.join(FOTOS, n + ".png")])


def libre():
    hasta(lambda: not v.ocupada)


a = ventana.App(flags=Gio.ApplicationFlags.NON_UNIQUE)
a.register(None)
a.activate()
v = a.get_active_window()
v.maximize()
ok("busca teles sola", hasta(lambda: v.tele()))
uris = [w.get_uri() for w in v.pie_enlaces if hasattr(w, "get_uri")]
ok("donar y contacto", uris == [play2tv.DONAR, "mailto:" + play2tv.CORREO])
foto("main")
v.acerca()
hasta(lambda: False, 0.5)
v.get_visible_dialog().force_close()
hasta(lambda: not v.get_visible_dialog(), 3)
v.editar()
d, f = v.abierto
f["nombre"].set_text("Big Buck & Bunny <DASH>")
f["url"].set_text("hola")
ok("rechaza un enlace malo", not d.get_response_enabled("si"))
f["url"].set_text("chrome-extension://abc/player.html#" + D + "/manifest.mpd")
ok("acepta enlace envuelto", d.get_response_enabled("si"))
f["url"].set_text(D + "/manifest.mpd")
foto("add")
d.emit("response", "si")
d.force_close()
L = v.datos["senales"]
ok("guarda", listas.cargar()["senales"][0]["url"] == D + "/manifest.mpd")
v.agregar([D + "/negro.webm"])
L[1]["nombre"] = "Holiday video"
v.pintar_lista()
v.enviar(L[0])
libre()
ok("reproduce", v.emision and falsa.estado == "PLAYING")
ok("avanza", hasta(lambda: v.pos >= 2, 8))
v.volumen(None, None, 41)
ok("volumen", hasta(lambda: falsa.vol == 41, 3))
v.b_mudo.set_active(True)
ok("silencio", hasta(lambda: falsa.mudo, 3))
v.b_mudo.set_active(False)
v.pausa()
libre()
ok("pausa", falsa.estado == "PAUSED_PLAYBACK")
v.pausa()
libre()
ok("sigue", falsa.estado == "PLAYING")
p = v.pos
v.saltar(30)
libre()
ok("adelanta", v.pos >= p + 30)
v.arrastrar(None, None, 200)
hasta(lambda: v.ocupada, 3)
libre()
ok("barra", 200 <= v.pos < 215)
hasta(lambda: False, 6)
foto("playing")
v.d_audio.set_selected(2)
libre()
ok("cambia de audio y conserva el punto", v.emision.audio is not None and v.emision.inicio >= 200)
v.d_cal.set_selected(3)
libre()
ok("cambia de calidad", v.emision.calidad == 480)
v.saltar(-30)
libre()
v.parar()
hasta(lambda: not v.emision)
ok("para y recuerda el punto", falsa.estado == "STOPPED" and L[0].get("pos", 0) >= 165)
v.enviar(L[0])
libre()
ok("retoma", v.emision.inicio >= 165)
v.datos["siguiente"] = True
v.ir_a(290)
libre()
hasta(lambda: v.pos >= 291, 6)
falsa.accion("Stop", "")
ok("sigue con la siguiente", hasta(lambda: v.emision and v.emision.nombre == "Holiday video" and not v.ocupada, 25))
hasta(lambda: False, 1)
falsa.uri = "http://otra/cosa"
ok("suelta si otro usa la tele", hasta(lambda: not v.emision, 8))
# pantalla de este PC (la virtual de la prueba) con un vídeo encima
captura.Captura._hay_sonido = staticmethod(lambda: False)
ok("los atajos están a la vista", len(v.b_atajos) == 2 and all(b.get_mapped() for b in v.b_atajos))
v.emitir_pantalla()
d, f = v.abierto
ok("sin segunda imagen no pregunta dónde va", f["ajuste"].get_visible() and not f["disposicion"].get_visible())
f["segunda"].set_text("screen")
ok("la pantalla no puede ir dos veces", not d.get_response_enabled("si"))
f["segunda"].set_text(D + "/manifest.mpd")
ok("pregunta esquina y tamaño", d.get_response_enabled("si") and f["esquina"].get_visible())
f["nombre"].set_text("Work + video")
f["tamano"].set_selected(1)
f["segunda"].set_text("https://www.youtube.com/watch?v=aqz-KE-bpKQ")
foto("screen")
f["segunda"].set_text(D + "/manifest.mpd")
d.emit("response", "si")
d.force_close()
libre()
ok("emite la pantalla con vídeo", v.emision and v.emision.compuesta and v.emision.duracion == 0
   and L[-1]["tamano"] == 33 and falsa.estado == "PLAYING")
v.b_pistas.popup()
foto("layout")
v.d_comp["disposicion"].set_selected(1)
libre()
ok("pasa a mitad y mitad en marcha", v.emision.senal["disposicion"] == "mitades" and L[-1]["disposicion"] == "mitades"
   and falsa.estado == "PLAYING" and not v.d_comp["esquina"].get_visible())
v.recomponer(disposicion="esquina", ajuste="estirar")
libre()
ok("llena la tele", L[-1]["ajuste"] == "estirar" and falsa.estado == "PLAYING" and v.d_comp["ajuste"].get_visible())
v.recomponer(invertida=True)
libre()
ok("intercambia las imágenes", v.emision.duracion > 200 and v.escala.get_visible() and falsa.estado == "PLAYING")
v.pausa()
libre()
v.pausa()
libre()
ok("pausa y vuelve al directo", falsa.estado == "PLAYING")
v.parar()
hasta(lambda: not v.emision)
v.borrar(L[-1])
L.append({"nombre": "x", "url": D + "/nada.mpd"})
v.enviar(L[2])
libre()
ok("avisa de una señal rota", v.emision is None)
v.borrar(L[2])
ok("borra", len(listas.cargar()["senales"]) == 2)
L += [{"nombre": f"Canal {i}", "url": f"http://a/{i}"} for i in range(3000)]
t = time.time()
v.pintar_lista()
ok(f"3000 señales en {time.time() - t:.2f} s", time.time() - t < 1.5)
v.filtro.set_text("canal 2999")
ok("buscador", hasta(lambda: v.lista.get_row_at_index(0) and not v.lista.get_row_at_index(1), 3))
hasta(lambda: False, 0.5)
r = subprocess.run(["pgrep", "-P", str(os.getpid()), "ffmpeg"], capture_output=True, text=True).stdout
ok("no quedan ffmpeg", not r)
print("FALLOS:", mal or "ninguno", flush=True)
os._exit(bool(mal))
