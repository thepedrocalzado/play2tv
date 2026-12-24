"""Configuración, direcciones y listas M3U."""
import json
import os
import re
import urllib.parse

from .i18n import T

BASE = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
CONFIG = os.path.join(BASE, "play2tv", "config.json")
PANTALLA = "pantalla:"  # la pantalla de este PC, como si fuera un enlace más
ESQUEMAS = ("http", "https", "rtsp", "rtmp", "rtmps", "udp", "rtp", "srt")


class Fallo(Exception):
    """Error que se puede enseñar tal cual a la persona."""


def cargar():
    datos = {}
    try:
        with open(CONFIG, encoding="utf-8") as f:
            datos = json.load(f)
    except FileNotFoundError:
        pass
    except ValueError:
        os.replace(CONFIG, CONFIG + ".rota")  # no se pierde: queda al lado
    base = {"senales": [], "tele": None, "ips": [], "siguiente": False, "calidad": 0}
    return {**base, **datos}


def guardar(datos):
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    tmp = CONFIG + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG)


def es_local(url):
    return url.startswith("/")


def limpiar_url(texto):
    """Acepta enlaces, ficheros y enlaces envueltos por extensiones (…/player.html#URL)."""
    t = texto.strip()
    if t.lower() in (PANTALLA, "pantalla", "mi pantalla", "screen", "my screen"):
        return PANTALLA
    if "-extension://" in t.split("#")[0] and "#" in t:
        t = t.split("#", 1)[1]
        if "://" not in t:
            t = urllib.parse.unquote(t)
    if t.startswith("file://"):
        t = urllib.parse.unquote(urllib.parse.urlsplit(t).path)
    if t.startswith("~/"):
        t = os.path.expanduser(t)
    if es_local(t):
        if not os.path.isfile(t):
            raise Fallo(T("Ese fichero no existe"))
        return t
    try:
        p = urllib.parse.urlsplit(t)
        bien = p.scheme.lower() in ESQUEMAS and p.netloc
    except ValueError:
        bien = False
    if not bien or re.search(r"[\s\x00-\x1f]", t):
        raise Fallo(T("Esa dirección no parece un vídeo"))
    return t


def nombre_de(url):
    if url == PANTALLA:
        return T("Mi pantalla")
    if es_local(url):
        return os.path.splitext(os.path.basename(url))[0]
    return urllib.parse.urlsplit(url).netloc.split("@")[-1]


def leer_m3u(ruta):
    with open(ruta, "rb") as f:
        crudo = f.read(50_000_000)
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("latin-1")
    if "#EXT-X-" in texto:
        raise Fallo(T("Ese fichero es un vídeo HLS, no una lista de señales"))
    salida, nombre, extra = [], "", {}
    for linea in texto.splitlines():
        linea = linea.strip()
        if linea.startswith("#EXTINF"):
            # la coma que separa el nombre es la primera fuera de comillas
            nombre = re.sub(r'"[^"]*"', "", linea).partition(",")[2].strip()
        elif m := re.match(r"#EXTVLCOPT:http-(referrer|user-agent)=(.+)", linea, re.I):
            extra["referer" if m[1].lower() == "referrer" else "agente"] = m[2].strip()
        elif linea and not linea.startswith("#"):
            if "://" not in linea and not es_local(linea):
                linea = os.path.join(os.path.dirname(os.path.abspath(ruta)), linea)
            try:
                url = limpiar_url(linea)
                salida.append({"nombre": nombre or nombre_de(url), "url": url, **extra})
            except Fallo:
                pass
            nombre, extra = "", {}
    if not salida:
        raise Fallo(T("No hay señales en esa lista"))
    return salida


def escribir_m3u(ruta, senales):
    plano = lambda t: re.sub(r"[\r\n]+", " ", t)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for s in senales:
            if s["url"] == PANTALLA:
                continue  # en otro reproductor no significa nada
            f.write(f"#EXTINF:-1,{plano(s['nombre'])}\n")
            for clave, op in (("referer", "referrer"), ("agente", "user-agent")):
                if s.get(clave):
                    f.write(f"#EXTVLCOPT:http-{op}={plano(s[clave])}\n")
            f.write(s["url"] + "\n")
