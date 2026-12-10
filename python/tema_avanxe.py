"""Tema visual AVANXE para la aplicación Braille + Dibujo (Equipo 3).

Solo cambia la APARIENCIA: colores, fuentes, barra superior, menú lateral,
tarjetas, desplazamiento con barra/rueda del ratón, nieve animada y consola.
No modifica ninguna función de control, protocolo UART, Braille, dibujo ni
simulación. Únicamente LEE el estado (conexión, posición, progreso).

Si algo del tema fallara, la aplicación sigue funcionando con el aspecto original.
Paleta tomada de la web: https://noctisrh.github.io/plotter-avanxe-bluetoothV2/
"""
from __future__ import annotations

import math
import random
import re
import tkinter as tk
from pathlib import Path
from tkinter import ttk
import tkinter.font as tkfont

ASSETS = Path(__file__).resolve().parent / 'assets'

# --- Paleta de la web AVANXE -------------------------------------------------
PAGE = '#eaf5ff'      # fondo general
CARD = '#ffffff'      # tarjetas / paneles
LINE = '#cfe5f6'      # bordes suaves
LINE2 = '#b5d7ed'     # bordes de botones y campos
INK = '#173852'       # texto principal
HEAD = '#133b63'      # títulos de tarjeta
MUTED = '#647f96'
BLUE = '#1377bd'
BLUE_H = '#1787c8'
FOCUS = '#73c9f9'
NAV = '#0c3556'       # menú lateral
NAV_H = '#15507f'
NAV_TXT = '#cfe8fb'
GRAD = ('#0e4c79', '#1a80ac', '#55b5d9')   # degradado de la barra superior
CONSOLE_BG = '#0b2239'
CONSOLE_FG = '#a6f4dc'
OK = '#0ba888'
WARN = '#f0a531'
IDLE = '#9aafc0'
PILL_BG = '#e2f2ff'   # títulos "cute" de las tarjetas
PILL_LINE = '#b9dcf5'

TITULO = 'Plotter Braille'
SUBTITULO = 'EQUIPO 3  ·  PROYECTO FINAL'
ETIQUETAS = ('FPGA', 'UART', 'Bluetooth')
ALTO_BARRA = 104

TAB_ICONOS = [  # (palabra clave del texto original, icono, texto corto)
    ('Control', '⌂', 'Control y G-code'),
    ('Movimiento', '✥', 'Movimiento manual'),
    ('Braille', '⠿', 'Braille'),
    ('Dibujo', '✎', 'Dibujo relieve'),
    ('Calibración', '⚙', 'Calibración'),
    ('Simulación', '▶', 'Simulación'),
]
PRIMARIOS = ('Conectar', 'Habilitar X/Y', 'Iniciar cola', 'Imprimir Braille', 'Iniciar dibujo',
             'Procesar imagen', 'Generar vista previa', 'Guardar configuración')


def _familia(root, opciones):
    disponibles = set(tkfont.families(root))
    for f in opciones:
        if f in disponibles:
            return f
    return None


def _hex(c):
    c = c.lstrip('#')
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _mezcla(a, b, t):
    a, b = _hex(a), _hex(b)
    t = min(1.0, max(0.0, t))
    return '#%02x%02x%02x' % tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def _redondeado(x0, y0, x1, y1, r):
    return (x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
            x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0)


def _foto(app, nombre):
    try:
        return tk.PhotoImage(master=app, file=str(ASSETS / nombre))
    except Exception:
        return None


# =============================================================================
# Nieve animada (barra superior y menú lateral)
# =============================================================================
class Nieve:
    """Copos que caen dentro de un Canvas.

    Se dibujan con óvalos y líneas (no con texto) porque es mucho más rápido en
    Tk, y se mueven según el tiempo real para que la velocidad sea constante.
    """

    def __init__(self, canvas, cantidad, colores, tam=(1.2, 2.6), vel=(14, 34), **_):
        self.c = canvas
        self.copos = []
        rnd = random.Random()
        for n in range(cantidad):
            etiqueta = f'nv{id(self)}_{n}'
            color = rnd.choice(colores)
            r = rnd.uniform(*tam)
            if rnd.random() < 0.28:          # copito de 6 brazos
                r *= 2.2
                for k in range(3):
                    a = math.pi * k / 3
                    dx, dy = math.cos(a) * r, math.sin(a) * r
                    canvas.create_line(-dx, -dy, dx, dy, fill=color, width=1, tags=('nieve', etiqueta))
            else:
                canvas.create_oval(-r, -r, r, r, fill=color, outline='', tags=('nieve', etiqueta))
            self.copos.append({'tag': etiqueta, 'x': None, 'y': None, 'u': rnd.uniform(0, 1),
                               'w': rnd.uniform(0, 1), 'v': rnd.uniform(*vel),
                               'fase': rnd.uniform(0, 6.3), 'amp': rnd.uniform(4, 12),
                               'cx': 0.0, 'cy': 0.0})

    def paso(self, t, dt):
        try:
            w, h = self.c.winfo_width(), self.c.winfo_height()
        except tk.TclError:
            return
        if w < 5 or h < 5:
            return
        mover = self.c.move
        for f in self.copos:
            if f['x'] is None:
                f['x'], f['y'] = f['u'] * w, f['w'] * h
            f['y'] += f['v'] * dt
            if f['y'] > h + 8:
                f['y'] = -8
                f['x'] = random.uniform(0, w)
            nx = f['x'] + math.sin(t * 0.8 + f['fase']) * f['amp']
            ny = f['y']
            if nx != f['cx'] or ny != f['cy']:
                mover(f['tag'], nx - f['cx'], ny - f['cy'])
                f['cx'], f['cy'] = nx, ny


