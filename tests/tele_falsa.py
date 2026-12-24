"""Tele DLNA simulada: responde a SSDP y SOAP y descarga el vídeo como una de verdad."""
import html
import re
import socket
import subprocess
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from play2tv import dlna

IP = (dlna._interfaces() or ["127.0.0.1"])[0]
AV = "urn:schemas-upnp-org:service:%s:1"


class TeleFalsa:
    def __init__(self, nombre="Demo TV", id_=None, descarga=700_000):
        self.nombre, self.id, self.descarga = nombre, id_ or f"uuid:{uuid.uuid4()}", descarga
        self.estado, self.uri, self.base, self.t = "NO_MEDIA_PRESENT", "", 0.0, 0
        self.vol, self.mudo, self.visto, self.meta = 20, False, [], ""
        self.rechaza = {}  # {"Play": 2}: dice que no a las dos primeras
        tele = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def fuera(self, b):
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                srv = "".join(f"<service><serviceType>{AV % n}</serviceType><controlURL>/{n}</controlURL></service>"
                              for n in ("AVTransport", "RenderingControl"))
                self.fuera(f'<root xmlns="urn:x"><device><friendlyName>{tele.nombre}</friendlyName><UDN>{tele.id}'
                           f"</UDN><serviceList>{srv}</serviceList></device></root>".encode())

            def do_POST(self):
                c = self.rfile.read(int(self.headers["Content-Length"])).decode()
                a = re.search(r"<u:(\w+)", c)[1]
                if tele.rechaza.get(a, 0) > 0:
                    tele.rechaza[a] -= 1
                    b = b"<errorDescription>Transition not available</errorDescription>"
                    self.send_response(500)
                    self.send_header("Content-Length", str(len(b)))
                    self.end_headers()
                    return self.wfile.write(b)
                self.fuera(f"<x>{tele.accion(re.search(r'<u:(\w+)', c)[1], c)}</x>".encode())

        self.http = ThreadingHTTPServer((IP, 0), H)
        self.http.daemon_threads = True
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.loc = f"http://{IP}:{self.http.server_port}/d.xml"
        threading.Thread(target=self._ssdp, daemon=True).start()

    def _ssdp(self):
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        u.bind((dlna.GRUPO[0], 1900))
        u.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                     socket.inet_aton(dlna.GRUPO[0]) + socket.inet_aton(IP))
        o = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        o.bind((IP, 0))
        while True:
            d, a = u.recvfrom(2048)
            if b"MediaRenderer" in d:
                o.sendto(f"HTTP/1.1 200 OK\r\nLOCATION: {self.loc}\r\n\r\n".encode(), a)

    def pos(self):
        return self.base + (time.time() - self.t if self.estado == "PLAYING" else 0)

    def _bajar(self, u):
        try:
            d = urllib.request.urlopen(u, timeout=20).read(self.descarga)
            p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,height", "-of",
                                "csv=p=0", "-"], input=d, capture_output=True, text=False)
            self.datos = d
            self.visto.append(sorted(set(p.stdout.decode().split())))
            if self.uri == u:
                self.estado, self.base, self.t = "PLAYING", 0, time.time()
        except OSError as e:
            self.visto.append(repr(e))

    def accion(self, a, c):
        if a == "SetAVTransportURI":
            self.uri = html.unescape(re.search("<CurrentURI>(.*?)<", c)[1])
            self.meta = html.unescape(re.search("<CurrentURIMetaData>(.*?)<", c)[1])
            self.estado, self.base = "STOPPED", 0
        elif a == "Play":
            if self.estado == "PAUSED_PLAYBACK":
                self.estado, self.t = "PLAYING", time.time()
            else:
                self.estado = "TRANSITIONING"
                if not re.search(r'duration="\d+:\d\d:\d\d"', self.meta):
                    return ""  # como las LG: sin duración se queda cargando para siempre
                threading.Thread(target=self._bajar, args=(self.uri,), daemon=True).start()
        elif a == "Pause":
            self.base, self.estado = self.pos(), "PAUSED_PLAYBACK"
        elif a == "Stop":
            self.estado, self.base = "STOPPED", 0
        elif a == "GetTransportInfo":
            return f"<CurrentTransportState>{self.estado}</CurrentTransportState>"
        elif a == "GetPositionInfo":
            p = int(self.pos())
            return f"<TrackURI>{self.uri}</TrackURI><RelTime>0:{p // 60:02}:{p % 60:02}</RelTime>"
        elif a == "SetVolume":
            self.vol = int(re.search(r"<DesiredVolume>(\d+)", c)[1])
        elif a == "SetMute":
            self.mudo = "<DesiredMute>1" in c
        elif a == "GetVolume":
            return f"<CurrentVolume>{self.vol}</CurrentVolume>"
        elif a == "GetMute":
            return f"<CurrentMute>{int(self.mudo)}</CurrentMute>"
        return ""


def videos(d):
    """Vídeos de prueba: DASH con dos calidades y dos audios, y un WebM que hay que convertir."""
    f = ["ffmpeg", "-v", "error", "-y"]
    subprocess.run(f + ["-f", "lavfi", "-i", "testsrc=s=640x360:r=25:d=300", "-f", "lavfi", "-i", "sine=300:d=300",
                        "-f", "lavfi", "-i", "sine=600:d=300", "-map", "0:v", "-map", "0:v", "-map", "1:a", "-map",
                        "2:a", "-s:v:1", "320x180", "-c:v", "libx264", "-preset", "ultrafast", "-g", "50",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-metadata:s:a:0", "language=spa",
                        "-metadata:s:a:1", "language=eng", "-adaptation_sets", "id=0,streams=v id=1,streams=2 id=2,streams=3",
                        "-f", "dash", "manifest.mpd"], cwd=d, check=True)
    subprocess.run(f + ["-f", "lavfi", "-i", "color=black:s=320x180:r=25:d=40", "-f", "lavfi", "-i", "sine=d=40",
                        "-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-c:a", "libopus",
                        "negro.webm"], cwd=d, check=True)
