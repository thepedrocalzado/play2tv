"""Analiza la señal, la convierte al vuelo con ffmpeg y la sirve a una sola tele."""
import html
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import dlna, web
from .i18n import T
from .listas import Fallo, es_local

PUERTOS = range(8770, 8780)  # fijos para poder abrirlos en un cortafuegos
RASGOS = "DLNA.ORG_OP=00;DLNA.ORG_CI=1;DLNA.ORG_FLAGS=01700000000000000000000000000000"


def hms(s):
    s = int(max(0, s))
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"


def _segundos(t):
    m = re.match(r"(\d+):(\d+):(\d+)", t)
    return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) if m else 0


def _entradas(senal):
    """Ficheros o enlaces que abrirá ffmpeg, con sus cabeceras."""
    cab = {"User-Agent": senal.get("agente"), "Referer": senal.get("referer")}
    return [{"url": senal["url"], "cabeceras": {k: v for k, v in cab.items() if v}}]


def _opciones(entrada):
    url, op = entrada["url"], []
    if es_local(url):
        return ["-i", "file:" + url]
    if url.lower().startswith("http"):
        def limpio(t):
            return re.sub(r"[\r\n]+", " ", str(t))
        cab = dict(entrada["cabeceras"])
        if "User-Agent" in cab:
            op += ["-user_agent", limpio(cab.pop("User-Agent"))]
        if cab:
            op += ["-headers", "".join(f"{limpio(k)}: {limpio(v)}\r\n" for k, v in cab.items())]
    return op + ["-i", url]


def _pista(n, x):
    """Las pistas de la entrada n se numeran desde n*1000 para no confundirlas."""
    return {**x, "index": n * 1000 + x["index"]}


def analizar(entradas):
    if len(entradas) == 1:
        return _analizar(entradas[0], 0)
    with ThreadPoolExecutor(len(entradas)) as ex:
        partes = list(ex.map(_analizar, entradas, range(len(entradas))))
    return {"duracion": max(p["duracion"] for p in partes),
            **{k: [x for p in partes for x in p[k]] for k in ("video", "audio", "grupos")}}


def _analizar(entrada, n):
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-show_programs", "-show_streams", "-show_format",
                            "-of", "json", *_opciones(entrada)], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, errors="replace", timeout=40)
    except subprocess.TimeoutExpired:
        raise Fallo(T("La señal no responde"))
    except FileNotFoundError:
        raise Fallo(T("Falta ffmpeg. Instálalo con: sudo apt install ffmpeg"))
    datos = json.loads(p.stdout or "{}")
    pistas = [_pista(n, x) for x in datos.get("streams") or []
              if not x.get("disposition", {}).get("attached_pic")]
    video = [x for x in pistas if x.get("codec_type") == "video"]
    audio = [x for x in pistas if x.get("codec_type") == "audio"]
    if not video and not audio:
        if re.search(r"\b(40[134]|410)\b", p.stderr):
            raise Fallo(T("La señal ha caducado, no existe o no permite el acceso"))
        raise Fallo(T("No se puede abrir la señal"))
    try:
        dur = float(datos.get("format", {}).get("duration") or 0)
    except ValueError:
        dur = 0
    grupos = [{n * 1000 + s["index"] for s in g.get("streams", ())} for g in datos.get("programs") or ()]
    return {"duracion": dur, "video": video, "audio": audio, "grupos": grupos}


def elegir(info, calidad=0, audio=None):
    """Mejor vídeo que no pase de `calidad` líneas y el audio pedido (o el de su mismo grupo)."""
    v = None
    if info["video"]:
        alto = lambda x: x.get("height") or 0
        orden = lambda x: (alto(x), int(x.get("bit_rate") or 0))
        caben = [x for x in info["video"] if not calidad or alto(x) <= calidad]
        v = max(caben, key=orden) if caben else min(info["video"], key=orden)
    a = next((x for x in info["audio"] if x["index"] == audio), None)
    if not a and info["audio"]:
        mismo = [x for x in info["audio"] if v and any({x["index"], v["index"]} <= g for g in info["grupos"])]
        cand = mismo or info["audio"]
        a = next((x for x in cand if x.get("disposition", {}).get("default")), cand[0])
    return v, a


