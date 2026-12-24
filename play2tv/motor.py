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

from . import dlna, escena, web
from .captura import Captura
from .i18n import T
from .listas import PANTALLA, Fallo, es_local

PUERTOS = range(8770, 8780)  # fijos para poder abrirlos en un cortafuegos
DIRECTO = 10 * 3600
RESERVA = 6  # segundos de pantalla que se guardan antes de entregarlos de golpe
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


def abrir_fuente(senal, calidad=0, pagina=False):
    """Averigua qué hay que enviar. En una página web, primero hay que encontrar el vídeo."""
    url = senal["url"]
    if not pagina and not web.es_sitio(url):
        entradas = _entradas(senal)
        try:
            info = analizar(entradas)
        except Fallo as motivo:
            if not web.puede_ser_pagina(url):
                raise
            try:
                return abrir_fuente(senal, calidad, True)
            except Fallo:
                raise motivo from None
        return {"web": False, "entradas": entradas, "info": info, "titulo": "", "duracion": info["duracion"]}
    for intento in (1, 2):
        r = web.resolver(url, calidad)
        try:
            info = analizar(r["entradas"])
            break
        except Fallo:  # YouTube rechaza a veces un enlace recién dado; el siguiente suele valer
            if intento == 2:
                raise Fallo(T("La web ha rechazado el vídeo. Suele arreglarse actualizando yt-dlp (yt-dlp -U o pipx upgrade yt-dlp)"))
            time.sleep(2)
    return {"web": True, "entradas": r["entradas"], "info": info, "titulo": r["titulo"],
            "duracion": r["duracion"] or info["duracion"]}


