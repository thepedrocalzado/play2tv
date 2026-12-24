"""Español de origen; inglés para el resto de idiomas."""
import os

EN = {
    "Ese fichero no existe": "That file does not exist",
    "Esa dirección no parece un vídeo": "That address does not look like a video",
    "Ese fichero es un vídeo HLS, no una lista de señales": "That file is an HLS video, not a channel list",
    "No hay señales en esa lista": "There are no streams in that list",
    "No hay conexión de red": "No network connection",
    "La tele ha rechazado la orden": "The TV rejected the command",
    "(este PC)": "(this PC)",
    "La señal no responde": "The stream is not responding",
    "Falta ffmpeg. Instálalo con: sudo apt install ffmpeg": "ffmpeg is missing. Install it with: sudo apt install ffmpeg",
    "La señal ha caducado, no existe o no permite el acceso": "The stream has expired, does not exist or denies access",
    "No se puede abrir la señal": "The stream cannot be opened",
    "No puedo abrir un puerto para enviar el vídeo": "Cannot open a port to send the video",
    "No puedo leer los subtítulos": "Cannot read the subtitles",
    "La tele no responde. ¿Está encendida?": "The TV is not responding. Is it on?",
    "La tele no llega a este PC. Revisa el cortafuegos (puertos 8770-8779)":
        "The TV cannot reach this PC. Check the firewall (ports 8770-8779)",
    "La tele ha aceptado el vídeo, pero no empieza": "The TV accepted the video but it does not start",
    "No encuentro ninguna tele": "No TV found",
    "Hay varias teles; elige una con --tv: ": "Several TVs found; pick one with --tv: ",
    "Reproduciendo en": "Playing on",
    "Envía señales y vídeos a las teles de tu red": "Send streams and videos to the TVs on your network",
    "busca teles y las muestra": "find TVs and list them",
    "envía un enlace o fichero sin abrir la ventana": "send a link or file without opening the window",
    "nombre (o parte) o IP de la tele": "TV name (or part of it) or IP",
    "pregunta también a esta IP": "also ask this IP",
    "segundo en el que empezar": "second to start at",
    "fichero de subtítulos": "subtitle file",
    "calidad máxima, p. ej. 720": "maximum quality, e.g. 720",
    "enlaces o ficheros que añadir a la ventana": "links or files to add to the window",
    "Añadir señal": "Add stream",
    "Editar señal": "Edit stream",
    "Tele": "TV",
    "Buscar teles": "Find TVs",
    "Señales": "Streams",
    "Buscar señal": "Search streams",
    "Pega un enlace, arrastra un vídeo o importa una lista M3U.":
        "Paste a link, drop a video or import an M3U list.",
    "Hay {n} más. Escribe en el buscador para encontrarlas.": "{n} more. Type in the search box to find them.",
    "Abrir vídeo…": "Open video…",
    "Importar lista M3U…": "Import M3U list…",
    "Exportar lista M3U…": "Export M3U list…",
    "Añadir tele por IP…": "Add TV by IP…",
    "Al acabar, seguir con la siguiente": "Play the next one when finished",
    "Acerca de Play2TV": "About Play2TV",
    "Menú": "Menu",
    "Atrás 30 segundos": "Back 30 seconds",
    "Adelante 30 segundos": "Forward 30 seconds",
    "Pausar": "Pause",
    "Seguir": "Resume",
    "Parar": "Stop",
    "Silenciar": "Mute",
    "Volumen": "Volume",
    "Audio y calidad": "Audio and quality",
    "Audio": "Audio",
    "Calidad máxima": "Maximum quality",
    "La mejor": "Best",
    "Automático": "Automatic",
    "Pista": "Track",
    "No hay conexión con la tele": "No connection to the TV",
    "Error": "Error",
    "No he podido guardar la lista": "Could not save the list",
    "Buscando…": "Searching…",
    "No encuentro ninguna. Enciéndela; seguiré buscando.": "None found. Turn it on; I will keep looking.",
    "Editar": "Edit",
    "Borrar": "Delete",
    "Enviar a la tele": "Send to TV",
    "visto hasta": "watched up to",
    "Nombre": "Name",
    "Enlace o fichero": "Link or file",
    "Elegir fichero": "Choose file",
    "Opciones": "Options",
    "Subtítulos (fichero)": "Subtitles (file)",
    "Referer (si la señal lo pide)": "Referer (if the stream needs it)",
    "User-Agent (si la señal lo pide)": "User-Agent (if the stream needs it)",
    "Enlace de YouTube, MPD, M3U8, MP4… También vale el de un reproductor de Chrome.":
        "YouTube link, MPD, M3U8, MP4… Links from a Chrome player extension work too.",
    "Para YouTube y otras webs hace falta yt-dlp. Instálalo con: pipx install yt-dlp":
        "YouTube and other sites need yt-dlp. Install it with: pipx install yt-dlp",
    "yt-dlp no ha podido abrir la página; prueba a actualizarlo": "yt-dlp could not open the page; try updating it",
    "Cancelar": "Cancel",
    "Guardar": "Save",
    "Añadir": "Add",
    "borrada": "deleted",
    "Deshacer": "Undo",
    "Señales importadas:": "Streams imported:",
    "Lista guardada": "List saved",
    "Dirección IP": "IP address",
    "Para teles en otra red o que no aparecen solas.": "For TVs on another network or that do not show up.",
    "Primero elige una tele": "Choose a TV first",
    "Enviando a": "Sending to",
    "Sigue desde": "Resumed at",
    "Desde el principio": "From the start",
    "En directo": "Live",
    "La tele ha pasado a reproducir otra cosa": "The TV is now playing something else",
    "Se ha parado en la tele": "Stopped on the TV",
    "He perdido la conexión con la tele": "Lost the connection to the TV",
    "Espera a que termine la orden en curso": "Wait for the current command to finish",
    "¿Cerrar y parar el vídeo?": "Close and stop the video?",
    "El vídeo pasa por este PC: si cierras, se corta en la tele.":
        "The video goes through this PC: closing stops it on the TV.",
    "Cerrar y parar": "Close and stop",
    "Enviando vídeo a la tele": "Sending video to the TV",
}


def _idioma():
    for v in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(v):
            return os.environ[v].split(":")[0][:2].lower()
    return "en"


ESPANOL = _idioma() == "es"


def T(texto):
    return texto if ESPANOL else EN.get(texto, texto)
