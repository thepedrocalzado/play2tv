"""Ventana GTK 4 / libadwaita."""
import ipaddress
import os
import threading
from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from . import CORREO, DONAR, ID, VERSION, WEB, captura, dlna, escena, listas, motor  # noqa: E402
from .i18n import T  # noqa: E402
from .listas import PANTALLA, Fallo  # noqa: E402
from .selector import Selector  # noqa: E402

MAX_FILAS = 200
CALIDADES = (0, 1080, 720, 480)
COMPOSICION = (  # clave de la señal, rótulo, valores y sus nombres
    ("ajuste", T("Ajuste a la tele"), escena.AJUSTES,
     (T("Entera, con bordes"), T("Llenar recortando"), T("Llenar estirando"))),
    ("disposicion", T("Disposición"), escena.DISPOSICIONES,
     (T("En una esquina"), T("Mitad y mitad"), T("Principal y lateral"))),
    ("esquina", T("Esquina"), escena.ESQUINAS,
     (T("Arriba a la derecha"), T("Arriba a la izquierda"), T("Abajo a la derecha"), T("Abajo a la izquierda"))),
    ("tamano", T("Tamaño"), escena.TAMANOS, (T("Pequeño"), T("Mediano"), T("Grande"))),
    ("sonido", T("Sonido"), escena.SONIDOS,
     (T("Automático"), T("El de la principal"), T("El de la segunda"), T("Los dos"))),
)


def crear_selector(clave, titulo, valores, nombres, elegidos):
    """Dibujos para lo que se ve; una lista para el sonido. `elegidos` es el diccionario que los reúne."""
    if clave == "sonido":
        return None

    def ahora():
        s = {c: v[elegidos[c].get_selected()] for c, _t, v, _n in COMPOSICION if c in elegidos and c != "ajuste"}
        return s if clave == "ajuste" else {**s, "segunda": "x"}
    return Selector(titulo, clave, valores, nombres, ahora)


def indice(senal, clave, valores):
    return valores.index(senal[clave]) if senal.get(clave) in valores else 0


def boton(icono, ayuda, accion, *clases):
    b = Gtk.Button(icon_name=icono, tooltip_text=ayuda, valign=Gtk.Align.CENTER)
    b.update_property([Gtk.AccessibleProperty.LABEL], [ayuda])
    for c in clases:
        b.add_css_class(c)
    b.connect("clicked", lambda *_: accion())
    return b


