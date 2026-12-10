"""V33 — Pestaña Braille rediseñada con dos diseños para comparar.

A · Estudio:        vista grande + columna de tarjetas (celdas, resumen,
                    estadísticas, hoja en vista y Miku).
B · Tira de hojas:  vista grande + tira de miniaturas de cada hoja con su
                    estado (lista / en curso / impresa / falta), progreso y Miku.

Solo construye la INTERFAZ: crea los mismos widgets y variables que usaba la
V32 (editor, canvas, vista_unicode, visual_braille, api_key, modelo_gemini,
combo_modelos, voice_status, status_braille...) y llama a las mismas funciones.
Las estadísticas se leen del estado de la app; nunca cambian el trabajo.
"""
from __future__ import annotations

import json
import math
import tkinter as tk
from pathlib import Path
from tkinter import ttk

ASSETS = Path(__file__).resolve().parent / 'assets'
DISENOS = ('A · Estudio', 'B · Tira de hojas')

# Colores de la paleta AVANXE (los mismos que tema_avanxe)
CARD = '#ffffff'
SOFT = '#eef7ff'
LINE = '#cfe5f6'
INK = '#173852'
HEAD = '#133b63'
MUTED = '#647f96'
BLUE = '#1377bd'
DOT = '#155a9a'
ESTADOS = {  # texto, fondo, letra
    'lista': ('lista', '#e2f2ff', '#155082'),
    'curso': ('en curso', '#1787c8', '#ffffff'),
    'siguiente': ('siguiente', '#fff1d6', '#8a5a00'),
    'impresa': ('impresa', '#d9f5ea', '#0b6e55'),
    'falta': ('falta', '#f1f4f7', '#5f6f7d'),
}


def _fmt_tiempo(seg):
    if seg is None:
        return '—'
    if seg < 90:
        return f'{seg:.0f} s'
    if seg < 5400:
        return f'{seg/60:.0f} min'
    return f'{seg/3600:.1f} h'


def _miku(master, alto):
    """Miku con gorro (sin fondo) escalada; None si falta Pillow o la imagen."""
    try:
        from PIL import Image, ImageTk
        im = Image.open(ASSETS / 'miku_conectado.png').convert('RGBA')
        w, h = im.size
        im = im.resize((max(1, int(w * alto / h)), alto), Image.LANCZOS)
        fondo = Image.new('RGBA', im.size, (255, 255, 255, 255))
        fondo.alpha_composite(im)
        return ImageTk.PhotoImage(fondo.convert('RGB'), master=master)
    except Exception:
        return None


