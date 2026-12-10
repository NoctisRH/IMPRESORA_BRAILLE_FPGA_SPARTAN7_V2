"""Comprobaciones sin FPGA para el límite, optimización acotada y exportación."""
from pathlib import Path
import tempfile
from unittest.mock import patch
import numpy as np
import cv2
from trayectorias import Trazo, extraer_imagen
from dibujo_v12 import TrazoDibujo, exportar_dibujo, importar_dibujo
from optimizacion_v65 import _dos_opt_local_grande, _distancia_aire


def run():
    with tempfile.TemporaryDirectory() as d:
        ruta=Path(d)/'test.png'
        cv2.imwrite(str(ruta),np.full((64,64),255,dtype=np.uint8))
        # Fuerza 5203 rutas internas, independientemente de CV/OCR.
        r=[Trazo([(1+i%80*0.1,1+i//80*0.1),(1.05+i%80*0.1,1+i//80*0.1)]) for i in range(5203)]
        with patch('trayectorias._rellenos_artistico',return_value=r),patch('trayectorias._eliminar_trazos_identicos',side_effect=lambda t:t):
            salida=extraer_imagen(str(ruta),200,200,modo='relleno sólido',orden_trazos='Original')
        assert len(salida)>=5203, len(salida)
        # 8000 sí, 8001 debe bloquearse para evitar un consumo ilimitado.
        with patch('trayectorias._rellenos_artistico',return_value=r),patch('trayectorias._eliminar_trazos_identicos',side_effect=lambda t:t):
            try:extraer_imagen(str(ruta),200,200,modo='relleno sólido',orden_trazos='Original',max_trazos=5000)
            except ValueError as exc:assert 'máximo 5000' in str(exc)
            else:raise AssertionError('No respetó el límite explícito')
        # Comprobar optimizador grande: reduce o conserva viajes sin borrar dibujos.
        rutas=[Trazo([(float(i%90),float(i//90)),(float(i%90)+0.01,float(i//90))]) for i in range(5203)]
        antes=_distancia_aire(rutas)
        despues=_dos_opt_local_grande(rutas)
        assert len(despues)==5203
        assert _distancia_aire(despues)<=antes+1e-6
        # Exporta los trazos reales (ningún límite de vista previa en el G-code).
        texto=exportar_dibujo([TrazoDibujo(list(t.puntos)) for t in despues])
        assert texto.splitlines().count('M3')==5203
        assert len(importar_dibujo(texto))==5203
        print('OK V20: >5000 trazos, límite configurado, 2-opt acotado y G-code íntegro')

if __name__=='__main__':run()
