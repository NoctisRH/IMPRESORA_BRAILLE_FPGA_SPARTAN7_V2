"""Ordenación experimental de trazos para plotter AVANXE.

Solo modifica orden, orientación e inicio de contornos cerrados;
NO crea ni borra líneas. Se conserva la convención M3/M5.
"""
import math
from trayectorias import Trazo


def longitud(trazo):
    return sum(math.dist(a,b) for a,b in zip(trazo.puntos,trazo.puntos[1:]))


def _cerrado(t):
    return len(t.puntos)>3 and math.dist(t.puntos[0],t.puntos[-1])<=0.002


def _rotar_cerrado(trazo, anterior):
    p=trazo.puntos[:-1]
    i=min(range(len(p)),key=lambda j:math.dist(anterior,p[j]))
    return Trazo(p[i:]+p[:i]+[p[i]])


def _distancia_aire(trazos, inicio=(0.,0.), retorno=True):
    prev=inicio
    largo=0.
    for t in trazos:
        largo+=math.dist(prev,t.puntos[0]);prev=t.puntos[-1]
    if retorno: largo+=math.dist(prev,inicio)
    return largo


def _dos_opt(rutas, max_pasadas=2):
    """2-opt sobre extremos: invierte el orden y sentido de cada segmento.
    Los ciclos cerrados se tratan como iguales en ambos sentidos.
    """
    n=len(rutas)
    if n<4:return rutas
    # Evita O(n^3): máximo 2 barridos de pares.
    for _ in range(max_pasadas):
        cambio=False
        for i in range(n-2):
            a=(0.,0.) if i==0 else rutas[i-1].puntos[-1]
            b=rutas[i].puntos[0]
            for j in range(i+1,n):
                c=rutas[j].puntos[-1]
                d=(0.,0.) if j==n-1 else rutas[j+1].puntos[0]
                actual=math.dist(a,b)+math.dist(c,d)
                alterno=math.dist(a,c)+math.dist(b,d)
                if alterno+1e-8<actual:
                    bloque=rutas[i:j+1][::-1]
                    rutas[i:j+1]=[Trazo(t.puntos[::-1]) for t in bloque]
                    cambio=True
                    break
            if cambio:break
        if not cambio:break
    return rutas




def _union_continua_segura(rutas, tolerancia=0.008, angulo_max=22):
    """Une solo extremos virtualmente coincidentes y tangentes alineadas.

    No agrega segmentos de conexion: el punto final/ inicial permanece intacto.
    Solo procede con una pareja sin ambiguedad y con extremo en grado 1;
    no intenta unir bifurcaciones ni tramos con saltos reales.
    """
    if len(rutas)<2:
        return rutas
    from collections import defaultdict
    bucket=defaultdict(list)
    cell=max(tolerancia,1e-6)
    for i,t in enumerate(rutas):
        if len(t.puntos)<2 or _cerrado(t):continue
        for end,point in enumerate((t.puntos[0],t.puntos[-1])):
            key=(round(point[0]/cell),round(point[1]/cell))
            bucket[key].append((i,end))
    parent=list(range(len(rutas)))
    paths=[list(t.puntos) for t in rutas]
    def tangent(p, at_start):
        # Orientación saliente en un extremo (hacia el interior de la curva)
        a,b=(p[0],p[1]) if at_start else (p[-1],p[-2])
        length=math.dist(a,b)
        if length<1e-10:return None
        return ((b[0]-a[0])/length,(b[1]-a[1])/length)
    used=set()
    for candidates in bucket.values():
        # Solo un nodo inequívoco compartido por exactamente dos extremos
        if len(candidates)!=2:continue
        (i,ei),(j,ej)=candidates
        if i==j or i in used or j in used:continue
        p=paths[i];q=paths[j]
        if math.dist(p[0 if ei==0 else -1],q[0 if ej==0 else -1])>tolerancia:continue
        a=tangent(p,ei==0);b=tangent(q,ej==0)
        if a is None or b is None:continue
        # Los vectores entran en direcciones opuestas en la unión para continuar rectos.
        if -(a[0]*b[0]+a[1]*b[1])<math.cos(math.radians(angulo_max)):continue
        left=p if ei==1 else p[::-1]
        right=q if ej==0 else q[::-1]
        merged=left+right[1:]  # evita dibujar un salto hasta el inicio casi idéntico
        paths[i]=merged
        used.add(i);used.add(j)
        parent[j]=-1
    return [Trazo(paths[i]) for i in range(len(rutas)) if parent[i]!=-1]

