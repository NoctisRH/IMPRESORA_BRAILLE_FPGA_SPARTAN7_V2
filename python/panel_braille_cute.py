"""V35.3 — Pestaña Braille «cute»: entrada a lo ancho; columna derecha con la
cola (progreso y Miku dentro) y el resumen del documento debajo.

    ┌ Entrada de texto ───────────┐ ┌ Resumen del documento ┐ ┌ Cola de impresión ┐
    │ editor (3 renglones)        │ │ Hojas  · Celdas       │ │ 1 Renglones…  ✓   │
    │ [PDF][TXT][Grabar]…         │ │ Puntos · Tiempo       │ │ 2 …      en curso │
    ├ Configuración avanzada  ▾ ──┤ ├ Braille ──────────────┤ │ (rueda = solo la  │
    │                             │ │ Generar Imprimir STOP │ │  cola)            │
    │                             │ │ [herramienta][G-code]…│ │                   │
    ┌ Vista previa | Simulación     − 100 % + ⤢   ◀ Hoja ▶ ┐ │                   │
    │  hoja grande con zoom y desplazamiento propio         │ │        Miku       │
    └───────────────────────────────────────────────────────┘ └───────────────────┘

Solo construye la INTERFAZ: mismos widgets/variables de la app y mismas
funciones. La rueda del ratón sobre la cola o la vista mueve solo esa zona.
"""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

import kit_cute as K
from kit_cute import Boton, Caja, Flujo
from panel_braille_v33 import estado_hojas, _estimado_documento, _fmt_tiempo

ASSETS = Path(__file__).resolve().parent / 'assets'
BLANCO = K.CARD

ESTADOS = {  # texto, fondo, letra, ícono
    'lista': ('Lista', '#eef4fa', '#47637d', 'reloj'),
    'curso': ('En curso', '#dff2ff', '#1679b8', 'giro'),
    'siguiente': ('Siguiente', '#eef0fb', '#3b4f8f', 'arena'),
    'impresa': ('Impresa', '#d9f5ea', '#0b7a5c', 'check'),
    'falta': ('Falta', '#f3f5f8', '#6b7a88', 'reloj'),
}
RESUMEN = (  # clave, etiqueta, ícono, fondo, color
    ('hojas', 'Hojas', 'capas', '#eef6fd', '#1a6fb0'),
    ('celdas', 'Celdas', 'rejilla', '#f3f0fd', '#5a43b5'),
    ('puntos', 'Puntos', 'puntos', '#ecf9f3', '#15805f'),
    ('tiempo', 'Tiempo estimado', 'reloj', '#fff5ea', '#c24e16'),
)


def _lbl(master, texto=None, var=None, fuente=K.F_TXT, color=K.INK, bg=BLANCO, **kw):
    return tk.Label(master, text=texto, textvariable=var, font=fuente, fg=color, bg=bg, **kw)


def _ico(master, nombre, tam=22, color='#1d78b8', bg=BLANCO):
    foto = K._foto(master, K.icono(nombre, tam, color))
    l = tk.Label(master, image=foto, bg=bg, bd=0)
    l._foto = foto
    return l


def _titulo(master, icono, texto, sub_var=None, tam=13):
    fila = tk.Frame(master, bg=BLANCO)
    _ico(fila, icono, 22).pack(side='left', padx=(0, 8))
    caja = tk.Frame(fila, bg=BLANCO)
    caja.pack(side='left')
    _lbl(caja, texto, fuente=(K.FUENTE, tam, 'bold'), color=K.HEAD).pack(anchor='w')
    if sub_var is not None:
        _lbl(caja, var=sub_var, fuente=K.F_SUB, color=K.MUTED).pack(anchor='w')
    return fila


def _chip(master, texto, cmd, icono, fondo=BLANCO):
    return Boton(master, texto, cmd, icono, 'blanco', alto=28, fondo=fondo, tam_icono=13,
                 fuente=(K.FUENTE, 8, 'bold'))