# =============================================================================
# 1) Estilo ttk: se aplica ANTES de construir la interfaz original
# =============================================================================
def preparar_estilo(app: tk.Tk):
    st = ttk.Style(app)
    try:
        st.theme_use('clam')
    except tk.TclError:
        pass

    fam = _familia(app, ('Segoe UI', 'Inter', 'Helvetica Neue', 'Helvetica', 'Arial')) or 'TkDefaultFont'
    fam_b = _familia(app, ('Segoe UI Semibold', 'Segoe UI')) or fam
    fam_s = _familia(app, ('Segoe UI Symbol', 'Segoe UI Emoji', 'DejaVu Sans')) or fam
    for nombre, tam in (('TkDefaultFont', 10), ('TkTextFont', 10), ('TkMenuFont', 10),
                        ('TkHeadingFont', 10), ('TkCaptionFont', 11), ('TkSmallCaptionFont', 9)):
        try:
            tkfont.nametofont(nombre).configure(family=fam, size=tam)
        except tk.TclError:
            pass
    app._avx_fuentes = {
        'base': (fam, 10), 'bold': (fam_b, 10, 'bold'), 'boton': (fam_b, 9, 'bold'),
        'titulo': (fam_b, 20, 'bold'), 'sub': (fam, 9), 'subt': (fam_b, 9, 'bold'),
        'chip': (fam_b, 9, 'bold'), 'tab': (fam_b, 10), 'mini': (fam_b, 8, 'bold'),
        'card': (fam_b, 10, 'bold'), 'badge': (fam_b, 9, 'bold'), 'simbolo': fam_s,
    }
    F = app._avx_fuentes

    app.configure(bg=PAGE)
    app.option_add('*Toplevel.background', PAGE)
    app.option_add('*TCombobox*Listbox.background', CARD)
    app.option_add('*TCombobox*Listbox.foreground', INK)
    app.option_add('*TCombobox*Listbox.selectBackground', BLUE_H)
    app.option_add('*TCombobox*Listbox.selectForeground', '#ffffff')
    app.option_add('*TCombobox*Listbox.font', F['base'])

    st.configure('.', background=PAGE, foreground=INK, font=F['base'], bordercolor=LINE2,
                 lightcolor=CARD, darkcolor=LINE, troughcolor='#e1f0fb',
                 selectbackground=BLUE_H, selectforeground='#ffffff', focuscolor=FOCUS,
                 insertcolor=INK)
    st.configure('TFrame', background=PAGE)
    st.configure('Card.TFrame', background=CARD)
    st.configure('TLabel', background=PAGE, foreground=INK)
    st.configure('Card.TLabel', background=CARD, foreground=INK)

    # Tarjetas (LabelFrame) como los paneles de la web
    st.configure('TLabelframe', background=CARD, bordercolor=LINE, lightcolor=CARD,
                 darkcolor=CARD, relief='solid', borderwidth=1, padding=(12, 8, 12, 12),
                 labelmargins=(8, 0, 8, 2))
    st.configure('TLabelframe.Label', background=CARD, foreground=HEAD, font=F['card'])

    # Botones
    st.configure('TButton', background='#e2f3fe', foreground='#155082', bordercolor=LINE2,
                 lightcolor='#eef9ff', darkcolor='#d5ecfc', font=F['boton'], padding=(11, 6),
                 focuscolor='#e2f3fe', relief='flat')
    st.map('TButton',
           background=[('disabled', '#eef3f7'), ('pressed', '#b9e0f8'), ('active', '#cbe9fc')],
           lightcolor=[('pressed', '#b9e0f8'), ('active', '#d9f0ff')],
           darkcolor=[('pressed', '#b9e0f8'), ('active', '#c3e5fb')],
           bordercolor=[('focus', BLUE_H)],
           foreground=[('disabled', '#9db3c4')])
    st.configure('Primary.TButton', background='#0e8bd0', foreground='#ffffff', bordercolor='#0b78bd',
                 lightcolor='#16a3db', darkcolor='#0875c4', focuscolor='#0e8bd0')
    st.map('Primary.TButton',
           background=[('disabled', '#9cc9e4'), ('pressed', '#075d9f'), ('active', '#0a7ec4')],
           lightcolor=[('pressed', '#075d9f'), ('active', '#209ed5')],
           darkcolor=[('pressed', '#075d9f'), ('active', '#075d9f')],
           foreground=[('disabled', '#eef6fb')])
    st.configure('Danger.TButton', background='#ffe7ea', foreground='#a33a43', bordercolor='#f1b4bb',
                 lightcolor='#fff5f5', darkcolor='#ffe2e5', focuscolor='#ffe7ea')
    st.map('Danger.TButton',
           background=[('pressed', '#ffc9d1'), ('active', '#ffd8df')],
           lightcolor=[('active', '#ffe3e8')], darkcolor=[('active', '#ffd2d9')],
           bordercolor=[('focus', '#d9737e')])

    # Campos
    campo = dict(fieldbackground='#f9fcff', foreground='#163c5f', bordercolor=LINE2,
                 lightcolor='#f9fcff', darkcolor='#f9fcff', insertcolor=INK, padding=(6, 4))
    st.configure('TEntry', **campo)
    st.map('TEntry', bordercolor=[('focus', BLUE_H)], lightcolor=[('focus', '#d7f0ff')],
           fieldbackground=[('disabled', '#eef3f7')])
    st.configure('TCombobox', background='#e2f3fe', arrowcolor=BLUE, arrowsize=13, **campo)
    st.map('TCombobox', bordercolor=[('focus', BLUE_H)], lightcolor=[('focus', '#d7f0ff')],
           fieldbackground=[('readonly', '#f9fcff')], selectbackground=[('readonly', '#f9fcff')],
           selectforeground=[('readonly', '#163c5f')], background=[('active', '#cbe9fc')])

    # Casillas
    for nombre, fondo in (('TCheckbutton', PAGE), ('Card.TCheckbutton', CARD)):
        st.configure(nombre, background=fondo, foreground=INK, indicatorbackground='#ffffff',
                     indicatorforeground=BLUE, upperbordercolor=LINE2, lowerbordercolor=LINE2,
                     focuscolor=fondo, indicatormargin=(0, 0, 6, 0))
        st.map(nombre, background=[('active', fondo)],
               indicatorbackground=[('pressed', '#d7f0ff'), ('selected', '#e8f6ff')],
               upperbordercolor=[('selected', BLUE_H)], lowerbordercolor=[('selected', BLUE_H)])
    st.configure('Footer.TCheckbutton', background='#dcecf8', foreground='#36607f', font=F['sub'],
                 indicatorbackground='#ffffff', indicatorforeground=BLUE, focuscolor='#dcecf8')
    st.map('Footer.TCheckbutton', background=[('active', '#dcecf8')])

    st.configure('Horizontal.TProgressbar', background=BLUE_H, troughcolor='#e1f0fb',
                 bordercolor=LINE, lightcolor='#2aa7e6', darkcolor=BLUE)
    # Barra de desplazamiento delgada y redondeada a la vista
    st.configure('Avx.Vertical.TScrollbar', background='#a9d4f1', troughcolor=PAGE,
                 bordercolor=PAGE, lightcolor='#bfe0f6', darkcolor='#9ccbec',
                 arrowcolor=BLUE, arrowsize=11, gripcount=0)
    st.map('Avx.Vertical.TScrollbar', background=[('pressed', '#5fb1e4'), ('active', '#7fc2ec')])
    st.configure('TScrollbar', background='#dbeefb', troughcolor=PAGE, bordercolor=LINE,
                 arrowcolor=BLUE, lightcolor='#e8f6ff', darkcolor='#cfe5f6')

    # Menú lateral (pestañas verticales, estilo panel de impresora 3D)
    st.configure('TNotebook', background=NAV, bordercolor=PAGE, lightcolor=PAGE, darkcolor=PAGE,
                 tabposition='wn', tabmargins=(0, 46, 0, 0), padding=0)
    st.configure('TNotebook.Tab', background=NAV, foreground=NAV_TXT, bordercolor=NAV,
                 lightcolor=NAV, darkcolor=NAV, padding=(18, 11), font=F['tab'], width=20,
                 anchor='w', focuscolor=NAV)
    st.map('TNotebook.Tab',
           background=[('selected', BLUE_H), ('active', NAV_H)],
           foreground=[('selected', '#ffffff'), ('active', '#ffffff')],
           lightcolor=[('selected', BLUE_H), ('active', NAV_H)],
           darkcolor=[('selected', BLUE_H), ('active', NAV_H)],
           bordercolor=[('selected', BLUE_H)],
           focuscolor=[('selected', BLUE_H), ('active', NAV_H)],
           expand=[('selected', (0, 0, 0, 0))])
    st.configure('Footer.TLabel', background='#dcecf8', foreground='#4f7593', font=F['sub'],
                 padding=(14, 5))
    return st


# =============================================================================
# 2) Decoración posterior: recorre los widgets ya construidos
# =============================================================================
def _tiene_estilo(w):
    try:
        return bool(str(w.cget('style')))
    except tk.TclError:
        return True