def _quitar_duplicados_reversibles(rutas, precision=0.002):
    """Quita sólo polilíneas idénticas (también en sentido contrario).

    No aproxima líneas paralelas por anchura de plumón ni suprime detalles.
    """
    seen=set(); out=[]
    for t in rutas:
        if len(t.puntos)<2:continue
        pts=tuple((round(x/precision),round(y/precision)) for x,y in t.puntos)
        # No se altera la forma ni el recorrido de los trazos conservados.
        key=min(pts,pts[::-1])
        if key not in seen:
            seen.add(key);out.append(t)
    return out


def _union_iterativa_conservadora(rutas, pasadas=5):
    """Une sólo extremos existentes y continuidad tangencial inequívoca.

    Las uniones se repiten porque cada fusión puede habilitar otra; jamás crea
    puentes por proximidad visual ni compensa grosor de plumón.
    """
    for _ in range(pasadas):
        prev=len(rutas)
        rutas=_union_continua_segura(rutas,tolerancia=0.003,angulo_max=25)
        if len(rutas)==prev:break
    return rutas


def _dos_opt_local_grande(rutas, ventana=20):
    """2-opt acotado para miles de trazos; evita el coste global cuadrático.

    No modifica vértices ni crea líneas: solo invierte orden y sentido
    de conjuntos contiguos cuando reduce el viaje entre trazos.
    """
    n=len(rutas)
    for i in range(n-2):
        a=(0.,0.) if i==0 else rutas[i-1].puntos[-1]
        b=rutas[i].puntos[0]
        mejor=0.0; mejor_j=None
        for j in range(i+1,min(i+ventana+1,n)):
            c=rutas[j].puntos[-1]
            d=(0.,0.) if j==n-1 else rutas[j+1].puntos[0]
            ahorro=(math.dist(a,b)+math.dist(c,d))-(math.dist(a,c)+math.dist(b,d))
            if ahorro>mejor+1e-5:
                mejor=ahorro;mejor_j=j
        if mejor_j is not None:
            bloque=rutas[i:mejor_j+1][::-1]
            rutas[i:mejor_j+1]=[Trazo(t.puntos[::-1]) for t in bloque]
    return rutas


