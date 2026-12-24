# Play2TV

*[Léeme en español](README.es.md)*

Send streams and videos from Linux to the TVs on your network. Play2TV finds DLNA TVs by itself, keeps your list of links, and gives you playback controls. It converts only what the TV cannot play.

<p><img src="docs/img/playing.png" width="380" alt="Play2TV playing a video, with progress bar, volume and playback controls"> <img src="docs/img/add.png" width="380" alt="Dialog to add a stream"></p>

## Install (Ubuntu 24.04+, Debian 13+)

Download the `.deb` from [Releases](https://github.com/thepedrocalzado/play2tv/releases/latest) and run:

```bash
sudo apt install ./play2tv_1.4.1_all.deb
```

## Features

- **Finds TVs automatically**, and keeps looking in the background. A TV that does not show up can be added by IP.
- **Links and files**: DASH, HLS, MP4, MKV, WebM, RTSP… anything ffmpeg opens. Drag and drop works too.
- **YouTube and other video sites**, if you have [yt-dlp](https://github.com/yt-dlp/yt-dlp) (see below).
- **Your screen on the TV**: the whole screen or one window, with the sound of the computer. If it is not 16:9, show it whole with bars, or fill the TV by cropping or stretching.
- **Two pictures at once**: a small video in a corner, half and half, or main and side. Mix your screen, YouTube, M3U8 or files, and change the layout, corner, size, sound or order while watching.
- **Controls**: pause, stop, ±30 s, seek bar, and volume and mute where the TV allows them.
- **Resumes** where you left off, and can play the next item when one ends.
- **Subtitles** (SRT, ASS, VTT) drawn on the picture, so they work on any TV.
- **Audio track and maximum quality** selection.
- **M3U lists**: import and export, with search for long lists.
- **Referer and User-Agent** per stream.
- **Command line**: `play2tv --list`, `play2tv --send URL --tv NAME`, `play2tv --send screen --second URL --layout corner`.
- English and Spanish.

## What it looks like on the TV

The desktop and the video below are made up, but the pictures come out of Play2TV itself.

**Your screen, when it is not 16:9**

| Whole, with bars | Fill by cropping | Fill by stretching |
|:-:|:-:|:-:|
| <img src="docs/img/tv-screen-bars.png" width="260" alt="Whole, with bars"> | <img src="docs/img/tv-screen-crop.png" width="260" alt="Fill by cropping"> | <img src="docs/img/tv-screen-stretch.png" width="260" alt="Fill by stretching"> |

**A small video in any corner**

| Top left | Top right |
|:-:|:-:|
| <img src="docs/img/tv-corner-top-left.png" width="260" alt="Top left"> | <img src="docs/img/tv-corner-top-right.png" width="260" alt="Top right"> |

| Bottom left | Bottom right |
|:-:|:-:|
| <img src="docs/img/tv-corner-bottom-left.png" width="260" alt="Bottom left"> | <img src="docs/img/tv-corner-bottom-right.png" width="260" alt="Bottom right"> |

**Three sizes**

| Small | Medium | Large |
|:-:|:-:|:-:|
| <img src="docs/img/tv-corner-top-right.png" width="260" alt="Small"> | <img src="docs/img/tv-size-medium.png" width="260" alt="Medium"> | <img src="docs/img/tv-size-large.png" width="260" alt="Large"> |

**Split screen**

| Half and half | Main and side | Pictures swapped |
|:-:|:-:|:-:|
| <img src="docs/img/tv-half.png" width="260" alt="Half and half"> | <img src="docs/img/tv-side.png" width="260" alt="Main and side"> | <img src="docs/img/tv-swapped.png" width="260" alt="Pictures swapped"> |

You choose by looking: each option is drawn as it will look. All of them can be changed while watching.

<p><img src="docs/img/screen.png" width="380" alt="Dialog to cast the screen, with a drawing for each option"> <img src="docs/img/layout.png" width="380" alt="Layout options while playing"></p>

## YouTube

Paste the normal link of the video. Play2TV needs `yt-dlp` for this, and it must be recent because YouTube changes often; the version in Ubuntu 24.04 is too old. Install it with:

```bash
sudo apt install pipx && pipx install "yt-dlp[default]"
```

yt-dlp also asks for [a JavaScript runtime such as Deno](https://github.com/yt-dlp/yt-dlp/wiki/EJS) for YouTube. Check that the site's terms allow this use.

## Good to know

- The video goes through your computer, so keep the app open while you watch.
- If the TV does not start and you use a firewall, let it reach TCP ports 8770–8779: `sudo ufw allow from 192.168.1.0/24 to any port 8770:8779 proto tcp` (use your own network).
- The screen reaches the TV between 5 and 20 seconds late, depending on the TV: fine for watching, not for playing games or using the TV as a monitor.
- Changing the layout restarts the stream, so it takes a few seconds too.
- On Wayland the system asks what to share the first time. To choose again: menu › Share another screen or window.
- Seeking restarts the stream at the new point, so it takes a few seconds.
- No DRM support, and no Chromecast yet.
- Tested on an LG (webOS), a Samsung (AU8005) and a simulated TV. An LG may take about 20 seconds to start showing the screen. Reports from other brands are welcome in [Issues](https://github.com/thepedrocalzado/play2tv/issues).
- Only play content you have the right to watch.

## Privacy

No accounts and no telemetry. The video link is random, works only for the chosen TV and exposes nothing else on your computer. DLNA itself is not encrypted. [Design notes and sources](docs/research.md).

## Development

```bash
bin/play2tv                 # run from source
python3 tests/test_motor.py   # engine tests, with a simulated TV
tests/ventana.sh              # window tests (needs xvfb and dbus)
packaging/build-deb.sh        # builds dist/*.deb
```

## Support

Play2TV is free. If you find it useful, you can [donate any amount](https://donate.stripe.com/4gM5kCcv35Oa4pf88m9Ve00). Payment is handled by Stripe.

Questions: [hola@pedrocalzado.dev](mailto:hola@pedrocalzado.dev)

## License

[MIT](LICENSE)
