"""G-code de dibujo separado del Braille. M3/M5 solo gobiernan el servo.
Este módulo NUNCA envía órdenes UART. Sin G2/G3, Z, M300 ni cambios de origen G92.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import re
from core_v6 import half_away, JobMove, split_line

@dataclass
class TrazoDibujo:
    puntos: list[tuple[float,float]]

NUM = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)"
PALABRAS = re.compile(r"([A-Z])\s*(" + NUM + r")")

def importar_dibujo(texto: str) -> list[TrazoDibujo]:
    """Admite G20/21, G90/91, G0/G1, M3/M5 y F. Solo tinta con M3.
    Rechaza movimiento G0 con pluma abajo para impedir marcas imprevistas.
    """
    absoluto=True; escala=1.; x=y=0.; modo=None; abajo=False
    trazos=[]; actual=[]
    for n,raw in enumerate(texto.splitlines(),1):
        linea=re.sub(r"\([^)]*\)","",raw.split(';',1)[0]).upper().strip()
        if not linea or linea.startswith('%'):continue
        items=PALABRAS.findall(linea)
        if not items or PALABRAS.sub('',linea).strip():raise ValueError(f'Línea {n}: sintaxis no compatible: {raw.strip()}')
        params={}; gs=[]; ms=[]
        for letra,valor in items:
            v=float(valor)
            if not math.isfinite(v):raise ValueError(f'Línea {n}: número inválido')
            if letra=='G':
                if not v.is_integer():raise ValueError(f'Línea {n}: G fraccionario')
                gs.append(int(v))
            elif letra=='M':
                if not v.is_integer():raise ValueError(f'Línea {n}: M fraccionario')
                ms.append(int(v))
            elif letra in ('X','Y','F'):
                params[letra]=v
            elif letra=='N':pass
            else:raise ValueError(f'Línea {n}: {letra} no soportado para dibujo')
        for g in gs:
            if g==90:absoluto=True
            elif g==91:absoluto=False
            elif g==20:escala=25.4
            elif g==21:escala=1.
            elif g in (0,1):modo=g
            else:raise ValueError(f'Línea {n}: G{g} no compatible con dibujo')
        for m in ms:
            if m==3:
                if not abajo:actual=[(x,y)];abajo=True
            elif m==5:
                if abajo and len(actual)>=2:trazos.append(TrazoDibujo(actual))
                actual=[];abajo=False
            elif m==300:raise ValueError(f'Línea {n}: M300 es exclusivo del modo Braille')
            else:raise ValueError(f'Línea {n}: M{m} no soportado')
        if 'X' in params or 'Y' in params:
            if modo is None:raise ValueError(f'Línea {n}: falta G0/G1 antes de X/Y')
            if abajo and modo==0:raise ValueError(f'Línea {n}: G0 con plumón abajo; usa M5 antes del traslado')
            xx=(params.get('X',x/escala)*escala if absoluto else x+params.get('X',0)*escala)
            yy=(params.get('Y',y/escala)*escala if absoluto else y+params.get('Y',0)*escala)
            x,y=xx,yy
            if abajo and (not actual or (x,y)!=actual[-1]):actual.append((x,y))
    if abajo and len(actual)>=2:trazos.append(TrazoDibujo(actual))
    return trazos

def exportar_dibujo(trazos):
    lines=['; M3/M5 = servo plumón; NUNCA M300 (Braille)','G21','G90','M5']
    for t in trazos:
        if len(t.puntos)<2:continue
        x,y=t.puntos[0];lines.append(f'G0 X{x:.4f} Y{y:.4f}');lines.append('M3')
        for x,y in t.puntos[1:]:lines.append(f'G1 X{x:.4f} Y{y:.4f}')
        lines.append('M5')
    lines.append('G0 X0 Y0')
    return '\n'.join(lines)+'\n'

def validar_trazos(trazos, max_x, max_y, sx, sy):
    if not trazos:raise ValueError('No se encontraron trazos para dibujar')
    if sx<=0 or sy<=0:raise ValueError('Micropasos/mm deben ser positivos')
    lm_x=min(20000,half_away(max_x*sx)); lm_y=min(20000,half_away(max_y*sy))
    for k,t in enumerate(trazos,1):
        if len(t.puntos)<2:raise ValueError(f'Trazo {k} sin puntos suficientes')
        for x,y in t.puntos:
            if not (math.isfinite(x) and math.isfinite(y) and 0<=half_away(x*sx)<=lm_x and 0<=half_away(y*sy)<=lm_y):
                raise ValueError(f'Trazo {k}: punto ({x:.3f},{y:.3f}) fuera del recorrido calibrado')
    return lm_x,lm_y

def convertir_trazo_pasos(trazo, sx, sy, rate):
    destinos=[(half_away(x*sx),half_away(y*sy)) for x,y in trazo.puntos]
    movs=[];anterior=destinos[0]
    for nuevo in destinos[1:]:
        for dx,dy in split_line(nuevo[0]-anterior[0],nuevo[1]-anterior[1],limit=30000):
            if dx or dy:movs.append(JobMove(dx,dy,rate,'Dibujo'))
        anterior=nuevo
    return destinos[0],movs
