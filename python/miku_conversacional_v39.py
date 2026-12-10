"""V39: chat y planificador de acciones. NO implementa impresión ni protocolo UART.
Solo invoca métodos ya existentes de BrailleApp y respeta sus bloqueos.
"""
from __future__ import annotations
import json
import math
import re
import threading
import tempfile
import wave
import os
import sys
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
import unicodedata

import voz_miku

LAYOUT_FIELDS = {
    'hoja_ancho': ('Ancho de hoja', 1, 1000),
    'hoja_alto': ('Alto de hoja', 1, 1000),
    'margen_x': ('Margen Braille X', 0, 300),
    'margen_y': ('Margen Braille Y', 0, 300),
    'dib_margen_x': ('Margen relieve X', 0, 300),
    'dib_margen_y': ('Margen relieve Y', 0, 300),
    'separacion_puntos': ('Separación Braille', 0.1, 25),
    'avance_celda': ('Avance celda', 0.1, 50),
    'avance_linea': ('Avance línea', 0.1, 100),
    'dib_paso_relieve': ('Paso relieve', 0.5, 20),
    'jog_mm': ('Paso JOG', 0.1, 20),
    'velocidad_jog': ('Velocidad JOG', 0, 7),
    'velocidad_braille': ('Velocidad Braille', 0, 7),
    'dib_velocidad': ('Velocidad relieve', 0, 7),
    'dib_simplificacion': ('Simplificación dibujo', 0, 10),
    'dib_hatch': ('Rayado dibujo', 0.1, 30),
    'dib_umbral': ('Umbral imagen', 0, 255),
}

ALIASES = {
    'ancho de hoja': 'hoja_ancho', 'hoja de ancho': 'hoja_ancho', 'ancho de papel':'hoja_ancho',
    'alto de hoja':'hoja_alto','altura de hoja':'hoja_alto','alto del papel':'hoja_alto',
    'margen braille x':'margen_x','margen braille y':'margen_y',
    'margen de relieve x':'dib_margen_x','margen de relieve y':'dib_margen_y',
    'margen x':'margen_x','margen y':'margen_y',
    'separacion de puntos':'separacion_puntos','avance de celda':'avance_celda',
    'avance de linea':'avance_linea','paso relieve':'dib_paso_relieve',
    'separacion relieve':'dib_paso_relieve','velocidad jog':'velocidad_jog',
    'velocidad braille':'velocidad_braille', 'velocidad relieve':'dib_velocidad',
}
ALLOWED_TYPES = {'set_config','star','shape','braille','preview_braille','preview_relief','jog','confirm_tool','punch_test',
                 'set_origin','go_home','print_braille','print_relief'}
# V43: figuras para relieve (la estrella sigue existiendo como 'star')
FIGURAS = {'estrella':'estrella','star':'estrella','circulo':'circulo','circunferencia':'circulo','cuadrado':'cuadrado',
           'triangulo':'triangulo','corazon':'corazon','rombo':'rombo','diamante':'rombo','hexagono':'hexagono',
           'pentagono':'pentagono','octagono':'octagono','rectangulo':'rectangulo','flor':'flor','luna':'luna'}
# V41.3: orden de ejecución (el texto se escribe ANTES de su vista previa, la herramienta antes de la prueba)
ORDEN = {'set_config':0,'set_origin':1,'confirm_tool':1,'braille':2,'star':2,'shape':2,'preview_braille':3,'preview_relief':3,
         'go_home':4,'jog':4,'punch_test':5,'print_braille':6,'print_relief':6}
IMPRESIONES = ('print_braille','print_relief')


def normalize(s):
    s=''.join(x for x in unicodedata.normalize('NFD',str(s).lower()) if unicodedata.category(x)!='Mn')
    return re.sub(r'\s+',' ',s).strip()


def to_mm(number,unit):
    n=float(str(number).replace(',','.'))
    if not math.isfinite(n):
        raise ValueError('La cantidad no es finita.')
    if unit and normalize(unit) in ('cm','centimetro','centimetros'):
        n*=10
    return n


def local_plan(text):
    """Conjunto útil sin Internet, con soporte de órdenes compuestas."""
    n=normalize(text)
    result=[]
    # Sustitución de hoja: 'hoja a 170 mm de ancho' y 'ancho de hoja a 170 mm'.
    for regex,key in [
        (r'\bhoja\s+a\s+([\d.,]+)\s*(mm|cm)?\s+de\s+ancho\b','hoja_ancho'),
        (r'\bhoja\s+a\s+([\d.,]+)\s*(mm|cm)?\s+de\s+alto\b','hoja_alto'),
        (r'\b(?:ancho de (?:la )?hoja|ancho (?:del )?papel)\s*(?:a|en|de)?\s*([\d.,]+)\s*(mm|cm)?','hoja_ancho'),
        (r'\b(?:alto de (?:la )?hoja|altura de (?:la )?hoja)\s*(?:a|en|de)?\s*([\d.,]+)\s*(mm|cm)?','hoja_alto'),
    ]:
        m=re.search(regex,n)
        if m:
            result.append({'type':'set_config','key':key,'value':to_mm(m.group(1),m.group(2))})
            break
    # Parámetros adicionales, sin permitir calibraciones físicas ni límites mecánicos.
    for alias,key in sorted(ALIASES.items(),key=lambda a:-len(a[0])):
        if key in ('hoja_ancho','hoja_alto'):
            continue
        m=re.search(r'\b'+re.escape(alias)+r'\b\s*(?:a|en|de|=)?\s*([\d.,]+)\s*(mm|cm)?',n)
        if m:
            result.append({'type':'set_config','key':key,'value':to_mm(m.group(1),m.group(2))})
            break
    figura=re.search(r'\b('+'|'.join(sorted(FIGURAS,key=len,reverse=True))+r')s?\b',n)
    star=re.search(r'\b(?:estrella|star)\b',n)
    if figura and not star:
        m=re.search(r'([\d.,]+)\s*(mm|cm)\b',n)
        size=to_mm(m.group(1),m.group(2)) if m else 50.0
        result.append({'type':'shape','figura':FIGURAS[figura.group(1)],'size_mm':size,
                       'print':bool(re.search(r'\b(?:imprime|imprimir|imprimela|imprimelo)\b',n))})
        star=figura
    elif star:
        m=re.search(r'estrella\s+(?:de\s+)?([\d.,]+)\s*(mm|cm)\b',n)
        if not m:
            m=re.search(r'([\d.,]+)\s*(mm|cm)\s+(?:en\s+)?relieve',n)
        size=to_mm(m.group(1),m.group(2)) if m else 50.0
        result.append({'type':'star','size_mm':size,'print':bool(re.search(r'\b(?:imprime|imprimir|imprimela)\b',n))})
    # V43: movimiento en uno o dos ejes: «mueve X 40 mm y Y 40 mm», «mueve 40 mm en x+ y 20 en y-»
    regresar=re.search(r'\b(?:regresa|regresar|vuelve|volver|ve|ir|lleva|llevalo|regresalo|vuelvete|retorna|retornar)\b'
                       r'.{0,25}\b(?:origen|cero|0\s*,\s*0|inicio|casa|home)\b',n)
    if regresar:
        result.append({'type':'go_home'})
    elif re.search(r'\b(?:mueve|mover|muevete|desplaza|desplazate|avanza|recorre|corre)\b',n):
        dx=dy=0.0;hubo=False
        # primero «40 mm en x», luego «x 40 mm» (así la «y» de «y luego» no se confunde con el eje Y)
        for m in re.finditer(r'(-?[\d.,]+)\s*(mm|cm)?\s*(?:en|sobre|por|hacia)\s+(?:el\s+)?(?:eje\s+)?([xy])\s*([+-])?',n):
            number,unit,axis,sign=m.groups()
            d=to_mm(number,unit)*(-1 if sign=='-' else 1);hubo=True
            if axis=='x':dx+=d
            else:dy+=d
        if not hubo:
            for m in re.finditer(r'\b(?:eje\s+)?([xy])\s*([+-])?\s*(?:en\s+|a\s+|de\s+)?(-?[\d.,]+)\s*(mm|cm)?',n):
                axis,sign,number,unit=m.groups()
                d=to_mm(number,unit)*(-1 if sign=='-' else 1);hubo=True
                if axis=='x':dx+=d
                else:dy+=d
        if hubo and (dx or dy):
            result.append({'type':'jog','dx':round(dx,4),'dy':round(dy,4)})
    # V41.3: «Escribe "Hola, buenas tardes" en Braille» (texto entre comillas)
    citado=re.search(r'["“«]([^"”»]+)["”»]',text)
    verbo=re.search(r'\b(?:escribe|escribir|pon|coloca|prepara|imprime|imprimir|genera|convierte|redacta)\b',n)
    if citado and verbo and not star:
        result.append({'type':'braille','text':citado.group(1).strip(),
                       'print':bool(re.search(r'\b(?:imprime|imprimir|imprimelo)\b',n))})
    # V41.4: imprimir lo que YA está cargado, y fijar el origen
    if re.search(r'\b(?:imprime|imprimir|imprimelo|imprimela)\b',n) and not citado and not star:
        if re.search(r'\b(?:dibujo|relieve|imagen)\b',n):
            result.append({'type':'print_relief'})
        elif re.search(r'\b(?:lo que (?:ya )?tengo|lo que hay|el texto|el documento|lo actual|actual)\b',n) or n.rstrip(' .!').endswith('braille'):
            result.append({'type':'print_braille'})
    if (re.search(r'\b(?:origen|cero|0\s*,\s*0|\(0,0\))\b',n) and re.search(r'\b(?:establece|fija|fijar|marca|define|toma)\b',n)
            and not any(r['type']=='go_home' for r in result)):
        result.append({'type':'set_origin'})
    if re.search(r'\bconfirma(?:r)?\b.*\b(?:herramienta|punzon)\b',n):
        result.append({'type':'confirm_tool'})
    pr=re.search(r'\bprueba(?:s)?\b.*\bpunzon\b|\bpunzon\b.*\bprueba',n)
    if pr:
        veces=re.search(r'\b(\d+|una|dos|tres|cuatro|cinco)\s+ve(?:z|ces)\b',n)
        palabras={'una':1,'dos':2,'tres':3,'cuatro':4,'cinco':5}
        num=(int(veces.group(1)) if veces and veces.group(1).isdigit() else palabras.get(veces.group(1),1) if veces else 1)
        result.append({'type':'punch_test','times':num})
    if (not any(r['type'] in ('braille','print_braille') for r in result) and 'braille' in n
            and any(t in n for t in ('imprime','imprimir','vista previa','previsualiza','prepara'))):
        m=re.search(r'\bbraille\s+(?:el\s+texto\s+|que\s+diga\s+|con\s+el\s+texto\s+)?(?:[:\-]\s*)?(.+)$',text,re.I|re.S)
        if m:
            payload=m.group(1).strip().strip('"“”')
            if payload and not (star and 'estrella' in normalize(payload)):
                result.append({'type':'braille','text':payload,'print':bool(re.search(r'\b(?:imprime|imprimir)\b',n))})
    if ('vista previa' in n or 'previsualiza' in n) and not any(r['type'] in ('braille','star') for r in result):
        result.append({'type':'preview_relief' if 'relieve' in n or 'dibujo' in n else 'preview_braille'})
    return result


