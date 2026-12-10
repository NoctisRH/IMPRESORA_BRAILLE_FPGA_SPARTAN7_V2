"""V32: impresión en varias hojas, reanudación y dibujo en relieve SIN FPGA.

Simula las respuestas de la FPGA (5A 00) y ejecuta la máquina de estados real
de aplicacion_braille. No abre ventanas: funciona sin pantalla.
Uso:  python test_v32_hojas_relieve.py
"""
from __future__ import annotations
import sys
import types


class Var:
    def __init__(self, v=''):
        self.v = v; self._t = []
    def get(self): return self.v
    def set(self, v):
        self.v = v
        for f in self._t: f()
    def trace_add(self, modo, f): self._t.append(f)


class Editor:
    def __init__(self, t=''): self.t = t
    def get(self, *a): return self.t
    def delete(self, *a): self.t = ''
    def insert(self, _i, t): self.t += t


class Lienzo:
    def __getattr__(self, n): return lambda *a, **k: None
    def winfo_width(self): return 700
    def winfo_height(self): return 500


def crear_app():
    try:
        import tkinter  # noqa: F401
    except ImportError:  # entorno sin Tk: módulo mínimo para importar
        tk = types.ModuleType('tkinter')
        for n in ('Tk', 'Toplevel', 'Frame', 'Canvas', 'Text', 'StringVar', 'BooleanVar'):
            setattr(tk, n, type(n, (), {}))
        tk.TclError = Exception
        sub = {n: types.ModuleType('tkinter.' + n) for n in ('ttk', 'filedialog', 'messagebox')}
        for n, m in sub.items():
            setattr(tk, n, m); sys.modules['tkinter.' + n] = m
        sys.modules['tkinter'] = tk
    import aplicacion_braille as ab

    class Mb:
        preguntas = []
        @staticmethod
        def askyesno(t, m): Mb.preguntas.append(t); return True
        @staticmethod
        def askyesnocancel(t, m): Mb.preguntas.append(t); return True
        @staticmethod
        def showerror(t, m): raise AssertionError(f'{t}: {m}')
        showwarning = showinfo = staticmethod(lambda t, m: None)
    ab.messagebox = Mb

    app = object.__new__(ab.BrailleApp)
    app.tk = types.SimpleNamespace()  # Evitar recursión Tk.__getattr__ en objeto simulado
    app.config_vars = {k: Var(v) for k, v in ab.DEFAULTS.items()}
    c = app.config_vars
    c['ancho'].set('216'); c['alto'].set('280')
    c['hoja_ancho'].set('215.9'); c['hoja_alto'].set('279.4')
    app.spm_x = c['micropasos_x']; app.spm_y = c['micropasos_y']
    app.velocidad_braille = c['velocidad_braille']; app._dib_vel = c['dib_velocidad']
    app.sim_mostrada = Var(False); app._relieve_cache = None; app._dib_procesando = False
    for n in ('status_braille', 'hoja_var', 'pos_var', 'state_var', '_dib_estado',
              '_dib_relieve_info', '_confirmacion_dibujo', 'voice_status'):
        setattr(app, n, Var(''))
    app.pulso_largo_verificado = Var(False)
    app.editor = Editor(); app.vista_unicode = Editor(); app.canvas = Lienzo()
    app.plan = None; app.paginas = []; app._gcode_plan = False
    app.hoja_actual = app.hoja_vista = 0
    app._esperando_hoja = app._reanudando = False
    app._hoja_interrumpida = None; app._texto_paginas = None
    app._trabajo_relieve = False; app._dibujo_trazos = []; app._hojas_impresas = set()
    app.impresion_braille = app.dibujo_activo = app.job_running = False
    app.pending = None; app._braille_recovery_id = None; app._anim_braille_id = None
    app._braille_regresando = False; app._direccion_y_comprobada = False
    app._geometria_plan = None
    app.herramienta_confirmada = 'braille'
    app.serial_port = object(); app.position_known = True; app.motores_habilitados = True
    app.pos_x = app.pos_y = 0
    app.registro = []; app.log = app.registro.append
    app.vista_mostrada = Var(True)
    app.status_braille.trace_add('write', lambda: ab.BrailleApp._espejo_estado_relieve(app))

    pendientes = []
    app.after = lambda ms, f=None, *a: pendientes.append(f) or 'id'
    app.after_cancel = lambda i: None
    golpes = []

    def send(cmd, x=0, y=0, z=0, rate=None, tag='manual'):
        assert app.pending is None
        app.pending = (cmd, x, y, tag)
        def responder():
            app.pending = None
            if cmd == 0x01:
                app.pos_x += x; app.pos_y += y
            if cmd == 0x09:
                golpes.append((app.pos_x, app.pos_y))
            app._on_braille_response(cmd, 0, x, y, tag)
        pendientes.append(responder)
        return True
    app.send = send

    def correr():
        n = 0
        while pendientes:
            pendientes.pop(0)()
            n += 1
            assert n < 200000, 'bucle sin fin'
    correr.pendientes = pendientes
    return ab, app, golpes, correr, Mb


