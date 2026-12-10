"""Motor de Braille español básico (6 puntos), maquetación y trayectorias.
No sustituye un transcriptor profesional de matemáticas, música o idiomas.
Referencias: ONCE CBE B1/B2/B3. Los valores dimensionales se calibran.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import re

ALFABETO = {
'a':'1','b':'12','c':'14','d':'145','e':'15','f':'124','g':'1245','h':'125','i':'24','j':'245',
'k':'13','l':'123','m':'134','n':'1345','o':'135','p':'1234','q':'12345','r':'1235','s':'234','t':'2345',
'u':'136','v':'1236','w':'2456','x':'1346','y':'13456','z':'1356',
'ñ':'12456','á':'12356','é':'2346','í':'34','ó':'346','ú':'23456','ü':'1256',
',':'2',';':'23',':':'25','.':'3','?':'26','¿':'26','!':'235','¡':'235',
'-':'36','(':'126',')':'345','"':'236',"'":'3',
}
MAYUS='46'
NUM='3456'
DIGITOS = dict(zip('1234567890', 'abcdefghij'))
DOT_POSITION={1:(0,0),2:(0,1),3:(0,2),4:(1,0),5:(1,1),6:(1,2)}

def unicode_braille(points):
    return chr(0x2800 + sum(1 << (int(c)-1) for c in points))

def convertir(texto: str) -> list[list[str]]:
    """Devuelve líneas de celdas. Espacio = celda vacía.
    Rechaza símbolos desconocidos en lugar de perder texto silenciosamente.
    """
    resultado=[]
    for linea in texto.replace('\r\n','\n').replace('\r','\n').split('\n'):
        cel=[]
        en_num=False
        for c in linea:
            if c in ' \t':
                cel.append(''); en_num=False
                continue
            if c.isdigit() and c in DIGITOS:
                if not en_num:
                    cel.append(NUM)
                cel.append(ALFABETO[DIGITOS[c]])
                en_num=True
                continue
            en_num=False
            if c.isalpha() and c != c.lower():
                cel.append(MAYUS)
            letra = c.lower()
            if letra not in ALFABETO:
                raise ValueError(f"Carácter no compatible con braille español básico: {c!r} (U+{ord(c):04X}). Edita el texto antes de imprimir.")
            cel.append(ALFABETO[letra])
        resultado.append(cel)
    return resultado

@dataclass(frozen=True)
class Geometria:
    separacion_puntos: float = 2.5
    avance_celda: float = 6.0
    avance_linea: float = 10.0
    margen_x: float = 10.0
    margen_y: float = 10.0
    ancho: float = 160.0
    alto: float = 230.0
    invertir_x: bool = False
    origen_derecho: bool = False  # X+ hacia la izquierda
    origen_superior: bool = True  # Y+ hacia abajo; requiere dirección física Y coherente
    hoja_ancho: float = 160.0  # tamaño de hoja efectiva desde origen físico
    hoja_alto: float = 230.0

    def validar(self):
        if min(self.separacion_puntos, self.avance_celda, self.avance_linea) <= 0:
            raise ValueError('La geometría Braille debe usar distancias positivas mayores que cero.')
        if min(self.margen_x,self.margen_y) < 0 or min(self.ancho,self.alto) <= 0:
            raise ValueError('Dimensiones y márgenes inválidos.')
        if not (math.isfinite(self.separacion_puntos) and math.isfinite(self.avance_celda) and math.isfinite(self.avance_linea)):
            raise ValueError('Las dimensiones deben ser números finitos.')
        if min(self.hoja_ancho, self.hoja_alto) <= 0 or not (math.isfinite(self.hoja_ancho) and math.isfinite(self.hoja_alto)):
            raise ValueError('El tamaño de hoja debe ser positivo y finito.')
        if self.hoja_ancho > self.ancho or self.hoja_alto > self.alto:
            raise ValueError(f'La hoja ({self.hoja_ancho:g} x {self.hoja_alto:g} mm) supera el recorrido calibrado ({self.ancho:g} x {self.alto:g} mm). Calibra el área antes de imprimir.')
        if self.avance_celda < self.separacion_puntos:
            raise ValueError('El paso entre celdas debe ser mayor o igual a la distancia entre puntos.')
        if self.avance_linea < 2*self.separacion_puntos:
            raise ValueError('El paso entre renglones debe ser al menos dos veces la separación de puntos.')
        if self.margen_x+self.separacion_puntos > self.hoja_ancho or self.margen_y+2*self.separacion_puntos > self.hoja_alto:
            raise ValueError('No cabe siquiera una celda dentro de la hoja con esos márgenes.')

@dataclass(frozen=True)
class Punto:
    x:float
    y:float
    linea:int
    columna:int
    numero:int

@dataclass
class Plan:
    celdas:list[list[str]]
    puntos:list[Punto]
    vista_unicode:str
    filas:int
    columnas:int


def _envolver(celdas:list[list[str]], max_celdas:int)->list[list[str]]:
    # Agrupa palabras de celdas manteniendo los espacios explícitos.
    lineas=[]
    for lin in celdas:
        if not lin:
            lineas.append([])
            continue
        tokens=[]; token=[]
        for item in lin:
            if item == '':
                if token: tokens.append(token); token=[]
                tokens.append([''])
            else: token.append(item)
        if token:tokens.append(token)
        actual=[]
        for tok in tokens:
            if tok==[''] and not actual:continue
            if len(tok)>max_celdas:
                raise ValueError(f'Una palabra de {len(tok)} celdas excede el ancho disponible ({max_celdas}); reduce el texto o cambia la orientación.')
            if len(actual)+len(tok)>max_celdas:
                if actual: lineas.append(actual)
                actual=[] if tok==[''] else list(tok)
            else:actual+=tok
        lineas.append(actual)
    return lineas


def _max_celdas(geo:Geometria)->int:
    return 1+math.floor((geo.hoja_ancho-geo.margen_x-geo.separacion_puntos+1e-8)/geo.avance_celda)


def max_renglones(geo:Geometria)->int:
    """Renglones Braille que caben en una hoja con la geometría actual."""
    return 1+math.floor((geo.hoja_alto-geo.margen_y-2*geo.separacion_puntos+1e-8)/geo.avance_linea)


def _plan_desde_lineas(lineas:list[list[str]], geo:Geometria, ordenar_celda=True)->Plan:
    puntos=[]
    for li,linea in enumerate(lineas):
        for col,celda in enumerate(linea):
            lista=[int(k) for k in celda]
            if ordenar_celda:
                # Recorrido corto serpenteando verticalmente, sin cambiar el conjunto de puntos.
                lista.sort(key=lambda d: (DOT_POSITION[d][0], DOT_POSITION[d][1] if DOT_POSITION[d][0]==0 else -DOT_POSITION[d][1]))
            for d in lista:
                xc,yc=DOT_POSITION[d]
                x=geo.margen_x+col*geo.avance_celda+xc*geo.separacion_puntos
                # La primera fila lógica (1/4) siempre queda ARRIBA.
                # Si el origen está arriba, Y+ baja y los renglones aumentan Y.
                # Si está abajo, Y+ sube y los renglones reducen Y.
                y_desde_arriba=geo.margen_y+li*geo.avance_linea+yc*geo.separacion_puntos
                y=y_desde_arriba if geo.origen_superior else geo.hoja_alto-y_desde_arriba
                if geo.invertir_x != geo.origen_derecho:
                    x=geo.hoja_ancho-x
                if not (0 <= x <= geo.hoja_ancho and 0 <= y <= geo.hoja_alto):
                    raise ValueError('Punto fuera de los límites de la hoja.')
                puntos.append(Punto(round(x,5),round(y,5),li,col,d))
    vista='\n'.join(''.join(unicode_braille(p) for p in l) for l in lineas)
    return Plan(lineas,puntos,vista,len(lineas),max((len(l) for l in lineas),default=0))


def planificar(texto:str, geo:Geometria, ordenar_celda=True)->Plan:
    """Una sola hoja (comportamiento V31): error si no cabe."""
    geo.validar()
    lineas=_envolver(convertir(texto),_max_celdas(geo))
    if len(lineas)>max_renglones(geo):
        raise ValueError('El texto no cabe en la altura de la zona configurada. Reduce el contenido o divide en páginas.')
    return _plan_desde_lineas(lineas,geo,ordenar_celda)


def planificar_paginas(texto:str, geo:Geometria, ordenar_celda=True)->list[Plan]:
    """V32: reparte el texto en tantas hojas como haga falta.

    Cada hoja es un Plan independiente con coordenadas desde el origen de la
    hoja, igual que una impresión de una sola hoja. Los renglones vacíos al
    inicio de una hoja nueva se omiten para no desperdiciar papel.
    """
    geo.validar()
    lineas=_envolver(convertir(texto),_max_celdas(geo))
    por_hoja=max_renglones(geo)
    if por_hoja<1:
        raise ValueError('No cabe ningún renglón en la hoja con esa geometría.')
    hojas=[];actual=[]
    for lin in lineas:
        if not actual and not lin and hojas:
            continue
        actual.append(lin)
        if len(actual)==por_hoja:
            hojas.append(actual);actual=[]
    if actual or not hojas:
        hojas.append(actual)
    return [_plan_desde_lineas(h,geo,ordenar_celda) for h in hojas]


def puntos_relieve(trazos, paso:float=2.5, separacion_minima:float|None=None):
    """V32: convierte trazos vectoriales (mm) en impactos de punzón.

    Recorre cada trazo y coloca un punto cada ``paso`` mm, incluyendo los
    extremos. Descarta puntos a menos de ``separacion_minima`` de uno ya
    colocado (cruces, rellenos solapados) para no perforar el papel dos veces.
    Conserva el orden de los trazos, que ya viene optimizado.
    Acepta objetos con atributo ``puntos`` o listas de (x, y).
    """
    if not (paso>0 and math.isfinite(paso)):
        raise ValueError('El paso entre puntos de relieve debe ser positivo.')
    minimo=paso*0.75 if separacion_minima is None else separacion_minima
    celda=max(minimo,1e-6)
    rejilla:dict[tuple[int,int],list[tuple[float,float]]]={}
    salida:list[tuple[float,float]]=[]

    def libre(x,y):
        cx,cy=int(math.floor(x/celda)),int(math.floor(y/celda))
        for i in (cx-1,cx,cx+1):
            for j in (cy-1,cy,cy+1):
                for qx,qy in rejilla.get((i,j),()):
                    if (qx-x)**2+(qy-y)**2 < minimo*minimo:
                        return False
        return True

    def poner(x,y):
        if libre(x,y):
            rejilla.setdefault((int(math.floor(x/celda)),int(math.floor(y/celda))),[]).append((x,y))
            salida.append((round(x,4),round(y,4)))

    for trazo in trazos:
        pts=list(getattr(trazo,'puntos',trazo))
        if not pts:
            continue
        poner(*pts[0])
        resto=0.0  # distancia recorrida desde el último punto colocado
        for (ax,ay),(bx,by) in zip(pts,pts[1:]):
            d=math.hypot(bx-ax,by-ay)
            if d<=0:
                continue
            t=paso-resto
            while t<=d+1e-9:
                poner(ax+(bx-ax)*t/d,ay+(by-ay)*t/d)
                t+=paso
            resto=(resto+d)%paso
        if len(pts)>1:
            poner(*pts[-1])
    return salida


def exportar_gcode(plan:Plan, ms:int=12)->str:
    if not 1<=ms<=1500:raise ValueError('Duración del punzón fuera de 1..1500 ms')
    lines=['; BRAILLE GENERADO - M300 P<ms> es extensión PROPIA de esta aplicación',
           '; No enviar M300 directamente a la FPGA: Python traduce a comando 0x09.',
           'G21','G90']
    for p in plan.puntos:
        lines += [f'G0 X{p.x:.4f} Y{p.y:.4f}', f'M300 P{ms} ; punto {p.numero} fila {p.linea+1}']
    return '\n'.join(lines)+'\n'


def agregar_dibujo_boa(plan: Plan, geo: Geometria) -> Plan:
    """Agrega un esquema táctil ORIGINAL de una boa con un elefante.

    El dibujo está formado por impactos del mismo punzón, no copia una
    ilustración publicada. Rechaza el trabajo si no cabe entero en la hoja.
    """
    # Y en este módulo describe la coordenada real desde el origen superior.
    # La figura va después del último renglón, con espacio de seguridad.
    dibujo_alto = 34.0
    dibujo_ancho = min(74.0, geo.hoja_ancho-2*geo.margen_x)
    if dibujo_ancho < 50:
        raise ValueError('No hay suficiente ancho para la ilustración de prueba (mínimo 50 mm).')
    y_inicio=geo.margen_y+plan.filas*geo.avance_linea+5.0
    if y_inicio + dibujo_alto > geo.hoja_alto-geo.margen_y:
        raise ValueError('La prueba de boa y elefante no cabe bajo el texto. Reduce el texto, los renglones o amplía el área segura de hoja.')
    # Dibujo en coordenadas locales, horizontal de izquierda a derecha,
    # con puntos espaciados para permitir la lectura táctil.
    # Silueta ORIGINAL de la boa: cabeza, bulto sobre el elefante y cola.
    superior=[(0,20),(5,17),(10,16),(17,17),(22,15),(26,9),(31,5),
              (38,3),(44,5),(49,10),(54,16),(62,19),(68,20),(74,23)]
    inferior=[(74,23),(67,27),(59,28),(50,29),(40,31),(30,31),
              (20,29),(12,25),(6,23),(0,20)]
    # Elefante visible DENTRO de la silueta, en trazado separado:
    # oreja amplia, trompa curvada, vientre, patas y cola.
    elefante=[(27,19),(29,15),(34,13),(37,15),(40,13),(44,14),
              (47,17),(50,20),(50,24),(48,27),(45,27),(44,23),
              (43,29),(40,29),(39,25),(35,25),(34,29),(31,29),
              (31,24),(28,23),(25,25),(23,24),(22,21),(23,19),
              (25,21),(27,19)]
    # Oreja y ojo: puntos independientes, espaciados del contorno.
    detalles=[[(33,17),(36,19),(35,22),(31,21),(31,18),(33,17)],
              [(27,20),(27.5,20)]]
    def interpolar(camino, paso=2.7):
        res=[]
        for (ax,ay),(bx,by) in zip(camino,camino[1:]):
            d=math.hypot(bx-ax,by-ay)
            n=max(1,round(d/paso))
            for k in range(n):
                t=k/n
                res.append((ax+(bx-ax)*t,ay+(by-ay)*t))
        res.append(camino[-1]);return res
    vistos={(round(pt.x,2),round(pt.y,2)) for pt in plan.puntos}
    # El cuerpo de la boa y el elefante son dibujos punteados de puntos 0.
    for lx,ly in interpolar(superior+inferior, paso=2.2)+interpolar(elefante, paso=1.6)+[q for detalle in detalles for q in interpolar(detalle, paso=1.7)]:
        xx=geo.margen_x+(lx/74.0)*dibujo_ancho
        # X físico crece a la izquierda, inversión opcional para punzonar reverso.
        x=xx if geo.invertir_x else geo.hoja_ancho-xx
        y=y_inicio+ly if geo.origen_superior else geo.hoja_alto-(y_inicio+ly)
        key=(round(x,2),round(y,2))
        if key in vistos:continue
        vistos.add(key)
        if not (0<=x<=geo.hoja_ancho and 0<=y<=geo.hoja_alto):
            raise ValueError('Ilustración fuera de hoja.')
        plan.puntos.append(Punto(round(x,5),round(y,5),plan.filas,-1,0))
    return plan