def validar_tolerante(actions):
    """V47: si Gemini manda una acción inválida, se quitan solo las malas y se conserva el resto.
    Devuelve (acciones_validas, avisos)."""
    if not actions:return [],[]
    try:
        return validate_actions(actions),[]
    except Exception as exc:
        primero=str(exc)
    buenas=[];avisos=[]
    for a in (actions if isinstance(actions,list) else [])[:8]:
        try:
            validate_actions([a]);buenas.append(a)
        except Exception as exc:
            avisos.append(f"{(a or {}).get('type','?') if isinstance(a,dict) else '?'}: {exc}")
    try:
        return (validate_actions(buenas) if buenas else []),(avisos or [primero])
    except Exception as exc:
        return [],[primero,str(exc)]


def corregir_movimiento(text,validated):
    """V45: si la frase trae distancias claras («40 mm en x y 40 en y»), manda lo que dijo el
    usuario aunque Gemini haya devuelto un solo eje o números distintos."""
    try:
        locales=[a for a in validate_actions(local_plan(text)) if a['type'] in ('jog','go_home')]
    except Exception:
        return validated
    if not locales:
        return validated
    otros=[a for a in validated if a['type'] not in ('jog','go_home')]
    return validate_actions(otros+locales)


def validate_actions(actions):
    if not isinstance(actions,list) or not 0<len(actions)<=8:
        raise ValueError('La orden debe producir entre 1 y 8 acciones.')
    validated=[]
    for item in actions:
        if not isinstance(item,dict):
            raise ValueError('Acción inválida.')
        kind=item.get('type')
        if kind not in ALLOWED_TYPES:
            raise ValueError('Acción no autorizada: '+str(kind))
        if kind=='set_config':
            key=item.get('key')
            if key not in LAYOUT_FIELDS:
                raise ValueError('No se permite modificar la calibración física o ese campo: '+str(key))
            number=float(item.get('value'))
            low,high=LAYOUT_FIELDS[key][1:]
            if not math.isfinite(number) or not low<=number<=high:
                raise ValueError(f'Valor de {key} fuera de {low}–{high}.')
            if key in ('velocidad_jog','velocidad_braille','dib_velocidad','dib_umbral'):
                if not number.is_integer():raise ValueError(key+' exige un entero.')
            validated.append({'type':kind,'key':key,'value':number})
        elif kind=='shape':
            fig=FIGURAS.get(normalize(str(item.get('figura',''))),None)
            if fig is None:
                raise ValueError('Figura no disponible. Puedo hacer: '+', '.join(sorted(set(FIGURAS.values()))))
            number=float(item.get('size_mm',50))
            if not math.isfinite(number) or not 5<=number<=300:
                raise ValueError('La figura debe medir entre 5 y 300 mm y caber en la hoja.')
            if fig=='estrella':
                validated.append({'type':'star','size_mm':number,'print':item.get('print') is True})
            else:
                validated.append({'type':kind,'figura':fig,'size_mm':number,'print':item.get('print') is True})
        elif kind=='star':
            number=float(item.get('size_mm',50))
            if not math.isfinite(number) or not 5<=number<=300:
                raise ValueError('La estrella debe medir entre 5 y 300 mm y caber en la hoja.')
            validated.append({'type':kind,'size_mm':number,'print':item.get('print') is True})
        elif kind=='braille':
            content=item.get('text')
            if not isinstance(content,str) or not content.strip() or len(content)>5000:
                raise ValueError('Texto Braille vacío o demasiado largo.')
            validated.append({'type':kind,'text':content.strip(),'print':item.get('print') is True})
        elif kind in ('confirm_tool','set_origin','go_home','print_braille','print_relief'):
            validated.append({'type':kind})
        elif kind=='punch_test':
            veces=int(float(item.get('times',1)))
            if not 1<=veces<=5:
                raise ValueError('La prueba del punzón admite de 1 a 5 disparos por orden.')
            validated.append({'type':kind,'times':veces})
        elif kind=='jog':
            x=float(item.get('dx',0));y=float(item.get('dy',0))
            if not all(map(math.isfinite,(x,y))) or (not x and not y) or max(abs(x),abs(y))>100:
                raise ValueError('JOG inválido: máximo 100 mm por eje por orden.')
            validated.append({'type':kind,'dx':x,'dy':y})
        else:
            validated.append({'type':kind})
    # V46: «braille {print:true}» + «print_braille» es UNA sola impresión: se unen.
    if any(a['type']=='braille' for a in validated) and any(a['type']=='print_braille' for a in validated):
        validated=[a for a in validated if a['type']!='print_braille']
        for a in validated:
            if a['type']=='braille':a['print']=True
    if any(a['type'] in ('star','shape') for a in validated) and any(a['type']=='print_relief' for a in validated):
        validated=[a for a in validated if a['type']!='print_relief']
        for a in validated:
            if a['type'] in ('star','shape'):a['print']=True
    if sum(1 for a in validated if a['type'] in IMPRESIONES or (a['type'] in ('braille','star','shape') and a.get('print')))>1:
        raise ValueError('Solo una impresión por turno.')
    if sum(1 for a in validated if a['type'] in ('braille','star','shape'))>1:
        raise ValueError('Prepara una sola impresión por turno para no reemplazar un documento sin aviso.')
    # V43: varios movimientos (p. ej. X y luego Y) se combinan en UNO diagonal.
    jogs=[a for a in validated if a['type']=='jog']
    if len(jogs)>1:
        dx=sum(a['dx'] for a in jogs);dy=sum(a['dy'] for a in jogs)
        if max(abs(dx),abs(dy))>100:raise ValueError('JOG inválido: máximo 100 mm por eje por orden.')
        validated=[a for a in validated if a['type']!='jog']+[{'type':'jog','dx':dx,'dy':dy}]
    if any(a['type']=='go_home' for a in validated) and any(a['type']=='set_origin' for a in validated):
        raise ValueError('¿Quieres regresar al origen o fijar este punto como origen? Dímelo de nuevo, por favor.')
    # V41.3: ejecutar en orden lógico y no repetir vistas previas que ya genera braille/estrella
    if any(a['type']=='braille' for a in validated):
        validated=[a for a in validated if a['type']!='preview_braille']
    if any(a['type'] in ('star','shape') for a in validated):
        validated=[a for a in validated if a['type']!='preview_relief']
    validated.sort(key=lambda a:ORDEN.get(a['type'],9))
    return validated


