from dibujo_v12 import importar_dibujo,exportar_dibujo,validar_trazos,convertir_trazo_pasos
from pathlib import Path

def check():
    data='G21\nG90\nM5\nG0 X10 Y10\nM3\nG1 X10 Y20\nG1 X20 Y20\nM5\nG0 X0 Y0\n'
    trazos=importar_dibujo(data)
    assert len(trazos)==1 and len(trazos[0].puntos)==3
    validar_trazos(trazos,160,230,40,40)
    origen, movs=convertir_trazo_pasos(trazos[0],40,40,3)
    assert origen==(400,400) and sum(m.dx for m in movs)==400 and sum(m.dy for m in movs)==400
    assert len(importar_dibujo(exportar_dibujo(trazos)))==1
    for wrong in ('M300 P12','G0 X2 Y2\nM3\nG0 X5 Y5','G0 X2 Y2\nM3\nG2 X5 Y5','G92 X0 Y0','G1 Z4'):
        try:importar_dibujo(wrong)
        except ValueError:pass
        else:raise AssertionError('se aceptó: '+wrong)
    try:validar_trazos(trazos,12,12,40,40)
    except ValueError:pass
    else:raise AssertionError('No detectó límite')
    print('OK V12: M3/M5, bloqueo M300/G2/Z, límites y micropasos')
if __name__=='__main__':check()
