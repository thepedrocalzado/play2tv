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
from play2tv import dlna, listas, motor, web  # noqa: E402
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