# =============================================================================
def construir(app, tab):
    if K.Image is None:
        raise RuntimeError('Pillow no está instalado')
    v = app.config_vars
    app.diseno_braille = v['braille_diseno']
    app._panel_firma = None
    app._cola_firma = None
    app._cola_fotos = {}
    app._est_cache = (None, None)
    app._zoom = 1.0
    app._resumen_txt = tk.StringVar(value='')
    app._hoja_txt = tk.StringVar(value='')
    app._contador_txt = tk.StringVar(value='Caracteres: 0')
    app._clave_estado = tk.StringVar(value='sin clave')
    app._voz_abierta = tk.BooleanVar(value=False)
    app._cola_sub = tk.StringVar(value='Sin hojas preparadas')
    app._prog_txt = tk.StringVar(value='')
    app._miku_dice = tk.StringVar(value='')            # compatibilidad: Miku ya no lleva letrero
    app._zoom_txt = tk.StringVar(value='100 %')
    app._stats_vars = {k: tk.StringVar(value='—' if k == 'tiempo' else '0') for k, *_ in RESUMEN}

    raiz = tk.Frame(tab, bg=K.PAGE)
    raiz._avx_propio = True
    raiz.pack(fill='both', expand=True)
    raiz.columnconfigure(0, weight=6, minsize=330)
    raiz.columnconfigure(1, weight=4, minsize=330)
    raiz.columnconfigure(2, weight=0, minsize=330)
    raiz.rowconfigure(2, weight=1, minsize=520)

    # ---------------- Entrada de texto ----------------
    entrada = Caja(raiz, width=660, pad=12)
    entrada.grid(row=0, column=0, columnspan=2, sticky='nsew', padx=(0, 4))
    b = entrada.body
    cab = tk.Frame(b, bg=BLANCO)
    cab.pack(fill='x')
    _titulo(cab, 'editar', 'Entrada de texto').pack(side='left')
    _lbl(cab, var=app._contador_txt, fuente=K.F_SUB, color=K.MUTED).pack(side='right')
    pozo = Caja(b, fondo=BLANCO, relleno='#fbfdff', borde='#d7e9f7', radio=12, sombra=0, pad=6, width=300)
    pozo.pack(fill='x', pady=(6, 6))
    app.editor = tk.Text(pozo.body, height=5, wrap='word', undo=True, font=(K.FUENTE, 11), bd=0,
                         relief='flat', bg='#fbfdff', fg=K.INK, insertbackground=K.INK,
                         highlightthickness=0, selectbackground='#cde9fb', selectforeground=K.INK)
    app.editor.pack(fill='x')
    app.editor.insert('1.0', v['texto_ejemplo'].get() if 'texto_ejemplo' in v else 'Hola, mundo 123')
    herr = Flujo(b, bg=BLANCO, sep=5)
    herr.pack(fill='x')
    for texto, ico, cmd in (('Imagen/PDF', 'imagen', app.abrir_documento),
                            ('TXT', 'documento', app.abrir_txt),
                            ('Grabar', 'micro', app.iniciar_audio),
                            ('Transcribir', 'detener', app.detener_audio),
                            ('Audio', 'nota', app.importar_audio)):
        herr.agregar(_chip(herr, texto, cmd, ico))

    # ---------------- Configuración avanzada ----------------
    conf = Caja(raiz, width=330, pad=10)
    conf.grid(row=1, column=0, sticky='new', padx=(0, 4), pady=(4, 0))
    b = conf.body
    fila = tk.Frame(b, bg=BLANCO)
    fila.pack(fill='x')
    _ico(fila, 'engrane', 18).pack(side='left', padx=(0, 8))
    _lbl(fila, 'Configuración avanzada', fuente=(K.FUENTE, 10, 'bold'), color=K.HEAD).pack(side='left')
    chevron = Boton(fila, '', None, 'chevron', 'blanco', alto=28, ancho=36, fondo=BLANCO, tam_icono=15)
    chevron.pack(side='right')
    for nombre in ('nube', 'llave', 'micro'):
        _ico(fila, nombre, 16).pack(side='right', padx=3)
    _lbl(fila, var=app._clave_estado, fuente=K.F_SUB, color='#1679b8').pack(side='right', padx=8)
    cuerpo = tk.Frame(b, bg=BLANCO)
    f = tk.Frame(cuerpo, bg=BLANCO)
    f.pack(fill='x', pady=(10, 3))
    _lbl(f, 'API key:', fuente=K.F_SUB).pack(side='left')
    app.api_key = tk.StringVar()
    app.recordar_clave = tk.BooleanVar(value=False)
    ttk.Entry(f, textvariable=app.api_key, show='•', width=18).pack(side='left', padx=6)
    ttk.Checkbutton(f, text='Recordar', variable=app.recordar_clave, style='Card.TCheckbutton',
                    command=app._guardar_clave_gemini).pack(side='left', padx=3)
    _chip(f, 'Olvidar', app._olvidar_clave_gemini, 'detener').pack(side='left', padx=4)
    fm = tk.Frame(cuerpo, bg=BLANCO)
    fm.pack(fill='x', pady=3)
    _lbl(fm, 'Modelo:', fuente=K.F_SUB).pack(side='left')
    app.modelo_gemini = tk.StringVar(value='gemini-3.5-flash-lite')
    app.combo_modelos = ttk.Combobox(fm, textvariable=app.modelo_gemini, width=24, state='normal',
                                     values=['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-3.8-flash'])
    app.combo_modelos.pack(side='left', padx=6)
    _chip(fm, 'Consultar modelos', app.consultar_modelos_gemini, 'nube').pack(side='left', padx=4)
    _lbl(cuerpo, var=app.voice_status, fuente=K.F_SUB, color=K.MUTED, wraplength=480,
         justify='left').pack(anchor='w', pady=(4, 0))

    def alternar():
        if app._voz_abierta.get():
            cuerpo.pack_forget()
            app._voz_abierta.set(False)
        else:
            cuerpo.pack(fill='x')
            app._voz_abierta.set(True)
        chevron.configurar(seleccionado=app._voz_abierta.get())
    chevron.comando = alternar
    app._cargar_clave_gemini()
    app.api_key.trace_add('write', lambda *_: app._guardar_clave_gemini(silencioso=True))
    app.modelo_gemini.trace_add('write', lambda *_: app._guardar_clave_gemini(silencioso=True))
    if not app.api_key.get().strip():
        alternar()

    # ---------------- Braille: acciones ----------------
    acc = Caja(raiz, width=330, pad=12)
    acc.grid(row=1, column=1, sticky='new', padx=4, pady=(4, 0))
    b = acc.body
    _titulo(b, 'puntos', 'Braille', tam=11).pack(fill='x')
    botones = tk.Frame(b, bg=BLANCO)
    botones.pack(fill='x', pady=(8, 6))
    for i, (texto, ico, estilo, cmd) in enumerate((
            ('Generar\nvista previa', 'brillo', 'turquesa', app.preparar),
            ('Imprimir\nBraille', 'impresora', 'azul', app.iniciar_braille),
            ('Pausar /\nSTOP', 'pausa', 'rojo', app.cancelar_braille))):
        Boton(botones, texto, cmd, ico, estilo, alto=50, ancho=100, fondo=BLANCO, radio=15,
              tam_icono=20, fuente=(K.FUENTE, 9, 'bold')).grid(row=0, column=i, sticky='ew', padx=3)
        botones.columnconfigure(i, weight=1)
    extras = Flujo(b, bg=BLANCO, sep=5)
    extras.pack(fill='x')
    for texto, ico, cmd in (('Confirmar herramienta', 'check', app.confirmar_herramienta_braille),
                            ('Exportar G-code', 'documento', app.guardar_gcode_braille),
                            ('Abrir G-code', 'documento', app.abrir_gcode_braille),
                            ('Celdas Unicode', 'puntos', lambda: _ventana_unicode(app)),
                            ('Prueba: boa', 'brillo', app.cargar_prueba_boa)):
        extras.agregar(_chip(extras, texto, cmd, ico))

    # ---------------- Vista previa ----------------
    vista = Caja(raiz, alto_auto=False, width=600, height=520, pad=12)
    vista.grid(row=2, column=0, columnspan=2, sticky='nsew', padx=(0, 4), pady=(8, 0))
    b = vista.body
    barra = tk.Frame(b, bg=BLANCO)
    barra.pack(fill='x')
    app._acciones_braille = barra          # visual_braille se recoloca después de esta barra
    seg_caja = Caja(barra, fondo=BLANCO, relleno='#eef6fd', borde=None, radio=21, sombra=0, pad=3,
                    ancho_auto=True, width=300)
    seg_caja.pack(side='left')
    t1 = Boton(seg_caja.body, 'Vista previa', None, 'ojo', 'transparente', alto=36, fondo='#eef6fd')
    t2 = Boton(seg_caja.body, 'Simulación', None, 'play', 'transparente', alto=36, fondo='#eef6fd')
    t1.pack(side='left', padx=(2, 1), pady=2)
    t2.pack(side='left', padx=(1, 2), pady=2)

    def modo(cual):
        t1.configurar(seleccionado=cual == 'vista')
        t2.configurar(seleccionado=cual == 'sim')
        if not app.vista_mostrada.get():
            app.vista_mostrada.set(True)
            app._toggle_vista_braille()
        if cual == 'sim':
            app._animar_braille_local()
        else:
            app._detener_braille_local()
            _redibujar(app)
    t1.comando = lambda: modo('vista')
    t2.comando = lambda: modo('sim')
    t1.configurar(seleccionado=True)
    app._modo_vista = modo

    def boton_ico(nombre, cmd):
        return Boton(barra, '', cmd, nombre, 'blanco', alto=34, ancho=38, fondo=BLANCO, tam_icono=15)
    boton_ico('der', lambda: app._ver_hoja(+1)).pack(side='right')
    pil = tk.Frame(barra, bg='#f3f9ff', highlightthickness=1, highlightbackground='#d7e9f7')
    pil.pack(side='right', padx=4)
    _lbl(pil, var=app.hoja_var, fuente=(K.FUENTE, 9, 'bold'), color=K.HEAD, bg='#f3f9ff', padx=10, pady=5).pack()
    boton_ico('izq', lambda: app._ver_hoja(-1)).pack(side='right')
    tk.Frame(barra, bg=BLANCO, width=14).pack(side='right')
    boton_ico('expandir', lambda: _zoom(app, 'hoja')).pack(side='right')
    boton_ico('lupa_mas', lambda: _zoom(app, 1.25)).pack(side='right', padx=(3, 0))
    _lbl(barra, var=app._zoom_txt, fuente=(K.FUENTE, 9, 'bold'), color=K.HEAD, width=6).pack(side='right')
    boton_ico('lupa_menos', lambda: _zoom(app, 1 / 1.25)).pack(side='right')

    visual = tk.Frame(b, bg=BLANCO)
    visual.pack(fill='both', expand=True, pady=(8, 0))
    app.visual_braille = visual
    hoja = Caja(visual, fondo=BLANCO, relleno='#f6fafe', borde='#d7e9f7', radio=14, sombra=0, pad=4,
                alto_auto=False, width=500, height=400)
    hoja.pack(fill='both', expand=True)
    app.canvas = tk.Canvas(hoja.body, bg='#f6fafe', highlightthickness=0, bd=0, width=480, height=380)
    app.canvas._avx_propio = True
    app.canvas.pack(fill='both', expand=True)
    app.canvas.bind('<Configure>', lambda e: _redibujar_pronto(app))
    app.canvas.bind('<MouseWheel>', lambda e: _rueda_vista(app, e))
    app.canvas.bind('<Button-4>', lambda e: _rueda_vista(app, e, -1))
    app.canvas.bind('<Button-5>', lambda e: _rueda_vista(app, e, 1))
    app.canvas.bind('<ButtonPress-1>', lambda e: app.canvas.scan_mark(e.x, e.y))
    app.canvas.bind('<B1-Motion>', lambda e: app.canvas.scan_dragto(e.x, e.y, gain=1))
    app._centro_braille = vista
    app.dibujar = lambda plan: _dibujar_hoja(app, plan)

    # ---------------- Columna derecha: cola + resumen + Miku ----------------
    derecha = tk.Frame(raiz, bg=K.PAGE)
    derecha._avx_propio = True
    derecha.grid(row=0, column=2, rowspan=3, sticky='nsew', padx=(4, 0))
    cola = Caja(derecha, alto_auto=False, width=330, height=520, pad=12)
    cola.pack(fill='both', expand=True)
    b = cola.body
    _titulo(b, 'capas', 'Cola de impresión', app._cola_sub).pack(fill='x')
    app._cola_canvas = tk.Canvas(b, bg=BLANCO, highlightthickness=0, bd=0, width=280, height=200,
                                 yscrollincrement=12)
    app._cola_canvas._avx_propio = True
    app._miku_canvas = tk.Canvas(b, bg=BLANCO, highlightthickness=0, bd=0, height=130, width=280)
    app._miku_canvas._avx_propio = True
    app._miku_canvas.pack(side='bottom', fill='x')
    app._miku_canvas.bind('<Configure>', lambda e: _dibujar_miku(app))
    app._prog_canvas = tk.Canvas(b, bg=BLANCO, highlightthickness=0, bd=0, height=38, width=280)
    app._prog_canvas._avx_propio = True
    app._prog_canvas.pack(side='bottom', fill='x')
    app._cola_canvas.pack(fill='both', expand=True, pady=(10, 4))
    app._cola_canvas.bind('<Configure>', lambda e: _cola_pronto(app))
    app._cola_canvas.bind('<Button-1>', lambda e: _clic_cola(app, e))
    app._cola_canvas.bind('<MouseWheel>', lambda e: _rueda_cola(app, e))
    app._cola_canvas.bind('<Button-4>', lambda e: _rueda_cola(app, e, -1))
    app._cola_canvas.bind('<Button-5>', lambda e: _rueda_cola(app, e, 1))
    app._prog_bar = _Progreso(app)
    app._prog_canvas.bind('<Configure>', lambda e: app._prog_bar.dibujar())

    # ---------------- Resumen del documento (compacto) ----------------
    res = Caja(derecha, width=330, pad=12)
    res.pack(fill='x', pady=(8, 0))
    b = res.body
    _titulo(b, 'documento', 'Resumen del documento', tam=11).pack(fill='x')
    rejilla = tk.Frame(b, bg=BLANCO)
    rejilla.pack(fill='x', pady=(6, 0))
    for i, (clave, etiqueta, ico, fondo, color) in enumerate(RESUMEN):
        t = Caja(rejilla, fondo=BLANCO, relleno=fondo, borde='#dceaf6', radio=10, sombra=0, pad=5, width=140)
        t.grid(row=i // 2, column=i % 2, sticky='ew', padx=3, pady=3)
        _ico(t.body, ico, 20, color, bg=fondo).pack(side='left', padx=(4, 8))
        col = tk.Frame(t.body, bg=fondo)
        col.pack(side='left')
        _lbl(col, etiqueta, fuente=(K.FUENTE, 8), color=K.MUTED, bg=fondo).pack(anchor='w')
        _lbl(col, var=app._stats_vars[clave], fuente=(K.FUENTE, 11, 'bold'), color=K.HEAD, bg=fondo).pack(anchor='w')
    rejilla.columnconfigure(0, weight=1)
    rejilla.columnconfigure(1, weight=1)


    # ---------------- Barra inferior ----------------
    pie = Caja(raiz, pad=9)
    pie.grid(row=3, column=0, columnspan=3, sticky='ew', pady=(8, 0))
    b = pie.body
    linea = tk.Frame(b, bg=BLANCO)
    linea.pack(fill='x')
    _ico(linea, 'engrane', 16).pack(side='left', padx=(0, 6))
    _lbl(linea, 'Velocidad Braille (0–7):', fuente=(K.FUENTE, 9, 'bold'), color=K.HEAD).pack(side='left')
    ttk.Combobox(linea, textvariable=app.velocidad_braille, values=[str(i) for i in range(8)],
                 state='readonly', width=4).pack(side='left', padx=6)
    _lbl(linea, var=app.status_braille, fuente=K.F_SUB, wraplength=900, justify='left').pack(side='left', padx=8)
    _lbl(b, 'Seguridad: solo X/Y y punzón · espera de retracción · varias hojas: pausa, cambia el papel y pulsa '
         'Imprimir o B3 · origen arriba a la derecha (X+ izquierda, Y+ abajo).', fuente=(K.FUENTE, 8),
         color=K.MUTED).pack(anchor='w', pady=(3, 0))

    app.vista_unicode = tk.Text(raiz, height=1, width=1)   # oculto; se consulta con «Celdas Unicode»
    app.after(300, lambda: _tick(app))


# =============================================================================
# Vista previa: hoja grande, zoom y desplazamiento propio
# =============================================================================
def _redibujar(app):
    app._redib_id = None
    if getattr(app, '_anim_braille_id', None):
        return
    plan = app.paginas[app.hoja_vista] if app.paginas else app.plan
    if plan is not None:
        try:
            app.dibujar(plan)
        except Exception as exc:
            print('Vista Braille:', exc)
    else:
        _hoja_vacia(app)


def _redibujar_pronto(app):
    if getattr(app, '_redib_id', None):
        try:
            app.after_cancel(app._redib_id)
        except Exception:
            pass
    app._redib_id = app.after(60, lambda: _redibujar(app))


def _escala(app):
    c = app.canvas
    geo = app._geometry()
    cw = max(200, c.winfo_width())
    base = (cw - 48) / geo.hoja_ancho          # 100 % = ancho de la hoja ocupa la vista
    return geo, cw, base * app._zoom


def _zoom(app, factor):
    if factor == 'hoja':
        geo, cw, _ = _escala(app)
        ch = max(150, app.canvas.winfo_height())
        base = (cw - 48) / geo.hoja_ancho
        app._zoom = min(1.0, (ch - 48) / (geo.hoja_alto * base))
    else:
        app._zoom = max(0.2, min(4.0, app._zoom * factor))
    app._zoom_txt.set(f'{app._zoom * 100:.0f} %')
    _redibujar(app)


def _rueda_vista(app, e, paso=None):
    c = app.canvas
    if paso is None:
        paso = -1 if e.delta > 0 else 1
    if e.state & 0x0004:                       # Ctrl + rueda = zoom
        _zoom(app, 1.15 if paso < 0 else 1 / 1.15)
        return 'break'
    if getattr(app, '_vista_total', 0) > c.winfo_height() + 2:
        c.yview_scroll(paso * 3, 'units')
        return 'break'
    return None                                # sin desplazamiento propio: se mueve la página


def _hoja_vacia(app):
    c = app.canvas
    c.delete('all')
    w, h = c.winfo_width(), c.winfo_height()
    c.create_text(w / 2, h / 2, text='Escribe un texto y pulsa «Generar vista previa»',
                  fill=K.MUTED, font=(K.FUENTE, 11))
    app._vista_total = 0
    c.configure(scrollregion=(0, 0, w, h))


def _dibujar_hoja(app, plan):
    """Solo la hoja, a buen tamaño (100 % = ancho de la hoja). Los puntos
    usan exactamente la misma geometría que la impresión."""
    c = app.canvas
    c.delete('all')
    if getattr(app, '_vista_plan', None) is not plan:
        app._vista_plan = plan
        c.yview_moveto(0)
        c.xview_moveto(0)
    geo, cw, s = _escala(app)
    ancho, alto = geo.hoja_ancho * s, geo.hoja_alto * s
    x0 = max(24, (cw - ancho) / 2)
    y0 = 24
    c.create_rectangle(x0 + 4, y0 + 5, x0 + ancho + 4, y0 + alto + 5, fill='#dfeaf5', outline='')
    c.create_rectangle(x0, y0, x0 + ancho, y0 + alto, fill='#ffffff', outline='#a9d3ee', width=2)
    c.create_oval(x0 + ancho - 6, y0 - 6, x0 + ancho + 6, y0 + 6, fill='#1a86c8', outline='#ffffff', width=2)
    c.create_text(x0 + ancho - 12, y0 - 11, text='(0,0)', anchor='e', fill=K.MUTED, font=(K.FUENTE, 8, 'bold'))
    r = max(1.6, 0.62 * s)

    def xy(pt):
        return x0 + (geo.hoja_ancho - pt.x) * s, y0 + pt.y * s
    for pt in plan.puntos:
        x, y = xy(pt)
        c.create_oval(x - r, y - r, x + r, y + r, fill='#155a9a', outline='')
    app._vista_total = y0 + alto + 30
    c.configure(scrollregion=(0, 0, max(cw, x0 + ancho + 24), app._vista_total))
    app._vista_xy = xy                        # la animación usa la misma posición
    app._vista_seguir = lambda y: _vista_seguir(app, y)


def _vista_seguir(app, y):
    """Durante la simulación, desplaza la vista para que el punto se vea."""
    c = app.canvas
    total = getattr(app, '_vista_total', 0)
    h = c.winfo_height()
    arriba, abajo = c.canvasy(0), c.canvasy(h)
    if total > h and not (arriba + 30 < y < abajo - 30):
        c.yview_moveto(max(0.0, (y - h / 2) / total))


# =============================================================================
def _ventana_unicode(app):
    w = tk.Toplevel(app)
    w.title('Celdas Braille Unicode')
    w.geometry('680x360')
    w.configure(bg=K.PAGE)
    t = tk.Text(w, wrap='word', font=('Segoe UI Symbol', 16), bd=0, padx=14, pady=12,
                bg='#ffffff', fg=K.INK, highlightthickness=1, highlightbackground=K.BORDE)
    t.pack(fill='both', expand=True, padx=12, pady=12)
    t.insert('1.0', app.vista_unicode.get('1.0', 'end-1c') or 'Genera la vista previa primero.')
    t.configure(state='disabled')


class _Progreso:
    """Barra redondeada compatible con app._prog_bar['value']."""

    def __init__(self, app):
        self.app = app
        self.valor = 0

    def __setitem__(self, k, v):
        if k == 'value':
            v = max(0, min(100, float(v)))
            if v != self.valor:
                self.valor = v
                self.dibujar()

    def __getitem__(self, k):
        return self.valor

    def dibujar(self):
        c = self.app._prog_canvas
        w = c.winfo_width()
        if w < 30:
            return
        c.delete('all')
        c.create_text(2, 9, anchor='w', text=self.app._prog_txt.get(), fill=K.HEAD, font=(K.FUENTE, 9, 'bold'))
        fondo, _ = K.redondeado(w - 4, 10, 5, '#e6f1fb', None, BLANCO, 0)
        img = fondo.copy()
        largo = int((w - 4) * max(0, self.valor) / 100)
        if largo >= 10:
            barra, _ = K.redondeado(largo, 10, 5, '#38b6e8', None, '#e6f1fb', 0,
                                    grad=('#4fd3c4', '#1f8fd0'), horizontal=True)
            img.paste(barra, (0, 0))
        self._img = K._foto(c, img)
        c.create_image(2, 22, anchor='nw', image=self._img)


def _dibujar_miku(app):
    """Miku chibi sobre nubes suaves, sin letrero."""
    c = app._miku_canvas
    w, h = c.winfo_width(), c.winfo_height()
    if w < 50 or getattr(app, '_miku_tam', None) == (w, h):
        return
    app._miku_tam = (w, h)
    c.delete('all')
    try:
        from PIL import Image, ImageDraw, ImageFilter
        fondo = Image.new('RGBA', (w, h), (255, 255, 255, 255))
        nubes = Image.new('L', (w, h), 0)
        d = ImageDraw.Draw(nubes)
        for x, y, r in ((w * .12, h * .92, 30), (w * .38, h * .97, 44), (w * .66, h * .92, 40), (w * .92, h * .86, 32)):
            d.ellipse((x - r * 1.5, y - r, x + r * 1.5, y + r), fill=255)
        nubes = nubes.filter(ImageFilter.GaussianBlur(6))
        fondo.paste(Image.new('RGBA', (w, h), (228, 242, 253, 255)), (0, 0), nubes)
        miku = Image.open(ASSETS / 'miku_chibi_nube.png').convert('RGBA')
        alto = max(60, min(h - 4, int(w * .85 * miku.height / miku.width), 130))
        miku = miku.resize((int(miku.width * alto / miku.height), alto), Image.LANCZOS)
        fondo.alpha_composite(miku, ((w - miku.width) // 2, h - miku.height))
        app._miku_img = K._foto(c, fondo.convert('RGB'))
        c.create_image(0, 0, anchor='nw', image=app._miku_img)
    except Exception as exc:
        print('Miku:', exc)


# =============================================================================
# Cola de impresión
# =============================================================================
def _miniatura(app, plan, base):
    from PIL import ImageDraw
    try:
        geo = app._geometry()
        hw, hh = geo.hoja_ancho, geo.hoja_alto
    except Exception:
        hw, hh = 216, 279
    W, H = 40, 50
    im, _ = K.redondeado(W, H, 6, '#ffffff', '#cfe3f3', base, 0)
    im = im.copy()
    d = ImageDraw.Draw(im)
    s = min((W - 8) / hw, (H - 8) / hh)
    ox = (W - hw * s) / 2
    oy = (H - hh * s) / 2
    for q in plan.puntos[::max(1, len(plan.puntos) // 220)]:
        d.point((ox + (hw - q.x) * s, oy + q.y * s), fill=(60, 120, 185))
    return im


ALTO_ITEM, SEP_ITEM = 64, 8


def _foto_item(app, i, plan, estado, sel, w):
    clave = (i, id(plan), estado, sel, w)
    foto = app._cola_fotos.get(clave)
    if foto is not None:
        return foto
    curso = estado == 'curso'
    fondo = '#f2f9ff' if (sel or curso) else '#ffffff'
    borde = '#58b4ea' if (sel or curso) else '#dcebf7'
    tarjeta, _ = K.redondeado(w - 2, ALTO_ITEM, 14, fondo, borde, BLANCO, 0, grosor=2 if sel else 1)
    img = tarjeta.convert('RGBA')
    img.alpha_composite(_miniatura(app, plan, fondo).convert('RGBA'), (9, (ALTO_ITEM - 50) // 2))
    from PIL import ImageDraw
    ImageDraw.Draw(img).ellipse((60, 9, 80, 29), fill=(24, 110, 170))
    txt, pf, pl, pico = ESTADOS[estado]
    pil_img, pw = K.pildora(txt, pf, pl, pico, base=fondo)
    img.paste(pil_img, (w - 2 - pw - 8, (ALTO_ITEM - 26) // 2))
    foto = K._foto(app._cola_canvas, img.convert('RGB'))
    if len(app._cola_fotos) > 300:
        app._cola_fotos.clear()
    app._cola_fotos[clave] = (foto, pw)
    return foto, pw


def _cola_pronto(app):
    if getattr(app, '_cola_id', None):
        try:
            app.after_cancel(app._cola_id)
        except Exception:
            pass
    app._cola_id = app.after(60, lambda: _dibujar_cola(app, forzar=True))


def _dibujar_cola(app, forzar=False):
    app._cola_id = None
    c = app._cola_canvas
    w = c.winfo_width()
    if w < 60:
        return
    pags = app.paginas
    estados = estado_hojas(app) if pags else []
    firma = (id(pags), len(pags), app.hoja_vista, tuple(estados), w)
    if not forzar and firma == app._cola_firma:
        return
    app._cola_firma = firma
    c.delete('all')
    if not pags:
        c.create_text(w / 2, 60, text='Las hojas aparecerán aquí\ncuando generes la vista previa.',
                      fill=K.MUTED, font=(K.FUENTE, 10), justify='center')
        c.configure(scrollregion=(0, 0, w, c.winfo_height()))
        c.yview_moveto(0)
        return
    try:
        import tkinter.font as tkfont
        medir = tkfont.Font(font=(K.FUENTE, 9)).measure
    except Exception:
        medir = lambda t: 6 * len(t)
    primero = 1
    for i, plan in enumerate(pags):
        y = i * (ALTO_ITEM + SEP_ITEM)
        foto, pw = _foto_item(app, i, plan, estados[i], i == app.hoja_vista, w)
        c.create_image(0, y, anchor='nw', image=foto)
        c.create_text(70, y + 19, text=str(i + 1), fill='#ffffff', font=(K.FUENTE, 9, 'bold'))
        rango = (f'Renglones {primero}–{primero + plan.filas - 1}' if plan.filas
                 else f'{len(plan.puntos)} puntos')
        if medir(rango) > (w - 2 - pw - 8) - 60 - 6:
            rango = rango.replace('Renglones ', 'R. ')
        c.create_text(60, y + 45, anchor='w', text=rango, fill=K.HEAD, font=(K.FUENTE, 9))
        txt, _pf, pl, _pi = ESTADOS[estados[i]]
        c.create_text(w - 2 - pw - 8 + 28, y + ALTO_ITEM / 2, anchor='w', text=txt, fill=pl,
                      font=(K.FUENTE, 9, 'bold'))
        primero += plan.filas
    total = len(pags) * (ALTO_ITEM + SEP_ITEM)
    alto_vis = max(1, c.winfo_height())
    c.configure(scrollregion=(0, 0, w, max(total, alto_vis)))
    if total <= alto_vis:
        c.yview_moveto(0)
        return
    foco = app.hoja_actual if (app.impresion_braille or app._esperando_hoja) else app.hoja_vista
    y0 = foco * (ALTO_ITEM + SEP_ITEM)
    arriba, abajo = c.canvasy(0), c.canvasy(alto_vis)
    if y0 < arriba or y0 + ALTO_ITEM > abajo:
        c.yview_moveto(max(0.0, (y0 - alto_vis / 3) / total))


def _rueda_cola(app, e, paso=None):
    """La rueda sobre la cola mueve SOLO la cola (nunca la página)."""
    c = app._cola_canvas
    if paso is None:
        paso = -1 if e.delta > 0 else 1
    total = len(app.paginas) * (ALTO_ITEM + SEP_ITEM)
    if total > c.winfo_height():
        c.yview_scroll(paso * 3, 'units')
    return 'break'


def _clic_cola(app, e):
    if not app.paginas:
        return
    i = int(app._cola_canvas.canvasy(e.y) // (ALTO_ITEM + SEP_ITEM))
    if 0 <= i < len(app.paginas):
        app._mostrar_hoja(i)


# =============================================================================
def _tick(app):
    try:
        if not app.editor.winfo_exists():
            return
    except tk.TclError:
        return
    try:
        app._contador_txt.set(f'Caracteres: {len(app.editor.get("1.0", "end-1c"))}')
        clave = app.api_key.get().strip()
        app._clave_estado.set('clave guardada ✓' if clave and app.recordar_clave.get()
                              else ('clave sin guardar' if clave else 'sin clave'))
        firma = (id(app.paginas), len(app.paginas), app.hoja_vista, app.hoja_actual, app.impresion_braille,
                 app._esperando_hoja, app.paso_braille if app.impresion_braille else -1,
                 tuple(sorted(getattr(app, '_hojas_impresas', ()))))
        if firma != app._panel_firma:
            app._panel_firma = firma
            _refrescar(app)
    except Exception as exc:
        print('Panel Braille:', exc)
    try:
        app.after(400, lambda: _tick(app))
    except tk.TclError:
        pass


def _estimado(app):
    clave = (id(app.paginas), app.velocidad_braille.get(), app.config_vars['duracion_punzon'].get(),
             app.config_vars['recuperacion_punzon'].get(), app.spm_x.get())
    if app._est_cache[0] != clave:
        app._est_cache = (clave, _estimado_documento(app))
    return app._est_cache[1]


def _refrescar(app):
    pags = app.paginas
    n = len(pags)
    if getattr(app, '_resumen_id', None) != id(pags):
        app._resumen_id = id(pags)
        app._resumen_num = (sum(sum(1 for lin in p.celdas for c in lin if c) for p in pags),
                            sum(len(p.puntos) for p in pags))
    celdas, puntos = app._resumen_num
    est = _estimado(app) if n else None
    app._stats_vars['hojas'].set(str(n))
    app._stats_vars['celdas'].set(f'{celdas:,}'.replace(',', ' '))
    app._stats_vars['puntos'].set(f'{puntos:,}'.replace(',', ' '))
    app._stats_vars['tiempo'].set(('≈ ' + _fmt_tiempo(est)) if n and est else '—')
    app._cola_sub.set(f'{n} hoja{"s" if n != 1 else ""} en total' if n else 'Sin hojas preparadas')
    estados = estado_hojas(app) if n else []
    if app.impresion_braille and not app._trabajo_relieve and n:
        hechos = sum(len(pags[i].puntos) for i in range(n) if estados[i] == 'impresa') + app.paso_braille
        pct = 100 * hechos / max(1, puntos)
        app._prog_txt.set(f'Imprimiendo hoja {app.hoja_actual + 1} de {n} · {pct:.0f} %')
    elif app._esperando_hoja and n:
        pct = 100 * sum(len(pags[i].puntos) for i in range(n) if estados[i] == 'impresa') / max(1, puntos)
        app._prog_txt.set(f'Cambia la hoja · sigue la {app.hoja_actual + 1} de {n}')
    elif n:
        hecho = bool(getattr(app, '_hojas_impresas', None)) and len(app._hojas_impresas) == n
        pct = 100 if hecho else 0
        app._prog_txt.set('Documento completo ✓' if hecho else 'Listo para imprimir')
    else:
        pct = 0
        app._prog_txt.set('Sin documento')
    app._prog_bar.valor = -1                     # fuerza el redibujo del texto
    app._prog_bar['value'] = pct
    _dibujar_cola(app)
