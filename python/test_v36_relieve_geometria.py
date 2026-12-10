"""Regresión V36: imagen normal, espejo, ajuste a área imprimible y arrastre.
Requiere Tk (en Linux sin monitor: xvfb-run -a python test_v36_relieve_geometria.py).
No manda comandos UART ni activa solenoide.
"""
from types import SimpleNamespace
from aplicacion_braille import BrailleApp
from dibujo_v12 import TrazoDibujo

app=BrailleApp()
try:
    app.update_idletasks()
    # Simula vectorización: x aumenta a la derecha de la IMAGEN.
    base=[TrazoDibujo([(15.,20.),(70.,20.),(70.,60.)])]
    app._dib_fin_procesamiento(base,[],None)
    app.update_idletasks()
    assert not app._relieve_fuera_de_hoja(), 'Ajustar debe dejar todos los puntos dentro del margen'
    geo=app._geometry()
    # Orden visual normal: el primer extremo izquierdo de la imagen sigue a la izquierda.
    xs=[x for x,y in app._dibujo_trazos[0].puntos]
    assert xs[0]>xs[1], f'La imagen no se convirtió al sistema X+ izquierda: {xs}'
    app.config_vars['invertir_x'].set(False)
    normal=app._relieve_puntos_fisicos()
    assert normal
    app.config_vars['invertir_x'].set(True)
    espejo=app._relieve_puntos_fisicos()
    assert len(normal)==len(espejo)
    assert all(abs(x1+x2-geo.hoja_ancho)<1e-3 and y1==y2 for (x1,y1),(x2,y2) in zip(normal,espejo))
    app.config_vars['invertir_x'].set(False)
    # Prueba de arrastre sintético: al mover no retransforma las rutas hasta soltar.
    app._redibujar_dibujo()
    app.update_idletasks()
    x,y,x2,y2=app._dib_bbox(app._dibujo_trazos)
    ox,oy,scale=app._dib_transform
    centro=SimpleNamespace(x=round(ox+(geo.ancho-(x+x2)/2)*scale),y=round(oy-(y+y2)/2*scale))
    app._dib_press(centro)
    assert app._dib_interaccion and app._dib_interaccion[0]=='mover'
    original_objeto=app._dibujo_trazos
    app._dib_drag(SimpleNamespace(x=centro.x+20,y=centro.y+10))
    assert app._dibujo_trazos is original_objeto, 'No se deben recalcular rutas durante el arrastre'
    app._dib_release(centro)
    assert app._dibujo_trazos is not original_objeto
    assert not app._relieve_fuera_de_hoja(), 'Mover nunca debe salir del área imprimible'
    print('OK V36: imagen X correcta, espejo, márgenes y arrastre sin recálculo por evento')
finally:
    app.destroy()