def construir(app, tab):
    """V34: una sola interfaz de impresora con cola y controles accesibles.

    Esta función sólo reorganiza widgets; los comandos siguen apuntando a los
    métodos originales de la aplicación y no modifica G-code ni hardware.
    """
    v = app.config_vars
    app.diseno_braille = v['braille_diseno']  # compatibilidad de configuración V33
    app.diseno_braille.set(DISENOS[1])
    app._panel_firma = None
    app._queue_firma = None
    app._resumen_txt = tk.StringVar(value='Genera la vista previa.')
    app._hoja_txt = tk.StringVar(value='—')

    def seccion(parent, titulo, **kw):
        f = ttk.LabelFrame(parent, text=titulo, **kw)
        return f

    # Entrada de texto y accesos rápidos, siempre accesibles.
    cab = ttk.Frame(tab)
    cab.pack(fill='x', pady=(0, 6))
    izq = seccion(cab, '✎  Texto para convertir a Braille')
    izq.pack(side='left', fill='both', expand=True, padx=(0, 8))
    contador = ttk.Frame(izq)
    contador.pack(fill='x', padx=9, pady=(4, 0))
    ttk.Label(contador, text='Escribe, importa o dicta el contenido del documento.',
              foreground=MUTED).pack(side='left')
    app._contador_txt = tk.StringVar(value='0 caracteres')
    ttk.Label(contador, textvariable=app._contador_txt, foreground=BLUE).pack(side='right')
    app.editor = tk.Text(izq, height=4, wrap='word', undo=True, font=('Segoe UI', 11),
                         bg='#ffffff', fg=INK, insertbackground=INK,
                         relief='flat', padx=12, pady=8, highlightthickness=1,
                         highlightbackground=LINE, highlightcolor=BLUE)
    app.editor.pack(fill='both', expand=True, padx=9, pady=(5, 8))
    app.editor.insert('1.0', v['texto_ejemplo'].get() if 'texto_ejemplo' in v else 'Hola, mundo 123')

    der = seccion(cab, '◉  Resumen del documento')
    der.pack(side='right', fill='both')
    app._stats_vars = {}
    items = [('hojas','Hojas'),('puntos','Puntos'),('celdas','Celdas'),('tiempo','Tiempo estimado')]
    for i,(key,name) in enumerate(items):
        box = tk.Frame(der, bg=('#e9f7ff' if i % 2 == 0 else '#e6f7f4'),
                       highlightthickness=1, highlightbackground=LINE, width=124)
        box.grid(row=i//2, column=i%2, sticky='nsew', padx=4, pady=4)
        var = tk.StringVar(value='—' if key == 'tiempo' else '0')
        app._stats_vars[key] = var
        tk.Label(box,text=name,bg=box['bg'],fg=MUTED,font=('Segoe UI',9)).pack(pady=(6,0),padx=8)
        tk.Label(box,textvariable=var,bg=box['bg'],fg=HEAD,
                 font=('Segoe UI',14,'bold')).pack(pady=(0,6),padx=8)
    der.columnconfigure(0,weight=1)
    der.columnconfigure(1,weight=1)

    # Herramientas que el usuario necesita a diario (visibles sin desplegar).
    herramientas = seccion(tab, '◉  Entrada de documentos y grabación de voz')
    herramientas.pack(fill='x', pady=(0, 6))
    row = ttk.Frame(herramientas)
    row.pack(fill='x', padx=7, pady=(5, 2))
    for texto, cmd in (
        ('⌨  Actualizar texto',app.preparar),
        ('▣  Imagen / PDF',app.abrir_documento),
        ('☰  Importar TXT',app.abrir_txt),
        ('●  Iniciar grabación',app.iniciar_audio),
        ('■  Detener y transcribir',app.detener_audio),
        ('♫  Abrir audio',app.importar_audio),
    ):
        ttk.Button(row,text=texto,command=cmd).pack(side='left',padx=(0,5),pady=2)
    app._clave_estado = tk.StringVar(value='Gemini: sin clave')
    app._voz_abierta = tk.BooleanVar(value=False)
    mini = ttk.Frame(herramientas)
    mini.pack(fill='x',padx=9,pady=(0,5))
    ttk.Label(mini,textvariable=app.voice_status,foreground=MUTED,
              wraplength=670).pack(side='left')
    ttk.Label(mini,textvariable=app._clave_estado,foreground=BLUE).pack(side='right',padx=7)

    # Credenciales y selección de modelo plegables (no exponer API key).
    api = ttk.Frame(tab)
    api.pack(fill='x',pady=(0,6))
    boton_api = ttk.Button(api,text='⚙  Configuración avanzada: Gemini / API key  ▾')
    boton_api.pack(fill='x')
    cuerpo_voz = ttk.LabelFrame(api,text='Clave y modelo de Gemini')
    f = ttk.Frame(cuerpo_voz)
    f.pack(fill='x',padx=8,pady=(7,3))
    ttk.Label(f,text='Gemini API key:').pack(side='left')
    app.api_key = tk.StringVar()
    app.recordar_clave = tk.BooleanVar(value=False)
    ttk.Entry(f,textvariable=app.api_key,show='•',width=38).pack(side='left',padx=7)
    ttk.Checkbutton(f,text='Recordar en este equipo',variable=app.recordar_clave,
                    command=app._guardar_clave_gemini).pack(side='left',padx=5)
    ttk.Button(f,text='Olvidar clave',command=app._olvidar_clave_gemini).pack(side='left',padx=4)
    fm = ttk.Frame(cuerpo_voz)
    fm.pack(fill='x',padx=8,pady=(3,5))
    ttk.Label(fm,text='Modelo para audio:').pack(side='left')
    app.modelo_gemini = tk.StringVar(value='gemini-3.5-flash-lite')
    app.combo_modelos = ttk.Combobox(fm,textvariable=app.modelo_gemini,
         values=['gemini-3.5-flash-lite','gemini-3.5-flash','gemini-3.8-flash'],
         width=30,state='normal')
    app.combo_modelos.pack(side='left',padx=6)
    ttk.Button(fm,text='Consultar modelos con mi clave',
               command=app.consultar_modelos_gemini).pack(side='left',padx=4)
    ttk.Label(cuerpo_voz,text='Micrófono: WAV mono 16 kHz. Gemini transcribe al detener; no usa Live ni Speech-to-Text.',
              foreground=MUTED).pack(anchor='w',padx=8,pady=(0,6))
    def alternar_voz():
        abierto = app._voz_abierta.get()
        if abierto:
            cuerpo_voz.pack_forget()
        else:
            cuerpo_voz.pack(fill='x',pady=(4,0))
        app._voz_abierta.set(not abierto)
        boton_api.configure(text=('⚙  Ocultar configuración avanzada  ▴' if not abierto
                                  else '⚙  Configuración avanzada: Gemini / API key  ▾'))
    boton_api.configure(command=alternar_voz)
    app._cargar_clave_gemini()
    app.api_key.trace_add('write',lambda *_: app._guardar_clave_gemini(silencioso=True))
    app.modelo_gemini.trace_add('write',lambda *_: app._guardar_clave_gemini(silencioso=True))

    # Acciones principales: un solo lugar para imprimir o detener.
    acciones = seccion(tab,'⠿  Braille · Preparar y enviar a la impresora')
    acciones.pack(fill='x',pady=(0,6))
    botones = ttk.Frame(acciones)
    botones.pack(fill='x',padx=7,pady=5)
    app._acciones_braille = acciones
    ttk.Button(botones,text='✧  Generar vista previa',command=app.preparar).pack(side='left',padx=4)
    ttk.Button(botones,text='▣  Imprimir Braille / continuar',command=app.iniciar_braille).pack(side='left',padx=4)
    ttk.Button(botones,text='■  Cancelar (STOP)',command=app.cancelar_braille).pack(side='left',padx=4)
    ttk.Button(botones,text='✓  Confirmar herramienta',command=app.confirmar_herramienta_braille).pack(side='left',padx=4)
    extras = ttk.Menubutton(botones,text='Más opciones ▾')
    menu = tk.Menu(extras,tearoff=False)
    for texto,cmd in (
        ('Exportar G-code Braille',app.guardar_gcode_braille),
        ('Abrir G-code Braille',app.abrir_gcode_braille),
        ('Prueba: boa y elefante',app.cargar_prueba_boa),
    ):
        menu.add_command(label=texto,command=cmd)
    extras.configure(menu=menu)
    extras.pack(side='right',padx=4)

    # Una sola área de previsualización y simulación; cola lateral de hojas.
    visual = ttk.Frame(tab)
    visual.pack(fill='both',expand=True,pady=(0,5))
    app.visual_braille = visual
    marco = seccion(visual,'◉  Vista previa · simulación sin FPGA')
    marco.pack(side='left',fill='both',expand=True,padx=(0,8))
    app._centro_braille = marco
    barra = ttk.Frame(marco)
    barra.pack(fill='x',padx=5,pady=4)
    ttk.Button(barra,text='◉  Vista previa',command=lambda: _modo_visual(app,'puntos')).pack(side='left',padx=3)
    ttk.Button(barra,text='▶  Animar recorrido',command=lambda: _modo_visual(app,'animar')).pack(side='left',padx=3)
    ttk.Button(barra,text='■  Detener',command=app._detener_braille_local).pack(side='left',padx=3)
    ttk.Checkbutton(barra,text='Mostrar',variable=app.vista_mostrada,
                    command=app._toggle_vista_braille).pack(side='right')
    ttk.Button(barra,text='Hoja ▶',command=lambda:app._ver_hoja(1)).pack(side='right',padx=2)
    ttk.Label(barra,textvariable=app.hoja_var).pack(side='right',padx=3)
    ttk.Button(barra,text='◀ Hoja',command=lambda:app._ver_hoja(-1)).pack(side='right',padx=2)
    app.canvas = tk.Canvas(marco,bg='#ffffff',height=330,width=620,
                           highlightthickness=1,highlightbackground=LINE)
    app.canvas.pack(fill='both',expand=True,padx=7,pady=(0,7))
    app.canvas.bind('<Configure>',lambda e:_redibujar_vista(app))

    lateral = seccion(visual,'▤  Cola de impresión')
    lateral.pack(side='right',fill='y')
    lateral.configure(width=272)
    lateral.pack_propagate(False)
    app._queue_parent = lateral
    app._queue_count = tk.StringVar(value='Sin hojas preparadas')
    ttk.Label(lateral,textvariable=app._queue_count,foreground=MUTED).pack(anchor='w',padx=8,pady=4)
    qwrap = ttk.Frame(lateral)
    qwrap.pack(fill='both',expand=True,padx=5)
    app._queue_canvas = tk.Canvas(qwrap,bg=SOFT,highlightthickness=0,width=250,height=250)
    app._queue_canvas.pack(side='left',fill='both',expand=True)
    qscroll = ttk.Scrollbar(qwrap,orient='vertical',command=app._queue_canvas.yview)
    qscroll.pack(side='right',fill='y')
    app._queue_canvas.configure(yscrollcommand=qscroll.set)
    app._queue_list = tk.Frame(app._queue_canvas,bg=SOFT)
    app._queue_window = app._queue_canvas.create_window((0,0),window=app._queue_list,anchor='nw')
    app._queue_list.bind('<Configure>',lambda e:app._queue_canvas.configure(
        scrollregion=app._queue_canvas.bbox('all')))
    app._queue_canvas.bind('<Configure>',lambda e:app._queue_canvas.itemconfigure(
        app._queue_window,width=e.width))
    app._queue_canvas.bind('<MouseWheel>',lambda e:app._queue_canvas.yview_scroll(
        -1 if e.delta>0 else 1,'units'))
    app._prog_txt = tk.StringVar(value='Sin documento')
    app._prog_bar = ttk.Progressbar(lateral,maximum=100)
    ttk.Label(lateral,textvariable=app._prog_txt,wraplength=230).pack(anchor='w',padx=8,pady=(5,2))
    app._prog_bar.pack(fill='x',padx=8,pady=(0,5))
    # Miku adicional pequeña en esquina inferior derecha, sin tocar las otras dos imágenes.
    app._miku_dice = tk.StringVar(value='¡Hola! Genera una vista previa ♪')
    pie_miku = ttk.Frame(lateral)
    pie_miku.pack(side='bottom',fill='x',padx=5,pady=3)
    app._miku_peq = _miku(pie_miku,64)
    if app._miku_peq is not None:
        tk.Label(pie_miku,image=app._miku_peq,bd=0,bg=CARD).pack(side='right')
    ttk.Label(pie_miku,textvariable=app._miku_dice,wraplength=155,
              foreground=MUTED).pack(side='left',padx=2)

    # Unicode permanece disponible para generación/importación de G-code.
    app.vista_unicode = tk.Text(tab,height=1,width=1)
    # No se muestra por defecto: se puede abrir con el botón sin ocupar pantalla.
    def abrir_unicode():
        panel = tk.Toplevel(app)
        panel.title('Celdas Braille Unicode')
        panel.geometry('640x320')
        text = tk.Text(panel,wrap='word',font=('Segoe UI Symbol',16))
        text.pack(fill='both',expand=True,padx=12,pady=12)
        text.insert('1.0',app.vista_unicode.get('1.0','end-1c'))
        text.configure(state='disabled')
    # Acceso visible con teclado; el texto real lo gestiona app.vista_unicode.
    ttk.Button(tab,text='⠿  Consultar celdas Unicode',command=abrir_unicode).pack(anchor='w',pady=(0,4))

    config = ttk.Frame(tab)
    config.pack(fill='x',pady=(0,4))
    ttk.Label(config,text='Velocidad Braille (0–7):').pack(side='left')
    ttk.Combobox(config,textvariable=app.velocidad_braille,values=[str(i) for i in range(8)],
                 state='readonly',width=5).pack(side='left',padx=6)
    ttk.Label(config,textvariable=app.status_braille,wraplength=800,
              foreground=INK).pack(side='left',padx=8)
    ayuda = ttk.Frame(tab)
    ayuda.pack(fill='x')
    ttk.Label(ayuda,text='Seguridad: solo X/Y y punzón · espera de retracción · cambio de hoja con pausa · '
              'origen superior derecho (X+ izquierda, Y+ abajo).',foreground=MUTED,
              wraplength=1100).pack(anchor='w')

    app.after(300,lambda:_tick(app))


def _modo_visual(app,modo):
    if not app.vista_mostrada.get():
        app.vista_mostrada.set(True)
        app._toggle_vista_braille()
    if modo == 'animar':
        app._animar_braille_local()
    else:
        _redibujar_vista(app)


# =============================================================================
def _aplicar_diseno(app, guardar=False):
    if app.diseno_braille.get() == DISENOS[1]:
        app._col_estudio.pack_forget()
        app._tira_estudio.pack(side='bottom', fill='x', pady=(6, 0), before=app.canvas)
    else:
        app._tira_estudio.pack_forget()
        app._col_estudio.pack(side='right', fill='y', padx=(8, 0), before=app._centro_braille)
    app._panel_firma = None
    if guardar:
        # Recordar el diseño sin pasar por la validación de «Guardar configuración».
        try:
            from aplicacion_braille import CONFIG_FILE
            try:
                datos = json.loads(CONFIG_FILE.read_text(encoding='utf-8'))
            except (FileNotFoundError, ValueError, OSError):
                datos = {}
            datos['braille_diseno'] = app.diseno_braille.get()
            CONFIG_FILE.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass


def _redibujar_vista(app):
    if getattr(app, 'paginas', None) and not getattr(app, '_anim_braille_id', None):
        try:
            app.dibujar(app.paginas[app.hoja_vista])
        except Exception:
            pass


def estado_hojas(app):
    """Estado de cada hoja para la tira (solo lectura)."""
    n = len(app.paginas)
    impresas = getattr(app, '_hojas_impresas', set())
    res = []
    for i in range(n):
        if app.impresion_braille and not app._trabajo_relieve and i == app.hoja_actual:
            res.append('curso')
        elif i in impresas:
            res.append('impresa')
        elif app._esperando_hoja and i == app.hoja_actual:
            res.append('siguiente')
        elif impresas or app._esperando_hoja:
            res.append('falta')
        else:
            res.append('lista')
    return res


def _estimado_documento(app):
    try:
        pulso = int(app.config_vars['duracion_punzon'].get())
        espera = int(app.config_vars['recuperacion_punzon'].get())
        from core_v6 import RATES
        vel = RATES[int(app.velocidad_braille.get())] / max(0.001, float(app.spm_x.get()))
    except (ValueError, IndexError):
        return None
    total = 0.0
    for p in app.paginas:
        pts = [(q.x, q.y) for q in p.puntos]
        viaje = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip([(0., 0.)] + pts, pts + [(0., 0.)]))
        total += len(pts) * (pulso + espera) / 1000 + viaje / vel
    return total


