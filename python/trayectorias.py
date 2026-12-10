"""Conversión de contornos a trazos de plotter (unidades mm).
Basado en draw_sketch.py suministrado: Canny multiescala, skeletonize opcional,
findContours, ordenación de trayectorias y ajuste contain.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import math
import numpy as np
import cv2

try:
    from skimage.morphology import skeletonize
except ImportError:
    skeletonize = None


# V7.1: Shapely se usa efectivamente para geometría de relleno con huecos.
try:
    from shapely.geometry import Polygon, LineString, MultiLineString, GeometryCollection
    from shapely.ops import unary_union
    SHAPELY_DISPONIBLE = True
except ImportError:
    SHAPELY_DISPONIBLE = False

@dataclass
class Trazo:
    puntos: list[tuple[float, float]]


def _poligonos_con_huecos(mascara, escala, dx, dy, alto_mm):
    """Convierte regiones raster en Shapely Polygon, conservando huecos RETR_CCOMP.

    No convierte trazos ABIERTOS en polígonos: sólo se usa para el rayado.
    Simplificación <0.4 px para evitar miles de vértices en imágenes grandes.
    """
    img=(mascara>0).astype(np.uint8)*255
    contours,hier=cv2.findContours(img,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return None
    hierarchy=hier[0]
    def coords(c):
        simp=cv2.approxPolyDP(c,0.3,True)
        return [(dx+float(x)*escala,alto_mm-dy-float(y)*escala) for x,y in simp[:,0,:]]
    shapes=[]
    for i,c in enumerate(contours):
        if hierarchy[i][3] != -1 or len(c)<3: continue
        shell=coords(c)
        if len(shell)<3:continue
        holes=[]; child=int(hierarchy[i][2])
        while child!=-1:
            ring=coords(contours[child]);
            if len(ring)>=3:holes.append(ring)
            child=int(hierarchy[child][0])
        try:
            geom=Polygon(shell,holes)
            if not geom.is_valid:geom=geom.buffer(0)
            if geom.area>0:shapes.append(geom)
        except Exception:continue
    if not shapes:return None
    return unary_union(shapes)


def _iter_lineas_shapely(geometry):
    if geometry.is_empty:return
    if geometry.geom_type in ('LineString','LinearRing'):
        yield geometry
    elif geometry.geom_type in ('MultiLineString','GeometryCollection'):
        for g in geometry.geoms:
            yield from _iter_lineas_shapely(g)


def _barrido_shapely(mascara,angulo_grados,separacion_mm,escala,dx,dy,alto_mm,minimo_mm,continuo=False):
    """Recorta cada raya con intersección geométrica. Nunca cruza un hueco."""
    geom=_poligonos_con_huecos(mascara,escala,dx,dy,alto_mm)
    if geom is None:return []
    minx,miny,maxx,maxy=geom.bounds
    theta=math.radians(angulo_grados)
    vx,vy=math.cos(theta),math.sin(theta)
    nx,ny=-vy,vx
    cx,cy=(minx+maxx)*0.5,(miny+maxy)*0.5
    radio=math.hypot(maxx-minx,maxy-miny)*0.5+2
    salida=[]
    for off in np.arange(-radio,radio+separacion_mm*0.5,max(.05,separacion_mm)):
        a=(cx+nx*off-vx*(radio+2),cy+ny*off-vy*(radio+2))
        b=(cx+nx*off+vx*(radio+2),cy+ny*off+vy*(radio+2))
        cut=geom.intersection(LineString((a,b)))
        for line in _iter_lineas_shapely(cut):
            if line.length<minimo_mm:continue
            pts=list(line.coords)
            if len(pts)>=2:
                salida.append(Trazo([(round(x,4),round(y,4)) for x,y in pts]))
    if continuo and len(salida)>1:
        # Solo conecta dos pasadas vecinas si la unión ENTERA permanece
        # dentro de la zona de tinta. Esto añade una pequeña línea de tinta
        # y por ello está DESACTIVADO por defecto en la interfaz.
        resultado=[salida[0]]
        region=geom.buffer(0.0005)
        max_puente=min(1.6*separacion_mm,2.0)
        for prox in salida[1:]:
            anterior=resultado[-1]
            candidates=[]
            for invertir in (False,True):
                puntos=prox.puntos[::-1] if invertir else prox.puntos
                d=math.dist(anterior.puntos[-1],puntos[0])
                candidates.append((d,puntos))
            d,puntos=min(candidates,key=lambda e:e[0])
            if d<=max_puente and d>1e-9 and region.covers(LineString([anterior.puntos[-1],puntos[0]])):
                # Conservar ambos extremos; no simplificar un puente en blanco.
                anterior.puntos.extend(puntos)
            elif d<=1e-9:
                anterior.puntos.extend(puntos[1:])
            else:
                resultado.append(prox)
        return resultado
    return salida


def _barrido_mascara(mascara, angulo_grados, separacion_mm, escala,
                     dx, dy, alto_mm, minimo_mm=0.18, continuo=False):
    """Genera segmentos dentro de la máscara, con un barrido rotado.

    Cada segmento respeta los huecos claros: se levanta el plumón entre
    regiones desconectadas. La separación está expresada en mm REALES.
    """
    if SHAPELY_DISPONIBLE and np.count_nonzero(mascara):
        # Demasiados objetos minúsculos: usar barrido raster como respaldo rápido.
        n, _ = cv2.connectedComponents((mascara > 0).astype(np.uint8))
        if n < 350:
            return _barrido_shapely(mascara, angulo_grados, separacion_mm,
                                    escala, dx, dy, alto_mm, minimo_mm, continuo=continuo)
    alto, ancho = mascara.shape
    theta = math.radians(angulo_grados)
    vx, vy = math.cos(theta), math.sin(theta)
    nx, ny = -vy, vx
    cx, cy = (ancho - 1) / 2., (alto - 1) / 2.
    radio = math.hypot(ancho, alto) / 2. + 2.
    esp = max(1.0, separacion_mm / escala)
    resultado = []
    # Al incrementar el offset se construyen líneas paralelas.
    for off in np.arange(-radio, radio + 0.01, esp):
        # Muestreo aproximadamente cada píxel en la dirección longitudinal.
        t = np.arange(-radio, radio + 1.0, 1.0)
        xx = np.rint(cx + nx * off + vx * t).astype(np.int32)
        yy = np.rint(cy + ny * off + vy * t).astype(np.int32)
        dentro = (xx >= 0) & (xx < ancho) & (yy >= 0) & (yy < alto)
        seleccion = np.zeros(len(t), dtype=np.bool_)
        indices = np.flatnonzero(dentro)
        seleccion[indices] = mascara[yy[indices], xx[indices]]
        cambios = np.diff(np.r_[False, seleccion, False].astype(np.int8))
        inicios = np.flatnonzero(cambios == 1)
        finales = np.flatnonzero(cambios == -1) - 1
        for i, j in zip(inicios, finales):
            if (j-i)*escala < minimo_mm:
                continue
            a = (round(dx + float(xx[i])*escala, 4),
                 round(alto_mm - (dy + float(yy[i])*escala), 4))
            b = (round(dx + float(xx[j])*escala, 4),
                 round(alto_mm - (dy + float(yy[j])*escala), 4))
            if a != b:
                resultado.append(Trazo([a, b]))
    return resultado


def _relleno_v74(mascara, angulo_grados, separacion_mm, escala, dx, dy, alto_mm,
                 minimo_mm=0.18, patron="Clásico V7.3", continuo=False,
                 diametro_tinta_mm=1.0):
    if patron == "Clásico V7.3":
        return _barrido_mascara(mascara,angulo_grados,separacion_mm,escala,dx,dy,
                               alto_mm,minimo_mm,continuo=continuo)
    if not SHAPELY_DISPONIBLE:
        raise RuntimeError('El relleno V7.4 necesita Shapely (pip install shapely).')
    from rellenos_v74 import generar_relleno
    geom=_poligonos_con_huecos(mascara,escala,dx,dy,alto_mm)
    rutas=generar_relleno(geom,patron,separacion_mm,angulo_grados,minimo_mm,
                         continuo=continuo,diametro_tinta_mm=diametro_tinta_mm)
    return [Trazo(p) for p in rutas]


def _rellenos_artistico(gris, escala, dx, dy, alto_mm, modo,
                       separacion_relleno_mm, umbral_relleno,
                       separacion_sombreado_mm, umbral_sombreado, continuo=False,
                       patron="Clásico V7.3",angulo=0.0,diametro_tinta_mm=1.0):
    """Relleno macizo y sombra tonal. Nunca traza fuera de las máscaras."""
    suavizada = cv2.GaussianBlur(gris, (3, 3), 0.55)
    # El umbral de relleno afecta solo a las zonas MÁS oscuras.
    # Los detalles claros dentro de ellas permanecen sin rellenar.
    solido = suavizada <= umbral_relleno
    if modo == 'relleno sólido':
        return _relleno_v74(solido, angulo, separacion_relleno_mm,
                                escala, dx, dy, alto_mm, continuo=continuo,
                                patron=patron,diametro_tinta_mm=diametro_tinta_mm)
    # Dos niveles de sombreado para imitar variaciones tonales.
    # Se evita duplicar la trama sólida en los tonos muy oscuros.
    excluir = solido if modo == 'mixto + relleno' else np.zeros_like(solido)
    sombra = (suavizada <= umbral_sombreado) & (~excluir)
    oscuro = (suavizada <= max(umbral_relleno + 8,
                               min(umbral_sombreado, 125))) & (~excluir)
    trazos = []
    if modo == 'mixto + relleno':
        trazos.extend(_relleno_v74(solido, angulo, separacion_relleno_mm,
                                       escala, dx, dy, alto_mm, continuo=continuo,
                                       patron=patron,diametro_tinta_mm=diametro_tinta_mm))
    trazos.extend(_relleno_v74(sombra, angulo+32, separacion_sombreado_mm,
                                   escala, dx, dy, alto_mm, continuo=continuo,
                                   patron=patron,diametro_tinta_mm=diametro_tinta_mm))
    trazos.extend(_relleno_v74(oscuro, angulo+148, separacion_sombreado_mm,
                                   escala, dx, dy, alto_mm, continuo=continuo,
                                   patron=patron,diametro_tinta_mm=diametro_tinta_mm))
    return trazos


def _trazos_centrales(mascara, escala, dx, dy, alto_mm, simplificacion_mm):
    """Vectoriza el esqueleto de la zona oscura sin recorrer una arista dos veces.

    A diferencia de findContours sobre una linea de 1 px, un grafo de pixels
    separa bifurcaciones y visita una unica vez cada enlace de la linea central.
    Esta modalidad es apropiada para logos con trazos ANCHOS sobre fondo claro.
    """
    if skeletonize is None:
        raise ValueError('Linea central requiere scikit-image: py -m pip install scikit-image')
    esqueleto = skeletonize(mascara > 0)
    yy, xx = np.nonzero(esqueleto)
    pixels = {(int(y), int(x)) for y, x in zip(yy, xx)}
    if not pixels:
        return []
    # Grafo de 8 vecinos. Evitamos diagonales redundantes que forman triangulos.
    vecinos = {}
    movimientos = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]
    for y,x in pixels:
        nb=[]
        for dy_,dx_ in movimientos:
            q=(y+dy_,x+dx_)
            if q not in pixels:
                continue
            if abs(dy_)==1 and abs(dx_)==1:
                if (y+dy_,x) in pixels or (y,x+dx_) in pixels:
                    continue
            nb.append(q)
        vecinos[(y,x)] = sorted(nb)
    def edge(a,b):return (a,b) if a<b else (b,a)
    vistos=set()
    rutas=[]
    # Cada segmento conecta dos extremos o bifurcaciones (grado distinto a 2).
    # Los ciclos sin extremos se recorren una sola vez al final.
    def seguir(a,b):
        ruta=[a,b]
        vistos.add(edge(a,b))
        anterior,actual=a,b
        while len(vecinos[actual])==2:
            candidatos=[v for v in vecinos[actual] if v!=anterior and edge(actual,v) not in vistos]
            if not candidatos: break
            siguiente=candidatos[0]
            vistos.add(edge(actual,siguiente))
            ruta.append(siguiente)
            anterior,actual=actual,siguiente
        return ruta
    for p in sorted(pixels):
        if len(vecinos[p])==2:
            continue
        for q in vecinos[p]:
            if edge(p,q) not in vistos:
                rutas.append(seguir(p,q))
    for p in sorted(pixels):
        for q in vecinos[p]:
            if edge(p,q) not in vistos:
                rutas.append(seguir(p,q))
    trazos=[]
    epsilon_px=max(0.15,simplificacion_mm/escala)
    # Descartamos ramas muy cortas generadas por discretizacion del esqueleto.
    largo_minimo=max(0.30,2.0*simplificacion_mm)
    for ruta in rutas:
        if len(ruta)<2:continue
        largo=sum(math.dist((a[1],a[0]),(b[1],b[0]))*escala for a,b in zip(ruta,ruta[1:]))
        if largo<largo_minimo: continue
        puntos_px=np.array([(float(x),float(y)) for y,x in ruta],dtype=np.float32).reshape(-1,1,2)
        cerrado=ruta[0]==ruta[-1]
        # Para caminos abiertos, evita simplificación excesiva que recorta detalles finos.
        aprox=cv2.approxPolyDP(puntos_px,min(epsilon_px,2.5) if not cerrado else epsilon_px,cerrado)
        puntos=[]
        for px,py in aprox[:,0,:]:
            punto=(round(dx+float(px)*escala,4),round(alto_mm-(dy+float(py)*escala),4))
            if not puntos or punto!=puntos[-1]: puntos.append(punto)
        if len(puntos)>=2:
            if cerrado and len(puntos)>=3 and puntos[0]!=puntos[-1]:puntos.append(puntos[0])
            trazos.append(Trazo(puntos))
    return trazos



def _suavizar_lineas_centrales(trazos, radio_mm=0.12, simplificacion_mm=0.08):
    """Filtra dientes del esqueleto sin modificar sus extremos/bifurcaciones.

    Las líneas se remuestrean por distancia real y luego se suavizan suavemente.
    No añade contornos, rellenos ni compensación del diámetro de herramienta.
    """
    if radio_mm <= 0:
        return trazos
    salida=[]
    for trazo in trazos:
        pts=np.asarray(trazo.puntos,dtype=np.float64)
        if len(pts)<4:
            salida.append(trazo);continue
        cerrado=np.linalg.norm(pts[0]-pts[-1])<1e-6
        if cerrado: pts=pts[:-1]
        if len(pts)<4:
            salida.append(trazo);continue
        sec=np.vstack([pts,pts[0]]) if cerrado else pts
        largo_seg=np.linalg.norm(np.diff(sec,axis=0),axis=1)
        acumulado=np.r_[0,np.cumsum(largo_seg)]
        largo=float(acumulado[-1])
        if largo<=0.6: salida.append(trazo);continue
        paso=max(0.04,min(0.13, radio_mm/2))
        n=max(4,min(6000,int(np.ceil(largo/paso))))
        dist=np.linspace(0,largo,n,endpoint=not cerrado)
        xs=np.interp(dist,acumulado,sec[:,0]); ys=np.interp(dist,acumulado,sec[:,1])
        radio_muestras=max(1,int(round(radio_mm/(largo/max(1,n-1)))))
        radio_muestras=min(radio_muestras,15)
        k=np.arange(-3*radio_muestras,3*radio_muestras+1,dtype=float)
        pesos=np.exp(-0.5*(k/radio_muestras)**2);pesos/=pesos.sum()
        if cerrado:
            def filtrado(z):
                return np.convolve(np.pad(z,(len(k)//2,len(k)//2),mode='wrap'),pesos,mode='valid')
        else:
            def filtrado(z):
                out=np.convolve(np.pad(z,(len(k)//2,len(k)//2),mode='edge'),pesos,mode='valid')
                # Extremos fijos: conservar conexiones entre ramas y detalles.
                out[0]=z[0];out[-1]=z[-1]
                return out
        suav=np.column_stack((filtrado(xs),filtrado(ys))).astype(np.float32)
        simple=cv2.approxPolyDP(suav.reshape(-1,1,2),max(0.025,simplificacion_mm*0.65),cerrado)[:,0,:]
        result=[(round(float(x),4),round(float(y),4)) for x,y in simple]
        if cerrado and len(result)>=3: result.append(result[0])
        salida.append(Trazo(result) if len(result)>=2 else trazo)
    return salida



def _unir_tramos_centrales(trazos, tolerancia_mm=0.24):
    """Concatena ramas que comparten un extremo, sin dibujar un puente nuevo.

    No conecta elementos próximos pero separados: solo puntos finales cuya
    distancia es igual o inferior a la tolerancia geométrica de muestreo.
    """
    if len(trazos)<2: return trazos
    rutas=[t.puntos[:] for t in trazos if len(t.puntos)>=2]
    # Emparejamiento local; en nodos ramificados pueden quedar varios trazos.
    cambio=True
    while cambio:
        cambio=False
        for i in range(len(rutas)):
            if cambio: break
            for j in range(i+1,len(rutas)):
                a,b=rutas[i],rutas[j]
                if a[0]==a[-1] or b[0]==b[-1]:continue
                opciones=[(math.dist(a[-1],b[0]),False,False),
                          (math.dist(a[-1],b[-1]),False,True),
                          (math.dist(a[0],b[0]),True,False),
                          (math.dist(a[0],b[-1]),True,True)]
                d,rev_a,rev_b=min(opciones,key=lambda q:q[0])
                if d>tolerancia_mm:continue
                aa=a[::-1] if rev_a else a
                bb=b[::-1] if rev_b else b
                # Comparten punto de bifurcación; evitar un salto visible.
                nuevo=aa+bb[1:] if d<0.03 else aa+bb
                rutas[i]=nuevo;rutas.pop(j)
                cambio=True;break
    return [Trazo(r) for r in rutas]


def _elegir_vectorizador(mascara, escala_mm_px):
    """Heuristica general: tinta fina = eje central; superficies anchas = bordes.

    Esta clasificacion no pretende ser universal para fotografias: el usuario
    puede seleccionar manualmente contorno limpio, linea central o sombreado.
    """
    if skeletonize is None:
        return 'contorno limpio', 0.0
    puntos = int(np.count_nonzero(mascara))
    if puntos == 0:
        return 'contorno limpio', 0.0
    esqueleto = skeletonize(mascara > 0)
    distancias = cv2.distanceTransform((mascara > 0).astype(np.uint8), cv2.DIST_L2, 5)
    anchos = distancias[esqueleto]
    if not len(anchos):
        return 'contorno limpio', 0.0
    ancho_mediano_mm = float(np.median(anchos) * 2 * escala_mm_px)
    porcentaje_tinta = puntos / mascara.size
    # Comparar con el grosor de una linea razonable de plumon fino.
    if ancho_mediano_mm <= 0.65 and porcentaje_tinta < 0.28:
        return 'línea central', ancho_mediano_mm
    return 'contorno limpio', ancho_mediano_mm


def _eliminar_trazos_identicos(trazos, precision_mm=0.025):
    """Elimina duplicados exactos bajo cuantizacion sub-milimetrica.

    Conserva curvas interiores distintas; NO funde lineas paralelas cercanas.
    Para loops el punto inicial y el sentido de trazado no importan.
    """
    claves = set()
    salida = []
    for trazo in trazos:
        pts = trazo.puntos
        if len(pts) < 2:
            continue
        q = tuple((round(x/precision_mm), round(y/precision_mm)) for x,y in pts)
        if len(q) > 2 and q[0] == q[-1]:
            cuerpo = q[:-1]
            # Un contorno cerrado es equivalente si cambia su inicio o sentido.
            minimo = min(range(len(cuerpo)),key=lambda i:cuerpo[i])
            rotado = cuerpo[minimo:]+cuerpo[:minimo]
            inverso = cuerpo[::-1]
            min_inv = min(range(len(inverso)),key=lambda i:inverso[i])
            reverso = inverso[min_inv:]+inverso[:min_inv]
            clave = ('cerrado',min(rotado,reverso))
        else:
            clave = ('abierto',min(q,q[::-1]))
        if clave not in claves:
            claves.add(clave)
            salida.append(trazo)
    return salida


def _iniciar_ciclo_cerca_del_origen(trazo, posicion):
    """Rota el primer vertice de un contorno cerrado sin cambiar su forma."""
    puntos = trazo.puntos
    if len(puntos) < 4 or puntos[0] != puntos[-1]:
        return trazo
    cuerpo=puntos[:-1]
    primero=min(range(len(cuerpo)),key=lambda i:math.dist(posicion,cuerpo[i]))
    nuevo=cuerpo[primero:]+cuerpo[:primero]
    return Trazo(nuevo+[nuevo[0]])


def extraer_imagen(ruta, ancho_mm, alto_mm, detalle='medio', invertir=False,
                   minimo_puntos=9, simplificacion_mm=0.14, margen_mm=1.0,
                   max_trazos=8000, max_puntos=160000, modo='contorno detallado',
                   separacion_sombreado_mm=1.2, umbral_sombreado=160,
                   separacion_relleno_mm=0.3, umbral_relleno=100,
                   region=None, quitar_fondo=False, limpieza='ninguna',
                   area_ruido_px=12, optimizar=True, diagnostico=None,
                   suavizado_central_mm=0.12, orden_trazos="Recorrido corto",
                   minimo_trazo_mm=0.0, rayado_continuo=False,
                   patron_relleno="Clásico V7.3", angulo_relleno=0.0,
                   diametro_tinta_mm=1.0):
    """Devuelve lista de trazos en mm, con origen abajo a la izquierda (G-code)."""
    modos = ('automático (logos y dibujos)', 'contorno limpio', 'línea central', 'trazo único suavizado', 'contorno único', 'contorno', 'contorno detallado', 'sketch', 'hatch', 'mixto',
             'relleno sólido', 'sombreado inteligente', 'mixto + relleno')
    if modo not in modos:
        raise ValueError(f'Modo inválido: {modo}')
    if not 0 <= umbral_sombreado <= 255:
        raise ValueError('Umbral de sombreado debe estar entre 0 y 255')
    if not (0 <= umbral_relleno <= 255):
        raise ValueError('Umbral de relleno debe estar entre 0 y 255')
    if separacion_relleno_mm <= 0:
        raise ValueError('La separación de relleno debe ser positiva')
    if separacion_sombreado_mm <= 0:
        raise ValueError('La separación de sombreado debe ser positiva')
    img = cv2.imread(str(ruta), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError('No se pudo leer la imagen')
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if region is not None:
        x1, y1, x2, y2 = map(int, region)
        hh, ww = gris.shape
        x1, x2 = sorted((max(0,min(ww-1,x1)), max(1,min(ww,x2))))
        y1, y2 = sorted((max(0,min(hh-1,y1)), max(1,min(hh,y2))))
        if x2-x1 < 8 or y2-y1 < 8:
            raise ValueError('La región debe abarcar al menos 8 x 8 píxeles.')
        if quitar_fondo:
            # GrabCut requiere imagen a color y una zona de primer plano aproximada.
            # La máscara se limita al ROI: fuera de éste siempre será blanco.
            original = img
            rect = (x1,y1,x2-x1,y2-y1)
            mask = np.zeros(original.shape[:2], dtype=np.uint8)
            bgmodel = np.zeros((1,65), np.float64)
            fgmodel = np.zeros((1,65), np.float64)
            try:
                cv2.grabCut(original,mask,rect,bgmodel,fgmodel,5,cv2.GC_INIT_WITH_RECT)
                fg = np.where((mask==cv2.GC_FGD)|(mask==cv2.GC_PR_FGD),255,0).astype(np.uint8)
                fg = cv2.morphologyEx(fg,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
                if cv2.countNonZero(fg) == 0:
                    raise ValueError('GrabCut no identificó el sujeto.')
                gris = np.where(fg == 255,gris,255).astype(np.uint8)
            except cv2.error as ex:
                raise ValueError('No se pudo aislar el sujeto. Prueba Recorte ROI o una imagen con mayor contraste.') from ex
        else:
            gris = gris[y1:y2,x1:x2]
    elif quitar_fondo:
        raise ValueError('Selecciona una región antes de activar el aislamiento del fondo.')
    if invertir:
        gris = cv2.bitwise_not(gris)
    if limpieza != 'ninguna':
        if limpieza not in ('suave','media','fuerte'):
            raise ValueError('Limpieza inválida.')
        # Bilateral preserva mejor bordes que el desenfoque gaussiano.
        k={'suave':3, 'media':5, 'fuerte':7}[limpieza]
        gris=cv2.bilateralFilter(gris,k,30 if k==3 else 50,30 if k==3 else 50)
        umbral=205 if limpieza=='suave' else (185 if limpieza=='media' else 165)
        candidata=(gris<umbral).astype(np.uint8)
        count,labels,stats,_=cv2.connectedComponentsWithStats(candidata,8)
        tamano = max(1,int(area_ruido_px)) * {'suave':0.5,'media':1.0,'fuerte':2.0}[limpieza]
        pequenos=np.zeros_like(candidata,dtype=np.uint8)
        for i in range(1,count):
            if stats[i,cv2.CC_STAT_AREA] < tamano:
                pequenos[labels==i]=1
        gris[pequenos != 0] = 255
    # Reducimos imágenes enormes: el número de trazos debe ser útil físicamente.
    ih0, iw0 = gris.shape
    if max(ih0, iw0) > 1300:
        fac = 1300.0 / max(ih0, iw0)
        gris = cv2.resize(gris, (max(2,round(iw0*fac)), max(2,round(ih0*fac))), interpolation=cv2.INTER_AREA)
    configuraciones = {
        'bajo': ([1.0, 2.0], 0.75, 1.25),
        'medio': ([0.8, 1.6, 3.2], 0.66, 1.33),
        'alto': ([0.8, 1.2, 1.8, 2.6, 3.5], 0.55, 1.45),
    }
    if detalle not in configuraciones:
        raise ValueError('Detalle debe ser bajo, medio o alto')
    sigmas, low_scale, high_scale = configuraciones[detalle]
    if modo in ('contorno', 'contorno único'):
        sigmas = [1.4, 2.5] # evita acumular bordes casi paralelos
    # Logos de colores o siluetas sobre fondo claro: umbralizar el relleno,
    # no el borde Canny. findContours(Canny+skeleton) tiende a REPASAR segmentos.
    mascara_logo = None
    if modo in ('automático (logos y dibujos)', 'contorno limpio', 'contorno único', 'línea central', 'trazo único suavizado'):
        difuminado_logo=cv2.GaussianBlur(gris,(3,3),sigmaX=0.65)
        _,mascara_logo=cv2.threshold(difuminado_logo,0,255,
                                    cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
    # La seleccion automatica utiliza la geometria de las regiones oscuras.
    # Si desea dibujar una foto, son preferibles los modos hatch/sombreado.
    modo_solicitado = modo
    auto_ancho_mm = None
    if modo == 'automático (logos y dibujos)':
        hh, ww = gris.shape
        escala_auto = min((ancho_mm-2*margen_mm)/ww, (alto_mm-2*margen_mm)/hh)
        if escala_auto <= 0:
            raise ValueError('Área o margen de dibujo inválido')
        modo, auto_ancho_mm = _elegir_vectorizador(mascara_logo, escala_auto)
    if diagnostico is not None:
        diagnostico['modo_solicitado'] = modo_solicitado
        diagnostico['modo_elegido'] = modo
        if auto_ancho_mm is not None:
            diagnostico['ancho_trazo_medio_mm'] = round(auto_ancho_mm, 3)
    bordes = np.zeros_like(gris)
    for sigma in ([] if mascara_logo is not None else sigmas):
        difuminado = cv2.GaussianBlur(gris, (0, 0), sigmaX=sigma)
        v = float(np.median(difuminado))
        low = int(max(0, low_scale * v))
        high = int(min(255, high_scale * v))
        if high <= low:
            low, high = 50, 150
        bordes = cv2.bitwise_or(bordes, cv2.Canny(difuminado, low, high, L2gradient=True))
    if modo in ('hatch', 'relleno sólido', 'sombreado inteligente'):
        bordes[:] = 0
    elif modo in ('sketch', 'mixto', 'mixto + relleno'):
        # V7.1: No unir Canny con un umbral: produciría los dos lados de cada
        # trazo de tinta. El grafo recorre su centro una sola vez.
        adapt = cv2.adaptiveThreshold(gris,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                      cv2.THRESH_BINARY_INV, 17, 8)
        bordes = adapt
    # V7: Separar explícitamente regiones cerradas y caminos ABIERTOS.
    # No se debe convertir una polilínea abierta en polígono con findContours.
    # RETR_TREE sólo para máscaras de regiones y huecos; los modos de bordes
    # se recorren como GRAFO de píxeles, conservando extremos y bifurcaciones.
    modos_regiones = ('contorno limpio', 'contorno único')
    modos_lineas = ('contorno', 'contorno detallado', 'sketch', 'mixto', 'mixto + relleno')
    # Los trazos sobre tinta gruesa se siguen por su centro, no por dos orillas.
    if modo in modos_lineas:
        sigma=cv2.GaussianBlur(gris,(3,3),0.55)
        _,linea_central_mascara=cv2.threshold(sigma,0,255,
                                            cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
        # En fotos se recomienda sketch con máscara adaptativa; para line art,
        # el Otsu global es más estable y evita superponer bordes Canny.
        bordes=linea_central_mascara if modo in ('contorno','contorno detallado') else bordes

    if modo in modos_regiones:
        contornos, _ = cv2.findContours(
            mascara_logo, cv2.RETR_EXTERNAL if modo=='contorno único' else cv2.RETR_TREE,
            cv2.CHAIN_APPROX_NONE)
    else:
        contornos = []
    if diagnostico is not None:
        diagnostico['motor_geometrico'] = ('regiones cerradas con huecos' if modo in modos_regiones
                                            else 'grafo de curvas abiertas (sin cierre forzado)'
                                            if modo in modos_lineas else 'línea central / relleno por máscaras')
    ih, iw = gris.shape
    disponible_x = ancho_mm - 2 * margen_mm
    disponible_y = alto_mm - 2 * margen_mm
    if disponible_x <= 0 or disponible_y <= 0:
        raise ValueError('El margen debe ser menor que la mitad del área de dibujo')
    escala = min(disponible_x / iw, disponible_y / ih)
    dx = (ancho_mm - iw * escala) / 2.0
    dy = (alto_mm - ih * escala) / 2.0
    trazos = _trazos_centrales(mascara_logo, escala, dx, dy, alto_mm,
                              simplificacion_mm) if modo in ('línea central','trazo único suavizado') else []
    if modo in modos_lineas:
        # Seguimiento topológico por aristas, no por bordes de una región.
        # Cada arista se visita una única vez; no se añade una cuerda al cerrar.
        trazos.extend(_trazos_centrales(bordes, escala, dx, dy, alto_mm,
                                        simplificacion_mm))
    if modo == 'trazo único suavizado':
        trazos = _suavizar_lineas_centrales(trazos, suavizado_central_mm, simplificacion_mm)
        trazos = _unir_tramos_centrales(trazos, tolerancia_mm=min(0.24,max(0.10,1.25*escala)))
    if modo == 'trazo único suavizado':
        # Puntos muy compactos (ojos, nariz) colapsan a un pixel durante la
        # esqueletización: recuperamos su frontera exterior una sola vez.
        componentes, etiquetas, estadisticas, _ = cv2.connectedComponentsWithStats(mascara_logo,8)
        for ci in range(1,componentes):
            xx,yy,ww,hh,area = [int(v) for v in estadisticas[ci]]
            if ww<3 or hh<3 or ww*hh==0 or area/(ww*hh)<0.56:
                continue
            if area*escala*escala < 0.10:
                continue
            bloque=((etiquetas[yy:yy+hh,xx:xx+ww]==ci).astype(np.uint8)*255)
            cs,_=cv2.findContours(bloque,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
            if not cs:continue
            cnt=max(cs,key=cv2.contourArea)
            simplificado=cv2.approxPolyDP(cnt,max(0.2,simplificacion_mm/escala),True)
            pts=[(round(dx+(xx+float(px))*escala,4),
                  round(alto_mm-(dy+(yy+float(py))*escala),4)) for px,py in simplificado[:,0,:]]
            if len(pts)>=3:
                pts.append(pts[0])
                trazos.append(Trazo(pts))
        if diagnostico is not None:
            diagnostico['modo_detalles_compactos']='contorno simple de ojos/nariz'
    for contorno in contornos:
        if len(contorno) < minimo_puntos:
            continue
        approx = cv2.approxPolyDP(contorno, max(0.01, simplificacion_mm / escala), True)
        puntos = []
        for (px, py) in approx[:, 0, :]:
            # La imagen crece hacia abajo; las coordenadas del papel hacia arriba.
            punto = (round(dx + px * escala, 4), round(alto_mm - (dy + py * escala), 4))
            if not puntos or punto != puntos[-1]:
                puntos.append(punto)
        if len(puntos) < 2:
            continue
        if cv2.arcLength(contorno, True) * escala >= 2 * simplificacion_mm:
            if len(puntos) >= 3 and puntos[0] != puntos[-1]:
                puntos.append(puntos[0])
            trazos.append(Trazo(puntos))
    # V7: rayado recortado a una máscara real; no se unen extremos que
    # atraviesen papel blanco, detalles o regiones desconectadas.
    if modo in ('hatch', 'mixto'):
        filtrada=cv2.GaussianBlur(gris,(5,5),0.9)
        sombra=(filtrada < umbral_sombreado)
        trazos.extend(_relleno_v74(sombra, angulo_relleno+16, separacion_sombreado_mm,
                                       escala, dx, dy, alto_mm, minimo_mm=0.18, continuo=rayado_continuo,
                                       patron=patron_relleno,diametro_tinta_mm=diametro_tinta_mm))
        if modo=='hatch':
            sombra_fuerte=(filtrada < min(75,umbral_sombreado))
            trazos.extend(_relleno_v74(sombra_fuerte, angulo_relleno+112, separacion_sombreado_mm*1.4,
                                           escala, dx, dy, alto_mm, minimo_mm=0.18, continuo=rayado_continuo,
                                           patron=patron_relleno,diametro_tinta_mm=diametro_tinta_mm))
    if modo in ('relleno sólido', 'sombreado inteligente', 'mixto + relleno'):
        trazos.extend(_rellenos_artistico(
            gris, escala, dx, dy, alto_mm, modo,
            separacion_relleno_mm, umbral_relleno,
            separacion_sombreado_mm, umbral_sombreado, continuo=rayado_continuo,
            patron=patron_relleno,angulo=angulo_relleno,diametro_tinta_mm=diametro_tinta_mm))
    trazos_previo = len(trazos)
    trazos = _eliminar_trazos_identicos(trazos)
    if diagnostico is not None:
        diagnostico['trazos_duplicados_descartados'] = trazos_previo - len(trazos)
    if diagnostico is not None:
        # Tramo base posterior a vectorización/limpieza, anterior al ordenado.
        # Se usa para comparar sin ejecutar dos veces la vectorización.
        diagnostico['trazos_base']=[Trazo(list(p.puntos)) for p in trazos]
    # Ordenar por distancia desde el extremo del trazo previo (y permitir invertir trazo).
    # Greedy O(n^2), limitado deliberadamente para que la GUI no se bloquee con dibujos enormes.
    if len(trazos) > max_trazos:
        raise ValueError(f'Imagen demasiado compleja: {len(trazos)} trazos; máximo {max_trazos}. Aumenta rayado (mm) o usa otro estilo.')
    if sum(len(t.puntos) for t in trazos) > max_puntos:
        raise ValueError(f'Demasiados vértices: máximo {max_puntos}. Aumenta ligeramente la simplificación o el rayado.')
    # El filtro es OPCIONAL: de forma predeterminada no elimina ojos ni detalles.
    from optimizacion_v65 import optimizar_trazos
    return optimizar_trazos(trazos,
        modo=(orden_trazos if optimizar else 'Original'),
        minimo_mm=minimo_trazo_mm)


def exportar_gcode(trazos, velocidad_mm_min=240):
    """Convención local: M3=plumón abajo, M5=arriba. No es GRBL estándar Z servo."""
    lineas = ["; G-code simplificado del plotter FPGA", "G21", "G90", "M5"]
    for trazo in trazos:
        if len(trazo.puntos) < 2:
            continue
        x, y = trazo.puntos[0]
        lineas += [f'G0 X{x:.3f} Y{y:.3f}', 'M3']
        for x, y in trazo.puntos[1:]:
            lineas.append(f'G1 X{x:.3f} Y{y:.3f} F{float(velocidad_mm_min):.1f}')
        lineas.append('M5')
    lineas.append('G0 X0 Y0')
    return '\n'.join(lineas) + '\n'


def importar_gcode(texto):
    """Admite G0/G1, G20/G21, G90/G91, M3/M5, F, X,Y. Rechaza arcos y Z."""
    import re
    absoluto = True
    factor = 1.0
    x = y = 0.0
    lapiz = False
    trazos = []
    actual = []
    for num, linea in enumerate(texto.splitlines(), 1):
        linea = re.sub(r'\([^)]*\)', '', linea.split(';', 1)[0]).strip().upper()
        if not linea:
            continue
        codigos = re.findall(r'([A-Z])\s*([-+]?\d+(?:\.\d+)?)', linea)
        if not codigos or re.sub(r'([A-Z])\s*([-+]?\d+(?:\.\d+)?)', '', linea).strip():
            raise ValueError(f'Línea {num}: sintaxis G-code no compatible: {linea}')
        params = {}
        for letra, valor in codigos:
            params[letra] = float(valor)
        if any(k not in 'GMXYF' for k in params):
            raise ValueError(f'Línea {num}: solo se admiten G/M/X/Y/F (no Z)')
        g = round(params['G']) if 'G' in params else None
        m = round(params['M']) if 'M' in params else None
        if 'G' in params and abs(params['G']-g)>1e-9:
            raise ValueError(f'Línea {num}: comando G inválido')
        if 'M' in params and abs(params['M']-m)>1e-9:
            raise ValueError(f'Línea {num}: comando M inválido')
        if g is not None:
            if g == 20: factor = 25.4
            elif g == 21: factor = 1.0
            elif g == 90: absoluto = True
            elif g == 91: absoluto = False
            elif g not in (0, 1):
                raise ValueError(f'Línea {num}: G{g} no admitido (solo G0/G1/G20/G21/G90/G91)')
        if m is not None:
            if m == 3:
                if not lapiz:
                    actual = [(x, y)]
                    lapiz = True
            elif m == 5:
                if lapiz and len(actual) >= 2:
                    trazos.append(Trazo(actual))
                actual = []
                lapiz = False
            else:
                raise ValueError(f'Línea {num}: M{m} no admitido (solo M3/M5)')
        if 'X' in params or 'Y' in params:
            if g not in (0, 1):
                raise ValueError(f'Línea {num}: coordenadas requieren G0 o G1')
            nx = (params['X'] * factor if absoluto else x + params['X'] * factor) if 'X' in params else x
            ny = (params['Y'] * factor if absoluto else y + params['Y'] * factor) if 'Y' in params else y
            if not math.isfinite(nx) or not math.isfinite(ny):
                raise ValueError('Coordenada inválida')
            if g == 0 and lapiz:
                raise ValueError(f'Línea {num}: no se permite G0 con el plumón abajo')
            if g == 1 and lapiz:
                actual.append((nx, ny))
            x, y = nx, ny
    if lapiz and len(actual) >= 2:
        trazos.append(Trazo(actual))
    return trazos


def metricas_trayectorias(trazos):
    """Longitudes y saltos (mm) para estimar duración sin hardware."""
    dibujado = libre = 0.0
    anterior=(0.,0.)
    validos=0
    segmentos=0
    for trazo in trazos:
        pts=trazo.puntos
        if len(pts)<2: continue
        validos+=1
        libre+=math.dist(anterior,pts[0])
        dibujado+=sum(math.dist(a,b) for a,b in zip(pts,pts[1:]))
        segmentos+=len(pts)-1
        anterior=pts[-1]
    libre+=math.dist(anterior,(0.,0.))
    return dict(trazos=validos,segmentos=segmentos,mm_dibujo=dibujado,mm_libre=libre)


def estimar_tiempo(trazos, pasos_x, pasos_y, pasos_z, contacto_z, velocidad=1):
    """Estimación ideal aproximada basada en velocidades VHDL V5.4.

    DDA XY: los medios pasos del eje dominante determinan el tiempo.
    Se agregan rampas, transiciones Z y sobrecarga UART como aproximación.
    No predice pérdida de pasos, fricción ni cambios de velocidad exactos.
    """
    tasas=[100.,200.,300.,450.,600.]
    v=max(0,min(4,int(velocidad)))
    tasa=tasas[v]
    xy_steps=0.0
    saltos=0.0
    prev=(0.,0.)
    ntrazos=0
    for trazo in trazos:
        pts=trazo.puntos
        if len(pts)<2: continue
        ntrazos+=1
        q=pts[0]
        xy_steps+=max(abs((q[0]-prev[0])*pasos_x),abs((q[1]-prev[1])*pasos_y))
        saltos+=math.dist(prev,q)
        for a,b in zip(pts,pts[1:]):
            xy_steps+=max(abs((b[0]-a[0])*pasos_x),abs((b[1]-a[1])*pasos_y))
        prev=pts[-1]
    xy_steps+=max(abs(prev[0]*pasos_x),abs(prev[1]*pasos_y))
    # Cada trazo requiere bajada y subida. El VHDL ejecuta Z en solitario.
    z_steps=2*ntrazos*max(0,int(contacto_z))
    minimo=(xy_steps+z_steps)/tasa
    # Rampa y protocolo de ida/vuelta: muy dependientes del número de segmentos.
    # No sumamos a la vez todos los overheads de manera ficticiamente precisa.
    movimientos=sum(max(0,len(t.puntos)-1) for t in trazos)+2*ntrazos
    margen=0.03*movimientos + 0.15*ntrazos
    return {'min_segundos':minimo,'estimado_segundos':minimo+margen,
            'pasos_xy':xy_steps,'pasos_z':z_steps,'comandos_aprox':movimientos,
            'trazos':ntrazos,'saltos_mm':saltos}
