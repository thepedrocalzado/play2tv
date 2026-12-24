"""Páginas de vídeo (YouTube y otras): yt-dlp busca dentro el vídeo de verdad."""
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse

from .i18n import T
from .listas import Fallo

SITIOS = ("youtube.com", "youtu.be", "youtube-nocookie.com")
ESPERA = 30  # lo máximo que se aguarda a que una web active el enlace, en segundos
DIRECTOS = (".mpd", ".m3u8", ".mp4", ".mkv", ".webm", ".ts", ".mov", ".avi", ".m4v", ".mp3", ".m4a")


def _entorno():
    # Una app abierta desde el menú no siempre hereda estas carpetas; yt-dlp usa deno con YouTube.
    casa = os.path.expanduser("~")
    extra = [os.path.join(casa, d) for d in (".local/bin", ".deno/bin")]
    return {**os.environ, "PATH": os.pathsep.join([os.environ.get("PATH", "/usr/bin:/bin"), *extra])}


def es_sitio(url):
    """¿Es una web que siempre necesita yt-dlp?"""
    h = (urllib.parse.urlsplit(url).hostname or "").lower()
    return any(h == s or h.endswith("." + s) for s in SITIOS)


def puede_ser_pagina(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme.lower() in ("http", "https") and not p.path.lower().endswith(DIRECTOS)


def resolver(url, calidad=0):
    """{"titulo", "duracion", "entradas": [{"url", "cabeceras"}]} con el vídeo que hay en la página."""
    entorno = _entorno()
    prog = shutil.which("yt-dlp", path=entorno["PATH"])
    if not prog:
        raise Fallo(T("Para YouTube y otras webs hace falta yt-dlp. Instálalo con: pipx install yt-dlp"))
    cmd = [prog, "--ignore-config", "--no-warnings", "--no-playlist", "--playlist-items", "1", "-J",
           "-S", f"vcodec:h264,res:{calidad or 1080},acodec:aac", "--", url]
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           errors="replace", timeout=60, env=entorno)
        d = json.loads(p.stdout or "null")
    except subprocess.TimeoutExpired:
        raise Fallo(T("La señal no responde"))
    except ValueError:
        d = None
    if d and "entries" in d:
        d = next((x for x in d["entries"] if x), None)
    if not d:
        m = re.search(r"ERROR: (?:\[[^\]]*\] )?(?:[\w-]+: )?(.+)", p.stderr)
        raise Fallo(T("yt-dlp no ha podido abrir la página; prueba a actualizarlo")
                    + (f" ({m[1][:120]})" if m else ""))
    formatos = d.get("requested_formats") or [d]
    entradas = [{"url": f["url"], "cabeceras": f.get("http_headers") or {}}
                for f in formatos
                if str(f.get("url", "")).startswith(("http://", "https://"))]
    if not entradas:
        raise Fallo(T("No se puede abrir la señal"))
    # YouTube da el enlace unos segundos antes de activarlo; hasta entonces contesta 403.
    falta = max(float(f.get("available_at") or 0) for f in formatos) - time.time()
    if falta > 0:
        time.sleep(min(falta + .5, ESPERA))
    return {"titulo": d.get("title") or "", "duracion": float(d.get("duration") or 0), "entradas": entradas}
