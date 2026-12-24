#!/bin/sh
# Prueba la ventana en una pantalla virtual (necesita xvfb y dbus).
cd "$(dirname "$0")" && unset WAYLAND_DISPLAY && export GDK_BACKEND=x11 GSK_RENDERER=cairo GTK_A11Y=none PYTHONDONTWRITEBYTECODE=1
exec xvfb-run -a -s "-screen 0 600x740x24" dbus-run-session -- /usr/bin/python3 prueba_ventana.py "$@"
