# Play2TV

*[Read me in English](README.md)*

Envía señales y vídeos desde Linux a las teles de tu red. Play2TV encuentra sola las teles DLNA, guarda tu lista de enlaces y te da los controles de reproducción. Solo convierte lo que la tele no entiende.

<p><img src="docs/img/playing.png" width="380" alt="Play2TV reproduciendo un vídeo, con barra de tiempo, volumen y controles"> <img src="docs/img/add.png" width="380" alt="Diálogo para añadir una señal"></p>

## Instalar (Ubuntu 24.04+, Debian 13+)

Descarga el `.deb` de [Releases](https://github.com/thepedrocalzado/play2tv/releases/latest) y ejecuta:

```bash
sudo apt install ./play2tv_1.4.1_all.deb
```

## Qué hace

- **Encuentra las teles sola** y sigue buscando en segundo plano. Si alguna no aparece, se añade por IP.
- **Enlaces y ficheros**: DASH, HLS, MP4, MKV, WebM, RTSP… todo lo que abra ffmpeg. También arrastrando.
- **YouTube y otras webs de vídeo**, si tienes [yt-dlp](https://github.com/yt-dlp/yt-dlp) (más abajo).
- **Tu pantalla en la tele**: entera o una sola ventana, con el sonido del ordenador. Si no es 16:9, puede verse entera con bordes o llenar la tele recortando o estirando.
- **Dos imágenes a la vez**: un vídeo pequeño en una esquina, mitad y mitad, o principal y lateral. Mezcla tu pantalla, YouTube, M3U8 o ficheros, y cambia la disposición, la esquina, el tamaño, el sonido o el orden mientras lo ves.
- **Controles**: pausa, parar, ±30 s, barra de tiempo, y volumen y silencio si la tele lo permite.
- **Retoma** donde lo dejaste y puede seguir con la siguiente al acabar.
- **Subtítulos** (SRT, ASS, VTT) dibujados en la imagen: valen para cualquier tele.
- **Pista de audio y calidad máxima** a elegir.
- **Listas M3U**: importar y exportar, con buscador para listas largas.
- **Referer y User-Agent** por señal.
- **Línea de órdenes**: `play2tv --list`, `play2tv --send URL --tv NOMBRE`, `play2tv --send screen --second URL --layout corner`.
- Español e inglés.

## Cómo se ve en la tele

El escritorio y el vídeo son inventados, pero las imágenes las ha compuesto el propio Play2TV.

**Tu pantalla, si no es 16:9**

| Entera, con bordes | Llenar recortando | Llenar estirando |
|:-:|:-:|:-:|
| <img src="docs/img/tv-screen-bars.png" width="260" alt="Entera, con bordes"> | <img src="docs/img/tv-screen-crop.png" width="260" alt="Llenar recortando"> | <img src="docs/img/tv-screen-stretch.png" width="260" alt="Llenar estirando"> |

**Un vídeo pequeño en cualquier esquina**

| Arriba a la izquierda | Arriba a la derecha |
|:-:|:-:|
| <img src="docs/img/tv-corner-top-left.png" width="260" alt="Arriba a la izquierda"> | <img src="docs/img/tv-corner-top-right.png" width="260" alt="Arriba a la derecha"> |

| Abajo a la izquierda | Abajo a la derecha |
|:-:|:-:|
| <img src="docs/img/tv-corner-bottom-left.png" width="260" alt="Abajo a la izquierda"> | <img src="docs/img/tv-corner-bottom-right.png" width="260" alt="Abajo a la derecha"> |

**Tres tamaños**

| Pequeño | Mediano | Grande |
|:-:|:-:|:-:|
| <img src="docs/img/tv-corner-top-right.png" width="260" alt="Pequeño"> | <img src="docs/img/tv-size-medium.png" width="260" alt="Mediano"> | <img src="docs/img/tv-size-large.png" width="260" alt="Grande"> |

**Pantalla dividida**

| Mitad y mitad | Principal y lateral | Imágenes intercambiadas |
|:-:|:-:|:-:|
| <img src="docs/img/tv-half.png" width="260" alt="Mitad y mitad"> | <img src="docs/img/tv-side.png" width="260" alt="Principal y lateral"> | <img src="docs/img/tv-swapped.png" width="260" alt="Imágenes intercambiadas"> |

Se elige mirando: cada opción está dibujada tal como quedará. Todas se pueden cambiar mientras lo ves.

<p><img src="docs/img/screen.png" width="380" alt="Diálogo para emitir la pantalla, con un dibujo por opción"> <img src="docs/img/layout.png" width="380" alt="Opciones de disposición durante la reproducción"></p>

## YouTube

Pega el enlace normal del vídeo. Para esto Play2TV necesita `yt-dlp`, y tiene que ser reciente porque YouTube cambia a menudo; la versión de Ubuntu 24.04 es demasiado antigua. Instálalo con:

```bash
sudo apt install pipx && pipx install "yt-dlp[default]"
```

Para YouTube, yt-dlp pide además [un intérprete de JavaScript como Deno](https://github.com/yt-dlp/yt-dlp/wiki/EJS). Comprueba que las condiciones de la web permiten este uso.

## Conviene saber

- El vídeo pasa por tu PC: deja la app abierta mientras lo ves.
- Si la tele no arranca y usas cortafuegos, permítele llegar a los puertos TCP 8770–8779: `sudo ufw allow from 192.168.1.0/24 to any port 8770:8779 proto tcp` (con tu red).
- La pantalla llega a la tele con entre 5 y 20 segundos de retraso, según la tele: vale para ver, no para jugar ni para usar la tele como monitor.
- Al cambiar la disposición se relanza la señal, así que también tarda unos segundos.
- En Wayland, el sistema pregunta la primera vez qué compartir. Para elegir de nuevo: menú › Compartir otra pantalla o ventana.
- Al saltar se relanza el vídeo desde ese punto, así que tarda unos segundos.
- No admite DRM ni, de momento, Chromecast.
- Probado en una LG (webOS), una Samsung (AU8005) y una tele simulada. Una LG puede tardar unos 20 segundos en empezar a mostrar la pantalla. Si tienes otra marca, cuéntalo en [Issues](https://github.com/thepedrocalzado/play2tv/issues).
- Reproduce solo contenido que tengas derecho a ver.

## Privacidad

Sin cuentas ni telemetría. El enlace del vídeo es aleatorio, solo funciona para la tele elegida y no expone nada más de tu PC. DLNA en sí no va cifrado. [Notas de diseño y fuentes](docs/research.md) (en inglés).

## Apoyar

Play2TV es gratis. Si te resulta útil, puedes [donar lo que quieras](https://donate.stripe.com/4gM5kCcv35Oa4pf88m9Ve00). El pago lo gestiona Stripe.

Dudas: [hola@pedrocalzado.dev](mailto:hola@pedrocalzado.dev)

## Licencia

[MIT](LICENSE)