def prueba_hojas():
    ab, app, golpes, correr, Mb = crear_app()
    texto = ' '.join(['palabra'] * 600) + '\nFin del documento.'
    app.editor.t = texto
    assert app.preparar()
    n = len(app.paginas)
    assert n >= 3, n
    total = sum(len(p.puntos) for p in app.paginas)
    for i in range(n):
        app.iniciar_braille()
        assert app.impresion_braille
        assert app._reanudando == (i > 0), 'solo la hoja 2+ dice «reanudando»'
        correr()
        assert not app.impresion_braille
        assert (app.pos_x, app.pos_y) == (0, 0), 'cada hoja termina en el origen'
        if i < n - 1:
            assert app._esperando_hoja and app.hoja_actual == i + 1
            assert 'terminada' in app.status_braille.get()
        else:
            assert not app._esperando_hoja
            assert app.status_braille.get().startswith('Finalizados')
    assert len(golpes) == total, (len(golpes), total)
    print(f'  {n} hojas, {total} puntos, pausa y reanudación correctas')


def prueba_interrupcion():
    ab, app, golpes, correr, Mb = crear_app()
    app.editor.t = ' '.join(['hola'] * 700)
    assert app.preparar()
    app.iniciar_braille(); correr()          # hoja 1
    app.iniciar_braille()                    # hoja 2 en marcha...
    app._braille_fail('prueba')              # ...y falla
    assert app._hoja_interrumpida == 1
    correr.pendientes.clear(); app.pending = None   # el STOP real vacía la orden
    app.position_known = True; app.pos_x = app.pos_y = 0
    Mb.preguntas.clear()
    app.iniciar_braille()                    # pregunta y reimprime la hoja 2
    assert 'Continuar documento' in Mb.preguntas and app.hoja_actual == 1
    correr()
    print('  tras un error se ofrece reimprimir desde la hoja interrumpida')


def prueba_relieve():
    ab, app, golpes, correr, Mb = crear_app()
    from dibujo_v12 import TrazoDibujo
    import braille_motor as bm
    app._dibujo_trazos = [TrazoDibujo([(20, 20), (50, 20), (50, 60)]),
                          TrazoDibujo([(20, 20), (35, 20)])]   # se solapa: no se repite
    c = app.config_vars
    c['dib_paso_relieve'].set('2.5')
    pts = app._relieve_puntos_fisicos()
    assert len(pts) == 29, len(pts)
    geo = app._geometry()
    assert all(0 <= x <= geo.hoja_ancho and 0 <= y <= geo.hoja_alto for x, y in pts), 'dentro de la hoja'
    # Sin espejo, cada punto cae justo donde está el trazo en el editor (X = x del editor, Y = alto - y)
    assert (20.0, round(geo.alto - 20, 4)) in pts
    # Espejo: misma regla que Braille -> X_espejo = hoja_ancho - X_normal
    c['invertir_x'].set(True)
    esp = app._relieve_puntos_fisicos()
    assert [round(geo.hoja_ancho - x, 3) for x, _ in pts] == [round(x, 3) for x, _ in esp]
    g2 = app._geometry()
    bn = bm.planificar('a', geo).puntos[0].x; be = bm.planificar('a', g2).puntos[0].x
    assert abs((geo.hoja_ancho - bn) - be) < 1e-6, 'Braille usa la misma regla de espejo'
    c['invertir_x'].set(False)
    app._iniciar_relieve()
    assert app._trabajo_relieve and app.impresion_braille
    correr()
    assert len(golpes) == 29 and (app.pos_x, app.pos_y) == (0, 0)
    assert app._dib_estado.get().startswith('Dibujo terminado'), app._dib_estado.get()
    assert not app._trabajo_relieve
    print('  relieve: en la posición del editor dentro de la hoja, espejo igual que Braille y regreso a (0,0)')


if __name__ == '__main__':
    prueba_hojas()
    prueba_interrupcion()
    prueba_relieve()
    print('V32 OK: varias hojas, reanudación y dibujo en relieve')
