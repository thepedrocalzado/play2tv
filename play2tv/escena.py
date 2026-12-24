"""Dos imágenes en una: vídeo pequeño en una esquina, mitad y mitad, o principal con lateral."""
from .captura import FPS, SONIDO

DISPOSICIONES = ("esquina", "mitades", "lateral")
ESQUINAS = ("sd", "si", "id", "ii")  # superior/inferior + derecha/izquierda
TAMANOS = (25, 33, 45)
AJUSTES = ("", "recortar", "estirar")  # vacío: se ve entera, con bordes negros si no es 16:9
SONIDOS = ("", "1", "2", "ambos")  # vacío: el del vídeo, antes que el del PC


def lienzo(calidad):
    alto = calidad or 1080
    return round(alto * 16 / 9 / 2) * 2, alto


def huecos(senal, calidad):
    """(x, y, ancho, alto) de cada imagen."""
    W, H = lienzo(calidad)
    if not senal.get("segunda"):
        return [(0, 0, W, H)]
    modo = senal.get("disposicion")
    if modo in ("mitades", "lateral"):
        w = int(W / 2 if modo == "mitades" else W * 2 / 3) // 2 * 2
        return [(0, 0, w, H), (w, 0, W - w, H)]
    k, e = (senal.get("tamano") or 25) / 100, senal.get("esquina") or "sd"
    w, h, m = round(W * k / 2) * 2, round(H * k / 2) * 2, round(H * 0.04)  # muchas teles recortan los bordes
    return [(0, 0, W, H), (W - w - m if e[1] == "d" else m, m if e[0] == "s" else H - h - m, w, h)]


def ajuste(senal, i):
    """Cómo se encaja cada imagen. Solo se llena la tele con la que la ocupa entera."""
    partida = senal.get("segunda") and senal.get("disposicion") in ("mitades", "lateral")
    return "" if i or partida else senal.get("ajuste") or ""


def lineas(hueco):
    """Líneas que de verdad se verán de un vídeo 16:9 en ese hueco."""
    return min(hueco[3], hueco[2] * 9 // 16)


def suenan(senal, fuentes):
    """Posiciones de las fuentes que se oyen."""
    con = [i for i, f in enumerate(fuentes) if f["audio"] is not None]
    pide = {"1": [0], "2": [1], "ambos": [0, 1]}.get(senal.get("sonido") or "")
    if pide:
        return [i for i in con if i in pide] or con[:1]
    return sorted(con, key=lambda i: fuentes[i]["pantalla"])[:1]


def comando(senal, fuentes, calidad, inicio=0, subs=None, captura=None):
    """`fuentes`: {"pantalla", "opciones": [[…]], "video", "audio", "duracion"}, con las pistas como (entrada, n)."""
    sitio = huecos(senal, calidad)
    W, H = lienzo(calidad)
    cmd, n, suelo = ["ffmpeg", "-nostdin", "-v", "error"], 0, {}
    # La pantalla se abre la última: un enlace lento no debe hacerla llegar con retraso.
    for i in sorted(range(len(fuentes)), key=lambda i: fuentes[i]["pantalla"]):
        f, suelo[i] = fuentes[i], n
        if f["pantalla"]:
            cmd += captura.entrada(*sitio[i][2:], ajuste(senal, i))
            n += 1
            if f["audio"] is not None and i in suenan(senal, fuentes):
                cmd += ["-thread_queue_size", "1024", *SONIDO]
                n += 1
            continue
        for op in f["opciones"]:
            if inicio and f["duracion"] > inicio:
                cmd += ["-ss", str(inicio)]
            cmd += op
            n += 1

    def pista(i, cual):
        e, p = fuentes[i][cual]
        return f"[{suelo[i] + e}:{p}]"

    def encajar(i):
        _, _, w, h = sitio[i]
        previo = "" if fuentes[i]["pantalla"] else "scale=trunc(iw*sar/2)*2:trunc(ih/2)*2,"
        modo = ajuste(senal, i)
        escala = {"recortar": f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h}",
                  "estirar": f"scale={w}:{h}"}.get(
                      modo, f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2")
        return f"{pista(i, 'video')}fps={FPS},{previo}{escala},setsar=1"

    x, y, w, h = sitio[0]
    texto = ""
    if subs and not fuentes[0]["pantalla"]:
        texto = f",setpts=PTS+{inicio}/TB,subtitles=filename={subs},setpts=PTS-{inicio}/TB"
    grafo = [f"{encajar(0)}{texto},pad={W}:{H}:{x}+({w}-iw)/2:{y}+({h}-ih)/2:black,format=yuv420p[v0]"]
    ultimo = "[v0]"
    if len(fuentes) > 1 and fuentes[1]["video"] is not None:
        x, y, w, h = sitio[1]
        if senal.get("disposicion") in ("mitades", "lateral"):
            marco, donde = "", f"x={x}+({w}-w)/2:y={y}+({h}-h)/2"
        else:  # pegado a su esquina aunque el vídeo sea estrecho, con un borde fino para distinguirlo
            b, e = max(2, H // 540 * 2), senal.get("esquina") or "sd"
            marco = f",pad=iw+{2 * b}:ih+{2 * b}:{b}:{b}:0x303030"
            donde = (f"x={x}+({w}-w)" if e[1] == "d" else f"x={x}") + (f":y={y}" if e[0] == "s" else f":y={y}+({h}-h)")
        grafo += [f"{encajar(1)}{marco},format=yuv420p[v1]", f"[v0][v1]overlay={donde}:eof_action=pass[v]"]
        ultimo = "[v]"
    oyen, queda = suenan(senal, fuentes), max(0, fuentes[0]["duracion"] - inicio)
    # Si el sonido acaba antes que la imagen principal se completa con silencio: sin él, ffmpeg retiene el vídeo.
    # Nunca sin fin, porque no terminaría; con la pantalla se corta al dejar de compartirla.
    silencio = f",apad=whole_dur={queda or 86400:.2f}" if queda or fuentes[0]["pantalla"] else ""
    for k, i in enumerate(oyen):
        grafo.append(f"{pista(i, 'audio')}aresample=48000:async=1000,"
                     f"aformat=sample_fmts=fltp:channel_layouts=stereo{silencio}[a{k}]")
    if len(oyen) > 1:
        grafo.append("[a0][a1]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]")
    cmd += ["-filter_complex", ";".join(grafo), "-map", ultimo]
    if oyen:
        cmd += ["-map", "[a]" if len(oyen) > 1 else "[a0]", "-c:a", "aac", "-b:a", "192k"]
    if queda:
        cmd += ["-t", f"{queda + 2:.2f}"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-g", str(FPS * 2)]
    if any(f["pantalla"] for f in fuentes):
        # Ritmo constante: con la pantalla quieta casi no hay datos y la tele tardaría en llenar su búfer.
        # zerolatency parte cada imagen en un trozo por núcleo y hay teles que no lo admiten: uno solo.
        cmd += ["-tune", "zerolatency", "-x264-params", "sliced-threads=0:threads=6", "-maxrate", "8M",
                "-bufsize", "4M", "-muxrate", "10M", "-flush_packets", "1"]
    else:
        cmd += ["-maxrate", "10M", "-bufsize", "10M"]
    return cmd + ["-max_interleave_delta", "1000000", "-f", "mpegts", "-"]