def _extracto(plan, n=70):
    from braille_motor import ALFABETO
    inverso = {v: k for k, v in ALFABETO.items()}
    texto = ' '.join(''.join(inverso.get(c, '') if c else ' ' for c in linea) for linea in plan.celdas)
    texto = ' '.join(texto.split())
    return (texto[:n] + '…') if len(texto) > n else texto


def _tick(app):
    """Refresca contador, clave, estadísticas y la tira solo cuando algo cambió."""
    try:
        if not app.editor.winfo_exists():
            return
    except tk.TclError:
        return
    try:
        texto = app.editor.get('1.0', 'end-1c')
        app._contador_txt.set(f'{len(texto)} caracteres')
        app._clave_estado.set('⚿ Gemini: clave guardada ✓' if app.recordar_clave.get() and app.api_key.get().strip()
                              else ('⚿ Gemini: clave escrita (no guardada)' if app.api_key.get().strip()
                                    else '⚿ Gemini: sin clave'))
        firma = (id(app.paginas), len(app.paginas), app.hoja_vista, app.hoja_actual, app.impresion_braille,
                 app._esperando_hoja, app.paso_braille if app.impresion_braille else -1,
                 tuple(sorted(getattr(app, '_hojas_impresas', ()))), 'cola_vertical')
        if firma != app._panel_firma:
            app._panel_firma = firma
            _refrescar(app)
    except Exception as exc:  # el panel nunca debe interrumpir la máquina
        print('Panel Braille:', exc)
    try:
        app.after(400, lambda: _tick(app))
    except tk.TclError:
        pass