class Emision:
    """Una señal enviándose a una tele."""

    def __init__(self, tele, senal, calidad=0):
        self.tele, self.senal, self.calidad = tele, senal, calidad
        self.nombre = senal["nombre"]
        self.audio = senal.get("audio")
        self.titulo, self.web, self.para = "", False, calidad
        self.compuesta = senal["url"] == PANTALLA or bool(senal.get("segunda"))
        self.captura, self.fuentes = None, []
        try:
            self._abrir()
        except BaseException:
            if self.captura:
                self.captura.cerrar()
            raise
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
        if self.compuesta:
            return self._abrir_escena()
        f = abrir_fuente(self.senal, self.calidad, self.web)
        self.web, self.entradas, self.info, self.duracion = f["web"], f["entradas"], f["info"], f["duracion"]
        self.titulo, self.para = f["titulo"], self.calidad

    def _abrir_escena(self):
        s, sitio = self.senal, escena.huecos(self.senal, self.calidad)
        # la segunda imagen es otra señal: no hereda las cabeceras de la primera
        partes = [s] + ([{"url": s["segunda"]}] if s.get("segunda") else [])
        urls = [p["url"] for p in partes]
        if len(partes) > 1 and s.get("invertida"):
            partes.reverse()
        if urls.count(PANTALLA) > 1:
            raise Fallo(T("La pantalla solo puede salir una vez; elige otra segunda imagen"))
        if PANTALLA in urls and not self.captura:
            self.captura = Captura()

        def una(i):
            if partes[i]["url"] == PANTALLA:
                return {"pantalla": True, "web": False, "titulo": "", "duracion": 0}
            f = abrir_fuente(partes[i], escena.lineas(sitio[i]))
            return {**f, "pantalla": False}
        with ThreadPoolExecutor(2) as ex:
            self.fuentes = list(ex.map(una, range(len(partes))))
        principal = self.fuentes[0]
        if not principal["pantalla"] and not principal["info"]["video"]:
            raise Fallo(T("La imagen principal no tiene vídeo"))
        self.web = any(f["web"] for f in self.fuentes)
        self.info = {"video": [], "audio": [], "grupos": [], "duracion": principal["duracion"]}
        self.titulo, self.duracion, self.para = principal["titulo"], principal["duracion"], self.calidad

    def _comando_escena(self):
        sitio, partes = escena.huecos(self.senal, self.calidad), []
        for f, h in zip(self.fuentes, sitio):
            if f["pantalla"]:
                partes.append({**f, "video": (0, 0), "audio": (1, 0) if self.captura.sonido else None})
                continue
            v, a = elegir(f["info"], escena.lineas(h))
            pista = [divmod(x["index"], 1000) if x else None for x in (v, a)]
            partes.append({**f, "opciones": [_opciones(e) for e in f["entradas"]], "video": pista[0],
                           "audio": pista[1]})
        subs = None if self.senal.get("invertida") else self.subs
        return escena.comando(self.senal, partes, self.calidad, self.inicio, subs, self.captura)

    def recomponer(self, **cambios):
        """Cambia la disposición o el sonido. Surte efecto en el siguiente lanzar()."""
        if self.compuesta:
            self.senal.update(cambios)
            if self.web or "invertida" in cambios:
                self.para = None  # hay que volver a abrir: otro orden u otra calidad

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
        if self.compuesta:
            return self._comando_escena()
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
        pantalla = None
        with self.cerrojo:
            if self.cerrada:
                return
            if self.captura:
                i = next(i for i, f in enumerate(self.fuentes) if f["pantalla"])
                try:
                    pantalla = self.captura.lanzar(*escena.huecos(self.senal, self.calidad)[i][2:],
                                                   escena.ajuste(self.senal, i))
                except Fallo:
                    return
            p = subprocess.Popen(self.comando(), stdin=pantalla.stdout if pantalla else subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            suyos = {x for x in (p, pantalla) if x}
            self.procs |= suyos
        if pantalla:  # si se deja de compartir, se acaba la señal aunque el sonido siga
            threading.Thread(target=lambda: (pantalla.wait(), p.kill()), daemon=True).start()
        try:
            # En directo no se puede ir por delante: sin reserva, las LG se paran al primer bache a rellenar su búfer.
            # A las demás no, que las Samsung hacen varias peticiones de tanteo y esperarían en cada una.
            lg = self.tele.get("fabricante", "").upper().startswith("LG")
            guardado, fin = bytearray(), time.monotonic() + RESERVA if self.captura and lg else 0
            while b := p.stdout.read1(65536):
                if time.monotonic() < fin:
                    guardado += b
                    continue
                if guardado:
                    b, guardado = bytes(guardado) + b, b""
                salida.write(b)
            if guardado:
                salida.write(guardado)
        except OSError:
            pass
        finally:
            for x in suyos:
                x.kill()
                x.wait()
                x.stdout.close()
            with self.cerrojo:
                self.procs -= suyos

    def _matar(self):
        with self.cerrojo:
            for p in self.procs:
                p.kill()

    def lanzar(self, desde=0, espera=45):
        if self.para is None or (self.web and self.para != self.calidad):
            self._abrir()  # en una web, cada calidad es un enlace distinto
            desde = min(desde, max(0, self.duracion - 5))
        self.inicio = int(desde)
        self.peticiones = 0
        self._nueva_ruta()
        self._matar()
        # Hay LG que no arrancan si no se les dice cuánto dura: en directo se anuncia un tiempo de sobra.
        dur = hms(self.duracion - self.inicio if self.duracion else DIRECTO)
        meta = ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" '
                'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
                '<item id="1" parentID="0" restricted="1">'
                f'<dc:title>{html.escape(self.nombre)}</dc:title>'
                '<upnp:class>object.item.videoItem</upnp:class>'
                f'<res protocolInfo="http-get:*:video/mpeg:{RASGOS}" duration="{dur}">{self.enlace}</res>'
                '</item></DIDL-Lite>')
        poner = (f"<CurrentURI>{self.enlace}</CurrentURI>"
                 f"<CurrentURIMetaData>{html.escape(meta)}</CurrentURIMetaData>")
        try:
            try:
                dlna.orden(self.tele, "SetAVTransportURI", poner, 15)
            except dlna.Rechazo:  # algunas no lo admiten mientras cargan otra cosa
                self._parar_tele()
                dlna.orden(self.tele, "SetAVTransportURI", poner, 15)
        except OSError:
            raise Fallo(T("La tele no responde. ¿Está encendida?"))
        fin, dado, rechazo = time.monotonic() + espera, False, None
        while time.monotonic() < fin:
            if not dado:
                try:
                    dlna.orden(self.tele, "Play", "<Speed>1</Speed>", 10)
                    dado, rechazo = True, None
                except dlna.Rechazo as e:  # aún está preparando el enlace: se insiste unos segundos
                    rechazo = rechazo or (e, time.monotonic() + 15)
                except OSError:
                    dado = True  # algunas LG no contestan hasta que arrancan; manda el estado
            try:
                if self.estado()["estado"] == "PLAYING":
                    return
            except (OSError, dlna.Rechazo):
                pass
            if rechazo and time.monotonic() > rechazo[1]:
                raise rechazo[0]
            time.sleep(1)
        if not self.peticiones:
            raise Fallo(T("La tele no llega a este PC. Revisa el cortafuegos (puertos 8770-8779)"))
        raise Fallo(T("La tele ha aceptado el vídeo, pero no empieza"))

    def _parar_tele(self):
        try:
            dlna.orden(self.tele, "Stop")
        except (OSError, dlna.Rechazo):
            pass
        time.sleep(1)

    def estado(self):
        e = dlna.campo(dlna.orden(self.tele, "GetTransportInfo"), "CurrentTransportState")
        x = dlna.orden(self.tele, "GetPositionInfo")
        uri = dlna.campo(x, "TrackURI")
        return {"estado": e, "pos": self.inicio + _segundos(dlna.campo(x, "RelTime")),
                "nuestra": not uri or uri == self.enlace}

    def pausar(self):
        dlna.orden(self.tele, "Pause")

    def seguir(self):
        if self.captura:  # la pantalla es en directo: se vuelve al ahora, no a donde se pausó
            return self.lanzar(self.estado()["pos"] if self.duracion else 0)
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
        if self.captura:
            self.captura.cerrar()
        self.servidor.shutdown()
        self.servidor.server_close()
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)
