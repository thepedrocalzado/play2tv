import functools
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from play2tv import captura, dlna, escena, listas, motor, web  # noqa: E402
from tele_falsa import IP, TeleFalsa, videos  # noqa: E402


class Listas(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_limpiar(self):
        u = "https://a.b/m.mpd"
        self.assertEqual(listas.limpiar_url(f"chrome-extension://x/player.html#{u}"), u)
        self.assertEqual(listas.limpiar_url("chrome-extension://x/player.html#https%3A%2F%2Fa.b%2Fm.mpd"), u)
        for malo in ("hola", "", "javascript:alert(1)", "http://", "/no/existe.mp4", "http://a/b c", "http://[a"):
            with self.assertRaises(listas.Fallo, msg=malo):
                listas.limpiar_url(malo)

    def test_guardar_y_fichero_roto(self):
        antes = listas.CONFIG
        self.addCleanup(lambda: setattr(listas, "CONFIG", antes))
        listas.CONFIG = os.path.join(self.d, "c", "config.json")
        d = listas.cargar()
        d["senales"].append({"nombre": "A", "url": "http://a/1"})
        listas.guardar(d)
        self.assertEqual(listas.cargar(), d)
        with open(listas.CONFIG, "w") as f:
            f.write("{")
        self.assertEqual(listas.cargar()["senales"], [])
        self.assertTrue(os.path.exists(listas.CONFIG + ".rota"))

    def test_m3u_ida_y_vuelta(self):
        s = [{"nombre": "Uno, dos & tres", "url": "http://a/1.m3u8", "referer": "http://r/", "agente": "X"},
             {"nombre": "B", "url": "http://a/2"}]
        r = os.path.join(self.d, "l.m3u")
        listas.escribir_m3u(r, s)
        self.assertEqual(listas.leer_m3u(r), s)

    def test_pantalla(self):
        self.assertEqual(listas.limpiar_url(" Screen "), listas.PANTALLA)
        r = os.path.join(self.d, "p.m3u")
        listas.escribir_m3u(r, [{"nombre": "P", "url": listas.PANTALLA}, {"nombre": "B", "url": "http://a/2"}])
        self.assertEqual([x["nombre"] for x in listas.leer_m3u(r)], ["B"])

    def test_m3u_iptv(self):
        r = os.path.join(self.d, "l.m3u")
        with open(r, "w") as f:
            f.write('#EXTM3U\n#EXTINF:-1 tvg-name="a, b" group-title="X",Canal 1\nhttp://a/1\n\n#EXTINF:-1,\nhttp://b/2\n')
        self.assertEqual([x["nombre"] for x in listas.leer_m3u(r)], ["Canal 1", "b"])
        with open(r, "w") as f:
            f.write("#EXTM3U\n#EXT-X-TARGETDURATION:10\na.ts\n")
        with self.assertRaises(listas.Fallo):
            listas.leer_m3u(r)


class Eleccion(unittest.TestCase):
    INFO = {"video": [{"index": 0, "height": 720}, {"index": 2, "height": 1080}],
            "audio": [{"index": 1}, {"index": 3}], "grupos": [{0, 1}, {2, 3}]}

    def test_calidad_y_grupo(self):
        ix = lambda *a: tuple(x["index"] for x in motor.elegir(self.INFO, *a))
        self.assertEqual(ix(), (2, 3))
        self.assertEqual(ix(720), (0, 1))
        self.assertEqual(ix(480), (0, 1))
        self.assertEqual(ix(0, 1), (2, 1))


class Escena(unittest.TestCase):
    def test_huecos_dentro_y_pares(self):
        for modo in escena.DISPOSICIONES:
            for esq in escena.ESQUINAS:
                for t in escena.TAMANOS:
                    for cal in (0, 1080, 720, 480):
                        W, H = escena.lienzo(cal)
                        s = {"segunda": "x", "disposicion": modo, "esquina": esq, "tamano": t}
                        for x, y, w, h in escena.huecos(s, cal):
                            self.assertTrue(0 <= x and 0 <= y and x + w <= W and y + h <= H and w % 2 == h % 2 == 0)

    def test_quien_suena(self):
        def f(pantalla, audio=(0, 0)):
            return {"pantalla": pantalla, "audio": audio}
        for sonido, fuentes, esperado in (("", [f(True), f(False)], [1]), ("", [f(False), f(True)], [0]),
                                          ("1", [f(True), f(False)], [0]), ("2", [f(False), f(False, None)], [0]),
                                          ("ambos", [f(True), f(False)], [0, 1]), ("", [f(True, None)], [])):
            self.assertEqual(escena.suenan({"sonido": sonido}, fuentes), esperado)


class Envio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        videos(cls.d)
        cls.cab = []

        class Q(SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                cls.cab.append((self.headers.get("Referer"), self.headers.get("User-Agent")))
                super().do_GET()
        w = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=cls.d))
        threading.Thread(target=w.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{w.server_port}/"
        cls.falsa = TeleFalsa()
        cls.tele = next(t for t in dlna.buscar_teles() if t["id"] == cls.falsa.id)

    def emitir(self, url, calidad=0, desde=0, **k):
        e = motor.Emision(self.tele, {"nombre": "A & <b>", "url": url, **k}, calidad)
        self.addCleanup(e.cerrar)
        e.lanzar(desde, 25)
        return e

    def test_etiqueta_de_este_pc(self):
        self.assertIn("PC)", self.tele["etiqueta"])

    def test_dash_se_copia_con_cabeceras(self):
        e = self.emitir(self.base + "manifest.mpd", referer="http://ref/", agente="Prueba/1")
        self.assertIn("copy", e.comando())
        self.assertNotIn("libx264", e.comando())
        self.assertIn(("http://ref/", "Prueba/1"), self.cab)
        self.assertTrue(any("360" in x for x in self.falsa.visto[-1]), self.falsa.visto[-1])
        self.assertIn("A &amp; &lt;b&gt;", self.falsa.meta)

    def test_calidad(self):
        self.emitir(self.base + "manifest.mpd", 200)
        self.assertTrue(any("180" in x for x in self.falsa.visto[-1]), self.falsa.visto[-1])

    def test_convierte_webm_local(self):
        self.emitir(os.path.join(self.d, "negro.webm"))
        self.assertTrue(any(x.startswith("h264") for x in self.falsa.visto[-1]), self.falsa.visto[-1])
        self.assertIn("aac", " ".join(self.falsa.visto[-1]))

    def brillo(self):
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-frames:v", "1", "-pix_fmt", "gray", "-f",
                            "rawvideo", "-"], input=self.falsa.datos, capture_output=True)
        return max(r.stdout)

    def test_subtitulos_sincronizados_tras_saltar(self):
        s = os.path.join(self.d, "raro 'n, [x].srt")
        with open(s, "w", encoding="cp1252") as f:
            f.write("1\n00:00:20,000 --> 00:00:30,000\n¡Mañana!\n")
        web = os.path.join(self.d, "negro.webm")
        self.emitir(web, subs=s)
        self.assertLess(self.brillo(), 60)
        self.emitir(web, subs=s, desde=22)
        self.assertGreater(self.brillo(), 150)

    def test_puente_cerrado_a_otros(self):
        e = self.emitir(self.base + "manifest.mpd")
        for ruta in ("/", "/otra.ts", "/etc/passwd"):
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(f"http://{IP}:{e.servidor.server_port}{ruta}", timeout=5)
        otra = motor.Emision({**self.tele, "ip": "192.0.2.1"}, {"nombre": "x", "url": self.base + "manifest.mpd"})
        self.addCleanup(otra.cerrar)
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(otra.enlace, timeout=5)

    def color(self, nombre, color, tono, dur=60, tam="640x360"):
        r = os.path.join(self.d, nombre)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color={color}:s={tam}:r=25:d={dur}",
                        "-f", "lavfi", "-i", f"sine={tono}:d={dur}", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", r], check=True)
        return r

    def pixeles(self, *puntos, t=1):
        """Color dominante (r, g, b, n=negro) en puntos dados en tanto por uno, en el segundo t."""
        d = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-vf", f"select=gte(t\\,{t}),scale=320:180",
                            "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                           input=self.falsa.datos, capture_output=True).stdout
        salida = ""
        for x, y in puntos:
            i = (int(y * 180) * 320 + int(x * 320)) * 3
            c = d[i:i + 3]
            salida += "rgb"[c.index(max(c))] if max(c) > 70 else "n"
        return salida

    def tonos(self):
        """¿Cuánto suenan 300 y 1500 Hz?"""
        r = []
        for hz in (300, 1500):
            p = subprocess.run(["ffmpeg", "-v", "info", "-i", "-", "-af", f"bandpass=f={hz}:w=60,volumedetect", "-vn",
                                "-f", "null", "-"], input=self.falsa.datos, capture_output=True)
            r.append(float(p.stderr.decode().split("max_volume: ")[1].split(" dB")[0]) > -30)
        return tuple(r)

    def test_dos_imagenes(self):
        rojo, azul = self.color("rojo.mp4", "red", 300), self.color("azul.mp4", "blue", 1500)
        e = self.emitir(rojo, segunda=azul)
        self.assertEqual(self.pixeles((.85, .15), (.15, .15), (.5, .5), (.85, .85)), "brrr")
        self.assertEqual(self.tonos(), (True, False))
        self.assertEqual(e.duracion, 60)
        e.recomponer(esquina="ii", tamano=45, sonido="ambos")
        e.lanzar(20, 25)
        self.assertEqual(self.pixeles((.85, .15), (.15, .85), (.35, .6)), "rbb")
        self.assertEqual(self.tonos(), (True, True))
        e.recomponer(disposicion="mitades", sonido="2")
        e.lanzar(0, 25)
        self.assertEqual(self.pixeles((.25, .5), (.75, .5), (.25, .05)), "rbn")
        self.assertEqual(self.tonos(), (False, True))
        e.recomponer(disposicion="lateral", invertida=True)
        e.calidad = 720
        e.lanzar(0, 25)
        self.assertEqual(self.pixeles((.3, .5), (.85, .5)), "br")
        self.assertIn("720", " ".join(self.falsa.visto[-1]))

    def test_llenar_la_tele(self):
        alto = self.color("alto.mp4", "red", 300, tam="640x400")  # 16:10, como muchos portátiles
        e = self.emitir(alto, segunda=self.color("azul.mp4", "blue", 1500))
        for modo, borde in (("", "n"), ("recortar", "r"), ("estirar", "r")):
            e.recomponer(ajuste=modo)
            e.lanzar(0, 25)
            self.assertEqual(self.pixeles((.02, .5), (.5, .5), (.85, .15)), borde + "rb", modo)
        c = captura.Captura.__new__(captura.Captura)
        c.tamano = (2560, 1600)
        self.assertEqual([c.medidas(1920, 1080, m) for m in escena.AJUSTES], [(1728, 1080), (1920, 1200), (1920, 1080)])

    def test_segunda_imagen_mas_corta(self):
        self.falsa.descarga = 3_000_000
        self.addCleanup(setattr, self.falsa, "descarga", 700_000)
        self.emitir(self.color("rojo6.mp4", "red", 300, 6), segunda=self.color("azul3.mp4", "blue", 1500, 3))
        self.assertEqual(self.pixeles((.85, .15), t=1) + self.pixeles((.85, .15), t=5), "br")

    def test_segunda_solo_sonido_y_principal_sin_imagen(self):
        a = os.path.join(self.d, "musica.m4a")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=1500:d=60", a], check=True)
        rojo = self.color("rojo.mp4", "red", 300)
        self.emitir(rojo, segunda=a, sonido="2")
        self.assertEqual((self.pixeles((.85, .15)), self.tonos()), ("r", (False, True)))
        with self.assertRaises(listas.Fallo):
            self.emitir(a, segunda=rojo)

    def test_la_segunda_no_recibe_las_cabeceras(self):
        self.cab.clear()
        self.emitir(self.color("rojo.mp4", "red", 300), segunda=self.base + "manifest.mpd", referer="http://secreto/",
                    agente="Mio")
        self.assertTrue(self.cab)
        self.assertNotIn("http://secreto/", [c[0] for c in self.cab])

    @unittest.skipUnless(os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"), "necesita X11 (tests/ventana.sh)")
    def test_pantalla_x11(self):
        with unittest.mock.patch.object(captura.Captura, "_hay_sonido", return_value=False):
            e = self.emitir(listas.PANTALLA)
            self.assertEqual(e.duracion, 0)
            e = self.emitir(listas.PANTALLA, segunda=self.color("azul.mp4", "blue", 1500))
            self.assertEqual(self.pixeles((.85, .15), (.3, .5), t=.2), "bn")
            self.assertEqual(self.tonos(), (False, True))
            crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-map", "0:v", "-c", "copy", "-f", "h264", "-"],
                                   input=self.falsa.datos, capture_output=True).stdout
            tipos = [crudo[i + 3] & 31 for i in range(len(crudo) - 3) if crudo[i:i + 3] == b"\0\0\1"]
            self.assertAlmostEqual(tipos.count(1) + tipos.count(5), tipos.count(9), delta=1)  # un trozo por imagen
            e.pausar()
            e.seguir()
            self.assertEqual(self.falsa.estado, "PLAYING")
            with self.assertRaises(listas.Fallo):
                self.emitir(listas.PANTALLA, segunda=listas.PANTALLA)

    @unittest.skipUnless(os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"), "necesita X11 (tests/ventana.sh)")
    def test_la_pantalla_sigue_al_acabar_el_video(self):
        self.falsa.descarga = 7_500_000  # 6 s a 10 Mb/s
        self.addCleanup(setattr, self.falsa, "descarga", 700_000)
        with unittest.mock.patch.object(captura.Captura, "_hay_sonido", return_value=False):
            azul, t = self.color("azul2.mp4", "blue", 1500, 2), time.monotonic()
            self.emitir(listas.PANTALLA, segunda=azul)
        self.assertLess(time.monotonic() - t, 11)
        self.assertEqual(self.pixeles((.85, .15), t=1) + self.pixeles((.85, .15), t=4), "bn")

    @unittest.skipUnless(os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"), "necesita X11 (tests/ventana.sh)")
    def test_reserva_solo_en_lg(self):
        for marca, lleva in (("LG Electronics", True), ("Samsung Electronics", False)):
            with unittest.mock.patch.object(captura.Captura, "_hay_sonido", return_value=False), \
                    unittest.mock.patch.object(motor, "RESERVA", 3), \
                    unittest.mock.patch.dict(self.tele, fabricante=marca):
                e = motor.Emision(self.tele, {"nombre": "x", "url": listas.PANTALLA})
                self.addCleanup(e.cerrar)
                t, trozos = time.monotonic(), []
                e._servir(unittest.mock.Mock(write=lambda b: (trozos.append(b), e._matar())))
                self.assertEqual(time.monotonic() - t >= 3, lleva, marca)
                self.assertEqual(len(trozos[0]) > 2_000_000, lleva, marca)  # 3 s a 10 Mb/s, de golpe

    def test_pantalla_sin_permiso(self):
        with unittest.mock.patch.object(captura.Captura, "_pedir", side_effect=listas.Fallo("no")), \
                unittest.mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "x"}):
            with self.assertRaises(listas.Fallo):
                motor.Emision(self.tele, {"nombre": "x", "url": listas.PANTALLA})

    def poner_yt(self, cuerpo):
        """Un yt-dlp de mentira: las pruebas no dependen de internet."""
        b = tempfile.mkdtemp()
        with open(os.path.join(b, "yt-dlp"), "w") as f:
            f.write("#!/usr/bin/python3\nimport json, sys\n" + cuerpo)
        os.chmod(f.name, 0o755)
        antes = os.environ["PATH"]
        os.environ["PATH"] = b + os.pathsep + antes
        self.addCleanup(os.environ.__setitem__, "PATH", antes)
        return b

    def test_youtube_une_video_y_audio(self):
        for n, m in (("v.mp4", "0:v:0"), ("a.m4a", "0:a:0")):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(self.d, "manifest.mpd"), "-map", m,
                            "-c", "copy", "-movflags", "+faststart", os.path.join(self.d, n)], check=True)
        self.poner_yt("alto = [a for a in sys.argv if 'res:' in a][0].split('res:')[1].split(',')[0]\n"
                      "f = [{'url': '%s' + n, 'http_headers': {'User-Agent': 'YT', 'Referer': 'http://yt/' + alto}}"
                      " for n in ('v.mp4', 'a.m4a')]\n"
                      "print(json.dumps({'title': 'Un título', 'duration': 300, 'requested_formats': f}))" % self.base)
        e = self.emitir("https://www.youtube.com/watch?v=x")
        self.assertEqual((e.titulo, e.duracion), ("Un título", 300))
        self.assertEqual(self.falsa.visto[-1][0], "aac")
        self.assertTrue(self.falsa.visto[-1][1].startswith("h264"))
        self.assertNotIn("libx264", e.comando())
        self.assertIn(("http://yt/1080", "YT"), self.cab)
        e.inicio = 100
        self.assertEqual(e.comando().count("-ss"), 2)  # el salto va en las dos entradas
        e.calidad = 480
        e.lanzar(0, 25)
        self.assertIn(("http://yt/480", "YT"), self.cab)

    def test_youtube_espera_a_que_se_active(self):
        self.poner_yt("import time\nf = [{'url': 'http://a/' + n, 'available_at': time.time() + s}"
                      " for n, s in (('v', 2), ('a', -5))]\n"
                      "print(json.dumps({'title': 'x', 'requested_formats': f}))")
        t = time.monotonic()
        self.assertEqual(len(web.resolver("https://youtu.be/x")["entradas"]), 2)
        self.assertTrue(2 <= time.monotonic() - t < 6)

    def test_youtube_errores(self):
        self.poner_yt("print('ERROR: [youtube] x: Video unavailable', file=sys.stderr); sys.exit(1)")
        with self.assertRaisesRegex(listas.Fallo, r"\(Video unavailable\)"):
            web.resolver("https://youtu.be/x")
        with unittest.mock.patch("shutil.which", return_value=None):
            with self.assertRaisesRegex(listas.Fallo, "pipx"):
                web.resolver("https://youtu.be/x")

    def test_que_webs_usan_ytdlp(self):
        self.assertTrue(web.es_sitio("https://m.youtube.com/watch?v=1") and web.es_sitio("https://youtu.be/1"))
        self.assertFalse(web.es_sitio("https://notyoutube.com/1") or web.es_sitio("https://a.b/youtube.com"))
        self.assertFalse(web.puede_ser_pagina("https://a.b/x.mpd") or web.puede_ser_pagina("rtsp://a/b"))

    def test_insiste_si_la_tele_esta_ocupada(self):
        self.falsa.rechaza = {"SetAVTransportURI": 1, "Play": 2}
        self.emitir(self.base + "manifest.mpd")
        self.assertEqual((self.falsa.estado, self.falsa.rechaza["Play"]), ("PLAYING", 0))

    def test_volumen(self):
        dlna.poner_volumen(self.tele, 33)
        dlna.silenciar(self.tele, True)
        self.assertEqual(dlna.volumen(self.tele), (33, True))

    def test_caducada(self):
        with self.assertRaises(listas.Fallo):
            motor.Emision(self.tele, {"nombre": "x", "url": self.base + "no.mpd"})

    def test_no_quedan_procesos(self):
        e = self.emitir(self.base + "manifest.mpd")
        e.cerrar()
        time.sleep(0.5)
        self.assertFalse(e.procs)
        self.assertEqual(self.falsa.estado, "STOPPED")


if __name__ == "__main__":
    unittest.main()
