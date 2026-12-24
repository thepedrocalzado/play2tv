"""Opciones dibujadas: cada botón enseña cómo quedará la tele, con su nombre debajo."""
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GObject, Gtk  # noqa: E402

from . import escena  # noqa: E402

PRINCIPAL, SEGUNDA = (.21, .52, .89), (.90, .38, .0)
PANTALLA_PC = 16 / 10  # para dibujar qué pasa con una pantalla que no es 16:9


def dibujar(c, w, h, senal):
    """La tele en pequeño, con las mismas medidas que se usan al emitir."""
    W, H = escena.lienzo(0)
    c.rectangle(0, 0, w, h)
    c.clip()
    c.set_source_rgb(.08, .08, .08)
    c.paint()
    c.scale(w / W, h / H)
    for i, (x, y, a, b) in enumerate(escena.huecos({**senal, "segunda": senal.get("segunda")}, 0)):
        modo = escena.ajuste(senal, i)
        forma = PANTALLA_PC if not i and "ajuste" in senal else 16 / 9
        k = min(a / forma, b)
        ancho, alto = (a, b) if modo == "estirar" else (a, a / forma) if modo == "recortar" else (k * forma, k)
        c.save()
        c.rectangle(x, y, a, b)
        c.clip()
        c.translate(x + (a - ancho) / 2, y + (b - alto) / 2)
        c.set_source_rgb(*(SEGUNDA if i else PRINCIPAL))
        c.rectangle(0, 0, ancho, alto)
        c.fill()
        if "ajuste" in senal:  # un círculo delata si se recorta o se deforma
            c.scale(ancho, alto)
            c.translate(.5, .5)
            c.scale(1 / forma, 1)
            c.arc(0, 0, .46, 0, 6.2832)
            c.set_source_rgba(1, 1, 1, .85)
            c.fill()
        c.restore()


class Selector(Gtk.Box):
    selected = GObject.Property(type=int, default=0)

    def __init__(self, titulo, clave, valores, nombres, ahora):
        """`ahora()`: el resto de lo elegido, para que cada dibujo sea fiel."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.append(Gtk.Label(label=titulo, xalign=0))
        fila = Gtk.Box(spacing=6, homogeneous=True)
        self.append(fila)
        self.botones, self.dibujos = [], []
        for i, (valor, nombre) in enumerate(zip(valores, nombres)):
            d = Gtk.DrawingArea(content_width=72, content_height=40, halign=Gtk.Align.CENTER)
            d.set_draw_func(lambda _d, c, w, h, v=valor: dibujar(c, w, h, {**ahora(), clave: v}))
            t = Gtk.Label(label=nombre, wrap=True, justify=Gtk.Justification.CENTER,
                          natural_wrap_mode=Gtk.NaturalWrapMode.NONE)
            t.add_css_class("caption")
            caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=4, margin_bottom=2)
            caja.append(d)
            caja.append(t)
            b = Gtk.ToggleButton(child=caja, group=self.botones[0] if self.botones else None, active=not i)
            b.update_property([Gtk.AccessibleProperty.LABEL], [f"{titulo}: {nombre}"])
            b.connect("toggled", lambda b, i=i: b.get_active() and self.set_selected(i))
            fila.append(b)
            self.botones.append(b)
            self.dibujos.append(d)

    def get_selected(self):
        return self.selected

    def set_selected(self, i):
        self.botones[i].set_active(True)
        if self.selected != i:
            self.selected = i

    def repintar(self):
        for d in self.dibujos:
            d.queue_draw()
