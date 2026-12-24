# Play2TV

*[Read me in English](README.md)*

Envía señales y vídeos desde Linux a las teles de tu red. Play2TV encuentra sola las teles DLNA, guarda tu lista de enlaces y te da los controles de reproducción. Solo convierte lo que la tele no entiende.

<p><img src="docs/img/playing.png" width="380" alt="Play2TV reproduciendo un vídeo, con barra de tiempo, volumen y controles"> <img src="docs/img/add.png" width="380" alt="Diálogo para añadir una señal"></p>

## Instalar (Ubuntu 24.04+, Debian 13+)

Descarga el `.deb` de [Releases](https://github.com/thepedrocalzado/play2tv/releases/latest) y ejecuta:

```bash
sudo apt install ./play2tv_1.3.0_all.deb
```

## Qué hace

- **Encuentra las teles sola** y sigue buscando en segundo plano. Si alguna no aparece, se añade por IP.
- **Enlaces y ficheros**: DASH, HLS, MP4, MKV, WebM, RTSP… todo lo que abra ffmpeg. También arrastrando.
- **YouTube y otras webs de vídeo**, si tienes [yt-dlp](https://github.com/yt-dlp/yt-dlp) (más abajo).
- **Controles**: pausa, parar, ±30 s, barra de tiempo, y volumen y silencio si la tele lo permite.
- **Retoma** donde lo dejaste y puede seguir con la siguiente al acabar.
- **Subtítulos** (SRT, ASS, VTT) dibujados en la imagen: valen para cualquier tele.
- **Pista de audio y calidad máxima** a elegir.
- **Listas M3U**: importar y exportar, con buscador para listas largas.
- **Referer y User-Agent** por señal.
- **Línea de órdenes**: `play2tv --list`, `play2tv --send URL --tv NOMBRE`.
- Español e inglés.

## YouTube

Pega el enlace normal del vídeo. Para esto Play2TV necesita `yt-dlp`, y tiene que ser reciente porque YouTube cambia a menudo; la versión de Ubuntu 24.04 es demasiado antigua. Instálalo con:

```bash
sudo apt install pipx && pipx install "yt-dlp[default]"
```

Para YouTube, yt-dlp pide además [un intérprete de JavaScript como Deno](https://github.com/yt-dlp/yt-dlp/wiki/EJS). Comprueba que las condiciones de la web permiten este uso.

## Conviene saber

- El vídeo pasa por tu PC: deja la app abierta mientras lo ves.
- Si la tele no arranca y usas cortafuegos, permítele llegar a los puertos TCP 8770–8779: `sudo ufw allow from 192.168.1.0/24 to any port 8770:8779 proto tcp` (con tu red).
- Al saltar se relanza el vídeo desde ese punto, así que tarda unos segundos.
- No admite DRM ni, de momento, Chromecast.
- Probada con una tele LG webOS (reproducción básica) y con una tele simulada (todo). Si tienes otra marca, cuéntalo en [Issues](https://github.com/thepedrocalzado/play2tv/issues).
- Reproduce solo contenido que tengas derecho a ver.

## Privacidad

Sin cuentas ni telemetría. El enlace del vídeo es aleatorio, solo funciona para la tele elegida y no expone nada más de tu PC. DLNA en sí no va cifrado. [Notas de diseño y fuentes](docs/research.md) (en inglés).

## Apoyar

Play2TV es gratis. Si te resulta útil, puedes [donar lo que quieras](https://donate.stripe.com/4gM5kCcv35Oa4pf88m9Ve00). El pago lo gestiona Stripe.

Dudas: [hola@pedrocalzado.dev](mailto:hola@pedrocalzado.dev)

## Licencia

[MIT](LICENSE)
