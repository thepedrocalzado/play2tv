# Play2TV

*[Léeme en español](README.es.md)*

Send streams and videos from Linux to the TVs on your network. Play2TV finds DLNA TVs by itself, keeps your list of links, and gives you playback controls. It converts only what the TV cannot play.

<p><img src="docs/img/playing.png" width="380" alt="Play2TV playing a video, with progress bar, volume and playback controls"> <img src="docs/img/add.png" width="380" alt="Dialog to add a stream"></p>

## Install (Ubuntu 24.04+, Debian 13+)

Download the `.deb` from [Releases](https://github.com/thepedrocalzado/play2tv/releases/latest) and run:

```bash
sudo apt install ./play2tv_1.3.0_all.deb
```

## Features

- **Finds TVs automatically**, and keeps looking in the background. A TV that does not show up can be added by IP.
- **Links and files**: DASH, HLS, MP4, MKV, WebM, RTSP… anything ffmpeg opens. Drag and drop works too.
- **YouTube and other video sites**, if you have [yt-dlp](https://github.com/yt-dlp/yt-dlp) (see below).
- **Controls**: pause, stop, ±30 s, seek bar, and volume and mute where the TV allows them.
- **Resumes** where you left off, and can play the next item when one ends.
- **Subtitles** (SRT, ASS, VTT) drawn on the picture, so they work on any TV.
- **Audio track and maximum quality** selection.
- **M3U lists**: import and export, with search for long lists.
- **Referer and User-Agent** per stream.
- **Command line**: `play2tv --list`, `play2tv --send URL --tv NAME`.
- English and Spanish.

## YouTube

Paste the normal link of the video. Play2TV needs `yt-dlp` for this, and it must be recent because YouTube changes often; the version in Ubuntu 24.04 is too old. Install it with:

```bash
sudo apt install pipx && pipx install "yt-dlp[default]"
```

yt-dlp also asks for [a JavaScript runtime such as Deno](https://github.com/yt-dlp/yt-dlp/wiki/EJS) for YouTube. Check that the site's terms allow this use.

## Good to know

- The video goes through your computer, so keep the app open while you watch.
- If the TV does not start and you use a firewall, let it reach TCP ports 8770–8779: `sudo ufw allow from 192.168.1.0/24 to any port 8770:8779 proto tcp` (use your own network).
- Seeking restarts the stream at the new point, so it takes a few seconds.
- No DRM support, and no Chromecast yet.
- Tested on an LG webOS TV (basic playback) and on a simulated TV (everything). Reports from other brands are welcome in [Issues](https://github.com/thepedrocalzado/play2tv/issues).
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
