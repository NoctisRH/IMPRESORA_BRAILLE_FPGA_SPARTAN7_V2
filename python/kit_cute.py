"""Kit gráfico «cute» para Tkinter, solo con Pillow.

Tkinter no tiene esquinas redondeadas, sombras ni degradados. Aquí se dibujan
con Pillow (a 3x y reducido, para bordes suaves) y el TEXTO se pone encima con
la fuente nativa de Tk, para que se vea nítido.

Piezas:
    Caja        tarjeta redondeada con sombra suave; sus hijos van en .body
    Boton       botón píldora con degradado, ícono, hover, foco y teclado
    Mosaico     tarjeta de estadística con degradado, ícono y valor grande
    icono()     íconos lineales dibujados (sin archivos ni fuentes extra)
"""
from __future__ import annotations

import math
import tkinter as tk

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageTk
except Exception:          # sin Pillow el panel cae al diseño anterior
    Image = None

E = 3  # sobremuestreo

PAGE = '#eaf5ff'
CARD = '#ffffff'
BORDE = '#d3e8f8'
INK = '#183a57'
HEAD = '#123a5e'
MUTED = '#6a8399'
AZUL = '#1a86c8'
SOMBRA = (40, 110, 170)

FUENTE = 'Segoe UI'
F_TIT = (FUENTE, 13, 'bold')
F_SUB = (FUENTE, 9)
F_BTN = (FUENTE, 10, 'bold')
F_VAL = (FUENTE, 17, 'bold')
F_TXT = (FUENTE, 10)

# Paletas de los botones: (arriba, abajo, texto, ícono)
ESTILOS = {
    'turquesa': ('#4fd3c4', '#1aa9b5', '#ffffff', '#ffffff'),
    'azul': ('#2f9fd8', '#176fa8', '#ffffff', '#ffffff'),
    'rojo': ('#ffe1e3', '#ffcdd2', '#b3262f', '#d32f2f'),
    'suave': ('#f4faff', '#e3f1fc', '#1d5f92', '#1d78b8'),
    'blanco': ('#ffffff', '#f3f9ff', '#1d5f92', '#1d78b8'),
    'activo': ('#e3f5ff', '#cdeafc', '#0f5b8f', '#1679b8'),
    'transparente': ('#eef6fd', '#eef6fd', '#355c7d', '#4f7ea6'),
    'apagado': ('#f1f4f7', '#e7ecf1', '#9aa9b6', '#a9b6c2'),
}