def _pastilla_pil(master, ancho, alto, d):
    """Pastilla e insignia con bordes suavizados (Pillow, 4x y reducción)."""
    try:
        from PIL import Image, ImageDraw, ImageTk
        E = 4
        bg = Image.new('RGBA', (ancho * E, alto * E), _hex(CARD) + (255,))
        dr = ImageDraw.Draw(bg)
        dr.rounded_rectangle((E, E, ancho * E - E - 1, alto * E - E - 1), radius=(alto * E) // 2 - E,
                             fill=_hex(PILL_BG) + (255,), outline=_hex(PILL_LINE) + (255,), width=E + 1)
        dr.ellipse((4 * E, 4 * E, (4 + d) * E, (4 + d) * E), fill=_hex(BLUE_H) + (255,))
        img = bg.resize((ancho, alto), Image.LANCZOS)
        return ImageTk.PhotoImage(img, master=master)
    except Exception:
        return None


def titulo_cute(app, lf):
    """Cambia el texto plano de una tarjeta por una 'pastilla' con insignia."""
    if getattr(lf, '_avx_titulo', False):
        return
    try:
        texto = str(lf.cget('text')).strip()
    except tk.TclError:
        return
    if not texto:
        return
    F = app._avx_fuentes
    m = re.match(r'^(\d+)\s*[.)]\s*(.+)$', texto)
    insignia, cuerpo = (m.group(1), m.group(2)) if m else ('❄', texto)
    f_txt = tkfont.Font(app, font=F['card'])
    alto = max(28, f_txt.metrics('linespace') + 12)   # alto de la pastilla
    sup, inf = 10, 8                                    # aire arriba y abajo de la pastilla
    d = alto - 8                                        # diámetro de la insignia
    ancho = 4 + d + 10 + f_txt.measure(cuerpo) + 18
    c = tk.Canvas(lf, width=ancho, height=alto + sup + inf, bg=CARD, highlightthickness=0, bd=0)
    c._avx_propio = True
    yc = sup + alto / 2
    img = _pastilla_pil(c, ancho, alto, d)
    if img is not None:
        c._avx_img = img
        c.create_image(0, sup, anchor='nw', image=img)
    else:   # sin Pillow: dibujo simple
        c.create_polygon(*_redondeado(1, sup + 1, ancho - 1, sup + alto - 1, alto // 2 - 1),
                         smooth=True, fill=PILL_BG, outline=PILL_LINE)
        c.create_oval(4, sup + 4, 4 + d, sup + 4 + d, fill=BLUE_H, outline='')
    if m:
        c.create_text(4 + d / 2, yc, text=insignia, fill='#ffffff', font=F['badge'])
    else:
        c.create_text(4 + d / 2, yc, text=insignia, fill='#ffffff', font=(F['simbolo'], 9))
    c.create_text(4 + d + 10, yc, anchor='w', text=cuerpo, fill=HEAD, font=F['card'])
    try:
        lf.configure(labelwidget=c)
        lf._avx_titulo = True
    except tk.TclError:
        c.destroy()


def estilizar_arbol(app, w, en_tarjeta=False):
    try:
        clase = w.winfo_class()
    except tk.TclError:
        return
    try:
        if clase == 'TLabelframe':
            en_tarjeta = True
            titulo_cute(app, w)
        elif clase in ('TFrame', 'TLabel', 'TCheckbutton') and en_tarjeta and not _tiene_estilo(w):
            w.configure(style='Card.' + clase)
        elif clase == 'TButton' and not _tiene_estilo(w):
            texto = str(w.cget('text'))
            if 'STOP' in texto or 'DESHABILITAR' in texto or texto.startswith('Cancelar'):
                w.configure(style='Danger.TButton')
            elif any(texto.startswith(p) for p in PRIMARIOS):
                w.configure(style='Primary.TButton')
        elif clase == 'Text':
            if w is getattr(app, 'log_text', None):
                fam = _familia(app, ('Cascadia Mono', 'Consolas', 'DejaVu Sans Mono')) or 'TkFixedFont'
                w.configure(bg=CONSOLE_BG, fg=CONSOLE_FG, insertbackground=CONSOLE_FG,
                            selectbackground='#1f5a86', selectforeground='#ffffff',
                            relief='flat', bd=0, padx=12, pady=10, highlightthickness=1,
                            highlightbackground='#173f63', highlightcolor='#2b6c9c',
                            font=(fam, 9))
            else:
                w.configure(bg='#fbfdff', fg=INK, insertbackground=INK, relief='flat', bd=0,
                            padx=10, pady=8, highlightthickness=1, highlightbackground=LINE,
                            highlightcolor=FOCUS, selectbackground='#cde9fb', selectforeground=INK)
        elif clase == 'Canvas' and not getattr(w, '_avx_propio', False):
            w.configure(bg='#ffffff', highlightthickness=1, highlightbackground=LINE,
                        highlightcolor=LINE)
    except tk.TclError:
        pass
    for hijo in w.winfo_children():
        if getattr(hijo, '_avx_propio', False):
            continue
        estilizar_arbol(app, hijo, en_tarjeta)


def _renombrar_pestanas(app):
    nb = app.tabs
    for tab_id in nb.tabs():
        texto = nb.tab(tab_id, 'text')
        for clave, icono, corto in TAB_ICONOS:
            if clave in texto:
                nb.tab(tab_id, text=f'{icono}   {corto}')
                break


# =============================================================================
# 3) Desplazamiento: cada pestaña dentro de un Canvas con barra y rueda del ratón
# =============================================================================
def hacer_pestanas_desplazables(app):
    """Envuelve cada pestaña en un contenedor con scroll SIN mover sus widgets.

    Tk permite que una ventana de Canvas sea hija de un ancestro del Canvas, así
    que el Frame original de cada pestaña (hijo del Notebook) se muestra dentro de
    un Canvas también hijo del Notebook. Los widgets y funciones no cambian.
    Para que el botón B3 de la FPGA siga reconociendo la pestaña Braille/Dibujo,
    Notebook.select() devuelve el Frame original, como antes.
    """
    nb = app.tabs
    select_original = nb.select
    nb._avx_select_original = select_original
    actual = select_original()
    envolturas = {}          # ruta del frame -> envoltura
    frames = {}              # ruta de la envoltura -> frame

    for tab_id in list(nb.tabs()):
        frame = nb.nametowidget(tab_id)
        texto = nb.tab(tab_id, 'text')
        try:
            env = ttk.Frame(nb, style='TFrame')
            canvas = tk.Canvas(env, bg=PAGE, highlightthickness=0, bd=0, yscrollincrement=24)
            canvas._avx_propio = True
            barra = ttk.Scrollbar(env, orient='vertical', command=canvas.yview,
                                  style='Avx.Vertical.TScrollbar')
            canvas.configure(yscrollcommand=barra.set)
            barra.pack(side='right', fill='y', padx=(0, 2), pady=2)
            canvas.pack(side='left', fill='both', expand=True)
        except Exception:
            continue                      # esta pestaña se queda sin scroll, intacta
        nb.insert(tab_id, env, text=texto)
        try:
            nb.forget(frame)
            ventana = canvas.create_window(0, 0, window=frame, anchor='nw')
            frame.lift(env)
        except Exception:
            # Restaurar la pestaña original exactamente donde estaba
            try:
                canvas.delete('all')
                nb.insert(str(env), frame, text=texto)
            except Exception:
                pass
            try:
                nb.forget(env)
                env.destroy()
            except Exception:
                pass
            continue
        env._avx = {'canvas': canvas, 'ventana': ventana, 'frame': frame, 'barra': barra, 'alto': 0}
        envolturas[str(frame)] = env
        frames[str(env)] = frame

        def ajustar(_e=None, env=env):
            d = env._avx
            c = d['canvas']
            try:
                cw, ch = c.winfo_width(), c.winfo_height()
                if cw < 10 or ch < 10:
                    return
                req = d['frame'].winfo_reqheight()
                alto = max(req, ch)
                c.itemconfigure(d['ventana'], width=cw, height=alto)
                c.configure(scrollregion=(0, 0, cw, alto))
                d['alto'] = req
                if req <= ch:
                    c.yview_moveto(0)
            except tk.TclError:
                pass
        env._avx['ajustar'] = ajustar
        canvas.bind('<Configure>', ajustar, add='+')

    if not envolturas:
        return
    if actual and str(actual) in envolturas:
        select_original(envolturas[str(actual)])

    def select(tab_id=None):
        if tab_id is None:
            sel = select_original()
            return str(frames.get(str(sel), sel)) if sel else sel
        return select_original(envolturas.get(str(tab_id), tab_id))
    nb.select = select
    app._avx_envolturas = envolturas

    def envoltura_actual():
        try:
            return nb.nametowidget(select_original())
        except Exception:
            return None

    # El contenido puede crecer (mostrar/ocultar vistas previas): revisión ligera periódica.
    def vigilar():
        env = envoltura_actual()
        if env is not None and hasattr(env, '_avx'):
            try:
                if env._avx['frame'].winfo_reqheight() != env._avx['alto']:
                    env._avx['ajustar']()
            except tk.TclError:
                pass
        try:
            app.after(400, vigilar)
        except tk.TclError:
            pass
    app.after(400, vigilar)
    def al_cambiar(_e=None):
        env = envoltura_actual()
        if env is not None and hasattr(env, '_avx'):
            env._avx['ajustar']()
    nb.bind('<<NotebookTabChanged>>', lambda e: app.after_idle(al_cambiar), add='+')

    PROPIOS = ('Text', 'Listbox', 'TCombobox', 'Spinbox', 'TSpinbox', 'Scrollbar', 'TScrollbar')

    def rueda(e):
        w = e.widget
        if not isinstance(w, tk.Misc):
            return
        try:
            if w.winfo_class() in PROPIOS:
                return
            env = envoltura_actual()
            if env is None or not hasattr(env, '_avx'):
                return
            d = env._avx
            ruta = str(w)
            if not (ruta == str(d['canvas']) or ruta.startswith(str(d['frame']) + '.')
                    or ruta == str(d['frame'])):
                return
            if d['frame'].winfo_reqheight() <= d['canvas'].winfo_height():
                return
            if getattr(e, 'num', None) == 4:
                pasos = -2
            elif getattr(e, 'num', None) == 5:
                pasos = 2
            else:
                pasos = -2 if e.delta > 0 else 2
            d['canvas'].yview_scroll(pasos, 'units')
        except tk.TclError:
            pass
    app.bind_all('<MouseWheel>', rueda, add='+')
    app.bind_all('<Button-4>', rueda, add='+')
    app.bind_all('<Button-5>', rueda, add='+')


# =============================================================================
# 4) Barra superior
# =============================================================================
_ARCHIVOS_FUENTE = {
    'regular': ('segoeui.ttf', 'DejaVuSans.ttf'),
    'semibold': ('seguisb.ttf', 'segoeuib.ttf', 'DejaVuSans-Bold.ttf'),
    'bold': ('segoeuib.ttf', 'DejaVuSans-Bold.ttf'),
    'simbolo': ('seguisym.ttf', 'DejaVuSans.ttf'),
}
_cache_fuentes = {}


def _fuente_pil(app, tipo, puntos):
    """Fuente TrueType para Pillow con el mismo tamaño en pantalla que Tk (o None)."""
    try:
        px = max(6, round(puntos * app.winfo_fpixels('1p')))
    except Exception:
        px = round(puntos * 1.33)
    clave = (tipo, px)
    if clave in _cache_fuentes:
        return _cache_fuentes[clave]
    fuente = None
    try:
        from PIL import ImageFont
        for nombre in _ARCHIVOS_FUENTE[tipo]:
            try:
                fuente = ImageFont.truetype(nombre, px)
                break
            except OSError:
                continue
    except Exception:
        fuente = None
    _cache_fuentes[clave] = fuente
    return fuente


def _cargar_rgba(nombre):
    from PIL import Image
    return Image.open(ASSETS / nombre).convert('RGBA')


class BarraSuperior(tk.Canvas):
    """Degradado + textos fijos + personaje "horneados" en UNA imagen (rápida).

    Encima solo quedan los textos que cambian (estado/posición) y la nieve.
    Si no hay Pillow o las fuentes, se dibuja con elementos normales de Tk.
    """

    def __init__(self, app):
        super().__init__(app, height=ALTO_BARRA, highlightthickness=0, bd=0, bg=GRAD[0])
        self._avx_propio = True
        self.app = app
        self.F = app._avx_fuentes
        self._fondo = None
        self._clave_fondo = None
        self._pendiente = None
        self._caja = (0, 0, 0, 0)
        self._conectado = False
        self._f_sub = tkfont.Font(self, font=self.F['sub'])
        self._f_mini = tkfont.Font(self, font=self.F['mini'])
        self.img_desc = _foto(app, 'personajes_desconectado.png')
        self.img_conn = _foto(app, 'miku_conectado.png')
        self._ancho_img = max((i.width() for i in (self.img_desc, self.img_conn) if i), default=0)
        self.bind('<Configure>', self._al_redimensionar)
        self._crear_items()
        self.nieve = Nieve(self, 16, ('#e3f4fe', '#c6e8fa', '#a6d8f4'))
        self.tag_raise('frente')          # la nieve pasa detrás del texto
        self.after(250, self._actualizar)

    def _crear_items(self):
        F = self.F
        self.i_fondo = self.create_image(0, 0, anchor='nw')
        # Elementos "estáticos" (solo se usan si no se pudo hornear la imagen)
        self.i_marca = self.create_text(40, ALTO_BARRA / 2, text='✎', fill='#ffffff',
                                        font=(F['titulo'][0], 32), angle=23, tags=('frente', 'fijo'))
        self.i_titulo = self.create_text(82, ALTO_BARRA / 2 - 13, anchor='w', fill='#ffffff',
                                         font=F['titulo'], text=TITULO, tags=('frente', 'fijo'))
        self.i_sub = self.create_text(84, ALTO_BARRA / 2 + 18, anchor='w', fill='#d2f1ff',
                                      font=F['subt'], text=SUBTITULO, tags=('frente', 'fijo'))
        self.i_panel = self.create_polygon(0, 0, 0, 0, 0, 0, smooth=True, fill='', outline='#9ed8f6',
                                           tags=('fijo',))
        self.i_personaje = self.create_image(0, 0, anchor='e', tags=('frente', 'fijo'))
        # Elementos dinámicos
        self.i_led = self.create_oval(0, 0, 0, 0, fill=IDLE, outline='', tags=('frente',))
        self.i_conn = self.create_text(0, 0, anchor='w', fill='#ffffff', font=F['chip'], text='',
                                       tags=('frente',))
        self.i_estado = self.create_text(0, 0, anchor='e', fill='#d2f1ff', font=F['chip'], text='',
                                         tags=('frente',))
        self.i_pos = self.create_text(0, 0, anchor='w', fill='#e6f6ff', font=F['sub'], text='',
                                      tags=('frente',))
        self.i_mode = self.create_text(0,0,anchor='w',fill='#ffffff',font=F['chip'],text='Modo: Braille',tags=('frente',))
        self.i_sep1 = self.create_line(0,0,0,0,fill='#b7e6f7',width=1,tags=('frente',))
        self.i_sep2 = self.create_line(0,0,0,0,fill='#b7e6f7',width=1,tags=('frente',))
        self.i_barra_fondo = self.create_rectangle(0, 0, 0, 0, fill='#0d4a78', outline='', tags=('frente',))
        self.i_barra = self.create_rectangle(0, 0, 0, 0, fill='#ffd166', outline='', tags=('frente',))
        self.i_pills = []

    def _al_redimensionar(self, _e=None):
        if self._pendiente:
            self.after_cancel(self._pendiente)
        self._pendiente = self.after(60, self._maquetar)

    def _caja_estado(self, w, h):
        derecha = w - (self._ancho_img + 30 if self._ancho_img else 18)
        ancho = min(800, int(w * .54)) if w > 1100 else 350
        izquierda = derecha - ancho
        if izquierda < 330:
            return (0, 0, 0, 0)
        return (izquierda, 14, derecha, h - 14)

    # --- fondo horneado -----------------------------------------------------
    def _hornear(self, w, h):
        from PIL import Image, ImageDraw, ImageTk
        f_tit = _fuente_pil(self.app, 'bold', self.F['titulo'][1])
        f_sub = _fuente_pil(self.app, 'semibold', self.F['subt'][1])
        f_pill = _fuente_pil(self.app, 'semibold', self.F['mini'][1])
        f_sim = _fuente_pil(self.app, 'simbolo', 30)
        if not (f_tit and f_sub and f_pill):
            raise RuntimeError('sin fuentes TrueType')
        # degradado diagonal
        peq = Image.new('RGB', (64, 8))
        px = peq.load()
        c0, c1, c2 = (_hex(c) for c in GRAD)
        for x in range(64):
            for y in range(8):
                t = min(1.0, max(0.0, (x / 63) * 0.9 + (y / 7) * 0.1))
                a, b, u = (c0, c1, t / .55) if t < .55 else (c1, c2, (t - .55) / .45)
                px[x, y] = tuple(int(i + (j - i) * u) for i, j in zip(a, b))
        img = peq.resize((w, h), Image.BILINEAR).convert('RGBA')
        # capa de dibujo a 2x para bordes suaves
        S = 2
        capa = Image.new('RGBA', (w * S, h * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(capa)
        x0, y0, x1, y1 = self._caja_estado(w, h)
        if x1 > x0:
            d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), radius=16 * S,
                                fill=(255, 255, 255, 30), outline=(185, 233, 255, 130), width=S)
        img = Image.alpha_composite(img, capa.resize((w, h), Image.LANCZOS))
        d = ImageDraw.Draw(img)
        # ✎ inclinado como en la web
        if f_sim is not None:
            caja = Image.new('RGBA', (90, 90), (0, 0, 0, 0))
            ImageDraw.Draw(caja).text((45, 45), '✎', font=f_sim, fill=(255, 255, 255, 255), anchor='mm')
            caja = caja.rotate(23, resample=Image.BICUBIC).crop((5, 0, 90, 90))
            img.alpha_composite(caja, (0, max(0, int(h / 2 - 45))))
        d.text((82, h / 2 - 13), TITULO, font=f_tit, fill=(255, 255, 255), anchor='lm')
        d.text((84, h / 2 + 18), SUBTITULO, font=f_sub, fill=(210, 241, 255), anchor='lm')
        # Pastillas FPGA · UART · Bluetooth
        x = max(82 + d.textlength(TITULO, font=f_tit), 84 + d.textlength(SUBTITULO, font=f_sub)) + 28
        limite = (x0 - 16) if x1 > x0 else (w - self._ancho_img - 40)
        capa = Image.new('RGBA', (w * S, h * S), (0, 0, 0, 0))
        dc = ImageDraw.Draw(capa)
        textos = []
        for texto in ETIQUETAS:
            ancho = d.textlength(texto, font=f_pill) + 26
            if x + ancho > limite:
                break
            dc.rounded_rectangle((x * S, (h / 2 - 12) * S, (x + ancho) * S, (h / 2 + 12) * S),
                                 radius=12 * S, outline=(185, 233, 255, 235), width=int(1.4 * S),
                                 fill=(255, 255, 255, 18))
            textos.append((x + ancho / 2, texto))
            x += ancho + 8
        img = Image.alpha_composite(img, capa.resize((w, h), Image.LANCZOS))
        d = ImageDraw.Draw(img)
        for cx, texto in textos:
            d.text((cx, h / 2), texto, font=f_pill, fill=(234, 248, 255), anchor='mm')
        # Personaje (Teto y Miku / Miku con gorrito)
        nombre = 'miku_conectado.png' if self._conectado else 'personajes_desconectado.png'
        if w > 700:
            try:
                p = _cargar_rgba(nombre)
                img.alpha_composite(p, (w - 18 - p.width, int(h / 2 - p.height / 2)))
            except Exception:
                pass
        self._fondo = ImageTk.PhotoImage(img.convert('RGB'), master=self)
        self.itemconfigure(self.i_fondo, image=self._fondo)
        self.itemconfigure('fijo', state='hidden')
        for it in self.i_pills:
            self.delete(it)
        self.i_pills = []
        self.delete('grad')

    def _fondo_simple(self, w, h):
        """Sin Pillow: degradado con rectángulos y textos de Tk."""
        self.delete('grad')
        paso = 3
        for x in range(0, w, paso):
            t = x / max(1, w)
            col = _mezcla(GRAD[0], GRAD[1], t / .55) if t < .55 else _mezcla(GRAD[1], GRAD[2], (t - .55) / .45)
            self.create_rectangle(x, 0, x + paso, h, fill=col, outline='', tags='grad')
        self.tag_lower('grad')
        self.itemconfigure('fijo', state='normal')
        x0, y0, x1, y1 = self._caja_estado(w, h)
        if x1 > x0:
            self.coords(self.i_panel, *_redondeado(x0, y0, x1, y1, 12))
        else:
            self.itemconfigure(self.i_panel, state='hidden')
        self.coords(self.i_personaje, w - 18, h / 2)
        img = self.img_conn if self._conectado else self.img_desc
        if img is not None:
            self.itemconfigure(self.i_personaje, image=img, state='normal' if w > 700 else 'hidden')
        for it in self.i_pills:
            self.delete(it)
        self.i_pills = []
        caja_t, caja_s = self.bbox(self.i_titulo), self.bbox(self.i_sub)
        x = max(caja_t[2] if caja_t else 300, caja_s[2] if caja_s else 300) + 28
        limite = (x0 - 16) if x1 > x0 else (w - self._ancho_img - 40)
        for texto in ETIQUETAS:
            ancho = self._f_mini.measure(texto) + 26
            if x + ancho > limite:
                break
            self.i_pills.append(self.create_polygon(*_redondeado(x, h / 2 - 12, x + ancho, h / 2 + 12, 12),
                                                    smooth=True, fill='', outline='#b9e9ff', tags=('frente',)))
            self.i_pills.append(self.create_text(x + ancho / 2, h / 2, text=texto, fill='#eaf8ff',
                                                 font=self.F['mini'], tags=('frente',)))
            x += ancho + 8

    def _dibujar_fondo(self, w, h):
        clave = (w, h, self._conectado)
        if clave == self._clave_fondo:
            return
        self._clave_fondo = clave
        try:
            self._hornear(w, h)
        except Exception:
            self._fondo = None
            self.itemconfigure(self.i_fondo, image='')
            self._fondo_simple(w, h)
        self.tag_raise('frente')

    def _maquetar(self):
        self._pendiente = None
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 60)
        x0, y0, x1, y1 = self._caja_estado(w, h)
        self._caja = (x0, y0, x1, y1)
        self._dibujar_fondo(w, h)
        visible = 'normal' if x1 > x0 else 'hidden'
        for it in (self.i_led, self.i_conn, self.i_estado, self.i_pos, self.i_mode, self.i_sep1, self.i_sep2):
            self.itemconfigure(it, state=visible)
        if x1 > x0:
            tercio=(x1-x0)/3
            self.coords(self.i_led,x0+15,y0+23,x0+25,y0+33)
            self.coords(self.i_conn,x0+32,y0+27)
            self.coords(self.i_pos,x0+tercio+12,y0+30)
            self.coords(self.i_mode,x0+2*tercio+18,y0+30)
            self.coords(self.i_estado,x1-14,y1-15)
            self.coords(self.i_sep1,x0+tercio,y0+9,x0+tercio,y1-13)
            self.coords(self.i_sep2,x0+2*tercio,y0+9,x0+2*tercio,y1-13)
            self.coords(self.i_barra_fondo, x0 + 16, y1 - 14, x1 - 14, y1 - 9)
        self._actualizar(reprogramar=False)

    def _ajustar(self, texto, ancho, f):
        if f.measure(texto) <= ancho:
            return texto
        while texto and f.measure(texto + '…') > ancho:
            texto = texto[:-1]
        return texto + '…'

    def _actualizar(self, reprogramar=True):
        try:
            app = self.app
            conectado = getattr(app, 'serial_port', None) is not None
            if conectado != self._conectado:
                self._conectado = conectado
                self._dibujar_fondo(max(self.winfo_width(), 200), max(self.winfo_height(), 60))
            progreso = None
            if getattr(app, 'impresion_braille', False):
                estado = 'IMPRIMIENDO BRAILLE'
                total = len(getattr(app, 'trabajo_braille', []) or [])
                if total:
                    progreso = getattr(app, 'paso_braille', 0) / total
            elif getattr(app, 'dibujo_activo', False):
                estado = 'DIBUJANDO'
                total = len(getattr(app, '_dibujo_trazos', []) or [])
                if total:
                    progreso = getattr(app, '_dibujo_indice', 0) / total
            elif getattr(app, 'job_running', False):
                estado = 'EJECUTANDO G-CODE'
            elif getattr(app, '_dib_procesando', False):
                estado = 'PROCESANDO IMAGEN'
            elif getattr(app, 'audio_activo', False):
                estado = 'GRABANDO VOZ'
            elif conectado and getattr(app, 'pending', None) is not None:
                estado = 'ESPERANDO FPGA'
            elif conectado:
                estado = 'EN ESPERA'
            else:
                estado = 'SIN CONEXIÓN'
            if progreso is not None:
                progreso = min(1.0, max(0.0, progreso))
                estado += f'  {progreso * 100:.0f}%'
            referenciada = getattr(app, 'position_known', False)
            led = (WARN if estado != 'EN ESPERA' else OK) if conectado else IDLE
            x0, y0, x1, y1 = self._caja
            ancho = max(60, (x1 - x0) - 32)
            pos = app.pos_var.get() if hasattr(app, 'pos_var') else ''
            try:
                pestana_actual = app.tabs.tab(app.tabs.select(),'text')
            except Exception:
                pestana_actual = ''
            nuevos = (led, conectado, estado, pos, referenciada, progreso, self._caja, pestana_actual)   # incluye el ancho del panel
            if nuevos != getattr(self, '_ultimo_estado', None):   # solo redibuja si cambió
                self._ultimo_estado = nuevos
                self.itemconfigure(self.i_led, fill=led)
                self.itemconfigure(self.i_conn, text='CONECTADO' if conectado else 'DESCONECTADO')
                self.itemconfigure(self.i_estado, text=estado,
                                   fill='#ffe6a8' if progreso is not None else '#d2f1ff')
                self.itemconfigure(self.i_pos, text=self._ajustar(pos, max(90, (x1-x0)/3-22), self._f_sub),
                                   fill='#e6f6ff' if referenciada else '#ffe0a3')
                try:
                    actual=app.tabs.tab(app.tabs.select(),'text').lower()
                    modo=('Braille' if 'braille' in actual else 'Dibujo' if 'dibujo' in actual else 'Control')
                except Exception:
                    modo='Braille'
                self.itemconfigure(self.i_mode,text='Modo: '+modo)
                activo = 'normal' if (progreso is not None and x1 > x0) else 'hidden'
                self.itemconfigure(self.i_barra_fondo, state=activo)
                self.itemconfigure(self.i_barra, state=activo)
                if progreso is not None and x1 > x0:
                    largo = (x1 - 14) - (x0 + 16)
                    self.coords(self.i_barra, x0 + 16, y1 - 14, x0 + 16 + largo * progreso, y1 - 9)
        except Exception:
            pass
        if reprogramar:
            try:
                self.after(400, self._actualizar)
            except tk.TclError:
                pass


