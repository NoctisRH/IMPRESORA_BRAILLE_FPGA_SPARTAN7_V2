"""Regresión V37: marco de puntos reales, zoom pequeño, espejo y arrastre.
Ejecutar con entorno gráfico: python test_v37_marco_relieve.py
Sin FPGA, sin puerto serial y sin disparo del punzón.
"""
from types import SimpleNamespace
from aplicacion_braille import BrailleApp
from dibujo_v12 import TrazoDibujo

app=BrailleApp()
try:
    app.update_idletasks()
    app._dib_fin_procesamiento([TrazoDibujo([(10,20),(60,20),(60,60)])],[],None)
    app.update_idletasks()
    # Imita el caso de la captura: figura reducida a pocos milímetros.
    app._dib_ancho.set('14.5')
    app._dib_alto.set('14.5')
    assert app._dib_aplicar_editor()
    app.update_idletasks()
    for espejo in (False, True):
        app.config_vars['invertir_x'].set(espejo)
        app._redibujar_dibujo()
        app.update_idletasks()
        bbox=app._dib_bbox_visible()
        assert bbox is not None
        izq,arr,der,aba=bbox
        assert der>izq and aba>arr
        # Todos los puntos finales visibles están dentro de la caja dibujada.
        x0,y0,s=app._dib_transform
        geo=app._geometry()
        for x,y in app._relieve_puntos_dibujo():
            cx=x0+(geo.ancho-x)*s;cy=y0-y*s
            assert izq-1e-5<=cx<=der+1e-5 and arr-1e-5<=cy<=aba+1e-5
        # El rectángulo del canvas coincide con el de la geometría exacta.
        rect=app._dib_canvas.coords('marco_rect')
        assert len(rect)==4 and all(abs(a-b)<.01 for a,b in zip(rect,bbox)), (rect,bbox)
        # Seleccionar el centro y mover en pantalla hacia la derecha.
        evento=SimpleNamespace(x=(izq+der)/2,y=(arr+aba)/2)
        app._dib_press(evento)
        assert app._dib_interaccion and app._dib_interaccion[0]=='mover', (espejo,app._dib_interaccion)
        x_antes=float(app._dib_pos_x.get())
        app._dib_drag(SimpleNamespace(x=evento.x+8,y=evento.y))
        x_despues=float(app._dib_pos_x.get())
        if espejo: assert x_despues>=x_antes, (x_antes,x_despues)
        else: assert x_despues<=x_antes, (x_antes,x_despues)
        app._dib_release(evento)
        assert not app._relieve_fuera_de_hoja()
        # Seleccionar también el tirador naranja y reducir un poco.
        app._redibujar_dibujo()
        izq,arr,der,aba=app._dib_bbox_visible()
        hx=(der+14) if espejo else (izq-14)
        hy=aba+14
        app._dib_press(SimpleNamespace(x=hx,y=hy))
        assert app._dib_interaccion and app._dib_interaccion[0]=='escalar'
        app._dib_drag(SimpleNamespace(x=hx + (-6 if espejo else 6),y=hy))
        app._dib_release(SimpleNamespace(x=hx,y=hy))
        assert not app._relieve_fuera_de_hoja()
    print('V37 OK: caja pequeña coincide con puntos finales; espejo y arrastre/escalado en ambos sentidos')
finally:
    app.destroy()
