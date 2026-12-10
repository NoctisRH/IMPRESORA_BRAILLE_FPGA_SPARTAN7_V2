"""Medición geométrica reproducible de trayectorias de dibujo, sin interacción con FPGA."""
from dataclasses import dataclass
from math import dist, isfinite

@dataclass(frozen=True)
class Metricas:
    trazos: int
    vertices: int
    tinta_mm: float
    vacio_mm: float
    elevaciones: int
    regreso_mm: float


def medir_trayectorias(trazos):
    tinta=vacio=0.0
    anterior=(0.0,0.0)
    n=vertices=0
    for t in trazos:
        pts=t.puntos
        if len(pts)<2:
            continue
        if not all(isfinite(float(x)) and isfinite(float(y)) for x,y in pts):
            raise ValueError('Trayectoria con coordenadas no finitas')
        n+=1
        vertices+=len(pts)
        vacio+=dist(anterior,pts[0])
        tinta+=sum(dist(a,b) for a,b in zip(pts,pts[1:]))
        anterior=pts[-1]
    regreso=dist(anterior,(0.0,0.0)) if n else 0.0
    return Metricas(n,vertices,tinta,vacio+regreso,n,regreso)


def comparar_metricas(base,final):
    if base is None:
        return None
    if base.vacio_mm<=1e-12:
        ahorro_vacio=0.0 if final.vacio_mm<=1e-12 else -float('inf')
    else:
        ahorro_vacio=100*(base.vacio_mm-final.vacio_mm)/base.vacio_mm
    return {'ahorro_vacio_pct':ahorro_vacio,
            'ahorro_elevaciones':base.elevaciones-final.elevaciones,
            'ahorro_vertices':base.vertices-final.vertices,
            'diferencia_tinta_mm':final.tinta_mm-base.tinta_mm}


def formatear_reporte(base,final):
    a=['                         ORIGINAL       RESULTADO',
       'Trazos / bajadas       {:>9}       {:>9}'.format(base.trazos if base else '—',final.trazos),
       'Subidas de plumón      {:>9}       {:>9}'.format(base.elevaciones if base else '—',final.elevaciones),
       'Vértices               {:>9}       {:>9}'.format(base.vertices if base else '—',final.vertices),
       'Distancia dibujada     {:>8.1f} mm    {:>8.1f} mm'.format(base.tinta_mm if base else 0,final.tinta_mm),
       'Plumón arriba (*)      {:>8.1f} mm    {:>8.1f} mm'.format(base.vacio_mm if base else 0,final.vacio_mm)]
    if base:
        c=comparar_metricas(base,final)
        a.append('Ahorro recorrido sin tinta: {:+.1f}% | cambios de subidas: {:+d}'.format(c['ahorro_vacio_pct'],c['ahorro_elevaciones']))
        a.append('Diferencia trazo con tinta: {:+.2f} mm'.format(c['diferencia_tinta_mm']))
    a.append('(*) Incluye salida desde (0,0) y regreso. Distancias teóricas; no tiempo real.')
    return '\n'.join(a)