class Ventana(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Play2TV", default_width=560, default_height=700)
        self.datos = listas.cargar()
        self.teles, self.ausencias = [], {}
        self.emision = self.senal = None
        self.estado = ""
        self.ocupada = self.sondeando = self.buscando = self.interno = False
        self.fallos = self.paradas = self.cookie = self.salto = self.t_vol = self.pos = self.ticks = 0
        self.cola = ThreadPoolExecutor(1)

        barra = Adw.HeaderBar()
        barra.pack_start(boton("list-add-symbolic", T("Añadir señal"), self.editar))
        self.acciones(app)
        m1, m2, m3, menu = Gio.Menu(), Gio.Menu(), Gio.Menu(), Gio.Menu()
        m1.append(T("Abrir vídeo…"), "win.abrir")
        m1.append(T("Importar lista M3U…"), "win.importar")
        m1.append(T("Exportar lista M3U…"), "win.exportar")
        m2.append(T("Añadir tele por IP…"), "win.ip")
        m2.append(T("Compartir otra pantalla o ventana"), "win.otrapantalla")
        m2.append(T("Al acabar, seguir con la siguiente"), "win.siguiente")
        m3.append(T("Acerca de Play2TV"), "win.acerca")
        for m in (m1, m2, m3):
            menu.append_section(None, m)
        barra.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                      tooltip_text=T("Menú"), primary=True))

        self.combo = Adw.ComboRow(title=T("Tele"), use_markup=False)
        self.combo.connect("notify::selected", self.tele_elegida)
        self.b_buscar = boton("view-refresh-symbolic", T("Buscar teles"), self.buscar, "flat")
        self.combo.add_suffix(self.b_buscar)
        g_tele = Adw.PreferencesGroup()
        g_tele.add(self.combo)

        self.filtro = Gtk.SearchEntry(placeholder_text=T("Buscar señal"), margin_bottom=12)
        self.filtro.connect("search-changed", lambda *_: self.pintar_lista())
        self.lista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.lista.add_css_class("boxed-list")
        self.pie = Gtk.Label(wrap=True, margin_top=12, justify=Gtk.Justification.CENTER)
        self.pie.add_css_class("dim-label")
        g_sen = Adw.PreferencesGroup(title=T("Señales"))
        for w in (self.filtro, self.lista, self.pie):
            g_sen.add(w)

        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24, margin_top=18,
                       margin_bottom=24, margin_start=12, margin_end=12)
        # A la vista y con su nombre: un icono solo, o un menú, esconde lo que se puede hacer.
        atajos = Gtk.Box(spacing=12, homogeneous=True)
        self.b_atajos = []
        for icono, t, f in (("video-display-symbolic", T("Emitir mi pantalla"), self.emitir_pantalla),
                            ("view-dual-symbolic", T("Dos imágenes a la vez"), lambda: self.editar(dos=True))):
            b = Gtk.Button(child=Adw.ButtonContent(icon_name=icono, label=t, can_shrink=True))
            b.add_css_class("pill")
            b.connect("clicked", lambda *_, f=f: f())
            atajos.append(b)
            self.b_atajos.append(b)

        caja.append(g_tele)
        caja.append(atajos)
        caja.append(g_sen)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                                    child=Adw.Clamp(child=caja, maximum_size=680))
        self.avisos = Adw.ToastOverlay(child=scroll)
        soltar = Gtk.DropTarget.new(GObject.TYPE_NONE, Gdk.DragAction.COPY)
        soltar.set_gtypes([Gdk.FileList, GObject.TYPE_STRING])
        soltar.connect("drop", self.al_soltar)
        self.add_controller(soltar)

        vista = Adw.ToolbarView(content=self.avisos)
        vista.add_top_bar(barra)
        vista.add_bottom_bar(self.crear_mando())
        vista.add_bottom_bar(self.crear_pie())
        self.set_content(vista)
        self.connect("close-request", self.al_cerrar)
        self.pintar_lista()
        self.buscar()
        GLib.timeout_add_seconds(2, self.sondear)
        GLib.timeout_add_seconds(30, self.rebuscar)

    def acciones(self, app):
        for n, f, teclas in (("nueva", self.editar, ["<Ctrl>n"]), ("abrir", self.abrir_fichero, ["<Ctrl>o"]),
                             ("importar", self.importar, []), ("exportar", self.exportar, []),
                             ("ip", self.pedir_ip, []), ("acerca", self.acerca, []),
                             ("otrapantalla", self.otra_pantalla, []),
                             ("cerrar", self.close, ["<Ctrl>q", "<Ctrl>w"]),
                             ("pausa", self.pausa, ["<Ctrl>space"]),
                             ("atras", lambda: self.saltar(-30), ["<Ctrl>Left"]),
                             ("adelante", lambda: self.saltar(30), ["<Ctrl>Right"])):
            a = Gio.SimpleAction.new(n, None)
            a.connect("activate", lambda *_, f=f: f())
            self.add_action(a)
            app.set_accels_for_action(f"win.{n}", teclas)
        a = Gio.SimpleAction.new_stateful("siguiente", None, GLib.Variant("b", bool(self.datos["siguiente"])))

        def cambiar(ac, _):
            self.datos["siguiente"] = not ac.get_state().get_boolean()
            ac.set_state(GLib.Variant("b", self.datos["siguiente"]))
            self.guardar()
        a.connect("activate", cambiar)
        self.add_action(a)

    def crear_pie(self):
        """Donación y contacto, siempre en inglés. Los pagos se hacen en la web de Stripe."""
        pie = Gtk.Box(halign=Gtk.Align.CENTER, margin_top=2, margin_bottom=2)
        pie.add_css_class("caption")
        if DONAR:
            pie.append(Gtk.Label(label="Enjoying Play2TV?"))
            pie.append(Gtk.LinkButton(uri=DONAR, label="♥ Donate"))
        pie.append(Gtk.LinkButton(uri=f"mailto:{CORREO}", label="Contact", tooltip_text=CORREO))
        self.pie_enlaces = pie
        return pie

    def crear_mando(self):
        self.t_nombre = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, hexpand=True)
        self.t_nombre.add_css_class("heading")
        self.t_tiempo = Gtk.Label(xalign=1)
        self.t_tiempo.add_css_class("numeric")
        self.giro = Gtk.Spinner(visible=False)
        fila = Gtk.Box(spacing=8)
        for w in (self.giro, self.t_nombre, self.t_tiempo):
            fila.append(w)
        self.escala = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 10)
        self.escala.connect("change-value", self.arrastrar)
        self.b_atras = boton("media-seek-backward-symbolic", T("Atrás 30 segundos"), lambda: self.saltar(-30))
        self.b_pausa = boton("media-playback-pause-symbolic", T("Pausar"), self.pausa)
        self.b_adel = boton("media-seek-forward-symbolic", T("Adelante 30 segundos"), lambda: self.saltar(30))
        self.b_parar = boton("media-playback-stop-symbolic", T("Parar"), self.parar)
        botones = Gtk.Box(spacing=12)
        for b in (self.b_atras, self.b_pausa, self.b_adel, self.b_parar):
            b.add_css_class("circular")
            botones.append(b)

        self.b_mudo = Gtk.ToggleButton(icon_name="audio-volume-high-symbolic", tooltip_text=T("Silenciar"),
                                       valign=Gtk.Align.CENTER)
        self.b_mudo.add_css_class("flat")
        self.b_mudo.connect("toggled", self.mudo)
        self.vol = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
        self.vol.set_size_request(110, -1)
        self.vol.set_tooltip_text(T("Volumen"))
        self.vol.update_property([Gtk.AccessibleProperty.LABEL], [T("Volumen")])
        self.vol.connect("change-value", self.volumen)
        self.caja_vol = Gtk.Box()
        self.caja_vol.append(self.b_mudo)
        self.caja_vol.append(self.vol)

        self.d_audio, self.d_cal = Gtk.DropDown(), Gtk.DropDown.new_from_strings(
            [T("La mejor")] + [f"{c}p" for c in CALIDADES[1:]])
        self.d_audio.connect("notify::selected", self.cambiar_pistas)
        self.d_cal.connect("notify::selected", self.cambiar_pistas)
        rej = Gtk.Grid(row_spacing=8, column_spacing=12, margin_top=8, margin_bottom=8,
                       margin_start=8, margin_end=8)
        filas = [(T("Audio"), self.d_audio), (T("Calidad máxima"), self.d_cal)]
        self.d_comp = {}
        for clave, t, valores, nombres in COMPOSICION:
            self.d_comp[clave] = (crear_selector(clave, t, valores, nombres, self.d_comp)
                                  or Gtk.DropDown.new_from_strings(list(nombres)))
            self.d_comp[clave].connect("notify::selected", self.cambiar_composicion)
            filas.append((t, self.d_comp[clave]))
        self.rotulos = {}
        for i, (t, w) in enumerate(filas):
            if isinstance(w, Selector):  # lleva su propio rótulo
                self.rotulos[w] = w
                rej.attach(w, 0, i, 2, 1)
                continue
            self.rotulos[w] = Gtk.Label(label=t, xalign=0)
            rej.attach(self.rotulos[w], 0, i, 1, 1)
            rej.attach(w, 1, i, 1, 1)
        self.b_cambiar = Gtk.Button(label=T("Intercambiar imágenes"))
        self.b_cambiar.connect("clicked", lambda *_: self.recomponer(invertida=not self.senal.get("invertida")))
        rej.attach(self.b_cambiar, 0, len(filas), 2, 1)
        self.b_pistas = Gtk.MenuButton(icon_name="emblem-system-symbolic", tooltip_text=T("Imagen y sonido"),
                                       popover=Gtk.Popover(child=rej), direction=Gtk.ArrowType.UP,
                                       valign=Gtk.Align.CENTER)
        self.b_pistas.add_css_class("flat")
        centro = Gtk.CenterBox(start_widget=self.caja_vol, center_widget=botones, end_widget=self.b_pistas)
        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=10,
                       margin_bottom=12, margin_start=16, margin_end=16)
        for w in (fila, self.escala, centro):
            caja.append(w)
        self.mando = Gtk.Revealer(child=caja, transition_type=Gtk.RevealerTransitionType.SLIDE_UP)
        return self.mando

    # ---------- utilidades ----------
    def avisar(self, texto, rotulo=None, accion=None):
        t = Adw.Toast(use_markup=False, timeout=6)
        t.set_title(texto)
        if rotulo:
            t.set_button_label(rotulo)
            t.connect("button-clicked", lambda *_: accion())
        self.avisos.add_toast(t)

    def en_fondo(self, tarea, bien, mal=None, cola=True):
        def correr():
            try:
                r = tarea()
            except Exception as e:
                if isinstance(e, Fallo):
                    m = str(e)
                elif isinstance(e, OSError):
                    m = f'{T("No hay conexión con la tele")} ({e})'
                else:
                    m = f'{T("Error")}: {e}'
                GLib.idle_add(lambda: (mal or self.avisar)(m) and False)
            else:
                GLib.idle_add(lambda: bien(r) and False)
        if cola:
            self.cola.submit(correr)
        else:
            threading.Thread(target=correr, daemon=True).start()

    def guardar(self):
        try:
            listas.guardar(self.datos)
        except OSError as e:
            self.avisar(f'{T("No he podido guardar la lista")}: {e.strerror}')

    def dialogo(self, titulo, cuerpo, si, contenido=None, peligro=False):
        d = Adw.AlertDialog(heading=titulo, body=cuerpo, extra_child=contenido)
        d.add_response("no", T("Cancelar"))
        d.add_response("si", si)
        d.set_response_appearance("si", Adw.ResponseAppearance.DESTRUCTIVE if peligro
                                  else Adw.ResponseAppearance.SUGGESTED)
        if not peligro:
            d.set_default_response("si")
        d.set_close_response("no")
        return d

    def elegir_fichero(self, titulo, bien, guardar=None):
        d = Gtk.FileDialog(title=titulo)
        if guardar:
            d.set_initial_name(guardar)

        def fin(dlg, res):
            try:
                f = (dlg.save_finish if guardar else dlg.open_finish)(res)
            except GLib.Error:
                return  # cancelado
            if f and f.get_path():
                bien(f.get_path())
        (d.save if guardar else d.open)(self, None, fin)

    # ---------- teles ----------
    def rebuscar(self):
        if not self.ocupada:
            self.buscar(callada=True)
        return True

    def buscar(self, callada=False):
        if self.buscando:
            return
        self.buscando = True
        if not callada:
            self.b_buscar.set_sensitive(False)
            self.combo.set_subtitle(T("Buscando…"))

        def fin(nuevas):
            self.buscando = False
            self.b_buscar.set_sensitive(True)
            ids = {t["id"] for t in nuevas}
            if callada:  # una tele que falla una vez no desaparece: UDP pierde respuestas
                for t in self.teles:
                    if t["id"] not in ids:
                        self.ausencias[t["id"]] = self.ausencias.get(t["id"], 0) + 1
                        if self.ausencias[t["id"]] < 3:
                            nuevas.append(t)
            for i in ids:
                self.ausencias.pop(i, None)
            self.poner_teles(nuevas)

        def mal(m):
            self.buscando = False
            self.b_buscar.set_sensitive(True)
            if not callada:
                self.tele_elegida()
                self.avisar(m)
        ips = list(self.datos["ips"])
        self.en_fondo(lambda: dlna.buscar_teles(ips), fin, mal, cola=False)

    def poner_teles(self, teles):
        cambia = [(t["id"], t["etiqueta"]) for t in teles] != [(t["id"], t["etiqueta"]) for t in self.teles]
        self.teles = teles
        if cambia:
            self.interno = True
            self.combo.set_model(Gtk.StringList.new([t["etiqueta"] for t in teles]))
            ids = [t["id"] for t in teles]
            if self.datos["tele"] in ids:
                self.combo.set_selected(ids.index(self.datos["tele"]))
            self.interno = False
        self.subtitulo_tele()

    def tele(self):
        i = self.combo.get_selected()
        return self.teles[i] if i < len(self.teles) else None

    def subtitulo_tele(self):
        t = self.tele()
        self.combo.set_subtitle(t["ip"] if t else T("No encuentro ninguna. Enciéndela; seguiré buscando."))

    def tele_elegida(self, *_):
        if self.interno:
            return
        self.subtitulo_tele()
        t = self.tele()
        if t and self.datos["tele"] != t["id"]:
            self.datos["tele"] = t["id"]
            self.guardar()

    def pedir_ip(self):
        e = Adw.EntryRow(title=T("Dirección IP"))
        g = Adw.PreferencesGroup()
        g.add(e)
        d = self.dialogo(T("Añadir tele por IP…"), T("Para teles en otra red o que no aparecen solas."),
                         T("Añadir"), g)

        def valida():
            try:
                return str(ipaddress.IPv4Address(e.get_text().strip()))
            except ValueError:
                return None
        e.connect("changed", lambda *_: d.set_response_enabled("si", bool(valida())))
        d.set_response_enabled("si", False)

        def fin(_d, r):
            if r == "si" and valida():
                if valida() not in self.datos["ips"]:
                    self.datos["ips"].append(valida())
                    self.guardar()
                self.buscar()
        d.connect("response", fin)
        d.present(self)

    # ---------- señales ----------
    def pintar_lista(self):
        self.lista.remove_all()
        todas, q = self.datos["senales"], self.filtro.get_text().strip().lower()
        self.filtro.set_visible(len(todas) > 8 or bool(q))
        ven = [s for s in todas if q in s["nombre"].lower()] if q else todas
        for s in ven[:MAX_FILAS]:
            f = Adw.ActionRow(use_markup=False, title_lines=2, subtitle_lines=1)
            f.set_title(s["nombre"])  # después de use_markup: si no, falla con «&»
            sub = " + ".join(os.path.basename(u) if listas.es_local(u) else listas.nombre_de(u)
                             for u in (s["url"], s.get("segunda")) if u)
            f.set_subtitle(sub + (f' · {T("visto hasta")} {motor.hms(s["pos"])}' if s.get("pos") else ""))
            f.add_suffix(boton("document-edit-symbolic", T("Editar"), lambda s=s: self.editar(s), "flat"))
            f.add_suffix(boton("user-trash-symbolic", T("Borrar"), lambda s=s: self.borrar(s), "flat"))
            b = boton("media-playback-start-symbolic", T("Enviar a la tele"), lambda s=s: self.enviar(s),
                      "suggested-action", "circular")
            f.add_suffix(b)
            f.set_activatable_widget(b)
            self.lista.append(f)
        self.lista.set_visible(bool(ven))
        resto = len(ven) - MAX_FILAS
        self.pie.set_text(T("Hay {n} más. Escribe en el buscador para encontrarlas.").format(n=resto) if resto > 0
                          else "" if todas else T("Pega un enlace, arrastra un vídeo o importa una lista M3U."))
        self.pie.set_visible(bool(self.pie.get_text()))

    def emitir_pantalla(self):
        self.editar(base={"url": PANTALLA}, emitir=True)

    def otra_pantalla(self):
        captura.olvidar()
        self.avisar(T("La próxima vez podrás elegir qué se comparte"))

    def editar(self, senal=None, base=None, emitir=False, dos=False):
        s = senal or base or {}
        campos = {}
        g1, op = Adw.PreferencesGroup(), Adw.ExpanderRow(title=T("Opciones"))
        segunda = Adw.ExpanderRow(title=T("Segunda imagen"), subtitle=T("Vídeo pequeño en una esquina o pantalla dividida"))
        for k, t in (("nombre", T("Nombre")), ("url", T("Enlace o fichero")),
                     ("segunda", T("Enlace o fichero")), ("subs", T("Subtítulos (fichero)")),
                     ("referer", T("Referer (si la señal lo pide)")),
                     ("agente", T("User-Agent (si la señal lo pide)"))):
            texto = s.get(k) or ""
            campos[k] = e = Adw.EntryRow(title=t, text=T("Mi pantalla") if texto == PANTALLA else texto)
            if k in ("url", "segunda"):
                e.add_suffix(boton("video-display-symbolic", T("Usar mi pantalla"),
                                   lambda e=e: e.set_text(T("Mi pantalla")), "flat"))
            if k in ("url", "segunda", "subs"):
                e.add_suffix(boton("document-open-symbolic", T("Elegir fichero"),
                                   lambda e=e, t=t: self.elegir_fichero(t, e.set_text), "flat"))
            g1.add(e) if k in ("nombre", "url") else (segunda if k == "segunda" else op).add_row(e)
        elige = {}
        for clave, t, valores, nombres in COMPOSICION:
            elige[clave] = f = fila = crear_selector(clave, t, valores, nombres, elige) or Adw.ComboRow(
                title=t, model=Gtk.StringList.new(list(nombres)))
            f.set_selected(indice(s, clave, valores))
            if isinstance(f, Selector):
                for lado in ("top", "bottom", "start", "end"):
                    f.set_property(f"margin-{lado}", 10)
                fila = Adw.PreferencesRow(child=f, activatable=False, focusable=False)
                f.bind_property("visible", fila, "visible")
            g1.add(fila) if clave == "ajuste" else segunda.add_row(fila)
        segunda.set_expanded(bool(s.get("segunda")) or emitir or dos)
        g1.add(segunda)
        op.set_expanded(any(s.get(k) for k in ("subs", "referer", "agente")))
        g1.add(op)
        d = self.dialogo(T("Emitir mi pantalla") if emitir else T("Dos imágenes a la vez") if dos else T("Editar señal") if senal else T("Añadir señal"),
                         T("Llega a la tele con unos segundos de retraso. Encima puedes poner un vídeo.") if emitir else
                         T("Enlace de YouTube, MPD, M3U8, MP4… También vale el de un reproductor de Chrome."),
                         T("Enviar a la tele") if emitir or dos else T("Guardar"), g1)

        def valida(e):
            try:
                return listas.limpiar_url(e.get_text())
            except Fallo:
                return None

        def revisar(*_):
            ok = True
            for k in ("url", "segunda", "subs"):
                hay = campos[k].get_text().strip()
                v = valida(campos[k]) if hay else None
                mal = bool(hay) and (not v or (k == "subs" and not listas.es_local(v))
                                     or (k == "segunda" and v == PANTALLA == valida(campos["url"])))
                (campos[k].add_css_class if mal else campos[k].remove_css_class)("error")
                ok = ok and not mal and (k != "url" or bool(hay))
            doble, modo = bool(campos["segunda"].get_text().strip()), elige["disposicion"].get_selected()
            for clave, f in elige.items():
                f.set_visible(doble and (modo == 0 or clave not in ("esquina", "tamano", "ajuste")))
            if not doble:
                elige["ajuste"].set_visible(valida(campos["url"]) == PANTALLA)
            for f in elige.values():
                if isinstance(f, Selector):
                    f.repintar()
            d.set_response_enabled("si", ok)

        def fin(_d, r):
            url = valida(campos["url"])
            if r != "si" or not url:
                return
            n = {k: e.get_text().strip() for k, e in campos.items()}
            n["url"], n["nombre"] = url, n["nombre"] or listas.nombre_de(url)
            for k in ("segunda", "subs"):
                n[k] = valida(campos[k]) if n[k] else ""
            if n["segunda"] or url == PANTALLA:
                n.update({c: v[elige[c].get_selected()] for c, _t, v, _n in COMPOSICION})
            if senal:
                if url != senal["url"]:
                    senal.pop("pos", None)
                    senal.pop("audio", None)
                if url != senal["url"] or n["segunda"] != senal.get("segunda", ""):
                    senal.pop("invertida", None)
                senal.update(n)
            else:
                self.datos["senales"].append(n)
            self.guardar()
            self.pintar_lista()
            if emitir or dos:
                self.enviar(n)
        for k in ("url", "segunda", "subs"):
            campos[k].connect("changed", revisar)
        for k in ("disposicion", "esquina", "tamano"):
            elige[k].connect("notify::selected", revisar)
        d.connect("response", fin)
        revisar()
        d.present(self)
        self.abierto = (d, {**campos, **elige})

    def borrar(self, senal):
        pos = next(i for i, s in enumerate(self.datos["senales"]) if s is senal)
        self.datos["senales"].pop(pos)
        self.guardar()
        self.pintar_lista()

        def deshacer():
            self.datos["senales"].insert(pos, senal)
            self.guardar()
            self.pintar_lista()
        self.avisar(f'«{senal["nombre"]}» {T("borrada")}', T("Deshacer"), deshacer)

    def agregar(self, textos):
        """Añade enlaces o ficheros (también listas M3U). Devuelve las señales nuevas."""
        nuevas = []
        for t in textos:
            try:
                url = listas.limpiar_url(t)
                if listas.es_local(url) and url.lower().endswith((".m3u", ".m3u8")):
                    try:
                        nuevas += listas.leer_m3u(url)
                        continue
                    except Fallo:
                        pass  # es un vídeo HLS local
                nuevas.append({"nombre": listas.nombre_de(url), "url": url})
            except (Fallo, OSError) as e:
                self.avisar(str(e))
        if nuevas:
            self.datos["senales"] += nuevas
            self.guardar()
            self.pintar_lista()
            self.avisar(f'{T("Señales importadas:")} {len(nuevas)}')
        return nuevas

    def al_soltar(self, _d, valor, _x, _y):
        if isinstance(valor, Gdk.FileList):
            textos = [f.get_path() for f in valor.get_files() if f.get_path()]
        else:
            textos = [x for x in str(valor).splitlines() if x.strip() and not x.startswith("#")]
        self.agregar(textos)
        return bool(textos)

    def abrir_fichero(self):
        def bien(ruta):
            n = self.agregar([ruta])
            if len(n) == 1 and self.tele():
                self.enviar(n[0])
        self.elegir_fichero(T("Abrir vídeo…"), bien)

    def importar(self):
        self.elegir_fichero(T("Importar lista M3U…"), lambda r: self.agregar([r]))

    def exportar(self):
        def bien(ruta):
            try:
                listas.escribir_m3u(ruta, self.datos["senales"])
                self.avisar(T("Lista guardada"))
            except OSError as e:
                self.avisar(e.strerror)
        self.elegir_fichero(T("Exportar lista M3U…"), bien, "play2tv.m3u")

    def acerca(self):
        d = Adw.AboutDialog(application_name="Play2TV", application_icon=ID, version=VERSION,
                        comments=T("Envía señales y vídeos a las teles de tu red"), website=WEB,
                        issue_url=WEB + "/issues", developer_name="thepedrocalzado",
                        license_type=Gtk.License.MIT_X11,
                        support_url=f"mailto:{CORREO}")
        if DONAR:
            d.add_link("Donate", DONAR)
        d.present(self)

    # ---------- reproducción ----------
    def ocupar(self, si):
        self.ocupada = si
        self.giro.set_visible(si)
        self.giro.set_spinning(si)
        self.lista.set_sensitive(not si)
        self.combo.set_sensitive(not si)
        self.botones()

    def botones(self):
        libre = bool(self.emision) and not self.ocupada
        dura = bool(self.emision and self.emision.duracion)
        for b in (self.b_pausa, self.b_parar, self.b_pistas, self.caja_vol):
            b.set_sensitive(libre)
        for w in (self.b_atras, self.b_adel, self.escala):
            w.set_visible(dura)
            w.set_sensitive(libre)
        p = self.estado == "PAUSED_PLAYBACK"
        self.b_pausa.set_icon_name("media-playback-start-symbolic" if p else "media-playback-pause-symbolic")
        self.b_pausa.set_tooltip_text(T("Seguir") if p else T("Pausar"))

    def enviar(self, senal, desde=None):
        t = self.tele()
        if not t:
            return self.avisar(T("Primero elige una tele"))
        if self.ocupada:
            return
        desde = senal.get("pos", 0) if desde is None else desde
        self.apuntar()
        vieja, self.emision = self.emision, None
        self.t_nombre.set_text(f'{T("Enviando a")} {t["etiqueta"]}: {senal["nombre"]}')
        self.t_tiempo.set_text("")
        self.mando.set_reveal_child(True)
        self.ocupar(True)
        copia, calidad = dict(senal), self.datos["calidad"]

        def tarea():
            if vieja:
                vieja.cerrar()
            e = motor.Emision(t, copia, calidad)
            ini = desde if desde < e.duracion - 10 else 0
            try:
                e.lanzar(ini)
            except BaseException:
                e.cerrar()
                raise
            return e, ini, dlna.volumen(t)

        def bien(r):
            e, ini, vol = r
            self.emision, self.senal, self.estado, self.fallos, self.paradas = e, senal, "PLAYING", 0, 0
            if e.titulo and senal["nombre"] == listas.nombre_de(senal["url"]):
                e.nombre = senal["nombre"] = e.titulo
                self.guardar()
                self.pintar_lista()
            self.t_nombre.set_text(f'{e.nombre} · {t["etiqueta"]}')
            if e.duracion:
                self.escala.set_range(0, e.duracion)
            self.pintar_tiempo(ini)
            self.pintar_volumen(vol)
            self.pintar_pistas()
            if not self.cookie:
                self.cookie = self.get_application().inhibit(
                    self, Gtk.ApplicationInhibitFlags.SUSPEND, T("Enviando vídeo a la tele"))
            self.ocupar(False)
            if ini:
                self.avisar(f'{T("Sigue desde")} {motor.hms(ini)}', T("Desde el principio"),
                            lambda: self.emision is e and self.ir_a(0))

        def mal(m):
            self.terminar()
            self.avisar(m)
        self.en_fondo(tarea, bien, mal)

    def pintar_pistas(self):
        self.interno = True
        e = self.emision
        rot = [T("Automático")]
        for i, a in enumerate(e.info["audio"], 1):
            tg = a.get("tags", {})
            rot.append(" · ".join(x for x in (f'{T("Pista")} {i}', tg.get("language"),
                                              tg.get("title") or tg.get("comment")) if x))
        self.d_audio.set_model(Gtk.StringList.new(rot))
        ids = [a["index"] for a in e.info["audio"]]
        self.d_audio.set_selected(ids.index(e.audio) + 1 if e.audio in ids else 0)
        self.d_cal.set_selected(CALIDADES.index(e.calidad) if e.calidad in CALIDADES else 0)
        doble = bool(e.senal.get("segunda"))
        for clave, _t, valores, _n in COMPOSICION:
            self.d_comp[clave].set_selected(indice(e.senal, clave, valores))
        en_esquina = doble and self.d_comp["disposicion"].get_selected() == 0
        for w, si in ((self.d_audio, not e.compuesta),
                      (self.d_comp["ajuste"], en_esquina or (e.compuesta and not doble)), (self.d_comp["disposicion"], doble),
                      (self.d_comp["esquina"], en_esquina), (self.d_comp["tamano"], en_esquina),
                      (self.d_comp["sonido"], doble)):
            w.set_visible(si)
            self.rotulos[w].set_visible(si)
            if isinstance(w, Selector):
                w.repintar()
        self.b_cambiar.set_visible(doble)
        self.interno = False

    def cambiar_composicion(self, *_):
        e = self.emision
        if self.interno or self.ocupada or not e:
            return
        nuevo = {c: v[self.d_comp[c].get_selected()] for c, _t, v, _n in COMPOSICION}
        if any(v != valores[indice(e.senal, c, valores)] for (c, _t, valores, _n), v in zip(COMPOSICION, nuevo.values())):
            self.recomponer(**nuevo)

    def recomponer(self, **cambios):
        """Aplica otra disposición a lo que se está viendo y la recuerda para esta señal."""
        e = self.emision
        if self.ocupada or not e:
            return
        e.recomponer(**cambios)
        self.senal.update(cambios)
        pos = self.pos if e.duracion else 0
        if "invertida" in cambios:  # manda la otra imagen, que tiene su propio tiempo
            self.senal.pop("pos", None)
            pos = 0
        self.guardar()
        self.b_pistas.popdown()
        self.relanzar(pos)

    def cambiar_pistas(self, *_):
        e = self.emision
        if self.interno or self.ocupada or not e:
            return
        i, c = self.d_audio.get_selected(), CALIDADES[self.d_cal.get_selected()]
        audio = e.info["audio"][i - 1]["index"] if 0 < i <= len(e.info["audio"]) else None
        if (audio, c) == (e.audio, e.calidad):
            return
        e.audio, e.calidad = audio, c
        self.senal["audio"], self.datos["calidad"] = audio, c
        self.guardar()
        self.b_pistas.popdown()
        self.relanzar(self.pos if e.duracion else 0)

    def pintar_tiempo(self, pos):
        self.pos = pos
        d = self.emision.duracion
        self.t_tiempo.set_text(f"{motor.hms(pos)} / {motor.hms(d)}" if d
                               else f'{T("En directo")} · {motor.hms(pos)}')
        if d and not self.salto:
            self.escala.set_value(pos)

    def pintar_volumen(self, v):
        self.caja_vol.set_visible(v is not None)
        if v is not None and not self.t_vol:
            self.interno = True
            self.vol.set_value(v[0])
            self.b_mudo.set_active(v[1])
            self.b_mudo.set_icon_name("audio-volume-muted-symbolic" if v[1] else "audio-volume-high-symbolic")
            self.interno = False

    def volumen(self, _e, _t, valor):
        if self.t_vol:
            GLib.source_remove(self.t_vol)

        def ya():
            self.t_vol = 0
            if self.emision:
                t, v = self.emision.tele, max(0, min(100, round(valor)))
                self.en_fondo(lambda: dlna.poner_volumen(t, v), lambda _: None, cola=False)
            return False
        self.t_vol = GLib.timeout_add(150, ya)
        return False

    def mudo(self, b):
        if self.interno or not self.emision:
            return
        t, si = self.emision.tele, b.get_active()
        b.set_icon_name("audio-volume-muted-symbolic" if si else "audio-volume-high-symbolic")
        self.en_fondo(lambda: dlna.silenciar(t, si), lambda _: None, cola=False)

    def apuntar(self):
        """Recuerda por dónde va lo que se está viendo."""
        e, s = self.emision, self.senal
        if e and s and e.duracion:
            if 60 < self.pos < e.duracion - 60:
                s["pos"] = int(self.pos)
            else:
                s.pop("pos", None)
            self.guardar()

    def terminar(self):
        self.apuntar()
        self.emision = self.senal = None
        self.estado = ""
        if self.salto:
            GLib.source_remove(self.salto)
            self.salto = 0
        if self.cookie:
            self.get_application().uninhibit(self.cookie)
            self.cookie = 0
        self.mando.set_reveal_child(False)
        self.ocupar(False)
        self.pintar_lista()

    def sondear(self):
        e = self.emision
        if not e or self.ocupada or self.sondeando:
            return True
        self.sondeando = True

        def bien(par):
            r, vol = par
            self.sondeando = False
            if e is not self.emision or self.ocupada:
                return
            self.fallos = 0
            if not r["nuestra"]:
                self.soltar(T("La tele ha pasado a reproducir otra cosa"))
            elif r["estado"] in ("STOPPED", "NO_MEDIA_PRESENT"):
                self.paradas += 1
                if self.paradas >= 2:
                    self.acabada()
            else:
                self.paradas, self.estado = 0, r["estado"]
                self.pintar_tiempo(r["pos"])
                self.pintar_volumen(vol)
                self.botones()
                self.ticks += 1
                if self.ticks % 15 == 0:
                    self.apuntar()

        def mal(m):
            self.sondeando = False
            if e is self.emision and not self.ocupada:
                self.fallos += 1
                if self.fallos >= 5:
                    self.soltar(T("He perdido la conexión con la tele"))
        self.en_fondo(lambda: (e.estado(), dlna.volumen(e.tele)), bien, mal, cola=False)
        return True

    def acabada(self):
        e, s = self.emision, self.senal
        final = e.duracion and self.pos >= e.duracion - 15
        todas = self.datos["senales"]
        i = next((i for i, x in enumerate(todas) if x is s), len(todas))
        self.soltar(None if final else T("Se ha parado en la tele"))
        if final and self.datos["siguiente"] and i + 1 < len(todas):
            self.enviar(todas[i + 1])

    def soltar(self, texto):
        e = self.emision
        self.terminar()
        if texto:
            self.avisar(texto)
        self.en_fondo(lambda: e.cerrar(False), lambda _: None)

    def pausa(self):
        e, p = self.emision, self.estado == "PAUSED_PLAYBACK"
        if not e or self.ocupada:
            return
        self.ocupar(True)

        def bien(_):
            self.estado = "PLAYING" if p else "PAUSED_PLAYBACK"
            self.ocupar(False)

        def mal(m):
            self.ocupar(False)
            self.avisar(m)
        self.en_fondo(e.seguir if p else e.pausar, bien, mal)

    def parar(self):
        e = self.emision
        self.ocupar(True)
        self.en_fondo(e.cerrar, lambda _: self.terminar(), lambda m: (self.terminar(), self.avisar(m)))

    def saltar(self, delta):
        self.ir_a(self.pos + delta)

    def arrastrar(self, _e, _t, valor):
        if self.salto:
            GLib.source_remove(self.salto)

        def ya():
            self.salto = 0
            self.ir_a(valor)
            return False
        self.salto = GLib.timeout_add(700, ya)
        return False

    def ir_a(self, seg):
        e = self.emision
        if e and e.duracion and not self.ocupada:
            self.relanzar(max(0, min(seg, e.duracion - 5)))

    def relanzar(self, seg):
        e = self.emision
        self.pintar_tiempo(seg)
        self.ocupar(True)

        def bien(_):
            self.estado = "PLAYING"
            if e.duracion:
                self.escala.set_range(0, e.duracion)
            self.pintar_pistas()
            self.ocupar(False)
        self.en_fondo(lambda: e.lanzar(seg), bien, self.soltar)

    def al_cerrar(self, *_):
        if self.ocupada:
            self.avisar(T("Espera a que termine la orden en curso"))
            return True
        if not self.emision:
            return False
        d = self.dialogo(T("¿Cerrar y parar el vídeo?"),
                         T("El vídeo pasa por este PC: si cierras, se corta en la tele."),
                         T("Cerrar y parar"), peligro=True)

        def fin(_d, r):
            if r == "si" and self.emision:
                e = self.emision
                self.ocupar(True)

                def salir(*_):
                    self.terminar()
                    self.destroy()
                self.en_fondo(e.cerrar, salir, salir)
        d.connect("response", fin)
        d.present(self)
        return True


class App(Adw.Application):
    def __init__(self, **k):
        k.setdefault("flags", Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        super().__init__(application_id=ID, **k)

    def do_activate(self):
        (self.get_active_window() or Ventana(self)).present()

    def do_command_line(self, orden):
        self.do_activate()
        textos = orden.get_arguments()[1:]
        if textos:
            base = orden.get_cwd() or os.getcwd()
            self.get_active_window().agregar(
                [t if "://" in t else os.path.join(base, t) for t in textos])
        return 0


def abrir(textos=()):
    GLib.set_prgname(ID)
    GLib.set_application_name("Play2TV")
    return App().run(["play2tv", *textos])