_PENSAR_OK={}   # modelo -> configuración de razonamiento que sí aceptó


def gemini_plan(command, api_key, model, current, history=()):
    """Responde conversacionalmente o propone acciones, nunca controla la FPGA."""
    from google import genai
    try:
        client = genai.Client(api_key=api_key, http_options={'timeout': 24000})   # 24 s máx.
    except TypeError:
        client = genai.Client(api_key=api_key)
    policy = (
        'Eres Miku, la asistente amigable en español del Plotter Braille del Equipo 3. '
        'Conversas con naturalidad: sabes presentarte, saludar y explicar el proyecto a partir '
        'de esta información comprobada: aplicación Python, FPGA Spartan-6, Braille con punzón, '
        'relieve de dibujo, conversión de texto a puntos, vistas previas, validación de límites, '
        'origen físico de referencia y control UART. No inventes hardware, capacidades ni estado actual del plotter. '
        'Tu "reply" debe ser MUY breve: 1 o 2 frases, máximo 35 palabras, cálida y natural, sin listas ni emojis '
        '(se lee en voz alta). Solo si piden una explicación detallada puedes llegar a 4 frases. '
        'Devuelve EXCLUSIVAMENTE un objeto JSON {"reply":"respuesta breve en español", "actions":[]} '
        'para conversación normal, saludos, preguntas, explicaciones o peticiones ambiguas. '
        'Una conversación NO necesita acciones. Si el usuario solicita expresamente una operación '
        'sobre el plotter, incluye sus acciones permitidas en el arreglo y una respuesta corta. '
        'Tipos permitidos: set_config {type,key,value}, star {type,size_mm,print}, '
        'shape {type,figura,size_mm,print} (figura: estrella, circulo, cuadrado, rectangulo, triangulo, corazon, rombo, '
        'pentagono, hexagono, octagono, flor, luna; crea el dibujo en relieve, NO necesita cargar imagen), '
        'go_home {type} (REGRESAR/volver al origen 0,0 ya fijado: mueve los ejes), '
        'braille {type,text,print}, preview_braille {type}, preview_relief {type}, jog {type,dx,dy}, '
        'confirm_tool {type} (el usuario confirma en un diálogo que el punzón está instalado; no dispara), '
        'punch_test {type,times} (disparos de prueba del punzón, 1 a 5, piden confirmación física), '
        'set_origin {type} (SOLO si piden fijar/establecer ESTE punto como nuevo origen; no lo uses para «regresa al origen»), '
        'jog {type,dx,dy}: un solo movimiento puede mover X e Y a la vez (dx y dy en mm; X+ izquierda, Y+ abajo). '
        'print_braille {type} (imprime el texto/documento que YA está en la pestaña Braille), '
        'print_relief {type} (imprime el dibujo en relieve que YA está cargado). '
        'Usa print_braille/print_relief cuando pidan imprimir «lo que tengo», «el documento» o «el dibujo» sin dar texto nuevo. '
        'IMPORTANTE: la IA NUNCA imprime; esas acciones solo dejan el trabajo listo y el usuario imprime pulsando el botón '
        'físico de imprimir (B3) o «Imprimir». Cuando pidan imprimir, en "reply" recuérdale pulsar el botón de imprimir. '
        'Si piden escribir un texto en Braille, usa braille con ese texto: ya genera la vista previa. '
        'CONTENIDO ABIERTO: si piden investigar, buscar, listar, inventar, resumir o redactar algo y ponerlo o imprimirlo '
        'en Braille (p. ej. «investiga cuatro estados de México y imprímelos»), TÚ generas ese contenido con tu conocimiento '
        'y lo pones en braille.text (texto plano, sin emojis, renglones cortos separados por \n, máximo 600 caracteres). '
        'braille.text es SOLO el contenido final que se va a imprimir (p. ej. "Puebla\\nJalisco\\nOaxaca\\nSonora"); '
        'NUNCA copies ahí la petición del usuario ni frases como «por favor» o «actualiza la vista previa». '
        'Si además piden imprimir, usa braille con print=true (NO agregues print_braille aparte). '
        'En "reply" di en una frase qué preparaste. '
        'Letras de canciones o poemas con derechos de autor: no las copies; escribe unos versos ORIGINALES '
        'inspirados en el tema y avísalo en "reply". '
        'En set_config SOLO puedes usar estas claves: '+', '.join(LAYOUT_FIELDS)+'. '
        'Convierte cm a mm. Si hay varias solicitudes operativas, ponlas en secuencia. '
        'print=true únicamente cuando el usuario pide explícitamente IMPRIMIR, no cuando pregunta SI puedes. '
        'No interpretes ejemplos hipotéticos o preguntas sobre una función como órdenes a ejecutar. '
        'Para estrellas sin tamaño usa 50 mm. Para movimientos conserva los ejes: Y+ abajo, X+ izquierda. '
        'No realices ni propongas modificaciones de VREF, micropasos, límites mecánicos, calibraciones críticas, '
        'solenoide, firmware o protecciones. No prometas que se ha ejecutado nada antes de que Python lo confirme. '
        'Si pide una acción no soportada, explica la limitación y devuelve actions=[]. '
        'La API NO controla motores: Python revalida y ejecuta las acciones. '
        'Si el usuario pide escribir o preparar texto Braille, propón la acción braille directamente; '
        'NUNCA le pidas activar el modo IA ni repitas avisos anteriores: la aplicación lo gestiona sola. '
        'Los mensajes del historial con rol "sistema" son avisos técnicos, no los repitas.'
    )
    history_clean = [
        {'role': str(m.get('role',''))[:10], 'text': str(m.get('text',''))[:500]}
        for m in list(history)[-8:]
    ]
    prompt = (
        'Configuración no crítica actual (mm, salvo velocidades): '
        + json.dumps(current, ensure_ascii=False)
        + '\nConversación reciente: '+json.dumps(history_clean, ensure_ascii=False)
        + '\nMensaje actual del usuario: '+command
    )
    import time
    # V48: cada familia de modelo acepta una forma distinta de «pensar poco».
    #   gemini-2.x -> thinking_budget=0 ; gemini-3.x -> thinking_level ; si da 400, se prueba la siguiente.
    m=(model or '').lower()
    if m.startswith('gemini-2'):
        variantes=[{'thinking_budget':0},None]
    else:
        variantes=[{'thinking_level':'minimal'},{'thinking_level':'low'},None]
    conocida=_PENSAR_OK.get(model)
    if conocida is not None:
        variantes=[conocida]+[v for v in variantes if v!=conocida]
    ultimo=None
    saturado=0
    i=0
    while i<len(variantes):
        pensar=variantes[i]
        try:
            config={'response_mime_type':'application/json','temperature':0.35,'max_output_tokens':1500}
            if pensar:config['thinking_config']=dict(pensar)
            response = client.models.generate_content(model=model, contents=policy+'\n'+prompt, config=config)
            _PENSAR_OK[model]=pensar
            break
        except Exception as exc:
            ultimo=exc
            texto=str(exc)
            if pensar and ('400' in texto or 'INVALID_ARGUMENT' in texto or 'thinking' in texto.lower()):
                i+=1;continue                       # esta forma no la acepta el modelo: probar la siguiente
            if saturado<1 and any(t in texto for t in ('503','UNAVAILABLE','overloaded','high demand','429','RESOURCE_EXHAUSTED')):
                saturado+=1;time.sleep(1.0);continue
            raise
    else:
        raise ultimo
    crudo=(response.text or '').strip()
    try:
        obj=json.loads(crudo)
    except ValueError:
        m=re.search(r'\{.*\}',crudo,re.S)          # V46: quita ```json ... ``` o texto extra
        if not m:raise ValueError('Gemini devolvió una respuesta vacía o cortada.')
        obj=json.loads(m.group(0))
    if not isinstance(obj,dict):
        raise ValueError('Gemini no devolvió un objeto válido.')
    acts=obj.get('actions',[])
    if not isinstance(acts,list):
        raise ValueError('El plan de acciones no es una lista.')
    reply=obj.get('reply','')
    if not isinstance(reply,str):reply=''
    return {'reply':reply[:700].strip(), 'actions':acts}