def _refrescar(app):
    pags = app.paginas
    n = len(pags)
    celdas = sum(sum(1 for lin in p.celdas for c in lin if c) for p in pags)
    puntos = sum(len(p.puntos) for p in pags)
    lineas = sum(p.filas for p in pags)
    est = _estimado_documento(app) if n else None
    app._stats_vars['hojas'].set(str(n))
    app._stats_vars['celdas'].set(str(celdas))
    app._stats_vars['puntos'].set(str(puntos))
    app._stats_vars['tiempo'].set(_fmt_tiempo(est) if n else '—')
    if n:
        texto = app._texto_paginas or ''
        app._resumen_txt.set(
            (f'Texto: {texto[:38]}{"…" if len(texto) > 38 else ""}\n' if texto else 'G-code importado\n')
            + f'Caracteres: {len(texto)}\nCeldas: {celdas}\nRenglones: {lineas}')
        p = pags[app.hoja_vista]
        primero = sum(q.filas for q in pags[:app.hoja_vista]) + 1
        rango = f'renglones {primero}–{primero + p.filas - 1}' if p.filas else 'sin renglones'
        app._hoja_txt.set(f'Hoja {app.hoja_vista + 1} de {n}: {rango}\n{len(p.puntos)} puntos\n“{_extracto(p)}”')
    else:
        app._resumen_txt.set('Genera la vista previa.')
        app._hoja_txt.set('—')

    # Progreso y mensaje de Miku
    estados = estado_hojas(app) if n else []
    if app.impresion_braille and not app._trabajo_relieve and n:
        hechos = sum(len(pags[i].puntos) for i in range(n) if estados[i] == 'impresa') + app.paso_braille
        pct = 100 * hechos / max(1, puntos)
        app._prog_txt.set(f'Hoja {app.hoja_actual + 1} de {n}\n{pct:.0f} % del documento')
        app._prog_bar['value'] = pct
        app._miku_dice.set(f'Imprimiendo la hoja {app.hoja_actual + 1}… no toques el papel ♪')
    elif app._esperando_hoja and n:
        pct = 100 * sum(len(pags[i].puntos) for i in range(n) if estados[i] == 'impresa') / max(1, puntos)
        app._prog_txt.set(f'Hoja {app.hoja_actual} lista\nsigue la {app.hoja_actual + 1} de {n}')
        app._prog_bar['value'] = pct
        app._miku_dice.set('Cambia la hoja y pulsa Imprimir o B3 para seguir ♪')
    elif n:
        hecho = bool(getattr(app, '_hojas_impresas', None)) and len(app._hojas_impresas) == n
        app._prog_txt.set(f'{n} hoja{"s" if n != 1 else ""} · {_fmt_tiempo(est)}')
        app._prog_bar['value'] = 100 if hecho else 0
        app._miku_dice.set('¡Documento completo! ✿' if hecho else 'Revisa las hojas y pulsa Imprimir ♪')
    else:
        app._prog_txt.set('Sin documento')
        app._prog_bar['value'] = 0
        app._miku_dice.set('¡Hola! Escribe algo y genera la vista ♪')
    if hasattr(app,'_queue_list'):
        firma_cola=(id(pags),len(pags),app.hoja_vista,app.hoja_actual,
                    tuple(estados),tuple(sorted(getattr(app,'_hojas_impresas',()))))
        if firma_cola != getattr(app,'_queue_firma',None):
            app._queue_firma=firma_cola
            _dibujar_cola_vertical(app,estados)