def codecs(v, a, calidad=0, subtitulos=False):
    """Copia lo que las teles entienden dentro de MPEG-TS y convierte solo el resto."""
    op = []
    if v:
        sirve = v.get("codec_name") in ("hevc", "mpeg2video") or (
            v.get("codec_name") == "h264" and v.get("pix_fmt") in ("yuv420p", "yuvj420p", None))
        grande = calidad and (v.get("height") or 0) > calidad
        if sirve and not grande and not subtitulos:
            op += ["-c:v", "copy"]
        else:
            op += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-g", "50"]
    if a:
        op += ["-c:a", "copy"] if a.get("codec_name") in ("aac", "mp3", "mp2", "ac3", "eac3") \
            else ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]
    return op


class Emision:
    """Una señal enviándose a una tele."""

    def __init__(self, tele, senal, calidad=0):
        self.tele, self.senal, self.calidad = tele, senal, calidad
        self.nombre = senal["nombre"]
        self.audio = senal.get("audio")
        self.titulo, self.web, self.para = "", False, calidad
        self._abrir()
        self.inicio = self.peticiones = 0
        self.procs, self.cerrojo, self.cerrada = set(), threading.Lock(), False
        self.tmp = self.subs = self.servidor = None
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((tele["ip"], 9))
            self.mi_ip = s.getsockname()[0]
        if senal.get("subs"):
            self._preparar_subs(senal["subs"])
        self._nueva_ruta()
        emision = self

        class Puente(BaseHTTPRequestHandler):
            timeout = 3600

            def log_message(self, *a):
                pass

            def cabecera(self):
                if self.client_address[0] != tele["ip"] or \
                        not secrets.compare_digest(self.path.encode(), emision.ruta.encode()):
                    self.send_error(404)
                    return False
                emision.peticiones += 1
                self.send_response(200)
                for k, v in (("Content-Type", "video/mpeg"), ("Accept-Ranges", "none"),
                             ("Connection", "close"), ("transferMode.dlna.org", "Streaming"),
                             ("contentFeatures.dlna.org", RASGOS)):
                    self.send_header(k, v)
                self.end_headers()
                return True

            def do_HEAD(self):
                self.cabecera()

            def do_GET(self):
                if self.cabecera():
                    emision._servir(self.wfile)

        for puerto in (*PUERTOS, 0):
            try:
                self.servidor = ThreadingHTTPServer((self.mi_ip, puerto), Puente)
                break
            except OSError:
                continue
        if not self.servidor:
            raise Fallo(T("No puedo abrir un puerto para enviar el vídeo"))
        self.servidor.daemon_threads = True
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def _abrir(self):
        """Averigua qué hay que enviar. En una página web, primero hay que encontrar el vídeo."""
        url = self.senal["url"]
        self.web = self.web or web.es_sitio(url)
        if not self.web:
            self.entradas = _entradas(self.senal)
            try:
                self.info = analizar(self.entradas)
            except Fallo as motivo:
                if not web.puede_ser_pagina(url):
                    raise
                self.web = True
                try:
                    return self._abrir()
                except Fallo:
                    raise motivo from None
            self.duracion = self.info["duracion"]
            return
        r = web.resolver(url, self.calidad)
        info = analizar(r["entradas"])
        self.entradas, self.info, self.titulo, self.para = r["entradas"], info, r["titulo"], self.calidad
        self.duracion = r["duracion"] or info["duracion"]

    def _preparar_subs(self, ruta):
        try:
            with open(ruta, "rb") as f:
                crudo = f.read(20_000_000)
        except OSError:
            raise Fallo(T("No puedo leer los subtítulos"))
        for cod in ("utf-8-sig", "utf-16" if crudo[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1252", "latin-1"):
            try:
                texto = crudo.decode(cod)
                break
            except UnicodeDecodeError:
                continue
        ext = os.path.splitext(ruta)[1].lower()
        self.tmp = tempfile.mkdtemp(prefix="play2tv-")
        # nombre fijo: así no hay que escapar nada en el filtro de ffmpeg
        self.subs = os.path.join(self.tmp, "subs" + (ext if ext in (".srt", ".ass", ".ssa", ".vtt") else ".srt"))
        with open(self.subs, "w", encoding="utf-8") as f:
            f.write(texto)

    def _nueva_ruta(self):
        self.ruta = f"/{secrets.token_urlsafe(18)}.ts"

    @property
    def enlace(self):
        return f"http://{self.mi_ip}:{self.servidor.server_port}{self.ruta}"

    def comando(self):
        v, a = elegir(self.info, self.calidad, self.audio)
        subs = self.subs if v else None
        cmd = ["ffmpeg", "-nostdin", "-v", "error"]
        for e in self.entradas:
            if self.inicio:
                cmd += ["-ss", str(self.inicio)]
            cmd += _opciones(e)
        for x in (v, a):
            if x:
                cmd += ["-map", "{}:{}".format(*divmod(x["index"], 1000))]
        filtros = []
        if v and self.calidad and (v.get("height") or 0) > self.calidad:
            filtros.append(f"scale=-2:{self.calidad}")
        if subs:
            # el filtro cuenta desde el principio de la película, no desde el salto
            filtros += [f"setpts=PTS+{self.inicio}/TB", f"subtitles=filename={subs}",
                        f"setpts=PTS-{self.inicio}/TB"]
        if filtros:
            cmd += ["-vf", ",".join(filtros)]
        return cmd + codecs(v, a, self.calidad, bool(subs)) + ["-f", "mpegts", "-"]

    def _servir(self, salida):
        with self.cerrojo:
            if self.cerrada:
                return
            p = subprocess.Popen(self.comando(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL)
            self.procs.add(p)
        try:
            while b := p.stdout.read1(65536):
                salida.write(b)
        except OSError:
            pass
        finally:
            p.kill()
            p.wait()
            p.stdout.close()
            with self.cerrojo:
                self.procs.discard(p)

    def _matar(self):
        with self.cerrojo:
            for p in self.procs:
                p.kill()

    def lanzar(self, desde=0, espera=45):
        if self.web and self.para != self.calidad:
            self._abrir()  # en una web, cada calidad es un enlace distinto
        self.inicio = int(desde)
        self.peticiones = 0
        self._nueva_ruta()
        self._matar()
        dur = f' duration="{hms(self.duracion - self.inicio)}"' if self.duracion else ""
        meta = ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" '
                'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
                '<item id="1" parentID="0" restricted="1">'
                f'<dc:title>{html.escape(self.nombre)}</dc:title>'
                '<upnp:class>object.item.videoItem</upnp:class>'
                f'<res protocolInfo="http-get:*:video/mpeg:{RASGOS}"{dur}>{self.enlace}</res>'
                '</item></DIDL-Lite>')
        try:
            dlna.orden(self.tele, "SetAVTransportURI", f"<CurrentURI>{self.enlace}</CurrentURI>"
                       f"<CurrentURIMetaData>{html.escape(meta)}</CurrentURIMetaData>", 15)
        except OSError:
            raise Fallo(T("La tele no responde. ¿Está encendida?"))
        try:
            dlna.orden(self.tele, "Play", "<Speed>1</Speed>", 10)
        except OSError:
            pass  # algunas LG no contestan hasta que arrancan; manda el estado
        fin = time.monotonic() + espera
        while time.monotonic() < fin:
            try:
                if self.estado()["estado"] == "PLAYING":
                    return
            except OSError:
                pass
            time.sleep(1)
        if not self.peticiones:
            raise Fallo(T("La tele no llega a este PC. Revisa el cortafuegos (puertos 8770-8779)"))
        raise Fallo(T("La tele ha aceptado el vídeo, pero no empieza"))

    def estado(self):
        e = dlna.campo(dlna.orden(self.tele, "GetTransportInfo"), "CurrentTransportState")
        x = dlna.orden(self.tele, "GetPositionInfo")
        uri = dlna.campo(x, "TrackURI")
        return {"estado": e, "pos": self.inicio + _segundos(dlna.campo(x, "RelTime")),
                "nuestra": not uri or uri == self.enlace}

    def pausar(self):
        dlna.orden(self.tele, "Pause")

    def seguir(self):
        dlna.orden(self.tele, "Play", "<Speed>1</Speed>", 15)

    def cerrar(self, parar_tele=True):
        try:
            if parar_tele and self.estado()["nuestra"]:
                dlna.orden(self.tele, "Stop")
        except (OSError, Fallo):
            pass
        with self.cerrojo:
            self.cerrada = True
        self._matar()
        self.servidor.shutdown()
        self.servidor.server_close()
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)
