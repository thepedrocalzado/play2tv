"""Entrada: ventana, o línea de órdenes con --list / --send."""
import argparse
import sys
import time

from . import VERSION
from .i18n import T


def _enviar(args):
    from . import dlna, listas, motor
    url = listas.limpiar_url(args.send)
    teles = dlna.buscar_teles(args.ip)
    if args.tv:
        teles = [t for t in teles if args.tv.lower() in t["etiqueta"].lower() or args.tv == t["ip"]]
    if not teles:
        raise listas.Fallo(T("No encuentro ninguna tele"))
    if len(teles) > 1:
        raise listas.Fallo(T("Hay varias teles; elige una con --tv: ") + ", ".join(t["etiqueta"] for t in teles))
    senal = {"nombre": listas.nombre_de(url), "url": url, "subs": args.subs,
             "referer": args.referer, "agente": args.user_agent}
    e = motor.Emision(teles[0], senal, args.max_height)
    try:
        e.lanzar(args.start)
        print(T("Reproduciendo en") + f' {teles[0]["etiqueta"]} (Ctrl+C)', flush=True)
        fallos = 0
        while fallos < 5:
            time.sleep(2)
            try:
                r = e.estado()
                fallos = 0
            except OSError:
                fallos += 1
                continue
            if not r["nuestra"] or r["estado"] in ("STOPPED", "NO_MEDIA_PRESENT"):
                break
    except KeyboardInterrupt:
        print()
    finally:
        e.cerrar()


def main():
    p = argparse.ArgumentParser(prog="play2tv", description=T("Envía señales y vídeos a las teles de tu red"))
    p.add_argument("--version", action="version", version=f"Play2TV {VERSION}")
    p.add_argument("--list", action="store_true", help=T("busca teles y las muestra"))
    p.add_argument("--send", metavar="URL", help=T("envía un enlace o fichero sin abrir la ventana"))
    p.add_argument("--tv", metavar="TV", help=T("nombre (o parte) o IP de la tele"))
    p.add_argument("--ip", action="append", default=[], help=T("pregunta también a esta IP"))
    p.add_argument("--start", type=int, default=0, metavar="SEG", help=T("segundo en el que empezar"))
    p.add_argument("--subs", help=T("fichero de subtítulos"))
    p.add_argument("--referer")
    p.add_argument("--user-agent")
    p.add_argument("--max-height", type=int, default=0, metavar="PX", help=T("calidad máxima, p. ej. 720"))
    p.add_argument("ficheros", nargs="*", metavar="URL", help=T("enlaces o ficheros que añadir a la ventana"))
    args = p.parse_args()
    from .listas import Fallo
    try:
        if args.list:
            from .dlna import buscar_teles
            for t in buscar_teles(args.ip):
                print(f'{t["ip"]:<16}{t["etiqueta"]}')
            return 0
        if args.send:
            _enviar(args)
            return 0
    except (Fallo, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    from .ventana import abrir
    return abrir(args.ficheros)