def optimizar_trazos(trazos, modo='Recorrido corto', minimo_mm=0.0):
    """Genera COPIAS de las rutas; nunca altera las entradas.

    Opciones:
      - Recorrido corto: vecino cercano + 2-opt + rotación de ciclos.
      - Lectura izquierda a derecha: orden espacial para logos/textos.
      - Original: no modifica el orden ni sentido.
    """
    rutas=[Trazo(list(t.puntos)) for t in trazos if len(t.puntos)>=2]
    if minimo_mm<0:raise ValueError('El filtro de microtrazos no puede ser negativo')
    if minimo_mm:
        rutas=[t for t in rutas if longitud(t)>=minimo_mm]
    if modo in ('vpype (geometría)', 'V7.2 avanzado (vpype + 2-opt)', 'V7.3 avanzado seguro (vpype + 2-opt)'):
        # Se ejecuta el motor real de vpype cuando está instalado en el entorno.
        # Evitamos unir caminos por proximidad: tolerancia de 0.01 mm.
        # Marco no va aquí: la GUI lo separa de los trazos interiores.
        try:
            import vpype
            import vpype_cli
        except ImportError as exc:
            raise RuntimeError('Para usar vpype instala las dependencias: py -m pip install -r requirements.txt') from exc
        if modo == 'V7.3 avanzado seguro (vpype + 2-opt)':
            rutas=_union_iterativa_conservadora(_quitar_duplicados_reversibles(rutas))
        doc=vpype.Document()
        doc.add(vpype.LineCollection([[complex(x,y) for x,y in t.puntos] for t in rutas]), layer_id=1)
        if modo in ('V7.2 avanzado (vpype + 2-opt)', 'V7.3 avanzado seguro (vpype + 2-opt)'):
            # El preprocesado no une fragmentos con una distancia abierta:
            # 0.008 mm se reserva para errores de cuantizacion en una misma union.
            # No se realizan uniones por proximidad de trazo o por tinta de 1 mm.
            # En dibujos grandes, un 2-opt global de 12 pasadas puede tardar mucho.
            # Primero ordenar con vpype y luego 2-opt LOCAL acotado en Python.
            # Para dibujos normales se mantiene V7.3 original sin cambios.
            if len(rutas)>2500:
                doc=vpype_cli.execute('linemerge --tolerance 0.008mm linesimplify --tolerance 0.025mm linesort',doc)
            else:
                doc=vpype_cli.execute('linemerge --tolerance 0.008mm linesimplify --tolerance 0.025mm linesort --two-opt --passes 12',doc)
        else:
            doc=vpype_cli.execute('linemerge --tolerance 0.01mm linesimplify --tolerance 0.035mm linesort',doc)
        sal=[]
        for line in doc.layers[1].lines:
            pts=[(round(float(p.real),4),round(float(p.imag),4)) for p in line]
            if len(pts)>=2:sal.append(Trazo(pts))
        # reloop: elegir entrada de cada ciclo según distancia, sin aleatoriedad.
        current=(0.,0.)
        for i,t in enumerate(sal):
            if _cerrado(t):sal[i]=_rotar_cerrado(t,current)
            current=sal[i].puntos[-1]
        if modo in ('V7.2 avanzado (vpype + 2-opt)', 'V7.3 avanzado seguro (vpype + 2-opt)'):
            sal=_union_continua_segura(sal)
        if modo == 'V7.3 avanzado seguro (vpype + 2-opt)':
            sal=_union_iterativa_conservadora(_quitar_duplicados_reversibles(sal))
            if len(rutas)>2500:
                sal=_dos_opt_local_grande(sal)
        return sal
    if modo=='Original':return rutas
    if modo=='Lectura izquierda a derecha':
        rutas.sort(key=lambda t:(round(min(x for x,y in t.puntos),1),
                                 -max(y for x,y in t.puntos)))
        p=(0.,0.)
        for i,t in enumerate(rutas):
            if _cerrado(t):rutas[i]=_rotar_cerrado(t,p)
            else:
                if math.dist(p,t.puntos[-1])<math.dist(p,t.puntos[0]):
                    rutas[i]=Trazo(t.puntos[::-1])
            p=rutas[i].puntos[-1]
        return rutas
    if modo!='Recorrido corto':raise ValueError('Modo de orden desconocido: '+str(modo))
    # Vecino cercano con contornos cerrados evaluados por su punto más próximo.
    pendientes=rutas
    orden=[]
    actual=(0.,0.)
    while pendientes:
        best=(float('inf'),None,False,None)
        for i,t in enumerate(pendientes):
            if _cerrado(t):
                p=t.puntos[:-1]
                j=min(range(len(p)),key=lambda k:math.dist(actual,p[k]))
                d=math.dist(actual,p[j]);inv=False
            else:
                a=math.dist(actual,t.puntos[0]);b=math.dist(actual,t.puntos[-1]);
                d,inv=(a,False) if a<=b else (b,True)
                j=None
            if d<best[0]:best=(d,i,inv,j)
        _,i,inv,j=best
        t=pendientes.pop(i)
        if j is not None:t=_rotar_cerrado(t,actual)
        elif inv:t=Trazo(t.puntos[::-1])
        orden.append(t);actual=t.puntos[-1]
    # 2-opt tiene mayor rendimiento para líneas abiertas. Para contornos cerrados,
    # realizar rotación final es esencial tras cualquier cambio de posición.
    orden=_dos_opt(orden,max_pasadas=2)
    actual=(0.,0.)
    for i,t in enumerate(orden):
        if _cerrado(t):orden[i]=_rotar_cerrado(t,actual)
        actual=orden[i].puntos[-1]
    return orden