def _rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mezcla(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _degradado(w, h, arriba, abajo, horizontal=False):
    a, b = _rgb(arriba), _rgb(abajo)
    if horizontal:
        fila = Image.new('RGB', (w, 1))
        fila.putdata([_mezcla(a, b, x / max(1, w - 1)) for x in range(w)])
        return fila.resize((w, h))
    col = Image.new('RGB', (1, h))
    col.putdata([_mezcla(a, b, y / max(1, h - 1)) for y in range(h)])
    return col.resize((w, h))


_CACHE = {}


def redondeado(w, h, radio, relleno, borde=None, fondo=PAGE, sombra=0, grad=None, grosor=1,
               horizontal=False):
    """Imagen RGB w×h: rectángulo redondeado (con sombra opcional) sobre ``fondo``.

    V35.1: la sombra se difumina a 1/2 de resolución (antes a 3x: era lo lento)
    y los resultados se guardan en caché.
    """
    clave = (w, h, radio, relleno, borde, fondo, sombra, grad, grosor, horizontal)
    hit = _CACHE.get(clave)
    if hit is not None:
        return hit
    base = Image.new('RGB', (w, h), _rgb(fondo))
    S = sombra
    caja = (S, max(0, S - 1), w - S - 1, h - S - 2) if S else (0, 0, w - 1, h - 1)
    if S:
        q = 2
        m = Image.new('L', (max(1, w // q), max(1, h // q)), 0)
        ImageDraw.Draw(m).rounded_rectangle((caja[0] / q, (caja[1] + 3) / q, caja[2] / q, (caja[3] + 3) / q),
                                            radio / q, fill=70)
        m = m.filter(ImageFilter.GaussianBlur(max(1, S * 0.55 / q * 1.0))).resize((w, h), Image.BILINEAR)
        base.paste(Image.new('RGB', (w, h), SOMBRA), (0, 0), m)
    # cuerpo a 3x solo en una máscara (bordes suaves)
    mascara = Image.new('L', (w * E, h * E), 0)
    ImageDraw.Draw(mascara).rounded_rectangle([v * E for v in caja], radio * E, fill=255)
    mascara = mascara.resize((w, h), Image.LANCZOS)
    cuerpo = _degradado(w, h, grad[0], grad[1], horizontal) if grad else Image.new('RGB', (w, h), _rgb(relleno))
    base.paste(cuerpo, (0, 0), mascara)
    if borde:
        linea = Image.new('L', (w * E, h * E), 0)
        ImageDraw.Draw(linea).rounded_rectangle([v * E for v in caja], radio * E, outline=255, width=grosor * E)
        base.paste(Image.new('RGB', (w, h), _rgb(borde)), (0, 0), linea.resize((w, h), Image.LANCZOS))
    res = (base, caja)
    if len(_CACHE) > 400:
        _CACHE.clear()
    _CACHE[clave] = res
    return res


# =============================================================================
# Íconos lineales (dibujados a mano con primitivas)
# =============================================================================
_ICONOS = {}


def icono(nombre, tam=20, color='#1d78b8', grosor=None):
    """Imagen RGBA cuadrada con el ícono ``nombre`` (en caché)."""
    clave = (nombre, tam, color, grosor)
    if clave not in _ICONOS:
        _ICONOS[clave] = _icono(nombre, tam, color, grosor)
    return _ICONOS[clave]


def _icono(nombre, tam, color, grosor):
    Z = tam * 4
    im = Image.new('RGBA', (Z, Z), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = _rgb(color) + (255,)
    g = grosor or max(2, Z // 11)
    u = Z / 24.0

    def P(x, y):
        return (x * u, y * u)

    def linea(*pts, w=g):
        d.line([P(*p) for p in pts], fill=c, width=w, joint='curve')
        for p in (pts[0], pts[-1]):
            x, y = P(*p)
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=c)

    def rect(x0, y0, x1, y1, r=2, relleno=False):
        d.rounded_rectangle((*P(x0, y0), *P(x1, y1)), r * u, outline=None if relleno else c,
                            fill=c if relleno else None, width=g)

    def circ(x, y, r, relleno=False, w=g):
        d.ellipse((*P(x - r, y - r), *P(x + r, y + r)), outline=None if relleno else c,
                  fill=c if relleno else None, width=w)

    def arco(x, y, r, a0, a1, w=g):
        d.arc((*P(x - r, y - r), *P(x + r, y + r)), a0, a1, fill=c, width=w)

    if nombre == 'editar':
        rect(3, 5, 17, 21, 3)
        linea((10, 15), (20, 5))
        linea((18, 3), (22, 7))
    elif nombre == 'engrane':
        circ(12, 12, 3.2)
        for k in range(8):
            a = k * math.pi / 4
            linea((12 + 6.2 * math.cos(a), 12 + 6.2 * math.sin(a)), (12 + 9 * math.cos(a), 12 + 9 * math.sin(a)), w=g + 2)
        circ(12, 12, 6.6)
    elif nombre == 'micro':
        rect(9, 3, 15, 14, 3)
        arco(12, 11, 6, 0, 180)
        linea((12, 17), (12, 21))
        linea((8.5, 21), (15.5, 21))
    elif nombre == 'llave':
        circ(7.5, 12, 4)
        linea((11.5, 12), (21, 12))
        linea((18, 12), (18, 15.5))
        linea((21, 12), (21, 15))
    elif nombre == 'nube':
        forma = Image.new('L', (Z, Z), 0)
        fd = ImageDraw.Draw(forma)
        def nube(k):
            fd.ellipse((*P(3 + k, 10 + k), *P(11 - k, 19 - k)), fill=255 if k == 0 else 0)
            fd.ellipse((*P(7 + k, 5 + k), *P(17 - k, 15.5 - k)), fill=255 if k == 0 else 0)
            fd.ellipse((*P(13 + k, 9 + k), *P(21 - k, 19 - k)), fill=255 if k == 0 else 0)
            fd.rectangle((*P(7, 13 + k), *P(17, 19 - k)), fill=255 if k == 0 else 0)
        nube(0)
        k2 = g / u
        nube(k2)
        im.paste(Image.new('RGBA', (Z, Z), c), (0, 0), forma)
    elif nombre == 'capas':
        for dy in (0, 4.5, 9):
            d.polygon([P(12, 4 + dy), P(21, 8 + dy), P(12, 12 + dy), P(3, 8 + dy)], outline=c, width=g)
    elif nombre == 'puntos':
        for i in range(3):
            for j in range(3):
                circ(6 + 6 * i, 6 + 6 * j, 1.7, relleno=True)
    elif nombre == 'rejilla':
        rect(3, 3, 21, 21, 2.5)
        for v in (9, 15):
            linea((v, 3.5), (v, 20.5))
            linea((3.5, v), (20.5, v))
    elif nombre == 'reloj':
        circ(12, 13.5, 7.5)
        linea((12, 13.5), (12, 9.5))
        linea((12, 13.5), (15, 15))
        linea((10, 3.5), (14, 3.5))
        linea((18.5, 6.5), (20, 5))
    elif nombre == 'brillo':
        for (x, y, r) in ((10, 13, 7), (18.5, 6, 3.2)):
            d.polygon([P(x, y - r), P(x + r * .28, y - r * .28), P(x + r, y), P(x + r * .28, y + r * .28),
                       P(x, y + r), P(x - r * .28, y + r * .28), P(x - r, y), P(x - r * .28, y - r * .28)],
                      outline=c, width=g)
    elif nombre == 'impresora':
        rect(7, 3, 17, 8, 1)
        rect(3, 8, 21, 17, 3)
        rect(7, 14, 17, 21, 1)
        circ(17.5, 11, .8, relleno=True)
    elif nombre == 'pausa':
        circ(12, 12, 10, relleno=True)
        d.rounded_rectangle((*P(8.8, 7.5), *P(10.8, 16.5)), u, fill=(255, 255, 255, 255))
        d.rounded_rectangle((*P(13.2, 7.5), *P(15.2, 16.5)), u, fill=(255, 255, 255, 255))
    elif nombre == 'ojo':
        arco(12, 17.33, 11.33, 208, 332)
        arco(12, 6.67, 11.33, 28, 152)
        circ(12, 12, 3.4)
    elif nombre == 'play':
        d.polygon([P(7, 4), P(19, 12), P(7, 20)], outline=c, width=g)
    elif nombre == 'lupa_mas' or nombre == 'lupa_menos':
        circ(10.5, 10.5, 6.5)
        linea((15.5, 15.5), (21, 21))
        linea((7.5, 10.5), (13.5, 10.5))
        if nombre == 'lupa_mas':
            linea((10.5, 7.5), (10.5, 13.5))
    elif nombre == 'expandir':
        for (a, b, cc) in (((3, 9), (3, 3), (9, 3)), ((15, 3), (21, 3), (21, 9)),
                           ((21, 15), (21, 21), (15, 21)), ((9, 21), (3, 21), (3, 15))):
            linea(a, b, cc)
    elif nombre == 'check':
        linea((5, 12.5), (10, 17.5), (19.5, 6.5))
    elif nombre == 'giro':
        arco(12, 12, 8, -60, 230, w=g + 1)
    elif nombre == 'arena':
        linea((6, 3), (18, 3))
        linea((6, 21), (18, 21))
        d.line([P(7, 3), P(7, 6), P(17, 18), P(17, 21)], fill=c, width=g, joint='curve')
        d.line([P(17, 3), P(17, 6), P(7, 18), P(7, 21)], fill=c, width=g, joint='curve')
    elif nombre == 'documento':
        d.polygon([P(5, 3), P(14, 3), P(19, 8), P(19, 21), P(5, 21)], outline=c, width=g)
        linea((8.5, 12), (15.5, 12))
        linea((8.5, 16), (15.5, 16))
    elif nombre == 'imagen':
        rect(3, 5, 21, 19, 3)
        circ(8.5, 9.5, 1.6, relleno=True)
        linea((4, 17.5), (10, 12), (14, 15.5), (17, 13), (20.5, 16.5))
    elif nombre == 'nota':
        linea((9, 17), (9, 5), (19, 3), (19, 15))
        circ(7, 17.5, 2.6, relleno=True)
        circ(17, 15.5, 2.6, relleno=True)
    elif nombre == 'detener':
        d.rounded_rectangle((*P(6, 6), *P(18, 18)), 2.5 * u, fill=c)
    elif nombre == 'mas':
        for x in (6, 12, 18):
            circ(x, 12, 1.9, relleno=True)
    elif nombre == 'chevron':
        linea((6, 9), (12, 15), (18, 9))
    elif nombre == 'izq':
        linea((15, 5), (8, 12), (15, 19))
    elif nombre == 'der':
        linea((9, 5), (16, 12), (9, 19))
    elif nombre == 'texto':
        linea((5, 6), (19, 6))
        linea((12, 6), (12, 19))
    elif nombre == 'cola':
        for y in (6, 12, 18):
            circ(5, y, 1.5, relleno=True)
            linea((9, y), (20, y))
    return im.resize((tam, tam), Image.LANCZOS)


def _foto(master, im):
    return ImageTk.PhotoImage(im, master=master)


class Flujo(tk.Frame):
    """Contenedor que acomoda sus hijos en renglones (como texto que se ajusta)."""

    def __init__(self, master, sep=6, **kw):
        super().__init__(master, **kw)
        self._avx_propio = True
        self._sep = sep
        self._hijos = []
        self._ultimo = None
        self.bind('<Configure>', lambda e: self._acomodar())

    def agregar(self, w):
        self._hijos.append(w)
        self.after_idle(self._acomodar)
        return w

    def _acomodar(self):
        ancho = self.winfo_width()
        if ancho < 20:
            ancho = 400
        x = y = alto_fila = 0
        for w in self._hijos:
            ww, hh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + ww > ancho:
                x = 0
                y += alto_fila + self._sep
                alto_fila = 0
            w.place(x=x, y=y)
            x += ww + self._sep
            alto_fila = max(alto_fila, hh)
        total = y + alto_fila
        if total != self._ultimo:
            self._ultimo = total
            self.configure(height=max(1, total))


# =============================================================================
class Caja(tk.Canvas):
    """Tarjeta redondeada con sombra. Los widgets se colocan en ``self.body``.

    alto_auto=True: la altura sigue al contenido. Si no, la decide el gestor
    de geometría (grid/pack con expand) y el contenido se estira.
    """

    def __init__(self, master, fondo=PAGE, relleno=CARD, borde=BORDE, radio=18, sombra=7, pad=14,
                 alto_auto=True, grad=None, ancho_auto=False, **kw):
        super().__init__(master, bg=fondo, highlightthickness=0, bd=0, **kw)
        self._avx_propio = True
        self._cfg = (fondo, relleno, borde, radio, sombra, grad)
        self._off = sombra + pad
        self._auto = alto_auto
        self._auto_w = ancho_auto
        self.body = tk.Frame(self, bg=relleno if not grad else grad[0])
        self.body._avx_propio = True
        self._fondo = self.create_image(0, 0, anchor='nw')
        self._win = self.create_window(self._off, self._off - 1, window=self.body, anchor='nw')
        self._tam = None
        self._pend = None
        self.bind('<Configure>', self._programar)
        if alto_auto or ancho_auto:
            self.body.bind('<Configure>', self._seguir_contenido, add='+')

    def _seguir_contenido(self, _e=None):
        if self._auto:
            alto = self.body.winfo_reqheight() + 2 * self._off
            if int(self.cget('height')) != alto:
                self.configure(height=alto)
        if self._auto_w:
            ancho = self.body.winfo_reqwidth() + 2 * self._off
            if int(self.cget('width')) != ancho:
                self.configure(width=ancho)

    def _programar(self, _e=None):
        if self._pend is not None:
            try:
                self.after_cancel(self._pend)
            except Exception:
                pass
        self._pend = self.after(40, self._render)

    def _render(self):
        self._pend = None
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 20 or Image is None:
            return
        if not self._auto_w:
            self.itemconfigure(self._win, width=max(10, w - 2 * self._off))
        if not self._auto:
            self.itemconfigure(self._win, height=max(10, h - 2 * self._off))
        if self._tam == (w, h):
            return
        self._tam = (w, h)
        fondo, relleno, borde, radio, sombra, grad = self._cfg
        im, _ = redondeado(w, h, radio, relleno, borde, fondo, sombra, grad)
        self._img = _foto(self, im)
        self.itemconfigure(self._fondo, image=self._img)


class Boton(tk.Canvas):
    """Botón píldora con degradado, ícono y texto (1 o 2 renglones).

    Accesible: recibe foco con Tab, se activa con Enter o Espacio y muestra
    un anillo de foco. ``alto`` fijo; el ancho se adapta o se estira.
    """

    def __init__(self, master, texto, comando=None, icono_nombre=None, estilo='suave', alto=40,
                 ancho=None, fondo=CARD, radio=None, tam_icono=18, fuente=F_BTN, **kw):
        self._f = fuente
        lineas = texto.split('\n')
        try:
            import tkinter.font as tkfont
            f = tkfont.Font(master, font=fuente)
            medida = max(f.measure(l) for l in lineas)
        except Exception:
            medida = 8 * max(len(l) for l in lineas)
        natural = medida + (tam_icono + 12 if icono_nombre else 0) + 34
        super().__init__(master, bg=fondo, highlightthickness=0, bd=0, height=alto,
                         width=ancho or natural, cursor='hand2', takefocus=1, **kw)
        self._avx_propio = True
        self.texto = texto
        self.comando = comando
        self._icono = icono_nombre
        self._estilo = estilo
        self._fondo = fondo
        self._radio = radio if radio is not None else (alto // 2 if alto <= 44 else 16)
        self._ti = tam_icono
        self._estado = 'normal'
        self._seleccionado = False
        self._cache = {}
        self._img_item = self.create_image(0, 0, anchor='nw')
        self._ico_item = self.create_image(0, 0, anchor='w')
        self._txt_item = self.create_text(0, 0, anchor='w', text=texto, font=fuente, justify='left')
        self.bind('<Configure>', lambda e: self._render())
        self.bind('<Enter>', lambda e: self._poner('hover'))
        self.bind('<Leave>', lambda e: self._poner('normal'))
        self.bind('<ButtonPress-1>', lambda e: self._poner('press'))
        self.bind('<ButtonRelease-1>', self._soltar)
        self.bind('<FocusIn>', lambda e: self._render())
        self.bind('<FocusOut>', lambda e: self._render())
        self.bind('<Return>', lambda e: self.invocar())
        self.bind('<space>', lambda e: self.invocar())

    def configurar(self, texto=None, estilo=None, icono_nombre=None, seleccionado=None):
        if texto is not None:
            self.texto = texto
            self.itemconfigure(self._txt_item, text=texto)
        if estilo is not None:
            self._estilo = estilo
        if icono_nombre is not None:
            self._icono = icono_nombre
        if seleccionado is not None:
            self._seleccionado = seleccionado
        self._render()

    def configure(self, cnf=None, **kw):
        r = super().configure(cnf, **kw)
        if 'state' in kw:
            self.configurar()
        return r

    config = configure

    def _apagado(self):
        try:
            return str(self.cget('state')) == 'disabled'
        except Exception:
            return False

    def invocar(self):
        if self.comando and not self._apagado():
            self.comando()

    def _soltar(self, e):
        dentro = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        self._poner('hover' if dentro else 'normal')
        if dentro:
            self.focus_set()
            self.invocar()

    def _poner(self, estado):
        self._estado = estado
        self._render()

    def _render(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10 or h < 10 or Image is None:
            return
        estilo = 'activo' if self._seleccionado and self._estilo in ('suave', 'blanco', 'transparente') else self._estilo
        if self._apagado():
            estilo = 'apagado'
        if estilo == 'activo' and self._estilo == 'transparente':
            estilo = 'blanco'
        arriba, abajo, txt, col_ico = ESTILOS[estilo]
        if self._estado == 'hover':
            arriba, abajo = _hex(_mezcla(_rgb(arriba), (255, 255, 255), .18)), _hex(_mezcla(_rgb(abajo), (255, 255, 255), .12))
        elif self._estado == 'press':
            arriba, abajo = abajo, _hex(_mezcla(_rgb(abajo), (0, 0, 0), .08))
        foco = self.focus_displayof() is self
        clave = (w, h, arriba, abajo, foco, self._seleccionado)
        if clave not in self._cache:
            borde = AZUL if foco else ('#8fcbef' if self._seleccionado else
                                       ('#cfe6f7' if estilo in ('suave', 'blanco', 'activo') else None))
            if self._estilo == 'transparente' and not self._seleccionado and not foco:
                borde = None
            im, _ = redondeado(w, h, min(self._radio, h // 2), arriba, borde, self._fondo, 0,
                               grad=(arriba, abajo), grosor=2 if foco else 1)
            if len(self._cache) > 6:
                self._cache.clear()
            self._cache[clave] = _foto(self, im)
        self.itemconfigure(self._img_item, image=self._cache[clave])
        x = 16
        if self._icono:
            clave_i = (self._icono, self._ti, col_ico)
            if getattr(self, '_ico_clave', None) != clave_i:
                self._ico = _foto(self, icono(self._icono, self._ti, col_ico))
                self._ico_clave = clave_i
            self.itemconfigure(self._ico_item, image=self._ico)
            self.coords(self._ico_item, x, h / 2)
            x += self._ti + 10
        else:
            self.itemconfigure(self._ico_item, image='')
        self.itemconfigure(self._txt_item, fill=txt)
        # centrar el bloque ícono+texto
        bb = self.bbox(self._txt_item)
        ancho_txt = (bb[2] - bb[0]) if bb else 0
        bloque = (self._ti + 10 if self._icono else 0) + ancho_txt
        x0 = max(12, (w - bloque) / 2)
        if self._icono:
            self.coords(self._ico_item, x0, h / 2)
            x0 += self._ti + 10
        self.coords(self._txt_item, x0, h / 2)


def _hex(rgb):
    return '#%02x%02x%02x' % rgb


class Mosaico(tk.Canvas):
    """Estadística: degradado suave, ícono, etiqueta y valor (StringVar)."""

    def __init__(self, master, etiqueta, variable, icono_nombre, grad, color, fondo=PAGE, alto=74, **kw):
        super().__init__(master, bg=fondo, highlightthickness=0, bd=0, height=alto, width=170, **kw)
        self._avx_propio = True
        self._cfg = (grad, color, fondo, icono_nombre)
        self._bg = self.create_image(0, 0, anchor='nw')
        self._ic = self.create_image(0, 0, anchor='center')
        self._lab = self.create_text(0, 0, anchor='w', text=etiqueta, font=(FUENTE, 10, 'bold'), fill=HEAD)
        self._val = self.create_text(0, 0, anchor='w', text=variable.get(), font=F_VAL, fill=color)
        variable.trace_add('write', lambda *_: self.itemconfigure(self._val, text=variable.get()))
        self._tam = None
        self.bind('<Configure>', lambda e: self._render())

    def _render(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or Image is None or self._tam == (w, h):
            return
        self._tam = (w, h)
        grad, color, fondo, nombre = self._cfg
        im, caja = redondeado(w, h, 16, grad[0], '#ffffff', fondo, 5, grad=grad, grosor=1)
        self._img = _foto(self, im)
        self.itemconfigure(self._bg, image=self._img)
        cy = (caja[1] + caja[3]) / 2
        self._ico = _foto(self, icono(nombre, 26, color))
        self.itemconfigure(self._ic, image=self._ico)
        self.coords(self._ic, caja[0] + 30, cy)
        self.coords(self._lab, caja[0] + 56, cy - 11)
        self.coords(self._val, caja[0] + 56, cy + 11)


def pildora(texto, fondo, letra, icono_nombre=None, alto=26, base=CARD):
    """Imagen de una etiqueta de estado (sin texto; el texto lo pone Tk)."""
    import tkinter.font as tkfont
    try:
        ancho = tkfont.Font(font=(FUENTE, 9, 'bold')).measure(texto)
    except Exception:
        ancho = 7 * len(texto)
    w = ancho + (30 if icono_nombre else 18) + 4
    im, _ = redondeado(w, alto, alto // 2, fondo, None, base, 0)
    if icono_nombre:
        im = im.convert('RGBA')
        im.alpha_composite(icono(icono_nombre, 14, letra), (9, (alto - 14) // 2))
    return im.convert('RGB'), w
