from braille_motor import convertir,planificar,Geometria,exportar_gcode
from core_v6 import packet,parse_gcode,half_away

def run():
    assert convertir('a')==[['1']]
    assert convertir('ñáéíóúü')==[['12456','12356','2346','34','346','23456','1256']]
    assert convertir('A1')==[['46','1','3456','1']]
    assert convertir('123')==[['3456','1','12','14']]
    assert convertir('Hola')[0][0]=='46'
    p=planificar('a',Geometria())
    assert len(p.puntos)==1 and (p.puntos[0].x,p.puntos[0].y)==(10,10)
    p=planificar('l',Geometria())
    assert len(p.puntos)==3
    assert {(a.x,a.y) for a in p.puntos}=={(10,10),(10,12.5),(10,15)}
    m=planificar('Hola, mundo 123',Geometria())
    assert len(m.puntos)>20
    assert 'M300 P12' in exportar_gcode(m)
    assert len(packet(0x09,12))==10
    try:planificar('🙂',Geometria())
    except ValueError:pass
    else:raise AssertionError('Debe bloquear emoji')
    try:planificar('a'*30,Geometria(ancho=50))
    except ValueError:pass
    else:raise AssertionError('Debe bloquear palabra que rebasa área')
    assert half_away(2.5)==3
    print('OK: 13 verificaciones, conversión y geometría Braille, UART y validación básica.')
if __name__=='__main__':run()