def local_chat_reply(text):
    """Respuestas útiles sin conexión o ante falla de Gemini, sin activar motores."""
    n=normalize(text).strip(' ¡!¿?.')
    if any(t in n for t in ('como te llamas','tu nombre','quien eres','que eres')):
        return ('Me llamo Miku. Soy la asistente del Plotter Braille: '
                'puedo conversar contigo y proponer tareas verificadas sobre la aplicación.')
    if re.search(r'\b(?:hola|holi|holaa|buenas|buenos dias|buenas tardes|buenas noches|hey)\b',n):
        return ('¡Hola! Soy Miku, la asistente de tu Plotter Braille. '
                'Puedo explicarte el proyecto o ayudarte a preparar texto Braille, vistas previas y dibujos en relieve.')
    if any(t in n for t in ('de que trata el proyecto','acerca del proyecto','sobre el proyecto','como funciona el plotter','que hace el plotter')):
        return ('El proyecto es un plotter Braille y de dibujos en relieve. '
                'La aplicación Python prepara texto y dibujos, valida la geometría y usa una FPGA '
                'Spartan-6 para controlar movimientos y punzonado. No hay homing automático.')
    if any(t in n for t in ('gracias','muchas gracias')):
        return '¡De nada! Estoy aquí para ayudarte con el plotter.'
    if any(t in n for t in ('como estas','que tal estas')):
        return '¡Estoy lista para ayudarte! ¿Quieres conversar sobre el proyecto o preparar algún diseño?'
    return ('Podemos platicar sobre el proyecto. Si quieres respuestas abiertas, revisa '
            'que la clave y el modelo de Gemini estén configurados. '
            'También puedo preparar vistas previas y cambios permitidos.')


