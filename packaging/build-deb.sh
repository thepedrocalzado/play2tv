#!/bin/sh
# Crea dist/play2tv_VERSION_all.deb. Solo necesita dpkg-deb.
set -eu
cd "$(dirname "$0")/.."
umask 022
ID=io.github.thepedrocalzado.Play2TV
V=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' play2tv/__init__.py)
R=$(mktemp -d); trap 'rm -rf "$R"' EXIT; chmod 755 "$R"
install -Dm755 bin/play2tv "$R/usr/bin/play2tv"
for f in play2tv/*.py; do install -Dm644 "$f" "$R/usr/share/play2tv/$f"; done
install -Dm644 data/$ID.desktop "$R/usr/share/applications/$ID.desktop"
install -Dm644 data/$ID.svg "$R/usr/share/icons/hicolor/scalable/apps/$ID.svg"
install -Dm644 data/$ID.metainfo.xml "$R/usr/share/metainfo/$ID.metainfo.xml"
install -Dm644 LICENSE "$R/usr/share/doc/play2tv/copyright"
gzip -9nc packaging/changelog > "$R/usr/share/doc/play2tv/changelog.gz"
mkdir -p "$R/usr/share/man/man1" "$R/DEBIAN" dist
gzip -9nc data/play2tv.1 > "$R/usr/share/man/man1/play2tv.1.gz"
cat > "$R/DEBIAN/control" <<C
Package: play2tv
Version: $V
Architecture: all
Maintainer: thepedrocalzado <46518927+thepedrocalzado@users.noreply.github.com>
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0 (>= 4.12), gir1.2-adw-1 (>= 1.5), ffmpeg, iproute2
Recommends: gstreamer1.0-tools, gstreamer1.0-pipewire, gstreamer1.0-plugins-base
Suggests: yt-dlp
Section: video
Priority: optional
Homepage: https://github.com/thepedrocalzado/play2tv
Description: Send streams and videos to the TVs on your network
 Play2TV finds the DLNA TVs on the local network and plays links
 (DASH, HLS, MP4...) and video files on them, with playback controls.
 Only what the TV cannot play is converted, on the fly.
C
dpkg-deb --root-owner-group -Zxz --build "$R" "dist/play2tv_${V}_all.deb"
