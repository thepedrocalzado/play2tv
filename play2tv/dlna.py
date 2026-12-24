"""Búsqueda (SSDP) y control (UPnP AV) de teles."""
import html
import json
import re
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from .i18n import T
from .listas import Fallo

GRUPO = ("239.255.255.250", 1900)
BUSCADOS = ("urn:schemas-upnp-org:device:MediaRenderer:1",
            "urn:lge-com:service:webos-second-screen:1")  # esta da el modelo en las LG


class Rechazo(Fallo):
    """La tele contesta, pero dice que no a una orden."""


def _interfaces():
    """IPv4 de cada interfaz con multidifusión, sin las de contenedores."""
    try:
        r = subprocess.run(["ip", "-j", "-4", "addr", "show", "up"], capture_output=True, timeout=3)
        return [a["local"] for i in json.loads(r.stdout)
                if "MULTICAST" in i.get("flags", ())
                and not re.match(r"docker|br-|veth|virbr|lxc|lxd", i["ifname"])
                for a in i["addr_info"]]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return []


def _describir(ip, loc):
    try:
        # Solo se confía en descripciones servidas por el propio equipo que responde.
        if urllib.parse.urlsplit(loc).hostname != ip or not loc.startswith("http://"):
            return None
        with urllib.request.urlopen(loc, timeout=4) as r:
            raiz = ET.fromstring(r.read(500_000))
    except (OSError, ET.ParseError, ValueError):
        return None
    for e in raiz.iter():
        e.tag = e.tag.split("}")[-1]
    servicios = {}
    for s in raiz.iter("service"):
        tipo = (s.findtext("serviceType") or "").strip()
        url = urllib.parse.urljoin(loc, (s.findtext("controlURL") or "").strip())
        for n in ("AVTransport", "RenderingControl"):
            if f":{n}:" in tipo and urllib.parse.urlsplit(url).hostname == ip:
                servicios[n] = (tipo, url)
    dev = raiz.find("device")

    def campo(k):
        return ((dev.findtext(k) if dev is not None else "") or "").strip()
    return {"ip": ip, "nombre": campo("friendlyName") or ip, "modelo": campo("modelNumber"),
            "fabricante": campo("manufacturer"), "id": campo("UDN") or ip, "servicios": servicios}


def buscar_teles(ips=(), segundos=4):
    """Busca por multidifusión en cada interfaz y, además, pregunta a las IP dadas."""
    sockets, propias = [], _interfaces()
    for origen in propias or [None]:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setblocking(False)
        try:
            if origen:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(origen))
                s.bind((origen, 0))
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        except OSError:
            s.close()
            continue
        sockets.append(s)
    directo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    directo.setblocking(False)
    vistos, enviados = set(), 0
    try:
        for vuelta in range(2):  # UDP se pierde: se pregunta dos veces
            for st in BUSCADOS:
                for s, destino in [(s, GRUPO) for s in sockets] + [(directo, (ip, 1900)) for ip in ips]:
                    m = (f"M-SEARCH * HTTP/1.1\r\nHOST: {destino[0]}:1900\r\nMAN: \"ssdp:discover\"\r\n"
                         f"MX: 2\r\nST: {st}\r\n\r\n")
                    try:
                        s.sendto(m.encode(), destino)
                        enviados += 1
                    except OSError:
                        pass
            fin = time.monotonic() + segundos / 2
            while time.monotonic() < fin:
                for s in sockets + [directo]:
                    try:
                        while True:
                            d, a = s.recvfrom(8192)
                            m = re.search(r"^location:\s*(\S+)", d.decode(errors="replace"), re.I | re.M)
                            if m:
                                vistos.add((a[0], m[1]))
                    except OSError:
                        pass
                time.sleep(0.05)
    finally:
        for s in sockets + [directo]:
            s.close()
    if not enviados:
        raise Fallo(T("No hay conexión de red"))
    with ThreadPoolExecutor(8) as ex:
        desc = [d for d in ex.map(lambda v: _describir(*v), vistos) if d]
    modelos = {d["ip"]: d["modelo"] for d in desc if not d["servicios"] and len(d["modelo"]) > 4}
    teles = {}
    for d in desc:
        if "AVTransport" in d["servicios"]:
            m = modelos.get(d["ip"])
            d["etiqueta"] = f'{d["nombre"]} {m}' if m and m not in d["nombre"] else d["nombre"]
            if d["ip"] in propias:  # un programa de este PC, no una tele (Tian et al., SI#3)
                d["etiqueta"] += " " + T("(este PC)")
            teles[d["id"]] = d
    return sorted(teles.values(), key=lambda d: (d["etiqueta"].lower(), d["ip"]))


def orden(tele, accion, args="", espera=8, servicio="AVTransport"):
    tipo, url = tele["servicios"][servicio]
    cuerpo = ('<?xml version="1.0" encoding="utf-8"?><s:Envelope '
              'xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
              's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
              f'<u:{accion} xmlns:u="{tipo}"><InstanceID>0</InstanceID>{args}</u:{accion}>'
              '</s:Body></s:Envelope>')
    req = urllib.request.Request(url, cuerpo.encode(), {
        "Content-Type": 'text/xml; charset="utf-8"', "SOAPACTION": f'"{tipo}#{accion}"'})
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            return r.read(500_000).decode(errors="replace")
    except urllib.error.HTTPError as e:
        m = re.search(r"<errorDescription>([^<]*)", e.read(50_000).decode(errors="replace"))
        raise Rechazo(T("La tele ha rechazado la orden") + f" ({accion}: {m[1] if m else e.code})")


def campo(xml, k):
    m = re.search(rf"<{k}[^>]*>([^<]*)", xml)
    return html.unescape(m[1]) if m else ""


def volumen(tele):
    """(volumen, silencio) o None si la tele no lo ofrece."""
    if "RenderingControl" not in tele["servicios"]:
        return None
    c = "<Channel>Master</Channel>"
    try:
        v = campo(orden(tele, "GetVolume", c, 4, "RenderingControl"), "CurrentVolume")
        m = campo(orden(tele, "GetMute", c, 4, "RenderingControl"), "CurrentMute")
        return int(v), m.lower() in ("1", "true")
    except (OSError, ValueError, Fallo):
        return None


def poner_volumen(tele, v):
    orden(tele, "SetVolume", f"<Channel>Master</Channel><DesiredVolume>{int(v)}</DesiredVolume>",
          servicio="RenderingControl")


def silenciar(tele, si):
    orden(tele, "SetMute", f"<Channel>Master</Channel><DesiredMute>{int(si)}</DesiredMute>",
          servicio="RenderingControl")
