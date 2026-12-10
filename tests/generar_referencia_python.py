"""Genera tests/referencia_python.json a partir de la app Python V48 (carpeta python/ del repositorio).
Uso:  python tests/generar_referencia_python.py python
No necesita Tkinter: se sustituye por un módulo vacío solo para importar el núcleo.
"""
import json, random, sys, types
from pathlib import Path
carpeta = sys.argv[1] if len(sys.argv) > 1 else 'Python_V21'
falso = types.ModuleType('tkinter'); falso.Tk = object
for n in ('tkinter', 'tkinter.ttk', 'tkinter.filedialog', 'tkinter.messagebox'): sys.modules[n] = falso
falso.ttk = falso.filedialog = falso.messagebox = falso
falso.StringVar = falso.BooleanVar = falso.Frame = falso.Toplevel = falso.Canvas = falso.Text = object
sys.path.insert(0, carpeta)
from braille_motor import Geometria, planificar, planificar_paginas, puntos_relieve, exportar_gcode
from core_v6 import packet, parse_gcode, half_away
from dibujo_v12 import importar_dibujo, convertir_trazo_pasos, TrazoDibujo, exportar_dibujo
rnd = random.Random(7)
out = {'braille': [], 'paginas': [], 'relieve': [], 'miku': [], 'packets': [], 'gcode': [], 'dibujo': [], 'half': []}
textos = ['Hola, mundo 123', 'ÁÉÍÓÚ ñandú ¿Qué tal? ¡Bien!', 'El año 2026 tiene 365 días.\nSegunda línea (prueba) "citas"',
          'a b  c', 'Palabra' * 3, '', 'Número 10 y 20; fin: sí.']
geos = [dict(ancho=160, alto=230, hoja_ancho=160, hoja_alto=230, origen_derecho=True),
        dict(ancho=220, alto=290, hoja_ancho=215.9, hoja_alto=279.4, origen_derecho=True, invertir_x=True, avance_linea=14.0),
        dict(ancho=120, alto=100, hoja_ancho=100, hoja_alto=80, margen_x=8, margen_y=12, separacion_puntos=2.4, avance_celda=6.2,
             avance_linea=10.5, origen_derecho=True),
        dict(ancho=150, alto=150, hoja_ancho=160, hoja_alto=100, origen_derecho=True)]
for t in textos:
    for g in geos:
        try:
            p = planificar(t, Geometria(**g))
            out['braille'].append({'t': t, 'g': g, 'ok': True, 'puntos': [[q.x, q.y, q.linea, q.columna, q.numero] for q in p.puntos],
                                   'vista': p.vista_unicode, 'filas': p.filas, 'columnas': p.columnas, 'gcode': exportar_gcode(p, 12)})
        except Exception as e:
            out['braille'].append({'t': t, 'g': g, 'ok': False, 'err': str(e)})
largo = ' '.join(['palabra'] * 220) + '\n\n\nFin del documento 2026.'
for g in geos[:3]:
    try:
        ps = planificar_paginas(largo, Geometria(**g))
        out['paginas'].append({'g': g, 'ok': True, 'hojas': [[[q.x, q.y, q.linea, q.columna, q.numero] for q in p.puntos] for p in ps],
                               'vistas': [p.vista_unicode for p in ps]})
    except Exception as e:
        out['paginas'].append({'g': g, 'ok': False, 'err': str(e)})
trz = [[(20, 20), (50, 20), (50, 60)], [(20, 20), (35, 20)], [(0, 0), (3.3, 4.4), (10, 1), (10, 1), (40, 40)], [(5, 5)]]
for paso in (2.5, 1.7, 4.0):
    out['relieve'].append({'paso': paso, 't': trz, 'p': [list(q) for q in puntos_relieve(trz, paso)]})
import miku_conversacional_v39 as mk
frases = ['mueve 40mm en x y luego 40 en y', 'mueve x 10 mm y y -5', 'regresa al origen', 'establece este punto como origen 0,0',
          'haz una estrella de 60 mm e imprimela', 'dibuja un corazón de 4 cm', 'escribe "Hola, buenas tardes" en braille',
          'imprime lo que tengo en braille', 'imprime el dibujo en relieve', 'confirma la herramienta y haz una prueba del punzón tres veces',
          'pon la hoja a 21.6 cm de ancho', 'margen x a 12 mm', 'vista previa del relieve', 'hola miku', 'mueve 150 mm en x']
for f in frases:
    try:
        out['miku'].append({'f': f, 'ok': True, 'a': mk.validate_actions(mk.local_plan(f)) if mk.local_plan(f) else []})
    except Exception as e:
        out['miku'].append({'f': f, 'ok': False, 'err': str(e)})
for _ in range(200):
    c = rnd.randint(1, 14); x, y, z = (rnd.randint(-32768, 32767) for _ in range(3)); r = rnd.randint(0, 7)
    out['packets'].append([c, x, y, z, r, list(packet(c, x, y, z, r))])
for v in [0.5, -0.5, 1.5, -1.5, 2.4999, 12345.5, -7.5, 0.49999999]:
    out['half'].append([v, half_away(v)])
gcodes = ['G21\nG90\nG0 X10 Y10\nG1 X50.5 Y20\nG1 X0 Y0\n', 'G91\nG1 X5 Y5\nX5\nY-2.5\n', 'G20 G90\nG0 X1 Y1\nG1 X2.5\n',
          'G1 X400 Y0\n', 'G0 X1 Y1 Z3\n', 'G2 X1\n', 'X5\n', '(coment) G0 X3 Y4 ; fin\n%\n']
for gtxt in gcodes:
    for sx, sy in [(40, 40), (37.3, 41.9)]:
        try:
            mv = parse_gcode(gtxt, sx, sy, 2, max_x=min(20000, half_away(160 * sx)), max_y=min(20000, half_away(230 * sy)))
            out['gcode'].append({'g': gtxt, 'sx': sx, 'sy': sy, 'ok': True, 'm': [[m.dx, m.dy, m.rate, m.source] for m in mv]})
        except Exception as e:
            out['gcode'].append({'g': gtxt, 'sx': sx, 'sy': sy, 'ok': False, 'err': str(e)})
dib = ['G21\nG90\nM5\nG0 X10 Y10\nM3\nG1 X20 Y10\nG1 X20 Y20\nM5\nG0 X0 Y0\n', 'G91\nG0 X5 Y5\nM3\nG1 X10\nG1 Y10\nM5\n',
       'G0 X1 Y1\nM3\nG0 X5 Y5\n', 'M300 P10\n', 'G20\nG0 X1 Y1\nM3\nG1 X2 Y1\nM5\n']
for d in dib:
    try:
        tr = importar_dibujo(d)
        conv = [convertir_trazo_pasos(t, 37.3, 41.9, 3) for t in tr]
        out['dibujo'].append({'d': d, 'ok': True, 't': [t.puntos for t in tr],
                              'c': [[list(o), [[m.dx, m.dy] for m in ms]] for o, ms in conv], 'exp': exportar_dibujo(tr)})
    except Exception as e:
        out['dibujo'].append({'d': d, 'ok': False, 'err': str(e)})
o, ms = convertir_trazo_pasos(TrazoDibujo([(0, 0), (900, 10), (905, 640)]), 40, 40, 2)
out['dibujo_largo'] = [list(o), [[m.dx, m.dy] for m in ms]]
destino = Path(__file__).with_name('referencia_python.json')
destino.write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
print('Referencia escrita en', destino)
