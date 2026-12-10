"""Pruebas de la V31 sin movimiento ni FPGA."""
from braille_motor import Geometria, planificar, agregar_dibujo_boa

base=Geometria(ancho=160,alto=230,hoja_ancho=160,hoja_alto=230,
              origen_derecho=True,origen_superior=True,
              separacion_puntos=3.0,avance_celda=8.0,avance_linea=14.0)
p=planificar('hola',base)
# Numeración Braille vertical: fila 1 > superior, fila 2 centro, fila 3 inferior.
assert next(pt.y for pt in p.puntos if pt.columna==0 and pt.numero==1)==10
assert next(pt.y for pt in p.puntos if pt.columna==0 and pt.numero==2)==13
# Salto de renglón aumenta Y hacia abajo físicamente en sistema Braille V31.
rows=planificar('a\na',base)
assert rows.puntos[1].y-rows.puntos[0].y==14
# Espejo invierte X, nunca invierte las filas verticales.
flip=Geometria(**{**base.__dict__,'invertir_x':True})
mir=planificar('hola',flip)
assert [pt.y for pt in mir.puntos]==[pt.y for pt in p.puntos]
assert p.puntos[0].x+mir.puntos[0].x==base.hoja_ancho
# No hay límites arbitrarios 2.3-2.7 etc.
Geometria(separacion_puntos=3.2,avance_celda=8.8,avance_linea=15.7).validar()
# Protecciones hoja/área mecánica intactas.
try:
    Geometria(ancho=160,alto=230,hoja_ancho=215.9,hoja_alto=279.4).validar()
    raise AssertionError('Carta debe fallar sin el área mecánica suficiente')
except ValueError: pass
# La ilustración original ocupa la página y mantiene todos los puntos dentro.
s=('LA BOA Y EL ELEFANTE\nUna boa se comio un elefante. Desde afuera, su figura '
   'parecia una montaña pequeña. Un niño dibujo la escena y quiso explicar '
   'que el elefante estaba escondido en la barriga de la serpiente. '
   'Los mayores no lo comprendieron.')
g=Geometria(origen_derecho=True,origen_superior=True,avance_linea=14)
plan=planificar(s,g)
antes=len(plan.puntos)
agregar_dibujo_boa(plan,g)
assert len(plan.puntos)>antes and all(0<=pt.x<=160 and 0<=pt.y<=230 for pt in plan.puntos)
print('V31 OK: Braille arriba/abajo, espejo, geometría libre, hoja segura e ilustración')