def _dibujar_tira(app, estados):
    c = app._tira_canvas
    c.delete('all')
    pags = app.paginas
    if not pags:
        c.create_text(12, 60, anchor='w', fill=MUTED, font=('Segoe UI', 10),
                      text='Las miniaturas de cada hoja aparecen al generar la vista previa.')
        c.configure(scrollregion=(0, 0, 400, 120))
        return
    try:
        geo = app._geometry()
        hw, hh = geo.hoja_ancho, geo.hoja_alto
    except Exception:
        hw, hh = 216, 279
    alto_m = 86
    ancho_m = max(40, alto_m * hw / hh)
    paso = ancho_m + 22
    for i, plan in enumerate(pags):
        x0 = 10 + i * paso
        y0 = 6
        sel = i == app.hoja_vista
        c.create_rectangle(x0 + 2, y0 + 2, x0 + ancho_m + 2, y0 + alto_m + 2, fill='#dbe9f5', outline='')
        c.create_rectangle(x0, y0, x0 + ancho_m, y0 + alto_m, fill='#ffffff',
                           outline=BLUE if sel else LINE, width=3 if sel else 1, tags=(f'h{i}',))
        s = ancho_m / hw
        salto = max(1, len(plan.puntos) // 500)
        for q in plan.puntos[::salto]:
            px = x0 + (hw - q.x) * s
            py = y0 + q.y * s
            c.create_rectangle(px, py, px + 1, py + 1, fill=DOT, outline='', tags=(f'h{i}',))
        txt, fondo, letra = ESTADOS[estados[i]]
        c.create_text(x0 + ancho_m / 2, y0 + alto_m + 10, text=f'Hoja {i + 1}', fill=HEAD,
                      font=('Segoe UI', 9, 'bold'), tags=(f'h{i}',))
        w = 8 + 6 * len(txt)
        cx = x0 + ancho_m / 2
        c.create_rectangle(cx - w / 2, y0 + alto_m + 18, cx + w / 2, y0 + alto_m + 32, fill=fondo, outline='',
                           tags=(f'h{i}',))
        c.create_text(cx, y0 + alto_m + 25, text=txt, fill=letra, font=('Segoe UI', 8, 'bold'), tags=(f'h{i}',))
    c.configure(scrollregion=(0, 0, 20 + len(pags) * paso, alto_m + 40), height=alto_m + 40)
    app._tira_paso = (10, paso, ancho_m)


def _clic_tira(app, e):
    if not getattr(app, 'paginas', None) or not hasattr(app, '_tira_paso'):
        return
    x = app._tira_canvas.canvasx(e.x)
    x0, paso, ancho = app._tira_paso
    i = int((x - x0) // paso)
    if 0 <= i < len(app.paginas) and (x - x0) - i * paso <= ancho:
        app._mostrar_hoja(i)


def _dibujar_cola_vertical(app, estados):
    """Lista de páginas reutilizando el estado real de la impresión."""
    cont=app._queue_list
    for hijo in cont.winfo_children():
        hijo.destroy()
    n=len(app.paginas)
    app._queue_count.set(f'{n} hoja{"s" if n!=1 else ""} en total' if n else 'Sin hojas preparadas')
    if not n:
        tk.Label(cont,text='Las hojas aparecerán aquí\ncuando generes la vista previa.',
                 fg=MUTED,bg=SOFT,justify='center',font=('Segoe UI',10)).pack(fill='x',pady=25)
        return
    for i,p in enumerate(app.paginas):
        estado=estados[i] if i<len(estados) else 'lista'
        tag,fondo,letra=ESTADOS[estado]
        seleccionado=(i==app.hoja_vista)
        tarjeta=tk.Frame(cont,bg='#ffffff',highlightthickness=2 if seleccionado else 1,
                        highlightbackground=BLUE if seleccionado else LINE,
                        cursor='hand2')
        tarjeta.pack(fill='x',padx=5,pady=4)
        mini=tk.Canvas(tarjeta,width=46,height=59,bg='#ffffff',highlightthickness=1,
                       highlightbackground=LINE)
        mini.pack(side='left',padx=(8,7),pady=7)
        try:
            geo=app._geometry()
            hw=max(1,geo.hoja_ancho)
            hh=max(1,geo.hoja_alto)
            s=min(38/hw,52/hh)
            for pt in p.puntos[::max(1,len(p.puntos)//130)]:
                xx=4+(hw-pt.x)*s;yy=4+pt.y*s
                mini.create_oval(xx,yy,xx+1.8,yy+1.8,fill=DOT,outline='')
        except Exception:
            pass
        txt=tk.Frame(tarjeta,bg='#ffffff')
        txt.pack(side='left',fill='both',expand=True,pady=8)
        primero=sum(q.filas for q in app.paginas[:i])+1
        rango=f'Renglones {primero}–{primero+p.filas-1}' if p.filas else f'{len(p.puntos)} puntos'
        tk.Label(txt,text=f'Hoja {i+1}',font=('Segoe UI',10,'bold'),bg='#ffffff',fg=HEAD,
                 anchor='w').pack(fill='x')
        tk.Label(txt,text=rango,font=('Segoe UI',9),bg='#ffffff',fg=MUTED,
                 anchor='w').pack(fill='x')
        tk.Label(tarjeta,text=tag,bg=fondo,fg=letra,font=('Segoe UI',9,'bold'),
                 padx=6,pady=5).pack(side='right',padx=6)
        def seleccionar(event=None,idx=i):
            app._mostrar_hoja(idx)
        for w in (tarjeta,mini,txt):
            w.bind('<Button-1>',seleccionar)
        for w in txt.winfo_children():
            w.bind('<Button-1>',seleccionar)