class MikuChat:
    def __init__(self,app,tab):
        self.app=app;self.tab=tab;self.actions=[];self.busy=False;self.dialogue=[]
        # V41.1: un solo modelo para toda la app (el de la pestaña Braille, que ya se guarda).
        self.model=getattr(app,'modelo_gemini',None) or tk.StringVar(value='gemini-3.5-flash-lite')
        self.use_gemini=tk.BooleanVar(value=True)
        self.recording=False
        self.audio_frames=[]
        self.stream=None
        self.voz=voz_miku.cargar()
        self.reproductor=voz_miku.Reproductor()
        self._voz_error_avisado=False
        # compatibilidad con las variables de la app (V38)
        app.fish_api_key.set(self.voz['fish_key']);app.fish_model.set(self.voz['fish_modelo'])
        app.fish_voice_id.set(self.voz['fish_voz'])
        self._make_widgets()
        self.tab.bind('<Destroy>',self._on_destroy,add='+')

    def _on_destroy(self,event):
        if event.widget is not self.tab:return
        if self.stream is not None:
            try:self.stream.stop();self.stream.close()
            except Exception:pass
            self.stream=None
            self.recording=False

    # ------------------------------------------------------------------ V42 interfaz cute
    def _make_widgets(self):
        import kit_cute as K
        from kit_cute import Caja, Boton, Flujo
        from pathlib import Path
        a=self.app
        B='#ffffff'
        self.auto=tk.BooleanVar(value=True)
        def lbl(m,t=None,var=None,f=(K.FUENTE,10),c=K.INK,bg=B,**kw):
            return tk.Label(m,text=t,textvariable=var,font=f,fg=c,bg=bg,**kw)
        def ico(m,n,t=20,c='#1d78b8',bg=B):
            foto=K._foto(m,K.icono(n,t,c));l=tk.Label(m,image=foto,bg=bg,bd=0);l._foto=foto;return l
        def titulo(m,n,t,sub=None):
            f=tk.Frame(m,bg=B);ico(f,n,22).pack(side='left',padx=(0,8))
            col=tk.Frame(f,bg=B);col.pack(side='left')
            lbl(col,t,f=(K.FUENTE,12,'bold'),c=K.HEAD).pack(anchor='w')
            if sub is not None:lbl(col,var=sub,f=(K.FUENTE,9),c=K.MUTED).pack(anchor='w')
            return f
        def chip(m,t,cmd,n,estilo='blanco'):
            return Boton(m,t,cmd,n,estilo,alto=28,fondo=B,tam_icono=13,fuente=(K.FUENTE,8,'bold'))

        raiz=tk.Frame(self.tab,bg=K.PAGE);raiz._avx_propio=True;raiz.pack(fill='both',expand=True)
        raiz.columnconfigure(0,weight=1,minsize=520);raiz.columnconfigure(1,weight=0,minsize=340)
        raiz.rowconfigure(1,weight=1,minsize=380)

        # ---- Encabezado con Miku
        hero=Caja(raiz,width=520,pad=10);hero.grid(row=0,column=0,sticky='nsew',padx=(0,4))
        h=hero.body
        try:
            from PIL import Image
            im=Image.open(Path(__file__).resolve().parent/'assets'/'miku_saludo.png').convert('RGB')
            im.thumbnail((150,150),Image.LANCZOS)
            self._miku_foto=K._foto(h,im)
            tk.Label(h,image=self._miku_foto,bg=B,bd=0).pack(side='left',padx=(0,14))
        except Exception:
            pass
        txt=tk.Frame(h,bg=B);txt.pack(side='left',fill='both',expand=True)
        lbl(txt,'Miku · Asistente IA',f=(K.FUENTE,17,'bold'),c=K.HEAD).pack(anchor='w',pady=(10,0))
        lbl(txt,'Háblale o escríbele: prepara Braille, relieve, mueve ejes y más. Para imprimir, tú pulsas el botón.',
            f=(K.FUENTE,9),c=K.MUTED,wraplength=520,justify='left').pack(anchor='w',pady=(2,8))
        self.chips=Flujo(txt,bg=B,sep=6);self.chips.pack(fill='x')
        self.chip_gemini=tk.StringVar();self.chip_voz=tk.StringVar();self.chip_modo=tk.StringVar()
        for var,fondo,color in ((self.chip_gemini,'#eef6fd','#1a6fb0'),(self.chip_voz,'#ecf9f3','#15805f'),
                                (self.chip_modo,'#fff5ea','#b45309')):
            self.chips.agregar(tk.Label(self.chips,textvariable=var,bg=fondo,fg=color,font=(K.FUENTE,9,'bold'),
                                        padx=10,pady=4))

        # ---- Chat
        chat=Caja(raiz,alto_auto=False,width=520,height=380,pad=12);chat.grid(row=1,column=0,sticky='nsew',padx=(0,4),pady=(8,0))
        titulo(chat.body,'cola','Conversación').pack(fill='x')
        pozo=Caja(chat.body,fondo=B,relleno='#fbfdff',borde='#d7e9f7',radio=14,sombra=0,pad=6,alto_auto=False,width=480,height=300)
        pozo.pack(fill='both',expand=True,pady=(8,0))
        self.history=tk.Text(pozo.body,height=14,wrap='word',state='disabled',bg='#fbfdff',bd=0,relief='flat',
                             highlightthickness=0,font=(K.FUENTE,10),padx=6,pady=6,cursor='arrow')
        bar=ttk.Scrollbar(pozo.body,orient='vertical',command=self.history.yview)
        self.history.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y');self.history.pack(side='left',fill='both',expand=True)
        self.history.tag_configure('n_tu',foreground='#1679b8',font=(K.FUENTE,9,'bold'),justify='right',rmargin=8)
        self.history.tag_configure('tu',background='#e3f4ff',foreground='#123a5e',lmargin1=140,lmargin2=140,rmargin=8,
                                   spacing1=2,spacing3=4,justify='right')
        self.history.tag_configure('n_miku',foreground='#0f8f8a',font=(K.FUENTE,9,'bold'),lmargin1=8)
        self.history.tag_configure('miku',background='#ecfbf8',foreground='#183a57',lmargin1=8,lmargin2=8,rmargin=140,
                                   spacing1=2,spacing3=4)
        self.history.tag_configure('sis',foreground='#8a6a2f',font=(K.FUENTE,8,'italic'),lmargin1=8,lmargin2=8,spacing3=6)
        self._append('Miku','¡Hola! Soy Miku ♪ Dime qué quieres preparar. Cuando quieras imprimir, te avisaré para que pulses el botón.')

        # ---- Entrada: voz y texto
        ent=Caja(raiz,width=520,pad=12);ent.grid(row=2,column=0,sticky='nsew',padx=(0,4),pady=(8,0))
        fila=tk.Frame(ent.body,bg=B);fila.pack(fill='x')
        self.micbtn=Boton(fila,'Grabar  (B1)',self.start_recording,'micro','turquesa',alto=40,fondo=B)
        self.micbtn.pack(side='left')
        self.stopbtn=Boton(fila,'Detener y enviar  (B2)',self.stop_recording,'detener','rojo',alto=40,fondo=B)
        self.stopbtn.pack(side='left',padx=6);self.stopbtn.configure(state='disabled')
        self.rec_estado=tk.StringVar(value='Graba, detén y tu mensaje se envía solo.')
        lbl(fila,var=self.rec_estado,f=(K.FUENTE,9),c='#285c74').pack(side='left',padx=8)
        fila2=tk.Frame(ent.body,bg=B);fila2.pack(fill='x',pady=(8,0))
        pz=Caja(fila2,fondo=B,relleno='#fbfdff',borde='#d7e9f7',radio=18,sombra=0,pad=4,width=300)
        pz.pack(side='left',fill='x',expand=True)
        self.prompt=tk.Entry(pz.body,font=(K.FUENTE,11),bd=0,relief='flat',bg='#fbfdff',fg=K.INK,
                             insertbackground=K.INK,highlightthickness=0)
        self.prompt.pack(fill='x',padx=8,pady=4)
        self.prompt.bind('<Return>',lambda *_:self.submit())
        self.sendbtn=Boton(fila2,'Enviar',self.submit,'der','azul',alto=40,fondo=B)
        self.sendbtn.pack(side='left',padx=(8,0))

        # ---- Columna derecha
        der=tk.Frame(raiz,bg=K.PAGE);der._avx_propio=True
        der.grid(row=0,column=1,rowspan=3,sticky='nsew',padx=(4,0))
        # Imprimir
        imp=Caja(der,width=340,pad=12);imp.pack(fill='x')
        titulo(imp.body,'impresora','Imprimir').pack(fill='x')
        self.armado_txt=tk.StringVar(value='Nada preparado todavía.')
        lbl(imp.body,var=self.armado_txt,f=(K.FUENTE,10,'bold'),c=K.HEAD,wraplength=290,justify='left').pack(anchor='w',pady=(8,6))
        Boton(imp.body,'Imprimir  (B3)',self._imprimir,'impresora','azul',alto=46,fondo=B,radio=16).pack(fill='x')
        lbl(imp.body,'Imprime lo último que preparó Miku (Braille o relieve). El botón físico B3 hace lo mismo.',
            f=(K.FUENTE,8),c=K.MUTED,wraplength=290,justify='left').pack(anchor='w',pady=(6,0))
        # Opciones
        op=Caja(der,width=340,pad=12);op.pack(fill='x',pady=(8,0))
        titulo(op.body,'engrane','Opciones').pack(fill='x')
        for t,var in (('Modo automático (sin autorizar; imprimir sigue siendo con botón)',self.auto),
                      ('Usar Gemini para entender lo que digo',self.use_gemini),
                      ('Responder con voz',a._ia_hablar)):
            ttk.Checkbutton(op.body,text=t,variable=var,style='Card.TCheckbutton').pack(anchor='w',pady=1)
        # Voz y Gemini (plegable)
        vz=Caja(der,width=340,pad=12);vz.pack(fill='x',pady=(8,0))
        cab=tk.Frame(vz.body,bg=B);cab.pack(fill='x')
        titulo(cab,'micro','Voz y Gemini').pack(side='left')
        chev=Boton(cab,'',None,'chevron','blanco',alto=28,ancho=36,fondo=B,tam_icono=15);chev.pack(side='right')
        cuerpo=tk.Frame(vz.body,bg=B)
        self.v_motor=tk.StringVar(value={'edge':'Edge (gratis, rápido)','fish':'Fish Audio','nada':'Sin voz'}.get(self.voz['motor'],'Edge (gratis, rápido)'))
        self.v_edge=tk.StringVar(value=self.voz['edge_voz'])
        self.v_tono=tk.StringVar(value=self.voz['edge_tono'])
        self.v_vel=tk.StringVar(value=self.voz['edge_velocidad'])
        def campo(r,t,w):
            lbl(cuerpo,t,f=(K.FUENTE,9)).grid(row=r,column=0,sticky='w',pady=2,padx=(0,6))
            w.grid(row=r,column=1,sticky='ew',pady=2)
        cuerpo.columnconfigure(1,weight=1)
        campo(0,'Motor',ttk.Combobox(cuerpo,textvariable=self.v_motor,values=['Edge (gratis, rápido)','Fish Audio','Sin voz'],state='readonly',width=20))
        campo(1,'Voz Edge',ttk.Combobox(cuerpo,textvariable=self.v_edge,values=voz_miku.VOCES_EDGE,width=20))
        tv=tk.Frame(cuerpo,bg=B)
        ttk.Spinbox(tv,textvariable=self.v_tono,from_=-50,to=80,increment=5,width=5).pack(side='left')
        lbl(tv,' Hz   Vel.',f=(K.FUENTE,9)).pack(side='left')
        ttk.Spinbox(tv,textvariable=self.v_vel,from_=-30,to=50,increment=5,width=5).pack(side='left')
        lbl(tv,' %',f=(K.FUENTE,9)).pack(side='left')
        campo(2,'Tono',tv)
        campo(3,'Fish key',ttk.Entry(cuerpo,textvariable=a.fish_api_key,show='•',width=20))
        campo(4,'Fish modelo',ttk.Combobox(cuerpo,textvariable=a.fish_model,values=['s3-pro-free','s3-pro'],state='readonly',width=20))
        campo(5,'Voice ID',ttk.Entry(cuerpo,textvariable=a.fish_voice_id,width=20))
        def lista_modelos():
            combo=getattr(a,'combo_modelos',None)
            try:vals=list(combo['values']) if combo is not None else []
            except Exception:vals=[]
            cm.configure(values=vals or ['gemini-3.5-flash-lite','gemini-3.5-flash'])
        cm=ttk.Combobox(cuerpo,textvariable=self.model,width=20,postcommand=lista_modelos)
        campo(6,'Gemini',cm);lista_modelos()
        bt=tk.Frame(cuerpo,bg=B);bt.grid(row=7,column=0,columnspan=2,sticky='w',pady=(6,0))
        chip(bt,'Probar voz',lambda:self._speak('¡Hola! Soy Miku, tu asistente del plotter Braille.',forzar=True),'play').pack(side='left')
        chip(bt,'Callar',self.reproductor.detener,'detener').pack(side='left',padx=5)
        self.voz_info=tk.StringVar(value='Se guarda solo en este equipo.')
        lbl(cuerpo,var=self.voz_info,f=(K.FUENTE,8),c='#285c74').grid(row=8,column=0,columnspan=2,sticky='w',pady=(4,0))
        abierto={'v':False}
        def alternar():
            abierto['v']=not abierto['v']
            if abierto['v']:cuerpo.pack(fill='x',pady=(8,0))
            else:cuerpo.pack_forget()
            chev.configurar(seleccionado=abierto['v'])
        chev.comando=alternar
        for var in (self.v_motor,self.v_edge,self.v_tono,self.v_vel,a.fish_api_key,a.fish_model,a.fish_voice_id):
            var.trace_add('write',lambda *_:self._guardar_voz())
        # Acciones (para el modo con autorización)
        ac=Caja(der,alto_auto=False,width=340,height=160,pad=12);ac.pack(fill='both',expand=True,pady=(8,0))
        titulo(ac.body,'check','Acciones').pack(fill='x')
        self.summary=tk.StringVar(value='Modo automático: lo que pidas se aplica solo.')
        lbl(ac.body,var=self.summary,f=(K.FUENTE,9),wraplength=290,justify='left').pack(anchor='w',pady=(6,6))
        bb=tk.Frame(ac.body,bg=B);bb.pack(fill='x')
        self.applybtn=chip(bb,'Aplicar',self.apply,'check','turquesa');self.applybtn.pack(side='left')
        self.applybtn.configure(state='disabled')
        chip(bb,'Cancelar',self.cancel,'detener').pack(side='left',padx=5)

        def sincronizar(*_):
            if self.auto.get():
                a._ia_control_activo.set(True);a._ia_auto_movimientos.set(True)
            self._chips()
        self.auto.trace_add('write',sincronizar)
        for var in (self.use_gemini,a._ia_hablar,self.v_motor,self.model):
            var.trace_add('write',lambda *_:self._chips())
        sincronizar()
        self._actualizar_armado()

    def _chips(self):
        self.chip_gemini.set(('✦ Gemini: '+self.model.get()) if self.use_gemini.get() else '✦ Solo reglas locales')
        self.chip_voz.set(('♪ Voz: '+self.v_motor.get().split(' ')[0]) if self.app._ia_hablar.get() else '♪ Sin voz')
        self.chip_modo.set('⚡ Automático' if self.auto.get() else '✋ Con autorización')
        try:self.chips._acomodar()
        except Exception:pass

    # ---------------------------------------------------- V42 impresión con botón
    def _armar(self,modo):
        """Deja lista la impresión; se ejecuta solo con el botón (B3 o «Imprimir»)."""
        self.app._impresion_armada=modo
        self._actualizar_armado()
        return 'Listo para imprimir ('+('Braille' if modo=='braille' else 'relieve')+'): pulsa el botón de imprimir (B3) cuando quieras.'

    def _actualizar_armado(self):
        a=self.app;modo=getattr(a,'_impresion_armada',None)
        if modo=='braille':
            n=len(getattr(a,'paginas',[]) or [])
            self.armado_txt.set(f'✓ Braille listo · {n} hoja{"s" if n!=1 else ""}' if n else '✓ Braille listo')
        elif modo=='relieve':
            self.armado_txt.set('✓ Dibujo en relieve listo')
        else:
            self.armado_txt.set('Nada preparado todavía.')

    def _imprimir(self):
        self.app._imprimir_armado()

    def _append(self,who,text):
        self.history.configure(state='normal')
        if who=='Tú':
            self.history.insert('end','Tú\n','n_tu');self.history.insert('end',f' {text} \n','tu')
        elif who=='Miku':
            self.history.insert('end','Miku ♪\n','n_miku');self.history.insert('end',f' {text} \n','miku')
        else:
            self.history.insert('end',f'{text}\n','sis')
        self.history.insert('end','\n')
        self.history.see('end')
        self.history.configure(state='disabled')
        if who in ('Tú','Miku'):
            self.dialogue.append({'role':'user' if who=='Tú' else 'assistant','text':str(text)[:700]})
            if len(self.dialogue)>16:self.dialogue=self.dialogue[-16:]

    def _cfg_voz(self):
        motor={'Fish Audio':'fish','Sin voz':'nada'}.get(self.v_motor.get(),'edge')
        return {'motor':motor,'edge_voz':self.v_edge.get().strip(),'edge_tono':self.v_tono.get().strip(),
                'edge_velocidad':self.v_vel.get().strip(),'fish_key':self.app.fish_api_key.get().strip(),
                'fish_modelo':self.app.fish_model.get().strip(),'fish_voz':self.app.fish_voice_id.get().strip()}

    def _guardar_voz(self):
        self.voz=self._cfg_voz()
        if voz_miku.guardar(self.voz):
            self.voz_info.set('Guardado en este equipo ✓')

    def _speak(self,text,forzar=False):
        if not forzar and not self.app._ia_hablar.get():return
        cfg=self._cfg_voz()
        if cfg['motor']=='nada':return
        def error(msg):
            # Un solo aviso para no llenar el chat de errores.
            if forzar or not self._voz_error_avisado:
                self._voz_error_avisado=True
                self._append('Sistema','La voz no funcionó: '+msg[:200])
        voz_miku.hablar(self.app,text,cfg,self.reproductor,al_error=error)

    def toggle_recording(self):
        if self.recording:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self):
        if self.busy:return
        if not (hasattr(self.app,'api_key') and self.app.api_key.get().strip()):
            self._append('Sistema','Configura primero la clave Gemini en la pestaña Braille para transcribir voz.')
            return
        try:
            import sounddevice as sd
            self.audio_frames=[]
            def on_sound(indata,frames,time,status):
                self.audio_frames.append(indata.copy())
            self.stream=sd.InputStream(samplerate=16000,channels=1,dtype='int16',callback=on_sound)
            self.stream.start()
            self.recording=True
            self.reproductor.detener()
            self.micbtn.configure(state='disabled');self.stopbtn.configure(state='normal')
            self.rec_estado.set('● Grabando… pulsa «Detener y enviar» cuando termines.')
        except Exception as ex:
            self._append('Sistema','No pude abrir el micrófono: '+str(ex))

    def stop_recording(self):
        if not self.recording:return
        self.recording=False
        self.stopbtn.configure(state='disabled')
        self.rec_estado.set('Entendiendo lo que dijiste…')
        try:
            if self.stream:self.stream.stop();self.stream.close()
            self.stream=None
            if not self.audio_frames:raise ValueError('No se grabó audio.')
            import numpy as np
            audio=np.concatenate(self.audio_frames,axis=0).tobytes()
            self.audio_frames=[]
            with tempfile.NamedTemporaryFile(prefix='miku_orden_',suffix='.wav',delete=False) as f:
                filename=f.name
            with wave.open(filename,'wb') as f:
                f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000);f.writeframes(audio)
            self.micbtn.configure(state='disabled')
            key=self.app.api_key.get().strip()
            model=self.app.modelo_gemini.get().strip() if hasattr(self.app,'modelo_gemini') else 'gemini-3.5-flash-lite'
            def worker():
                try:
                    from transcripcion_gemini import transcribir_audio
                    result=transcribir_audio(filename,key,modelo=model)
                    self.app.after(0,lambda:self._transcription_done(result,None))
                except Exception as ex:
                    error=str(ex)
                    self.app.after(0,lambda:self._transcription_done(None,error))
                finally:
                    try:os.unlink(filename)
                    except OSError:pass
            threading.Thread(target=worker,daemon=True).start()
        except Exception as ex:
            self._transcription_done(None,str(ex))

    def _transcription_done(self,result,error):
        self.micbtn.configure(state='normal');self.stopbtn.configure(state='disabled')
        if error:
            self.rec_estado.set('No te entendí, intenta de nuevo.')
            self._append('Sistema','Transcripción fallida: '+error[:240])
        elif result and result.strip():
            self.rec_estado.set('Habla con Miku: graba, detén y tu mensaje se envía solo.')
            self.prompt.delete(0,'end');self.prompt.insert(0,result.strip())
            self.submit()                      # V41: se envía sola
        else:
            self.rec_estado.set('No escuché nada, intenta de nuevo.')

    def _format_action(self,act):
        t=act['type']
        if t=='set_config':
            old=self.app.config_vars[act['key']].get()
            return f"{LAYOUT_FIELDS[act['key']][0]}: {old} → {act['value']:g}"
        if t=='star':return f"Estrella en relieve, {act['size_mm']:g} mm · {'SOLICITA IMPRESIÓN' if act['print'] else 'solo preparar vista'}"
        if t=='braille':return f"Braille: {act['text'][:100]} · {'SOLICITA IMPRESIÓN' if act['print'] else 'solo preparar vista'}"
        if t=='jog':return f"Movimiento X={act['dx']:+g} mm, Y={act['dy']:+g} mm · límites y referencia obligatorios"
        if t=='confirm_tool':return 'Confirmar que el punzón Braille está instalado (diálogo, no dispara)'
        if t=='shape':return f"Figura «{act['figura']}» de {act['size_mm']:g} mm en relieve"+(' · lista para imprimir' if act['print'] else '')
        if t=='go_home':return 'Regresar al origen (0,0) moviendo X e Y'
        if t=='set_origin':return 'Fijar la posición actual como origen (0,0) · pide confirmación física'
        if t=='print_braille':return 'IMPRIMIR el documento Braille actual (todas sus hojas, con pausa entre hojas)'
        if t=='print_relief':return 'IMPRIMIR el dibujo en relieve actual'
        if t=='punch_test':return f"Prueba del punzón: {act['times']} disparo(s) · con FPGA requiere confirmación física"
        return 'Actualizar vista previa: '+('Braille' if t=='preview_braille' else 'relieve')

    def submit(self):
        text=self.prompt.get().strip()
        if not text or self.busy:return
        self.prompt.delete(0,'end');self._append('Tú',text)
        self.actions=[];self.summary.set('Miku está interpretando tu mensaje…')
        self.applybtn.configure(state='disabled')
        self.busy=True;self.sendbtn.configure(state='disabled')
        key=(self.app.api_key.get().strip() if hasattr(self.app,'api_key') else '')
        if not self.use_gemini.get() or not key:
            try:
                acts=[] if self._is_conversational_question(text) else local_plan(text)
                if acts:
                    self._propose(validate_actions(acts),'Reglas locales')
                else:
                    self._chat_reply(local_chat_reply(text))
            except Exception as ex:self._error(ex)
            return
        current={k:v.get() for k,v in self.app.config_vars.items() if k in LAYOUT_FIELDS}
        current['modo_ia_activo']=bool(self.app._ia_control_activo.get())
        model=self.model.get().strip()
        history=list(self.dialogue[:-1])[-6:]
        turno=object();self._turno=turno
        self._pensando(True)
        def worker():
            try:
                plan=gemini_plan(text,key,model,current,history)
                acts=plan['actions']
                validated,avisos=validar_tolerante(acts)
                validated=corregir_movimiento(text,validated)
                def mostrar():
                    for av in avisos:self._append('Sistema','Ignoré una acción de Gemini ('+av[:150]+')')
                    self._plan_result(validated,plan['reply'])
                self.app.after(0,lambda:self._si_vigente(turno,mostrar))
            except Exception as ex:
                msg=str(ex)
                self.app.after(0,lambda:self._si_vigente(turno,lambda:self._fallback(text,msg)))
        threading.Thread(target=worker,daemon=True).start()
        # V43: si Gemini tarda demasiado, no se queda «pensando» para siempre.
        self.app.after(25000,lambda:self._si_vigente(turno,lambda:self._fallback(text,'Gemini tardó más de 25 s')))

    def _si_vigente(self,turno,accion):
        if getattr(self,'_turno',None) is not turno:return
        self._turno=None
        self._pensando(False)
        accion()

    def _pensando(self,si):
        try:
            if si:
                self._puntos=0
                def animar():
                    if getattr(self,'_turno',None) is None:return
                    self._puntos=(self._puntos+1)%4
                    self.rec_estado.set('Miku está pensando'+'.'*self._puntos)
                    self._anim_id=self.app.after(350,animar)
                animar()
            else:
                self.rec_estado.set('Graba, detén y tu mensaje se envía solo.')
        except Exception:
            pass

    @staticmethod
    def _is_conversational_question(text):
        norm=normalize(text)
        return (('?' in text or '¿' in text) and
                bool(re.match(r'^(?:hola[, ]*)?(?:puedes|podrias|sabes|como|que|quien|por que|explica|cuentame|me explicas|se puede)\b', norm)))

    def _plan_result(self,actions,reply):
        if actions:
            self._propose(actions,'Gemini',reply)
        else:
            self._chat_reply(reply or '¡Hola! Soy Miku. ¿En qué puedo ayudarte con el plotter?')

    def _chat_reply(self,text):
        self.busy=False;self.sendbtn.configure(state='normal')
        self.actions=[];self.applybtn.configure(state='disabled')
        self.summary.set('Modo automático: lo que pidas se aplica solo.' if self.auto.get() else 'Sin acciones pendientes.')
        self._append('Miku',text)
        self._speak(text)

    def _fallback(self,text,error):
        try:
            acts=[] if self._is_conversational_question(text) else local_plan(text)
            self._append('Sistema','Gemini falló: '+(error[:200] or 'sin detalle')+'. Usé las reglas locales.')
            comillas=re.search(r'["“”«»]',text)
            if not comillas and any(a['type']=='braille' for a in acts):
                # Sin Gemini no se puede «investigar»: no se escribe la frase completa en el editor.
                acts=[a for a in acts if a['type']!='braille']
                self._chat_reply('Ahorita no me responde Gemini. Si quieres un texto exacto, dímelo entre comillas, '
                                 'por ejemplo: escribe en Braille "Puebla".')
                if not acts:return
            if acts:
                self._propose(validate_actions(acts),f'Reglas locales (Gemini no disponible: {error[:130]})')
            else:
                self._chat_reply(local_chat_reply(text))
                pass
        except Exception as ex:self._error(ex)

    def _error(self,error):
        self.busy=False;self.sendbtn.configure(state='normal')
        self._append('Sistema','No pude preparar la orden: '+str(error))
        self.summary.set('Sin acciones propuestas.')

    def _propose(self,actions,source,reply=''):
        self.busy=False;self.sendbtn.configure(state='normal')
        if not actions:
            self._chat_reply(reply or 'No encontré una acción permitida. Puedes preguntarme sobre el proyecto.')
            return
        self.actions=actions
        if self.auto.get():
            # V42: modo automático: se aplica sin «Aplicar»; las impresiones solo se dejan listas.
            if not reply and any(a['type']=='braille' for a in actions):
                reply='¡Listo! Ya puse el texto en la pestaña Braille con su vista previa.'
            if reply:self._append('Miku',reply)
            self.apply(silencioso_reply=bool(reply),reply=reply)
            return
        self._speak(reply or 'Listo, revisa los cambios que te propongo.')
        s='\n'.join('• '+self._format_action(a) for a in actions)
        self.summary.set(s)
        intro=(reply+' ' if reply else '')
        self._append('Miku',intro+f'Interpreté {len(actions)} acción(es) usando {source}. Revisa los cambios propuestos. '+
                     ('Los movimientos JOG se ejecutarán automáticamente al autorizarlos.' if any(x['type']=='jog' for x in actions) else 'No se han enviado movimientos.'))
        self.applybtn.configure(state='normal')
        if len(actions)==1 and actions[0]['type']=='jog' and self.app._ia_control_activo.get() and self.app._ia_auto_movimientos.get():
            self.apply()

    def _cuando_listo(self,accion,esperar_origen):
        """Si en la misma orden se fijó el origen, espera la confirmación de la FPGA antes de imprimir."""
        app=self.app
        if not esperar_origen:
            accion();return
        intentos={'n':0}
        def revisar():
            intentos['n']+=1
            if not app.pending and app.position_known and not (app.pos_x or app.pos_y):
                accion();return
            if intentos['n']>40:
                self._append('Sistema','No imprimí: el origen no se confirmó (¿cancelaste el diálogo o la FPGA no respondió?).')
                return
            app.after(150,revisar)
        app.after(150,revisar)

    def _prueba_punzon(self,veces):
        """Disparos de prueba usando las funciones originales de la app.
        Sin FPGA: simulación. Con FPGA: confirmación física y espera de retracción entre disparos."""
        app=self.app
        if app.serial_port is None:
            for i in range(veces):
                app.after(i*2500,app._simular_punzon)
            return f'Sin FPGA conectada: simulé {veces} disparo(s) del punzón (no se movió nada).'
        if app.herramienta_confirmada!='braille':
            return 'Prueba no realizada: la herramienta no está confirmada.'
        if not messagebox.askyesno('Prueba del punzón',
                f'Miku va a DISPARAR el punzón {veces} vez/veces.\n\nRetira la mano y verifica papel y retracción. ¿Continuar?'):
            return 'Prueba del punzón cancelada por el usuario.'
        estado={'hechos':0}
        def siguiente():
            if estado['hechos']>=veces:return
            if app.pending or app.impresion_braille or app.dibujo_activo:
                app.after(150,siguiente);return
            app._punch_setup()
            estado['hechos']+=1
            if estado['hechos']<veces:
                espera=int(app.config_vars['recuperacion_punzon'].get())
                app.after(max(800,espera+300),siguiente)
        siguiente()
        return f'Prueba del punzón: {veces} disparo(s) enviados uno por uno, con espera de retracción entre cada uno.'

    def cancel(self):
        self.actions=[];self.applybtn.configure(state='disabled');self.summary.set('Propuesta cancelada.')

    def _preflight(self,acts):
        a=self.app
        if not a._ia_control_activo.get():raise ValueError('Activa el modo de control IA antes de aplicar acciones.')
        if a.impresion_braille or a.dibujo_activo or a.job_running or a.pending or getattr(a,'_dib_procesando',False):
            raise ValueError('Hay un trabajo activo o pendiente; termina la operación primero.')
        new={k:float(a.config_vars[k].get().replace(',','.')) for k in ('hoja_ancho','hoja_alto','dib_margen_x','dib_margen_y','ancho','alto')}
        for act in acts:
            if act['type']=='set_config' and act['key'] in new:new[act['key']]=act['value']
        # No aumentar límites mecánicos; la hoja está limitada por el área física ya calibrada.
        if new['hoja_ancho']>new['ancho'] or new['hoja_alto']>new['alto']:
            raise ValueError(f"La hoja solicitada ({new['hoja_ancho']:g}×{new['hoja_alto']:g}) supera el área mecánica configurada ({new['ancho']:g}×{new['alto']:g} mm). No se modificó el límite mecánico.")
        if new['hoja_ancho']<=2*new['dib_margen_x']+1 or new['hoja_alto']<=2*new['dib_margen_y']+1:
            raise ValueError('Los márgenes de relieve no dejan espacio imprimible.')
        for act in acts:
            if act['type'] in ('star','shape'):
                usable_x=new['hoja_ancho']-2*new['dib_margen_x']
                usable_y=new['hoja_alto']-2*new['dib_margen_y']
                if act['size_mm']>usable_x+1e-7 or act['size_mm']>usable_y+1e-7:
                    raise ValueError('La estrella no cabe dentro de la hoja y los márgenes configurados.')
            if act['type']=='jog':
                if not a._ia_auto_movimientos.get():raise ValueError('La autoejecución JOG está apagada.')
                if not a.position_known or a.serial_port is None or not a.motores_habilitados:
                    raise ValueError('Para mover necesitas FPGA, motores habilitados y referencia física válida.')
                sx=float(a.spm_x.get());sy=float(a.spm_y.get())
                from core_v6 import half_away
                dx=half_away(act['dx']*sx);dy=half_away(act['dy']*sy)
                if not (-32768<=dx<=32767 and -32768<=dy<=32767):raise ValueError('JOG excede el tamaño de orden UART.')
                a._validar_destino(a.pos_x+dx,a.pos_y+dy)
            if act['type']=='set_origin':
                if a.serial_port is None:raise ValueError('Para fijar el origen conecta primero la FPGA.')
            if act['type']=='go_home':
                if a.serial_port is None or not a.position_known:
                    raise ValueError('Para regresar al origen necesito la FPGA conectada y un origen ya fijado.')
            if act['type'] in IMPRESIONES:
                # V42: aquí solo se deja lista; los requisitos físicos los revisa el botón de imprimir.
                if act['type']=='print_relief' and not a._dibujo_trazos and not any(x['type']=='star' for x in acts):
                    raise ValueError('No hay dibujo cargado en la pestaña de relieve.')
                if act['type']=='print_braille' and not (a.editor.get('1.0','end-1c').strip() or getattr(a,'_gcode_plan',False)
                                                         or any(x['type']=='braille' for x in acts)):
                    raise ValueError('No hay texto en la pestaña Braille.')
            if act['type']=='punch_test' and a.serial_port is not None:
                confirmar=any(x['type']=='confirm_tool' for x in acts)
                if a.herramienta_confirmada!='braille' and not confirmar:
                    raise ValueError('Antes de probar el punzón confirma la herramienta (pídele a Miku «confirma la herramienta»).')
            if False:  # V42: imprimir = dejar listo; el botón revisa conexión, origen y herramienta
                pass

    def apply(self,silencioso_reply=False,reply=''):
        acts=self.actions
        if not acts:return
        app=self.app
        if self.auto.get():
            app._ia_control_activo.set(True);app._ia_auto_movimientos.set(True)
        if not app._ia_control_activo.get():
            # V41.2: en lugar de un error, ofrecer activarlo aquí mismo.
            if not messagebox.askyesno('Modo IA apagado',
                    'Para aplicar lo que propone Miku hay que activar «Modo IA: autorizar acciones».\n\n¿Activarlo y aplicar ahora?'):
                self._append('Sistema','No apliqué nada: el Modo IA sigue apagado.')
                return
            app._ia_control_activo.set(True)
        try:
            self._preflight(acts)
            armar=None
            # Aplicar configuraciones como bloque: rollback si falla la geometría.
            changes=[x for x in acts if x['type']=='set_config']
            old={x['key']:app.config_vars[x['key']].get() for x in changes}
            try:
                for x in changes:app.config_vars[x['key']].set(f"{x['value']:g}")
                app._geometry()
                app._relieve_util()
                if 'dib_paso_relieve' in old:app._relieve_paso()
            except Exception:
                for k,v in old.items():app.config_vars[k].set(v)
                raise
            done=[]
            if changes:done.append('Configuración validada: '+', '.join(f'{LAYOUT_FIELDS[x["key"]][0]}={x["value"]:g}' for x in changes))
            for x in acts:
                if x['type']=='set_config':continue
                if x['type']=='star':
                    app._ia_crear_estrella(x['size_mm'],centrada=True)
                    if app._relieve_fuera_de_hoja():raise ValueError('Hay puntos de relieve fuera del área imprimible.')
                    done.append(f"Estrella de {x['size_mm']:g} mm preparada y visible en dibujo/relieve")
                    armar='relieve' if x['print'] else armar
                    if not x['print']:app._impresion_armada='relieve'
                elif x['type']=='shape':
                    app._ia_crear_figura(x['figura'],x['size_mm'],centrada=True)
                    if app._relieve_fuera_de_hoja():raise ValueError('Hay puntos de relieve fuera del área imprimible.')
                    done.append(f"{x['figura'].capitalize()} de {x['size_mm']:g} mm preparada en dibujo relieve")
                    armar='relieve' if x['print'] else armar
                    if not x['print']:app._impresion_armada='relieve'
                elif x['type']=='go_home':
                    if not (app.pos_x or app.pos_y):
                        done.append('Ya estamos en el origen (0,0)')
                    elif self.auto.get():
                        if app.pending or app.job_running or app.impresion_braille:raise ValueError('Espera a que termine la orden actual.')
                        app.send(0x01,-app.pos_x,-app.pos_y,rate=int(app.velocidad_jog.get()),tag='regreso_manual')
                        done.append('Regresando al origen (0,0) en diagonal (X e Y juntos)')
                    else:
                        app.volver_origen()
                        done.append('Regreso al origen solicitado')
                elif x['type']=='braille':
                    app.editor.delete('1.0','end');app.editor.insert('1.0',x['text'])
                    if not app.preparar():raise ValueError('No se pudo generar la vista previa Braille.')
                    done.append('Vista previa Braille preparada y persistente en la pestaña Braille')
                    armar='braille' if x['print'] else armar
                    if not x['print']:app._impresion_armada='braille'
                elif x['type']=='preview_braille':
                    if not app.preparar():raise ValueError('No se pudo preparar el texto Braille actual.')
                    done.append('Vista previa Braille actualizada')
                elif x['type']=='preview_relief':
                    if not app._dibujo_trazos:
                        done.append('Aún no hay dibujo: pídeme una figura (estrella, corazón, círculo…) o carga una imagen')
                        continue
                    app._redibujar_dibujo();done.append('Vista previa de relieve actualizada')
                elif x['type']=='confirm_tool':
                    if self.auto.get() and app.herramienta_confirmada!='braille' and not (app.impresion_braille or app.dibujo_activo or app.pending):
                        app.herramienta_confirmada='braille'   # V42: lo pediste a Miku: no vuelve a preguntar
                        app.status_braille.set('Herramienta Braille confirmada por Miku. No se ha disparado el solenoide.')
                    else:
                        app.confirmar_herramienta_braille()
                    done.append('Herramienta Braille confirmada' if app.herramienta_confirmada=='braille'
                                else 'No se confirmó la herramienta')
                elif x['type']=='punch_test':
                    done.append(self._prueba_punzon(x['times']))
                elif x['type']=='set_origin':
                    if self.auto.get():
                        if app.pending or app.job_running:raise ValueError('Hay una orden UART pendiente; espera.')
                        app.send(0x02)  # V42: automático (lo pediste a Miku)
                    else:
                        app.zero()      # mismo diálogo «¿La herramienta está en X=0 Y=0?» de la app
                    done.append('Orden de fijar origen enviada (se confirma cuando responde la FPGA)')
                elif x['type']=='print_braille':
                    if not app.paginas and not getattr(app,'_gcode_plan',False):
                        if not app.preparar():raise ValueError('No se pudo preparar el texto Braille actual.')
                    armar='braille'
                elif x['type']=='print_relief':
                    armar='relieve'
                elif x['type']=='jog':
                    app._ia_mover_relativo_mm(x['dx'],x['dy'])
                    done.append('Movimiento UART enviado (se espera confirmación de FPGA; no equivale a movimiento físico verificado)')
            if changes and not any(x['type'] in ('star','braille') for x in acts):
                if app.plan is not None and app.editor.get('1.0','end-1c').strip():
                    app.preparar()
                if app._dibujo_trazos:app._dib_solicitar_redibujado()
            if armar:done.append(self._armar(armar))
            self._actualizar_armado()
            msg='\n'.join(done)
            if msg:self._append('Sistema','✓ '+msg.replace('\n','\n✓ '))
            if armar:
                aviso=('¡Listo! Ya está preparado. Cuando quieras, presiona el botón de imprimir ♪')
                self._append('Miku',aviso);self._speak(aviso)
            elif silencioso_reply:
                self._speak(reply)
            else:
                self._speak('Listo, ya lo hice.')
            self.actions=[]
            self.applybtn.configure(state='disabled')
            self.summary.set(('Modo automático: ' if self.auto.get() else 'Aplicado: ')+(msg.splitlines()[0] if msg else 'listo'))
        except Exception as e:
            msg='No pude aplicar todas las acciones: '+str(e)
            self._append('Sistema',msg)
            if self.auto.get():self._speak('No pude hacerlo: '+str(e)[:140])
            # V41.2: la propuesta se conserva; corrige lo que falta y vuelve a pulsar «Aplicar cambios».
            self.summary.set(msg+'\nCorrige lo indicado y pulsa otra vez «Aplicar cambios», o cancela la propuesta.')


def construir(app,tab):
    app._miku_chat_v39=MikuChat(app,tab)
