"""Pruebas sin FPGA de la geometría con origen a derecha y las dos pruebas del punzón."""
from unittest.mock import patch
from braille_motor import Geometria, planificar
from aplicacion_braille import BrailleApp

# Lectura física izquierda->derecha a pesar de que X+ crece hacia la izquierda.
g=Geometria(ancho=200, alto=220, hoja_ancho=160, hoja_alto=220, origen_derecho=True)
p=planificar('aa',g)
assert p.puntos[0].x==150.0 and p.puntos[1].x==144.0,[(z.x,z.y) for z in p.puntos]
g_inv=Geometria(ancho=200,alto=220,hoja_ancho=160,hoja_alto=220,origen_derecho=True,invertir_x=True)
assert planificar('a',g_inv).puntos[0].x==10.0

app=BrailleApp()
try:
    assert app._geometry().origen_derecho
    assert app.punzon_prueba_estado.get()
    app.config_vars['duracion_punzon'].set('250')
    app.config_vars['recuperacion_punzon'].set('800')
    app.herramienta_confirmada='braille'
    app.pending=None;app.job_running=False;app.dibujo_activo=False;app.impresion_braille=False
    calls=[]
    app.send=lambda cmd,*args,**kwargs: calls.append((cmd,args,kwargs)) or True
    # Modo sin FPGA nunca envia UART.
    app.serial_port=None
    app._simular_punzon()
    assert 'SIMULACIÓN' in app.punzon_prueba_estado.get()
    assert not calls
    # Modo físico sin conexión indica causa, en lugar de silencio.
    with patch('aplicacion_braille.messagebox.showwarning'):
        app._punch_setup()
    assert 'conexión UART' in app.punzon_prueba_estado.get()
    assert not calls
    app.serial_port=object()
    app.pulso_largo_verificado.set(True)
    app._punch_setup()
    assert len(calls)==1 and calls[0][0]==0x09 and calls[0][1][0]==250
    app._on_braille_response(0x09,0,0,0,'braille_prueba_punzon')
    assert 'confirmó' in app.punzon_prueba_estado.get()
    # Los previsualizadores mantienen (0,0) a la derecha.
    app.update_idletasks()
    app.preparar()
    app.actualizar_simulacion('braille')
    text=[app.sim_canvas.itemcget(i,'text') for i in app.sim_canvas.find_all() if app.sim_canvas.type(i)=='text']
    assert any('(0,0)' in t for t in text) and any('X+' in t for t in text)
    print('OK regresion V30: origen derecho, espejo independiente y test de punzon sin FPGA')
finally:
    app.destroy()
