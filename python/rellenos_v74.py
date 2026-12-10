"""Rellenos vectoriales V7.4 para plotter; no modifica contornos ni el protocolo.

Las polilíneas están en mm, origen inferior izquierdo. Solo conecta rayas con
plumón abajo si lo pide el usuario y el conector completo es seguro.
"""
import math
from shapely.geometry import LineString, Polygon, GeometryCollection


def _lines(g):
    if g.is_empty:
        return
    if g.geom_type in ('LineString','LinearRing'):
        yield list(g.coords)
    elif hasattr(g,'geoms'):
        for child in g.geoms:
            yield from _lines(child)


def _rings(g):
    if g.is_empty:
        return
    if g.geom_type == 'Polygon':
        yield list(g.exterior.coords)
        for hole in g.interiors:
            yield list(hole.coords)
    elif hasattr(g,'geoms'):
        for child in g.geoms:
            yield from _rings(child)


def _shapely_scanlines(geom, angle, spacing, min_length):
    """Barrido bidireccional: filas alternadas, preservando huecos."""
    minx,miny,maxx,maxy=geom.bounds
    cx,cy=(minx+maxx)/2,(miny+maxy)/2
    r=math.hypot(maxx-minx,maxy-miny)+2
    a=math.radians(angle); vx,vy=math.cos(a),math.sin(a); nx,ny=-vy,vx
    count=int(math.ceil(2*r/spacing))+1
    if count>8000: raise ValueError('Rayado muy denso: aumenta separación (mm).')
    result=[]
    for i in range(count):
        d=-r+i*spacing
        p=(cx+nx*d-vx*r,cy+ny*d-vy*r)
        q=(cx+nx*d+vx*r,cy+ny*d+vy*r)
        hits=[]
        for line in _lines(geom.intersection(LineString([p,q]))):
            if len(line)<2:continue
            dist=math.dist(line[0],line[-1])
            if dist < min_length:continue
            hits.append(line)
        if not hits:continue
        hits.sort(key=lambda coords: (coords[0][0]-cx)*vx+(coords[0][1]-cy)*vy)
        # El orden de cada fila cambia, evitando volver siempre al mismo lado.
        if i%2:
            hits=[list(reversed(l)) for l in reversed(hits)]
        result.extend(hits)
    return result


def _conectores_seguros(lines, geom, max_dist, width):
    """Conservador: nunca cruza huecos ni sale de la región con el ancho elegido.

    No une polilíneas distintas si deja tinta que pudiera alterar el aspecto.
    Esta función solo se activa con la opción experimental explícita.
    """
    if not lines:return []
    allowed=geom.buffer(-max(0.0, width)*0.5)
    result=[list(lines[0])]
    for line in lines[1:]:
        prior=result[-1]
        gap=math.dist(prior[-1],line[0])
        link=LineString([prior[-1],line[0]])
        # La erosión considera la huella de la pluma. No relajamos el criterio
        # si es imposible dibujar una unión con el grosor configurado.
        if gap<=1e-8:
            prior.extend(line[1:])
        elif gap <= max_dist and not allowed.is_empty and allowed.covers(link):
            prior.extend(line)
        else:
            result.append(list(line))
    return result


def generar_relleno(geom, patron='Barrido bidireccional', separacion_mm=0.8,
                     angulo_grados=0.0, minimo_mm=0.18,
                     continuo=False, diametro_tinta_mm=1.0):
    """Devuelve listas de puntos; el llamador las envuelve en Trazo.

    Barrido bidireccional, achurado cruzado y contornos concéntricos.
    El relleno concéntrico NO promete una espiral única: separa las islas.
    """
    if geom is None or geom.is_empty:return []
    if separacion_mm<=0:raise ValueError('Separación de relleno debe ser positiva.')
    if patron not in ('Barrido bidireccional','Achurado cruzado','Concéntrico'):
        raise ValueError('Patrón de relleno desconocido')
    if patron=='Concéntrico':
        paths=[]
        current=geom
        # El primer contorno queda inset: evita trazar dos veces el borde externo.
        for _ in range(1000):
            current=current.buffer(-separacion_mm,join_style=1)
            if current.is_empty:break
            for ring in _rings(current):
                if len(ring)>2 and LineString(ring).length>=minimo_mm:
                    # Evita copiar miles de escalones subpíxel de la máscara raster.
                    ruta=LineString(ring).simplify(min(0.08,separacion_mm*0.12), preserve_topology=True)
                    coords=list(ruta.coords)
                    if coords[0]!=coords[-1]:coords.append(coords[0])
                    paths.append(coords)
            if len(paths)>10000:raise ValueError('Demasiados anillos de relleno.')
    else:
        angulos=[angulo_grados] if patron=='Barrido bidireccional' else [angulo_grados,angulo_grados+90]
        paths=[]
        for angle in angulos:
            group=_shapely_scanlines(geom,angle,separacion_mm,minimo_mm)
            if continuo:
                group=_conectores_seguros(group,geom,
                      max_dist=min(2*separacion_mm,2),width=diametro_tinta_mm)
            paths.extend(group)
    return [[(round(x,4),round(y,4)) for x,y in p] for p in paths if len(p)>=2]