# =============================================================================
# 5) Menú lateral propio: degradado, selección translúcida animada, Miku y nieve
# =============================================================================
MENU_GRAD = ('#0e4c79', '#0d4068', '#0b2b49')   # arriba → abajo
MIKU_OPACIDAD = 0.55


class MenuLateral(tk.Canvas):
    """Cubre la columna de pestañas del Notebook y la reemplaza visualmente.

    Al hacer clic selecciona la pestaña real del Notebook (todo sigue igual por
    dentro). Si algo falla, quedan visibles las pestañas normales de ttk.
    """
    ARRIBA = 52

    def __init__(self, app):
        super().__init__(app, bg=MENU_GRAD[1], highlightthickness=0, bd=0, cursor='hand2')
        self._avx_propio = True
        self.app = app
        self.nb = app.tabs
        self.sel_orig = getattr(self.nb, '_avx_select_original', self.nb.select)
        self.F = app._avx_fuentes
        f = tkfont.Font(self, font=self.F['tab'])
        self.alto_item = f.metrics('linespace') + 24
        self._miku_src = None
        try:
            im = _cargar_rgba('miku_lateral.png')
            if MIKU_OPACIDAD < 1:
                im.putalpha(im.getchannel('A').point(lambda v: int(v * MIKU_OPACIDAD)))
            self._miku_src = im
        except Exception:
            pass
        self._clave = None
        self._fondo = None
        self._img_sel = None
        self._img_hover = None
        self._y_sel = None
        self._anim = None
        self.indice = 0
        self.hover = -1
        self.i_fondo = self.create_image(0, 0, anchor='nw')
        self.i_hover = self.create_image(0, -100, anchor='nw', state='hidden')
        self.i_sel = self.create_image(0, -100, anchor='nw')
        self.i_titulo = self.create_text(22, 26, anchor='w', text='PANEL DE CONTROL', fill='#7fb4da',
                                         font=self.F['mini'], tags=('fijo',))
        self.items = []
        self.nieve = Nieve(self, 10, ('#d7ecfb', '#a9d5f2', '#86bfe6'))
        self.bind('<Button-1>', self._clic)
        self.bind('<Motion>', self._mover)
        self.bind('<Leave>', lambda e: self._poner_hover(-1))
        self.bind('<MouseWheel>', lambda e: 'break')

    # --- datos de pestañas ----------------------------------------------------
    def _pestanas(self):
        out = []
        for tid in self.nb.tabs():
            texto = str(self.nb.tab(tid, 'text'))
            partes = texto.split(None, 1)
            if len(partes) == 2 and len(partes[0]) == 1:
                out.append((tid, partes[0], partes[1]))
            else:
                out.append((tid, '', texto))
        return out

    def _indice_actual(self):
        sel = str(self.sel_orig())
        for i, tid in enumerate(self.nb.tabs()):
            if str(tid) == sel:
                return i
        return 0

    # --- dibujo -----------------------------------------------------------------
    def construir(self, w, h):
        pestanas = self._pestanas()
        clave = (w, h, tuple(p[1:] for p in pestanas))
        if clave == self._clave:
            return
        self._clave = clave
        y_fin = self.ARRIBA + len(pestanas) * self.alto_item + 12
        iconos_horneados = False
        try:
            from PIL import Image, ImageDraw, ImageTk
            # degradado vertical (con un toque diagonal como la barra de arriba)
            peq = Image.new('RGB', (8, 64))
            px = peq.load()
            a, b, c = (_hex(x) for x in MENU_GRAD)
            for yy in range(64):
                for xx in range(8):
                    t = min(1.0, max(0.0, yy / 63 * 0.92 + xx / 7 * 0.08))
                    p, q, u = (a, b, t / .5) if t < .5 else (b, c, (t - .5) / .5)
                    px[xx, yy] = tuple(int(i + (j - i) * u) for i, j in zip(p, q))
            img = peq.resize((w, h), Image.BILINEAR).convert('RGBA')
            # V35: arriba, el menú continúa el color exacto del borde inferior de la
            # barra superior y se funde con su propio degradado (sin costura).
            try:
                W = max(w, self.app.winfo_width())
                c0, c1, c2 = (_hex(x) for x in GRAD)
                fila = Image.new('RGB', (w, 1))
                fp = fila.load()
                for xx in range(w):
                    t = min(1.0, max(0.0, (xx / max(1, W - 1)) * 0.9 + 0.1))
                    p, q, u = (c0, c1, t / .55) if t < .55 else (c1, c2, (t - .55) / .45)
                    fp[xx, 0] = tuple(int(i + (j - i) * u) for i, j in zip(p, q))
                banda = min(150, h)
                capa = fila.resize((w, banda)).convert('RGBA')
                capa.putalpha(Image.linear_gradient('L').rotate(180).resize((w, banda)))
                img.alpha_composite(capa, (0, 0))
            except Exception:
                pass
            # Miku de borde a borde, con aparición suave arriba
            libre = h - y_fin
            if self._miku_src is not None and libre > 80:
                sw, sh = self._miku_src.size
                ancho = w + 2
                mk = self._miku_src.resize((ancho, max(1, int(sh * ancho / sw))), Image.LANCZOS)
                if mk.height > libre:
                    mk = mk.crop((0, 0, ancho, libre))
                rampa = Image.linear_gradient('L').resize((ancho, min(40, mk.height)))
                alfa = mk.getchannel('A')
                tope = Image.new('L', mk.size, 255)
                tope.paste(rampa, (0, 0))
                mk.putalpha(Image.composite(alfa, Image.new('L', mk.size, 0), tope))
                mk = mk.crop((1, 0, ancho - 1, mk.height))      # de borde a borde
                img.alpha_composite(mk, (0, max(0, h - mk.height)))
            # línea luminosa a la derecha del menú
            ImageDraw.Draw(img).line((w - 1, 0, w - 1, h), fill=(52, 112, 160, 255))
            # iconos con fuente de símbolos (evita la búsqueda de fuente en cada cuadro)
            f_sim = _fuente_pil(self.app, 'simbolo', self.F['tab'][1] + 1)
            if f_sim is not None:
                d = ImageDraw.Draw(img)
                for i, (_tid, icono, _t) in enumerate(pestanas):
                    if icono:
                        yc = self.ARRIBA + i * self.alto_item + self.alto_item / 2
                        d.text((30, yc), icono, font=f_sim, fill=(207, 232, 251), anchor='mm')
                iconos_horneados = True
            self._fondo = ImageTk.PhotoImage(img.convert('RGB'), master=self)
            self.itemconfigure(self.i_fondo, image=self._fondo)
            # selección translúcida (efecto cristal) y hover
            ws, hs = w - 14, self.alto_item - 6
            S = 3
            sel = Image.new('RGBA', (ws * S, hs * S), (0, 0, 0, 0))
            ds = ImageDraw.Draw(sel)
            ds.rounded_rectangle((0, 0, ws * S - 1, hs * S - 1), radius=11 * S,
                                 fill=_hex(BLUE_H) + (150,), outline=(150, 215, 250, 150), width=S)
            ds.rounded_rectangle((3 * S, 7 * S, 7 * S, hs * S - 7 * S), radius=2 * S,
                                 fill=(127, 227, 255, 255))
            self._img_sel = ImageTk.PhotoImage(sel.resize((ws, hs), Image.LANCZOS), master=self)
            hov = Image.new('RGBA', (ws * S, hs * S), (0, 0, 0, 0))
            ImageDraw.Draw(hov).rounded_rectangle((0, 0, ws * S - 1, hs * S - 1), radius=11 * S,
                                                  fill=(255, 255, 255, 22))
            self._img_hover = ImageTk.PhotoImage(hov.resize((ws, hs), Image.LANCZOS), master=self)
            self.itemconfigure(self.i_sel, image=self._img_sel)
            self.itemconfigure(self.i_hover, image=self._img_hover)
        except Exception:
            self.configure(bg=NAV)
            self.itemconfigure(self.i_fondo, image='')
            self.delete('sel_simple')
            self.create_rectangle(7, -100, w - 7, -100 + self.alto_item - 6, fill=BLUE_H, outline='',
                                  tags=('sel_simple',))
        # textos de las pestañas (Segoe UI: rápido)
        self.delete('item')
        self.items = []
        for i, (_tid, icono, texto) in enumerate(pestanas):
            yc = self.ARRIBA + i * self.alto_item + self.alto_item / 2
            if icono and not iconos_horneados:
                self.create_text(30, yc, text=icono, fill=NAV_TXT, font=self.F['tab'], tags=('item',))
            t = self.create_text(52, yc, anchor='w', text=texto, fill=NAV_TXT, font=self.F['tab'],
                                 tags=('item',))
            self.items.append(t)
        self.tag_raise('nieve')
        self.tag_raise('item')
        self.tag_raise('fijo')
        self._y_sel = None
        self.marcar(animar=False)

    def _y_de(self, i):
        return self.ARRIBA + i * self.alto_item + 3

    def _colocar_sel(self, y):
        self.coords(self.i_sel, 7, y)
        if self.find_withtag('sel_simple'):
            self.coords('sel_simple', 7, y, self.winfo_width() - 7, y + self.alto_item - 6)

    def marcar(self, animar=True):
        """Mueve la selección a la pestaña actual con una animación corta."""
        nuevo = self._indice_actual()
        anterior = self.indice
        self.indice = nuevo
        for i, t in enumerate(self.items):
            self.itemconfigure(t, fill='#ffffff' if i == nuevo else NAV_TXT)
        destino = self._y_de(nuevo)
        if self._anim:
            self.after_cancel(self._anim)
            self._anim = None
        if not animar or self._y_sel is None:
            self._y_sel = destino
            self._colocar_sel(destino)
            for i, t in enumerate(self.items):
                self.coords(t, 52 + (6 if i == nuevo else 0), self._y_de(i) + self.alto_item / 2 - 3)
            return
        import time
        y0 = self._y_sel
        t0 = time.perf_counter()
        DUR = 0.20
        texto_nuevo = self.items[nuevo] if nuevo < len(self.items) else None
        texto_viejo = self.items[anterior] if anterior < len(self.items) and anterior != nuevo else None

        def paso():
            u = min(1.0, (time.perf_counter() - t0) / DUR)
            e = 1 - (1 - u) ** 3                       # ease-out
            self._y_sel = y0 + (destino - y0) * e
            self._colocar_sel(self._y_sel)
            if texto_nuevo is not None:
                self.coords(texto_nuevo, 52 + 6 * e, self._y_de(nuevo) + self.alto_item / 2 - 3)
            if texto_viejo is not None:
                self.coords(texto_viejo, 52 + 6 * (1 - e), self._y_de(anterior) + self.alto_item / 2 - 3)
            if u < 1:
                self._anim = self.after(12, paso)
            else:
                self._anim = None
        paso()

    # --- ratón ------------------------------------------------------------------
    def _indice_en(self, y):
        i = int((y - self.ARRIBA) // self.alto_item)
        return i if 0 <= i < len(self.items) and y >= self.ARRIBA else -1

    def _poner_hover(self, i):
        if i == self.hover:
            return
        self.hover = i
        if i < 0 or i == self.indice or self._img_hover is None:
            self.itemconfigure(self.i_hover, state='hidden')
            self.configure(cursor='' if i < 0 else 'hand2')
            return
        self.configure(cursor='hand2')
        self.coords(self.i_hover, 7, self._y_de(i))
        self.itemconfigure(self.i_hover, state='normal')

    def _mover(self, e):
        self._poner_hover(self._indice_en(e.y))

    def _clic(self, e):
        i = self._indice_en(e.y)
        if i < 0:
            return
        tabs = self.nb.tabs()
        if i < len(tabs):
            self.sel_orig(tabs[i])      # dispara <<NotebookTabChanged>> → marcar()
            self._poner_hover(-1)


def _menu_lateral(app):
    nb = app.tabs
    select_original = getattr(nb, '_avx_select_original', nb.select)
    menu = MenuLateral(app)
    app._avx_pie = menu

    def colocar(_e=None):
        try:
            sel = select_original()
            ancho_menu = nb.nametowidget(sel).winfo_x() if sel else 0
            if ancho_menu < 120:
                ancho_menu = 230
            alto = nb.winfo_height()
            if alto < 50:
                return
            menu.place(in_=nb, x=0, y=0, width=ancho_menu, height=alto)
            tk.Misc.tkraise(menu)       # (Canvas.lift reordena dibujos, no el widget)
            menu.construir(ancho_menu, alto)
        except Exception as exc:
            print('Menú lateral:', exc)

    nb.bind('<Configure>', lambda e: app.after_idle(colocar), add='+')
    nb.bind('<<NotebookTabChanged>>', lambda e: app.after_idle(menu.marcar), add='+')
    app.after(300, colocar)


def _ocupado(app):
    """True si la máquina trabaja o hay un hilo de procesamiento activo."""
    if (getattr(app, 'impresion_braille', False) or getattr(app, 'dibujo_activo', False)
            or getattr(app, 'job_running', False) or getattr(app, '_dib_procesando', False)
            or getattr(app, 'audio_activo', False)):
        return True
    import threading
    propio = getattr(getattr(app, '_voz', None), 'hilo', None)
    principal = threading.main_thread()
    for h in threading.enumerate():
        if h is principal or h is propio or not h.is_alive():
            continue
        return True                       # p. ej. vectorización, OCR, Gemini
    return False


def _animar(app):
    """Nieve a ~60 fps; se pausa sola cuando la máquina o un hilo trabajan,
    y baja los fps automáticamente si la computadora va lenta."""
    import time
    capas = [x for x in (getattr(app, '_avx_barra', None), getattr(app, '_avx_pie', None)) if x]
    est = {'t': 0.0, 'ant': time.perf_counter(), 'int': 16, 'prom': 0.016}

    def tick():
        ahora = time.perf_counter()
        dt = ahora - est['ant']
        est['ant'] = ahora
        try:
            if app.state() == 'iconic' or _ocupado(app):
                app.after(200, tick)      # en pausa: casi sin costo
                return
        except tk.TclError:
            return
        dt = min(0.1, dt)
        est['t'] += dt
        est['prom'] = est['prom'] * 0.9 + dt * 0.1
        objetivo = est['int'] / 1000
        if est['prom'] > objetivo * 1.6 and est['int'] < 50:
            est['int'] += 4               # la compu no alcanza: menos fps
        elif est['prom'] < objetivo * 1.15 and est['int'] > 16:
            est['int'] -= 1               # vuelve a subir poco a poco
        for capa in capas:
            try:
                if capa.winfo_ismapped():
                    capa.nieve.paso(est['t'], dt)
            except Exception:
                pass
        try:
            app.after(est['int'], tick)
        except tk.TclError:
            pass
    app.after(400, tick)


def decorar(app: tk.Tk):
    st = ttk.Style(app)
    try:
        app._avx_icono = tk.PhotoImage(master=app, file=str(ASSETS / 'icono.png'))
        app.iconphoto(True, app._avx_icono)
    except Exception:
        pass
    # Barra superior y pie
    barra = BarraSuperior(app)
    barra.pack(side='top', fill='x', before=app.tabs)
    app._avx_barra = barra
    pie = ttk.Frame(app, style='TFrame')
    pie.pack(side='bottom', fill='x', before=app.tabs)
    tk.Frame(pie, bg=LINE, height=1).pack(fill='x', side='top')
    linea = tk.Frame(pie, bg='#dcecf8')
    linea.pack(fill='x')
    ttk.Label(linea, text='Plotter Braille  ·  Equipo 3  ·  Proyecto final  ·  V48',
              style='Footer.TLabel').pack(side='left')
    if hasattr(app, '_voz_activa'):
        ttk.Checkbutton(linea, text='♪ Avisos de voz', variable=app._voz_activa,
                        style='Footer.TCheckbutton').pack(side='left', padx=8)
    if hasattr(app, 'state_var'):
        ttk.Label(linea, textvariable=app.state_var, style='Footer.TLabel').pack(side='right')
    for paso in (_renombrar_pestanas, lambda a: estilizar_arbol(a, a), hacer_pestanas_desplazables,
                 _menu_lateral, _animar):
        try:
            paso(app)
        except Exception as exc:
            print('Tema AVANXE: paso omitido:', exc)

    # Diálogos que se abran después (calibración, etc.) reciben el mismo estilo
    def _al_mapear(e):
        w = e.widget
        if isinstance(w, tk.Toplevel) and not getattr(w, '_avx_ok', False):
            w._avx_ok = True
            try:
                w.configure(bg=PAGE)
            except tk.TclError:
                pass
            estilizar_arbol(app, w)
    app.bind_all('<Map>', _al_mapear, add='+')

    try:
        sw, sh = app.winfo_screenwidth(), app.winfo_screenheight()
        w, h = min(1420, sw - 40), min(900, sh - 70)
        app.geometry(f'{w}x{h}')
        app.minsize(min(1000, w), min(560, h))
    except tk.TclError:
        pass
    return st


def ejecutar(clase_base):
    """Crea la aplicación original con el tema AVANXE y los avisos de voz."""
    try:
        from avisos_voz import AvisosVozMixin
        bases = (AvisosVozMixin, clase_base)
    except Exception as exc:
        print('Avisos de voz no disponibles:', exc)
        bases = (clase_base,)

    def _build(self):
        if hasattr(self, '_voz_preparar'):
            try:
                self._voz_preparar()
            except Exception as exc:
                print('Avisos de voz no preparados:', exc)
        try:
            preparar_estilo(self)
        except Exception as exc:  # el tema nunca debe impedir usar la máquina
            print('Tema AVANXE (estilo) no aplicado:', exc)
        super(AplicacionAvanxe, self)._build()
        try:
            decorar(self)
        except Exception as exc:
            print('Tema AVANXE (decoración) no aplicado:', exc)
        if hasattr(self, '_voz_monitor'):
            self.after(500, self._voz_monitor)

    AplicacionAvanxe = type('AplicacionAvanxe', bases, {'_build': _build})
    AplicacionAvanxe().mainloop()
