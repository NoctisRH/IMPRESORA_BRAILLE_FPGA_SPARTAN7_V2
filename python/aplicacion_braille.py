"""Aplicación CNC Braille V9 (Gemini con modelos seleccionables). Usa exactamente el protocolo UART de la V6.
Tres entradas: teclado, voz por API, imagen/PDF. No incluye homing físico.
"""
from __future__ import annotations
import json
from collections import deque
import math
import os
import queue
import re
import tempfile
import threading
import wave
import unicodedata
import urllib.request
import urllib.error
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from core_v6 import Panel, packet, half_away, parse_gcode, RATES
from braille_motor import Geometria, planificar, planificar_paginas, max_renglones, puntos_relieve, exportar_gcode, Punto, Plan

ROOT = Path(__file__).resolve().parent
CONFIG_FILE = Path.home()/'.plotter_braille_v7.json'
# V32: la clave de Gemini se guarda aparte, solo si el usuario lo pide.
GEMINI_FILE = Path.home()/'.plotter_braille_gemini.json'
DEFAULTS={
 'ancho':'160','alto':'230','margen_x':'10','margen_y':'10',
 'separacion_puntos':'2.5','avance_celda':'6.0','avance_linea':'14.0',
 'invertir_x':False,'hoja_ancho':'160','hoja_alto':'230',
 'duracion_punzon':'12','recuperacion_punzon':'800','micropasos_x':'40','micropasos_y':'40',
 'dib_paso_relieve':'2.5','dib_margen_x':'15','dib_margen_y':'15','dib_ajuste':'Ajustar a la hoja','dib_servo_arriba':'45','dib_servo_contacto':'90','dib_servo_abajo':'94','dib_velocidad':'3','dib_detalle':'medio','dib_modo':'contorno limpio','dib_simplificacion':'0.12','dib_margen':'2','dib_hatch':'1.6','dib_umbral':'140','dib_pasos_relleno':'0.7','dib_orden':'V7.3 avanzado seguro (vpype + 2-opt)','velocidad':'2','velocidad_braille':'3','braille_diseno':'A · Estudio','velocidad_jog':'2','jog_mm':'1','texto_ejemplo':'Hola, mundo 123',
}

# Formatos de papel reales en milímetros (ancho x alto, orientación vertical).
# El usuario puede seleccionar horizontal o introducir medidas personalizadas.
FORMATOS_PAPEL = {
    'Personalizada / área actual': None,
    'Carta (US Letter)': (215.9, 279.4),
    'Media carta (US Half Letter)': (139.7, 215.9),
    'Oficio (México, 216 x 340 mm)': (216.0, 340.0),
    'Legal (US, 8.5 x 14 in)': (215.9, 355.6),
    'A4': (210.0, 297.0),
    'A5': (148.0, 210.0),
    'A3': (297.0, 420.0),
    'Ejecutivo (US Executive)': (184.15, 266.7),
    'Tabloide (US Tabloid)': (279.4, 431.8),
}

class BrailleApp(Panel):
    def _build(self):
        self.config_vars={}
        for k,v in DEFAULTS.items():
            cls=tk.BooleanVar if isinstance(v,bool) else tk.StringVar
            self.config_vars[k]=cls(value=v)
        self.status_braille=tk.StringVar(value='Sin documento. Revise dimensiones y referencia.')
        self.voice_status=tk.StringVar(value='Voz: graba y transcribe con Gemini Flash-Lite, o importa un archivo de audio.')
        self.texto_braille=None
        self.plan=None
        self.trabajo_braille=[]
        self.paso_braille=0
        self.impresion_braille=False
        self.dibujo_activo=False
        self._dibujo_indice=0
        self._dibujo_trazos=[]
        self._dib_original=[]
        self._dib_base=[]
        self._dib_original_base=[]
        self._dib_vista='resultado'
        self.herramienta_confirmada=None
        self.motores_habilitados=False
        self.audio_activo=False
        self.modelos_gemini=[]
        self.gemini_ocupado=False
        self.audio_frames=[]
        self.audio_stream=None
        self.velocidad_braille=self.config_vars['velocidad_braille']
        self.velocidad_jog=self.config_vars['velocidad_jog']
        self.seleccion_archivo=None
        self.extremo_x_pasos=None
        self.extremo_y_pasos=None
        self._origen_cal_registrado=False
        self.vista_mostrada=tk.BooleanVar(value=True)
        self.sim_mostrada=tk.BooleanVar(value=True)
        self._braille_regresando=False
        self._direccion_y_comprobada=False
        self._braille_recovery_id=None
        self._geometria_plan=None
        self.pulso_largo_verificado=tk.BooleanVar(value=False)
        self.punzon_prueba_estado=tk.StringVar(value='Prueba de punzón: lista para diagnóstico (sin disparar).')
        self._anim_braille_id=None
        # V32: impresión en varias hojas
        self.paginas=[]
        self.hoja_actual=0          # hoja que se imprime o se imprimirá
        self.hoja_vista=0           # hoja mostrada en la vista previa
        self._esperando_hoja=False  # True entre hojas: falta cambiar el papel
        self._reanudando=False      # True al arrancar la hoja 2, 3...
        self._hoja_interrumpida=None
        self._texto_paginas=None
        self._hojas_impresas=set()
        self.hoja_var=tk.StringVar(value='Hoja 0 de 0')
        # V32: dibujo en relieve (punzón) en lugar de plumón
        self._trabajo_relieve=False
        self._relieve_puntos=[]
        # V38: asistente IA + Fish Audio
        self._ia_estado=tk.StringVar(value='Modo IA listo. Usa órdenes como «mueve 5 mm en Y+» o «vista previa braille hola».')
        self._ia_control_activo=tk.BooleanVar(value=False)
        self._ia_auto_movimientos=tk.BooleanVar(value=True)
        self._ia_hablar=tk.BooleanVar(value=False)
        self.fish_api_key=tk.StringVar(value='')
        self.fish_model=tk.StringVar(value='s3-pro-free')
        self.fish_voice_id=tk.StringVar(value='')
        self._ia_ultima_respuesta=''
        super()._build()
        self._reorganizar_panel_principal()
        # Unificar la calibración editable en ambas pestañas para evitar valores discordantes.
        self.config_vars['micropasos_x']=self.spm_x
        self.config_vars['micropasos_y']=self.spm_y
        self._tab_braille()
        self._tab_ajustes()
        self._tab_manual()
        self._tab_simulacion()
        self.tabs.insert(1,self.tabs.tabs()[-2])
        self._tab_dibujo()
        self.tabs.insert(3,self.tab_dibujo)
        self._tab_asistente_ia()
        # V41.3: al mostrar una pestaña, repintar su vista (pudo prepararse estando oculta).
        self.tabs.bind('<<NotebookTabChanged>>',lambda e:self.after(60,self._repintar_pestana_visible),add='+')
        self._load_config()
        self.spm_x.set(self.config_vars['micropasos_x'].get())
        self.spm_y.set(self.config_vars['micropasos_y'].get())
        self.rate_var.set(self.config_vars['velocidad'].get())
        self._factores_guardados=(float(self.spm_x.get()),float(self.spm_y.get()))
        self.title('Plotter Braille + Relieve V48 | varias hojas | origen superior derecho | Spartan-6')
        self.geometry('1190x870')

    def _reorganizar_panel_principal(self):
        """Mantener comunicación y órdenes de seguridad, separar operaciones manuales."""
        raiz=self.tabs.nametowidget(self.tabs.tabs()[0])
        cajas=[w for w in raiz.winfo_children() if isinstance(w,ttk.LabelFrame)]
        motores=next(w for w in cajas if 'Motores X/Y' in w.cget('text'))
        for widget in list(motores.winfo_children()):
            if int(widget.grid_info().get('row',0)) > 0:
                widget.grid_remove()
        ttk.Label(motores,textvariable=self.pos_var).grid(row=1,column=0,columnspan=5,
                                                        sticky='w',padx=8,pady=7)
        actuadores=next(w for w in cajas if 'Servo de cuerda' in w.cget('text'))
        actuadores.pack_forget()
        gcode=next(w for w in cajas if 'Ejecutar G-code' in w.cget('text'))
        for w in gcode.winfo_children():
            if isinstance(w,ttk.Label) and 'No ejecuta Z' in w.cget('text'):
                w.configure(text='Dibujo: G0/G1 XY y G90/G91. Para Braille usa la pestaña Braille; M300 se interpreta allí.')
        velocidad=ttk.Frame(gcode); velocidad.grid(row=3,column=0,columnspan=2,sticky='w',padx=6,pady=6)
        ttk.Label(velocidad,text='Velocidad de dibujo G-code (0–7):').pack(side='left')
        ttk.Combobox(velocidad,textvariable=self.rate_var,values=[str(i) for i in range(8)],
                     state='readonly',width=5).pack(side='left',padx=7)
        ttk.Label(velocidad,text='Seleccionar antes de abrir el G-code; 0=200, 7=8000 pulsos/s.').pack(side='left')
        self.tabs.tab(0,text='Control e impresión G-code')

    def _tab_manual(self):
        tab=ttk.Frame(self.tabs,padding=12)
        self.tabs.add(tab,text='Movimiento manual')
        cab=ttk.LabelFrame(tab,text='Cruceta de movimiento X/Y (JOG)')
        cab.pack(fill='x',pady=7)
        ttk.Label(cab,text='ATENCIÓN: la impresión Braille V31 presupone origen SUPERIOR derecho y Y+ hacia ABAJO. Verifica DIR Y del VHDL antes de mover.').grid(
            row=0,column=0,columnspan=5,padx=10,pady=9,sticky='w')
        ttk.Button(cab,text='↖ X+ Y−',width=13,command=lambda:self._jog(1,-1)).grid(row=1,column=1,pady=5)
        ttk.Button(cab,text='Y−  ▲',width=13,command=lambda:self._jog(0,-1)).grid(row=1,column=2,pady=5)
        ttk.Button(cab,text='↗ X− Y−',width=13,command=lambda:self._jog(-1,-1)).grid(row=1,column=3,pady=5)
        ttk.Button(cab,text='X+  ◀',width=13,command=lambda:self._jog(1,0)).grid(row=2,column=1,padx=8,pady=5)
        ttk.Label(cab,text='X / Y',anchor='center',width=13).grid(row=2,column=2)
        ttk.Button(cab,text='▶  X−',width=13,command=lambda:self._jog(-1,0)).grid(row=2,column=3,padx=8,pady=5)
        ttk.Button(cab,text='↙ X+ Y+' ,width=13,command=lambda:self._jog(1,1)).grid(row=3,column=1,pady=5)
        ttk.Button(cab,text='▼  Y+' ,width=13,command=lambda:self._jog(0,1)).grid(row=3,column=2,pady=5)
        ttk.Button(cab,text='↘ X− Y+' ,width=13,command=lambda:self._jog(-1,1)).grid(row=3,column=3,pady=5)
        conf=ttk.LabelFrame(tab,text='Distancia y velocidad del movimiento manual')
        conf.pack(fill='x',pady=10)
        ttk.Label(conf,text='Avance por pulsación (mm):').grid(row=0,column=0,padx=10,pady=10,sticky='w')
        ttk.Combobox(conf,textvariable=self.config_vars['jog_mm'],width=12,
                     values=['0.1','0.25','0.5','1','2','5','10','20'],state='normal').grid(row=0,column=1)
        ttk.Label(conf,text='Velocidad JOG (0–7):').grid(row=1,column=0,padx=10,pady=10,sticky='w')
        ttk.Combobox(conf,textvariable=self.velocidad_jog,values=[str(i) for i in range(8)],
                     state='readonly',width=11).grid(row=1,column=1)
        ttk.Label(conf,text='0=200, 1=400, 2=800, 3=1600, 4=3200, 5=4800, 6=6400, 7=8000 pulsos/s. La V6 limita la aceleración en recorridos cortos.',
                  wraplength=600).grid(row=2,column=0,columnspan=4,sticky='w',padx=10,pady=5)
        estado=ttk.LabelFrame(tab,text='Referencia y seguridad')
        estado.pack(fill='x',pady=7)
        ttk.Label(estado,textvariable=self.pos_var).pack(anchor='w',padx=10,pady=7)
        ttk.Label(estado,text='UBICA ORIGEN ARRIBA A LA DERECHA PARA BRAILLE. IMPORTANTE: programa el nuevo sentido DIR X en C5 antes de mover físicamente. '
                  'El modo sin referencia requiere confirmación y NO protege frente a topes mecánicos.',
                  wraplength=900,foreground='#955125').pack(anchor='w',padx=10,pady=7)
        botones=ttk.Frame(estado);botones.pack(anchor='w',padx=10,pady=8)
        ttk.Button(botones,text='Volver a (0,0) · X/Y simultáneos',command=self.volver_origen).pack(side='left',padx=(0,12))
        ttk.Button(botones,text='STOP',command=lambda:self.emergency(0x05)).pack(side='left')

    def _tab_braille(self):
        # V33: diseño nuevo (A · Estudio / B · Tira de hojas) en panel_braille_v33.py.
        tab=ttk.Frame(self.tabs,padding=10)
        self.tab_braille=tab
        self.tabs.add(tab,text='Braille: teclado / voz / OCR')
        # V35: diseño «cute» (tarjetas redondeadas). Si algo falla, se usa el de la V34.
        try:
            from panel_braille_cute import construir
            construir(self,tab)
        except Exception as exc:
            print('Panel cute no disponible, se usa el clásico:',exc)
            for hijo in tab.winfo_children():
                hijo.destroy()
            from panel_braille_v33 import construir
            construir(self,tab)

    def _tab_ajustes(self):
        tab=ttk.Frame(self.tabs,padding=12);self.tabs.add(tab,text='Calibración y límites')
        geometry=ttk.LabelFrame(tab,text='Geometría Braille (mm)')
        geometry.pack(fill='x',pady=5)
        self._entries(geometry,[('separacion_puntos','Distancia puntos en celda'),('avance_celda','Paso entre celdas'),('avance_linea','Paso entre renglones'),('margen_x','Margen X'),('margen_y','Margen Y')])
        ttk.Button(geometry,text='Renglones amplios (14 mm)',command=lambda:self.config_vars['avance_linea'].set('14')).grid(row=4,column=0,columnspan=3,sticky='w',padx=8,pady=4)
        ttk.Checkbutton(geometry,text='Espejo Braille para punzonado por reverso (independiente del origen X)',variable=self.config_vars['invertir_x']).grid(row=3,column=0,columnspan=4,sticky='w',padx=8,pady=5)
        hoja=ttk.LabelFrame(tab,text='Hoja Braille desde el origen (0,0) superior derecho')
        hoja.pack(fill='x',pady=5)
        self.formato_hoja=tk.StringVar(value='Personalizada / área actual')
        self.orientacion_hoja=tk.StringVar(value='Vertical')
        ttk.Label(hoja,text='Formato de papel:').grid(row=0,column=0,sticky='w',padx=8,pady=5)
        ttk.Combobox(hoja,textvariable=self.formato_hoja,width=32,state='readonly',
            values=list(FORMATOS_PAPEL)).grid(row=0,column=1,sticky='w',padx=8)
        ttk.Label(hoja,text='Orientación:').grid(row=0,column=2,sticky='w',padx=8)
        ttk.Combobox(hoja,textvariable=self.orientacion_hoja,width=13,state='readonly',
            values=['Vertical','Horizontal']).grid(row=0,column=3,sticky='w',padx=8)
        ttk.Button(hoja,text='Aplicar formato',command=self.aplicar_formato_hoja).grid(row=1,column=2,columnspan=2,padx=8)
        medidas_hoja=ttk.Frame(hoja)
        medidas_hoja.grid(row=2,column=0,columnspan=4,sticky='w',padx=3)
        self._entries(medidas_hoja,[('hoja_ancho','Ancho hoja (mm)'),('hoja_alto','Alto hoja (mm)')])
        ttk.Label(hoja,text='El tamaño de hoja NO puede superar el área útil X/Y. Coloca su esquina superior derecha en el origen físico; los márgenes se miden desde esa esquina.',
            wraplength=900,foreground='#805b16').grid(row=3,column=0,columnspan=4,sticky='w',padx=8,pady=4)
        mecanica=ttk.LabelFrame(tab,text='Área mecánica y conversión NEMA 17')
        mecanica.pack(fill='x',pady=5)
        self._entries(mecanica,[('ancho','Máximo X (mm)'),('alto','Máximo Y (mm)'),('micropasos_x','Micropasos/mm X'),('micropasos_y','Micropasos/mm Y')])
        ttk.Label(mecanica,text='Límite FPGA actual: 20 000 micropasos/eje desde origen. El límite efectivo es el menor entre FPGA y configuración de Python.',wraplength=920,foreground='#935426').grid(row=3,column=0,columnspan=4,sticky='w',padx=8,pady=5)
        punzon=ttk.LabelFrame(tab,text='Punzón Braille: calibración independiente (sin servo)')
        punzon.pack(fill='x',pady=5)
        self._entries(punzon,[('duracion_punzon','Pulso solenoide (ms)'),('recuperacion_punzon','Espera tras pulso (ms)')])
        ttk.Button(punzon,text='Punzón prueba REAL (FPGA)',command=self._punch_setup).grid(row=1,column=0,columnspan=2,sticky='w',padx=8,pady=8)
        ttk.Button(punzon,text='Simular punzón (sin FPGA)',command=self._simular_punzon).grid(row=1,column=2,columnspan=2,sticky='w',padx=8,pady=8)
        ttk.Label(punzon,textvariable=self.punzon_prueba_estado,wraplength=750,foreground='#186387').grid(row=5,column=0,columnspan=4,sticky='w',padx=8,pady=7)
        ttk.Checkbutton(punzon,text='Para pulsos >50 ms: verifiqué especificaciones y ciclo de trabajo (una vez por sesión)',variable=self.pulso_largo_verificado).grid(row=2,column=0,columnspan=4,sticky='w',padx=8,pady=4)
        ttk.Label(punzon,text='No necesitas ejecutar el pulso de prueba para imprimir. Los parámetros editados se usan directamente al iniciar; Guardar configuración los conserva al reiniciar.',foreground='#326b59').grid(row=3,column=0,columnspan=4,sticky='w',padx=8,pady=4)
        ttk.Label(punzon,text='La recuperación empieza tras terminar el pulso y bloquea el siguiente movimiento X/Y. Valida retracción real y límites térmicos.',foreground='#805b16').grid(row=4,column=0,columnspan=4,sticky='w',padx=8,pady=4)
        ctrl=ttk.LabelFrame(tab,text='Calibración mediante medición')
        ctrl.pack(fill='x',pady=5)
        ttk.Button(ctrl,text='Calcular micropasos/mm desde medición',command=self.asistente_calibracion).grid(row=0,column=0,columnspan=3,padx=8,pady=8)
        ttk.Button(ctrl,text='Calibrar 3 puntos (origen, X+, Y+)',command=self.calibracion_tres_puntos).grid(row=0,column=3,padx=8,pady=8)
        ttk.Button(ctrl,text='Guardar configuración',command=self.guardar_config).grid(row=1,column=0,columnspan=2,pady=8)
        ttk.Button(ctrl,text='Actualizar vista previa',command=self.preparar).grid(row=1,column=2,columnspan=2,pady=8)
        ttk.Label(tab,text='Antes de usar límites: referenciar físicamente la posición y configurar la zona. STOP/desconexión invalidan la referencia. No hay finales de carrera ni homing.',wraplength=910,foreground='#9b3d29').pack(anchor='w',pady=8)

    def _entries(self,parent,fields):
        for i,(key,name) in enumerate(fields):
            r,c=divmod(i,2)
            ttk.Label(parent,text=name+':').grid(row=r,column=c*2,sticky='w',padx=8,pady=5)
            ttk.Entry(parent,textvariable=self.config_vars[key],width=12).grid(row=r,column=c*2+1,sticky='w',padx=8,pady=5)

    def _load_config(self):
        try:
            data=json.loads(CONFIG_FILE.read_text(encoding='utf-8'))
            for k,v in data.items():
                if k in self.config_vars:self.config_vars[k].set(v)
        except (FileNotFoundError, ValueError, OSError):pass

    def guardar_config(self):
        try:
            self._geometry()
            for key in ['micropasos_x','micropasos_y']:
                if float(self.config_vars[key].get())<=0:raise ValueError('Los micropasos/mm deben ser positivos')
            for key in ['dib_servo_arriba','dib_servo_contacto','dib_servo_abajo']:
                if not 0<=int(self.config_vars[key].get())<=180:raise ValueError('Servo de dibujo fuera de 0–180°')
            if not 1<=int(self.config_vars['duracion_punzon'].get())<=1500:raise ValueError('Punzón fuera de 1–1500 ms')
            if not 100<=int(self.config_vars['recuperacion_punzon'].get())<=5000:raise ValueError('Espera tras pulso: usa 100–5000 ms')
            for key in ['velocidad_braille','velocidad_jog']:
                if self.config_vars[key].get() not in [str(i) for i in range(8)]:
                    raise ValueError('La velocidad debe ser de 0 a 7')
            data={k:v.get() for k,v in self.config_vars.items()}
            data['velocidad']=self.rate_var.get()
            # Cambiar pasos/mm invalida la conversión de la posición estimada.
            if self.position_known and getattr(self,'_factores_guardados',None) is not None:
                nuevos=(float(self.spm_x.get()),float(self.spm_y.get()))
                if nuevos != self._factores_guardados:
                    self.position_known=False
                    self.pos_var.set('Posición: NO REFERENCIADA (recalibración)')
                    self.log('Cambió micropasos/mm: vuelve a fijar físicamente el origen.')
            self._factores_guardados=(float(self.spm_x.get()),float(self.spm_y.get()))
            CONFIG_FILE.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
            self.spm_x.set(self.config_vars['micropasos_x'].get())
            self.spm_y.set(self.config_vars['micropasos_y'].get())
            self.status_braille.set('Calibración guardada. Límites FPGA: 20 000 micropasos/eje. Regenera vista si cambiaste geometría.')
            if self.plan is not None and not self._gcode_plan:
                self.preparar()
        except Exception as e:messagebox.showerror('Configuración',str(e))

    def aplicar_formato_hoja(self):
        formato=self.formato_hoja.get()
        medidas=FORMATOS_PAPEL.get(formato)
        if formato not in FORMATOS_PAPEL:
            messagebox.showerror('Hoja Braille','Formato desconocido.')
            return
        if medidas is None:
            # En el modo personalizado se conservan las medidas ya escritas.
            ancho=self.config_vars['hoja_ancho'].get()
            alto=self.config_vars['hoja_alto'].get()
        else:
            ancho,alto=medidas
            if self.orientacion_hoja.get()=='Horizontal':
                ancho,alto=alto,ancho
        self.config_vars['hoja_ancho'].set(f'{float(ancho):g}')
        self.config_vars['hoja_alto'].set(f'{float(alto):g}')
        try:
            self._geometry()
        except (ValueError, OverflowError) as e:
            messagebox.showwarning('Hoja seleccionada',
                f'Formato aplicado, pero aún no se puede imprimir: {e}\n\n'
                'Revisa el recorrido X/Y realmente calibrado. No aumentes el área solo para ocultar el aviso.')
        else:
            messagebox.showinfo('Hoja Braille',
                'Formato aplicado. Guarda la configuración y revisa la vista previa antes de imprimir.')

    def _geometry(self):
        kw={k:float(self.config_vars[k].get().replace(',','.')) for k in
            ['separacion_puntos','avance_celda','avance_linea','margen_x','margen_y','ancho','alto','hoja_ancho','hoja_alto']}
        kw['invertir_x']=bool(self.config_vars['invertir_x'].get())
        kw['origen_derecho']=True
        kw['origen_superior']=True
        result=Geometria(**kw);result.validar()
        return result

    def cargar_prueba_boa(self):
        # Texto original para calibración, no una reproducción del libro.
        muestra=("LA BOA Y EL ELEFANTE\n"
                "Una boa se comio un elefante. Desde afuera, su figura "
                "parecia una montaña pequeña. Un niño dibujo la escena "
                "y quiso explicar que el elefante estaba escondido "
                "en la barriga de la serpiente. Los mayores no lo comprendieron.")
        self.editor.delete('1.0','end')
        self.editor.insert('1.0',muestra)
        self._demo_boa_texto=muestra
        self.preparar()

    def preparar(self):
        self._gcode_plan=False
        try:
            texto=self.editor.get('1.0','end-1c')
            if not texto.strip(): raise ValueError('Escribe o importa un texto primero.')
            geo=self._geometry()
            paginas=planificar_paginas(texto,geo)
            if texto == self.__dict__.get('_demo_boa_texto'):
                from braille_motor import agregar_dibujo_boa
                agregar_dibujo_boa(paginas[-1],geo)
            for plan in paginas:
                self._validate_plan(plan)
            self._olvidar_progreso_hojas()
            self.paginas=paginas
            self.plan=paginas[0]
            self._texto_paginas=texto
            self._geometria_plan=geo
            total=sum(len(p.puntos) for p in paginas)
            hojas=len(paginas)
            if hojas==1:
                plan=paginas[0]
                self.status_braille.set(f'{total} puntos, {plan.columnas} celdas de ancho y {plan.filas} filas. Revise la vista previa antes de imprimir.')
            else:
                self.status_braille.set(f'{hojas} hojas, {total} puntos en total ({max_renglones(geo)} renglones por hoja). '
                                        'Revisa cada hoja con ◀ ▶ antes de imprimir.')
            self.vista_unicode.delete('1.0','end')
            self.vista_unicode.insert('1.0',self._unicode_paginas())
            self._mostrar_hoja(0)
            if hasattr(self,'sim_canvas'):self.actualizar_simulacion()
            return True
        except Exception as e:
            self.plan=None
            self.paginas=[]
            self._olvidar_progreso_hojas()
            self._actualizar_hoja_var()
            messagebox.showerror('Braille',str(e))
            return False

    # ------------------------------------------------------------------ V32
    def _unicode_paginas(self):
        if len(self.paginas)<=1:
            return self.paginas[0].vista_unicode if self.paginas else ''
        return '\n'.join(f'── Hoja {i+1} ──\n{p.vista_unicode}' for i,p in enumerate(self.paginas))

    def _actualizar_hoja_var(self):
        n=len(self.paginas)
        texto=f'Hoja {self.hoja_vista+1} de {n}' if n else 'Hoja 0 de 0'
        if self._esperando_hoja:
            texto+=f'  ·  sigue la {self.hoja_actual+1}'
        self.hoja_var.set(texto)

    def _mostrar_hoja(self,indice):
        if not self.paginas:return
        self.hoja_vista=max(0,min(indice,len(self.paginas)-1))
        self._actualizar_hoja_var()
        self._detener_braille_local()
        self.dibujar(self.paginas[self.hoja_vista])

    def _ver_hoja(self,delta):
        if not self.paginas:
            return self.status_braille.set('Genera la vista previa para ver las hojas.')
        self._mostrar_hoja(self.hoja_vista+delta)

    def _olvidar_progreso_hojas(self):
        self.hoja_actual=0
        self.hoja_vista=0
        self._esperando_hoja=False
        self._reanudando=False
        self._hoja_interrumpida=None
        self._hojas_impresas=set()

    def _cargar_clave_gemini(self):
        try:
            datos=json.loads(GEMINI_FILE.read_text(encoding='utf-8'))
        except (FileNotFoundError, ValueError, OSError):
            return
        clave=str(datos.get('api_key','')).strip()
        if clave:
            self.api_key.set(clave)
            self.recordar_clave.set(True)
            self.voice_status.set('Clave de Gemini cargada de este equipo. Puedes dictar directamente.')
        modelo=str(datos.get('modelo','')).strip()
        if modelo:self.modelo_gemini.set(modelo)

    def _guardar_clave_gemini(self,silencioso=False):
        if not hasattr(self,'recordar_clave'):return
        if not self.recordar_clave.get():
            if not silencioso:self._olvidar_clave_gemini(confirmar=False)
            return
        clave=self.api_key.get().strip()
        if not clave:
            if not silencioso:self.voice_status.set('Escribe la clave y vuelve a marcar «Recordar en este equipo».')
            return
        try:
            GEMINI_FILE.write_text(json.dumps({'api_key':clave,'modelo':self.modelo_gemini.get().strip()},
                                              ensure_ascii=False),encoding='utf-8')
            try:os.chmod(GEMINI_FILE,0o600)
            except OSError:pass
            if not silencioso:
                self.voice_status.set('Clave guardada solo en este equipo (archivo de tu usuario). No se sube a ningún lado.')
        except OSError as exc:
            if not silencioso:messagebox.showerror('Gemini','No se pudo guardar la clave: '+str(exc))

    def _olvidar_clave_gemini(self,confirmar=True):
        if confirmar and not messagebox.askyesno('Gemini','¿Borrar la clave guardada en este equipo?'):
            return
        try:GEMINI_FILE.unlink(missing_ok=True)
        except OSError:pass
        self.recordar_clave.set(False)
        if confirmar:self.api_key.set('')
        self.voice_status.set('La clave ya no se guarda en este equipo.')

    def _validate_plan(self,plan):
        sx=float(self.config_vars['micropasos_x'].get());sy=float(self.config_vars['micropasos_y'].get())
        if sx<=0 or sy<=0:raise ValueError('Calibra micropasos/mm de ambos ejes')
        geo=self._geometry()
        for p in plan.puntos:
            if not (0<=p.x<=geo.ancho and 0<=p.y<=geo.alto):
                raise ValueError(f'El punto ({p.x}, {p.y}) excede el área de Python ({geo.ancho} x {geo.alto} mm).')
            if not (0<=half_away(p.x*sx)<=20000 and 0<=half_away(p.y*sy)<=20000):
                raise ValueError(f'La coordenada ({p.x}, {p.y}) excede los límites VHDL (20 000 micropasos por eje). Reduce área o corrige calibración.')

    def dibujar(self,plan):
        c=self.canvas;c.delete('all')
        geo=self._geometry()
        w=max(c.winfo_width(),620);h=max(c.winfo_height(),300)
        scl=min((w-45)/geo.ancho,(h-38)/geo.alto)
        x0=y0=18
        c.create_rectangle(x0,y0,x0+geo.ancho*scl,y0+geo.alto*scl,outline='#637080')
        c.create_rectangle(x0+max(0,geo.ancho-geo.hoja_ancho)*scl,y0,x0+geo.ancho*scl,y0+geo.hoja_alto*scl,outline='#16a34a',width=2)
        c.create_text(x0+geo.ancho*scl,y0-8,text='(0,0) hoja',anchor='e',fill='#36556f')
        c.create_text(x0,y0+geo.alto*scl+12,text='X+ izquierda',anchor='w',fill='#36556f')
        for pt in plan.puntos:
            x=x0+(geo.ancho-pt.x)*scl;y=y0+pt.y*scl
            radius=max(2.2,0.65*scl)
            c.create_oval(x-radius,y-radius,x+radius,y+radius,fill='#155a9a',outline='')

    def guardar_gcode_braille(self):
        if not (getattr(self,'_gcode_plan',False) and self.plan is not None):
            if not self.preparar():return
        path=filedialog.asksaveasfilename(defaultextension='.gcode',filetypes=[('G-code','*.gcode')])
        if path:
            try:
                Path(path).write_text(exportar_gcode(self.plan,int(self.config_vars['duracion_punzon'].get())),encoding='utf-8')
                self.status_braille.set('G-code Braille exportado. El comando M300 es propio de esta aplicación, NO se envía directamente al VHDL.')
            except Exception as e:messagebox.showerror('Exportar',str(e))

    def abrir_gcode_braille(self):
        path=filedialog.askopenfilename(filetypes=[('G-code Braille','*.gcode *.nc *.txt')])
        if not path:return
        try:
            texto=Path(path).read_text(encoding='utf-8-sig')
            geo=self._geometry();puntos=[];x=y=None;ms=None
            for num,line in enumerate(texto.splitlines(),1):
                line=line.split(';',1)[0].strip().upper()
                if not line:continue
                if line in ('G21','G90'):continue
                m=re.fullmatch(r'G0\s+X([-+]?\d+(?:\.\d+)?)\s+Y([-+]?\d+(?:\.\d+)?)',line)
                if m:
                    x,y=map(float,m.groups());continue
                m=re.fullmatch(r'M300\s+P(\d+)',line)
                if m and x is not None and y is not None:
                    ms_nuevo=int(m.group(1))
                    if not 1<=ms_nuevo<=1500:raise ValueError(f'Línea {num}: duración fuera de 1–1500 ms')
                    if ms is not None and ms!=ms_nuevo:raise ValueError('El G-code contiene distintas duraciones M300; esta versión usa una duración única por trabajo.')
                    ms=ms_nuevo
                    puntos.append(Punto(x,y,0,len(puntos),0));continue
                raise ValueError(f'Línea {num}: comando no admitido en G-code Braille: {line}')
            if not puntos:raise ValueError('El archivo no contiene puntos M300')
            if any(not(0<=p.x<=geo.ancho and 0<=p.y<=geo.alto) for p in puntos):
                raise ValueError('El G-code tiene puntos fuera del área de trabajo.')
            plan=Plan([],puntos,'G-code Braille importado (sin texto original)',1,len(puntos))
            self._validate_plan(plan)
            self.plan=plan
            self._olvidar_progreso_hojas()
            self.paginas=[plan]
            self._texto_paginas=None
            self._actualizar_hoja_var()
            self._geometria_plan=self._geometry()
            if ms is not None:self.config_vars['duracion_punzon'].set(str(ms))
            self.vista_unicode.delete('1.0','end');self.vista_unicode.insert('1.0',plan.vista_unicode)
            self.status_braille.set(f'G-code cargado: {len(puntos)} puntos. Revisa la vista previa.')
            self.dibujar(plan)
            self._gcode_plan=True
        except Exception as exc:messagebox.showerror('Importar G-code',str(exc))

    def abrir_txt(self):
        path=filedialog.askopenfilename(filetypes=[('Texto','*.txt'),('Todos','*.*')])
        if path:
            try:self._set_text(Path(path).read_text(encoding='utf-8-sig'))
            except Exception as e:messagebox.showerror('Archivo',str(e))

    def _set_text(self,txt):
        self._gcode_plan=False
        self.plan=None
        self.paginas=[]
        self._olvidar_progreso_hojas()
        self.editor.delete('1.0','end');self.editor.insert('1.0',txt)
        self.status_braille.set('Texto importado. Revisa caracteres, acentos y puntuación antes de generar Braille.')

    def abrir_documento(self):
        p=filedialog.askopenfilename(filetypes=[('Imagen/PDF','*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.pdf'),('Todos','*.*')])
        if not p:return
        self.status_braille.set('Extrayendo texto; espera a que aparezca en el editor...')
        def worker():
            try:
                from extraccion import extraer_texto
                text,warn=extraer_texto(p)
                self.after(0,lambda:self._ocr_result(text,warn))
            except Exception as exc:
                msg=str(exc);self.after(0,lambda:messagebox.showerror('OCR/PDF',msg))
        threading.Thread(target=worker,daemon=True).start()

    def _ocr_result(self,txt,warn):
        self._set_text(txt)
        if warn:messagebox.showwarning('Revisión de extracción',warn)

    def iniciar_audio(self):
        """Graba audio PCM 16 kHz mono y transcribe al detener; sin Gemini Live."""
        if self.audio_activo or self.gemini_ocupado:
            messagebox.showwarning('Voz','Ya hay una grabación o transcripción en curso.')
            return
        try:
            import sounddevice as sd
            self.audio_frames=[]
            def cb(indata, frames, time_info, status):
                self.audio_frames.append(indata.copy())
            self.audio_stream=sd.InputStream(samplerate=16000,channels=1,dtype='int16',callback=cb)
            self.audio_stream.start()
            self.audio_activo=True
            self.voice_status.set('Grabando en español (16 kHz mono). Pulsa Detener y transcribir.')
        except Exception as exc:
            messagebox.showerror('Micrófono','No se pudo iniciar el micrófono: '+str(exc))

    def detener_audio(self):
        if not self.audio_activo:
            return
        self.audio_activo=False
        stream=self.audio_stream
        self.audio_stream=None
        try:
            stream.stop()
            stream.close()
            if not self.audio_frames:
                raise ValueError('No se recibieron muestras del micrófono.')
            import numpy as np
            audio=np.concatenate(self.audio_frames,axis=0).tobytes()
            with tempfile.NamedTemporaryFile(suffix='.wav',delete=False) as fh:
                path=fh.name
            with wave.open(path,'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(audio)
            self._transcribir(path,temporal=True)
        except Exception as exc:
            messagebox.showerror('Dictado',str(exc))

    def importar_audio(self):
        p=filedialog.askopenfilename(filetypes=[('Audio','*.wav *.mp3 *.m4a *.webm *.flac'),('Todos','*.*')])
        if p:self._transcribir(p)

    def consultar_modelos_gemini(self):
        key=self.api_key.get().strip() or os.environ.get('GEMINI_API_KEY','')
        if not key:
            messagebox.showerror('Gemini','Introduce tu API key para consultar los modelos.')
            return
        self.voice_status.set('Consultando los modelos disponibles en tu proyecto...')
        def worker():
            try:
                from transcripcion_gemini import modelos_disponibles
                nombres=modelos_disponibles(key)
                self.after(0,lambda n=nombres:self._modelos_cargados(n))
            except Exception as exc:
                msg=str(exc)
                self.after(0,lambda:self._voice_error(msg))
        threading.Thread(target=worker,daemon=True).start()

    def _modelos_cargados(self,nombres):
        if not nombres:
            self.voice_status.set('La API no devolvió modelos generateContent.')
            return
        # Presentar primero nombres probablemente útiles para voz, sin
        # afirmar que todos garantizan entrada de audio.
        candidatos=[x for x in nombres if x.startswith('gemini-') and
                    not any(t in x for t in ('-image','embedding','-tts','live'))]
        otros=[x for x in nombres if x not in candidatos]
        lista=candidatos+otros
        self.modelos_gemini=lista
        self.combo_modelos['values']=lista
        actual=self.modelo_gemini.get()
        if actual not in lista:
            self.modelo_gemini.set(candidatos[0] if candidatos else lista[0])
        self.voice_status.set(f'{len(lista)} modelos disponibles para generateContent. Selecciona uno que admita audio.')

    def _transcribir(self,path,temporal=False):
        """Archivos ya grabados: Gemini Flash/Flash-Lite, sin Speech-to-Text."""
        key=self.api_key.get().strip() or os.environ.get('GEMINI_API_KEY','')
        if not key:
            messagebox.showerror('Gemini','Introduce tu clave de Gemini o configura GEMINI_API_KEY.')
            if temporal:Path(path).unlink(missing_ok=True)
            return
        modelo=self.modelo_gemini.get().strip().removeprefix('models/')
        if not modelo or 'live' in modelo.lower():
            messagebox.showerror('Gemini','Selecciona un modelo Flash compatible con generateContent para archivos.')
            if temporal:Path(path).unlink(missing_ok=True)
            return
        if self.gemini_ocupado:
            messagebox.showwarning('Dictado','Ya hay una transcripción en curso.')
            if temporal:Path(path).unlink(missing_ok=True)
            return
        self.gemini_ocupado=True
        self.voice_status.set(f'Transcribiendo archivo con {modelo}…')
        def worker():
            try:
                from transcripcion_gemini import transcribir_audio
                texto=transcribir_audio(path,key,modelo=modelo,
                    progreso=lambda mensaje:self.after(0,lambda m=mensaje:self.voice_status.set(m)))
                self.after(0,lambda t=texto:self._voice_done(t))
            except Exception as exc:
                self.after(0,lambda m=str(exc):self._voice_error(m))
            finally:
                if temporal:Path(path).unlink(missing_ok=True)
                self.after(0,lambda:setattr(self,'gemini_ocupado',False))
        threading.Thread(target=worker,daemon=True).start()

    def _voice_error(self,msg):
        self.voice_status.set('Falló la transcripción: consulta el detalle del error.')
        messagebox.showerror('Transcripción de voz',msg)

    def _voice_done(self,txt):
        self._set_text(txt)
        self.voice_status.set('Transcripción recibida. Corrige el texto antes de convertirlo a Braille.')

    def _duraciones_punzon(self):
        ms=int(self.config_vars['duracion_punzon'].get())
        reposo=int(self.config_vars['recuperacion_punzon'].get())
        if not 1<=ms<=1500:raise ValueError('Pulso fuera de 1–1500 ms')
        if not 100<=reposo<=5000:raise ValueError('Recuperación fuera de 100–5000 ms')
        if ms>50 and not self.pulso_largo_verificado.get():
            if not messagebox.askyesno('Pulso largo: confirmar seguridad',
                    f'Vas a activar el solenoide durante {ms} ms por punto.\n'
                    '¿Comprobaste en la ficha técnica que la bobina, alimentación y ciclo de trabajo toleran este pulso y las repeticiones previstas?\n\n'
                    'Esta confirmación se solicita solo una vez por sesión. NO es necesario hacer una prueba de punzón.'):
                raise ValueError('Pulso largo cancelado: primero verifica los límites térmicos y eléctricos del solenoide.')
            self.pulso_largo_verificado.set(True)
        return ms,reposo

    def _cancelar_esperas_braille(self):
        for nombre in ('_braille_recovery_id',):
            ident=getattr(self,nombre,None)
            if ident is not None:
                try:self.after_cancel(ident)
                except Exception:pass
                setattr(self,nombre,None)

    def confirmar_herramienta_braille(self):
        if self.impresion_braille or self.dibujo_activo or self.job_running or self.pending:
            self.status_braille.set('Espera a que termine la operación antes de cambiar de herramienta.')
            return
        if self.herramienta_confirmada=='braille':
            self.status_braille.set('Herramienta Braille ya confirmada. Puedes imprimir o hacer una prueba.')
            return
        if messagebox.askyesno('Herramienta instalada',
            '¿Está colocado físicamente el mecanismo Braille (punzón)? '
            'Comprueba la retracción del punzón y el papel. '
            'Este botón NO activa el solenoide.'):
            self.herramienta_confirmada='braille'
            self.status_braille.set('Herramienta Braille confirmada. No se ha disparado el solenoide.')

    def _estado_punzon(self, texto, error=False):
        """Mostrar el resultado junto al botón, no en una pestaña oculta."""
        self.punzon_prueba_estado.set(texto)
        self.status_braille.set(texto)
        if error:
            messagebox.showwarning('Prueba del punzón', texto)

    def _simular_punzon(self):
        """Secuencia temporal ilustrativa. NO envía UART ni acciona la bobina."""
        if self.impresion_braille or self.dibujo_activo:
            self._estado_punzon('Simulación bloqueada: hay una impresión activa.', True)
            return
        try:
            ms=int(self.config_vars['duracion_punzon'].get())
            espera=int(self.config_vars['recuperacion_punzon'].get())
            if not (1<=ms<=1500 and 100<=espera<=5000):
                raise ValueError('Pulso 1–1500 ms y espera 100–5000 ms.')
        except ValueError as e:
            self._estado_punzon(f'Valores inválidos: {e}',True)
            return
        self._estado_punzon(f'SIMULACIÓN: punzón extendido durante {ms} ms (sin corriente ni FPGA).')
        self.after(ms,lambda:self._estado_punzon(f'SIMULACIÓN: pulso terminado, recuperación {espera} ms.'))
        self.after(ms+espera,lambda:self._estado_punzon('SIMULACIÓN: retracción teórica terminada; siguiente punto habilitado. NO comprueba el mecanismo real.'))

    def _punch_setup(self):
        if self.dibujo_activo or self.impresion_braille or self.pending or self.job_running:
            self._estado_punzon('Prueba bloqueada: termina la impresión u orden UART pendiente.',True)
            return
        if not self.serial_port:
            self._estado_punzon('No hay conexión UART con la FPGA. Usa «Simular punzón» para probar sin hardware.',True)
            return
        if self.herramienta_confirmada!='braille':
            self._estado_punzon('Primero confirma la herramienta Braille instalada en su pestaña (no se requiere disparar).',True)
            return
        try:
            ms,reposo=self._duraciones_punzon()
            if self.send(0x09,ms,tag='braille_prueba_punzon'):
                self._estado_punzon(f'Enviado comando 0x09: {ms} ms. Esperando confirmación FPGA; recuperación configurada {reposo} ms.')
            else:
                self._estado_punzon('La orden 0x09 no se envió. Revisa conexión y órdenes pendientes.',True)
        except Exception as exc:
            self._estado_punzon('Prueba de punzón no realizada: '+str(exc),True)

    def open_gcode(self):
        """Entrada principal: reconoce dibujo M3/M5 y deriva al modo adecuado."""
        p=filedialog.askopenfilename(filetypes=[('G-code','*.gcode *.nc *.gco *.txt'),('Todos','*.*')])
        if not p:return
        try:
            contenido=Path(p).read_text(encoding='utf-8-sig')
            if re.search(r'(?im)^\s*M\s*300\b',contenido):
                raise ValueError('Este archivo contiene M300 de Braille. Ábrelo desde la pestaña Braille, no desde Dibujo.')
            if re.search(r'(?im)^\s*M\s*(3|5)\b',contenido):
                self._cargar_gcode_dibujo(p)
                self.tabs.select(self.tab_dibujo)
                return
            # G-code sin M3/M5: trayectoria XY sin automatismo de herramienta, legado.
            geo=self._geometry();sx=float(self.spm_x.get());sy=float(self.spm_y.get())
            moves=parse_gcode(contenido,sx,sy,int(self.rate_var.get()),
                max_x=min(20000,half_away(geo.ancho*sx)),
                max_y=min(20000,half_away(geo.alto*sy)))
            self.queue=deque(moves)
            self.filename_var.set(f'{Path(p).name}: {len(moves)} movimientos (sin pluma)')
            self._sim_gcode_movs=list(moves)
            self.log(f'G-code XY sin M: {len(moves)} movimientos; servo NO se acciona.')
        except Exception as exc:
            self.queue.clear();messagebox.showerror('G-code',str(exc))

    def _jog(self,dx,dy):
        try:
            if self.impresion_braille or self.job_running or self.pending is not None:
                raise ValueError('Espera a que termine el trabajo o la orden pendiente.')
            if self.serial_port is None:
                raise ValueError('Conecta la FPGA antes de mover.')
            n=float(self.config_vars['jog_mm'].get().replace(',','.'))
            if n<=0:raise ValueError('El tamaño de JOG debe ser positivo.')
            sx=float(self.spm_x.get());sy=float(self.spm_y.get())
            x=half_away(n*dx*sx);y=half_away(n*dy*sy)
            if not x and not y:
                raise ValueError('El avance es menor que un micropaso. Aumenta los mm de JOG.')
            if not (-32768<=x<=32767 and -32768<=y<=32767):
                raise ValueError('Avance demasiado grande para una orden.')
            if self.position_known:
                self._validar_destino(self.pos_x+x,self.pos_y+y)
            elif not messagebox.askyesno('Movimiento sin origen',
                    'No hay referencia física: los límites de software NO pueden proteger el recorrido. ¿Continuar?'):
                return
            self.send(0x01 if self.position_known else 0x07,x,y,rate=int(self.velocidad_jog.get()))
        except Exception as exc:messagebox.showerror('JOG',str(exc))

    def _validar_destino(self,x,y):
        geo=self._geometry()
        max_x=min(20000,half_away(float(self.spm_x.get())*geo.ancho))
        max_y=min(20000,half_away(float(self.spm_y.get())*geo.alto))
        if not (0<=x<=max_x and 0<=y<=max_y):
            raise ValueError(f'Fuera de área software: X=0..{max_x}, Y=0..{max_y} micropasos')

    def manual_move(self):
        try:
            x=half_away(float(self.x_var.get().replace(',','.'))*float(self.spm_x.get()))
            y=half_away(float(self.y_var.get().replace(',','.'))*float(self.spm_y.get()))
            if not (-32768<=x<=32767 and -32768<=y<=32767):raise ValueError('Movimiento demasiado grande')
            if self.position_known:self._validar_destino(self.pos_x+x,self.pos_y+y)
            elif not messagebox.askyesno('JOG sin referencia','Sin origen no se pueden comprobar límites. ¿Mover con precaución?'):return
            self.send(0x01 if self.position_known else 0x07,x,y)
        except Exception as e:messagebox.showerror('Movimiento',str(e))

    def _detener_braille_local(self):
        ident=getattr(self,'_anim_braille_id',None)
        if ident is not None:
            try:self.after_cancel(ident)
            except Exception:pass
        self._anim_braille_id=None
        if hasattr(self,'canvas'):self.canvas.delete('anim_braille')

    def _animar_braille_local(self):
        self._detener_braille_local()
        if not self.plan or not self.plan.puntos:
            return messagebox.showinfo('Simulación Braille','Genera o importa puntos Braille primero.')
        if not self.vista_mostrada.get():self.vista_mostrada.set(True);self._toggle_vista_braille()
        plan=self.paginas[self.hoja_vista] if self.paginas else self.plan   # V35: anima la hoja en vista
        self.dibujar(plan)
        geo=self._geometry();c=self.canvas
        w=max(c.winfo_width(),620);h=max(c.winfo_height(),300)
        scl=min((w-45)/geo.ancho,(h-38)/geo.alto)
        puntos=list(plan.puntos)
        def tick(i=0):
            if i>=len(puntos):
                self._anim_braille_id=None
                self.status_braille.set('Animación Braille completada. No se movió la FPGA.')
                return
            p=puntos[i]
            if hasattr(self,'_vista_xy'):            # V35: vista con zoom de la pestaña nueva
                x,y=self._vista_xy(p)
                if hasattr(self,'_vista_seguir'):self._vista_seguir(y)
            else:
                x=18+(geo.ancho-p.x)*scl;y=18+p.y*scl
            c.delete('anim_braille')
            c.create_oval(x-7,y-7,x+7,y+7,outline='#e87524',width=3,tags='anim_braille')
            self.status_braille.set(f'Animación Braille sin FPGA: punto {i+1} de {len(puntos)}')
            self._anim_braille_id=self.after(75,lambda:tick(i+1))
        tick()

    def _toggle_vista_braille(self):
        self._detener_braille_local()
        if self.vista_mostrada.get():
            antes=getattr(self,'_acciones_braille',None)
            if antes is not None:self.visual_braille.pack(fill='both',expand=True,after=antes)
            else:self.visual_braille.pack(fill='both',expand=True)
            if self.paginas:self.after(80,lambda:self._mostrar_hoja(self.hoja_vista))
            elif self.plan is not None:self.after(80,lambda:self.dibujar(self.plan))
        else:
            self.visual_braille.pack_forget()

    def volver_origen(self):
        """Regreso coordinado al cero registrado, no homing físico."""
        if not self.position_known:
            messagebox.showwarning('Origen','No se conoce (0,0). Necesitas una referencia válida; no hay homing.');return
        if not self.serial_port or self.pending or self.job_running or self.impresion_braille:
            messagebox.showwarning('Origen','Conecta y espera a que termine la orden o el trabajo.');return
        if self.pos_x==0 and self.pos_y==0:
            self.state_var.set('Ya estamos en el origen estimado (0,0).');return
        dx,dy=-self.pos_x,-self.pos_y
        if abs(dx)>32767 or abs(dy)>32767:
            messagebox.showerror('Origen','Recorrido demasiado largo para una orden UART.');return
        if not messagebox.askyesno('Regresar al origen',
                'Mover simultáneamente X e Y hacia el cero registrado.\n¿El camino diagonal está libre de obstáculos?'):
            return
        self.send(0x01,dx,dy,rate=int(self.velocidad_jog.get()),tag='regreso_manual')

    def calibracion_tres_puntos(self):
        """Medición por origen más extremos seguros independientes de X/Y."""
        if self.impresion_braille or self.job_running:
            messagebox.showwarning('Calibración','Termina primero el trabajo activo.');return
        dlg=tk.Toplevel(self)
        dlg.title('Calibración 3 puntos · X/Y independientes')
        dlg.geometry('750x545')
        dlg.transient(self)
        estado=tk.StringVar(value='1. Coloca manualmente el cabezal en la esquina superior DERECHA SEGURA y fija el origen.')
        ttk.Label(dlg,text='Tres referencias: (0,0), extremo seguro X+ y extremo seguro Y+.\n'
            'La diagonal NO sirve para calibrar cada eje por separado. Usa JOG en la pestaña Movimiento manual.\n'
            'No toques los topes. No hay sensores ni homing. Mantén el motor habilitado.',
            wraplength=710,justify='left').pack(anchor='w',padx=15,pady=12)
        ttk.Label(dlg,textvariable=estado,wraplength=700,foreground='#8d531e').pack(anchor='w',padx=15,pady=8)
        botones=ttk.Frame(dlg);botones.pack(fill='x',padx=15,pady=8)
        def fijar():
            if not self.serial_port or self.pending or self.job_running:
                messagebox.showerror('Calibración','Conecta y espera fin de movimiento.',parent=dlg);return
            if self.pos_x or self.pos_y or not self.position_known:
                messagebox.showinfo('Origen','Sitúa la herramienta en el origen seguro y pulsa «Fijar origen X=Y=0» en Control.\nDespués vuelve aquí y marca origen.',parent=dlg)
                return
            self.extremo_x_pasos=None;self.extremo_y_pasos=None
            self._origen_cal_registrado=True
            estado.set('Origen registrado. Mueve SOLO X+ hasta el extremo seguro; pulsa «Marcar X+».')
        def marcar_x():
            if not self._origen_cal_registrado or not self.position_known or self.pending or self.pos_x<=0 or self.pos_y!=0:
                messagebox.showerror('Extremo X','Debes estar referenciado, con X>0 e Y=0, sin movimiento pendiente.',parent=dlg);return
            self.extremo_x_pasos=self.pos_x
            estado.set(f'X+ (hacia la izquierda) registrado: {self.pos_x} micropasos. Regresa a (0,0); después recorre SOLO Y+.')
        def marcar_y():
            if not self._origen_cal_registrado or self.extremo_x_pasos is None or not self.position_known or self.pending or self.pos_y<=0 or self.pos_x!=0:
                messagebox.showerror('Extremo Y','Debes estar referenciado, con Y>0 y X=0, sin movimiento pendiente.',parent=dlg);return
            self.extremo_y_pasos=self.pos_y
            estado.set(f'Y+ registrado: {self.pos_y} micropasos. Introduce ambas distancias reales y calcula.')
        for i,(name,cb) in enumerate([('1 · Registrar origen (0,0)',fijar),('2 · Marcar extremo X+',marcar_x),('3 · Marcar extremo Y+',marcar_y)]):
            ttk.Button(botones,text=name,command=cb).grid(row=0,column=i,padx=4,pady=6,sticky='ew')
            botones.grid_columnconfigure(i,weight=1)
        ttk.Button(dlg,text='Regresar a (0,0) con X/Y coordinados',command=self.volver_origen).pack(pady=4)
        datos=ttk.LabelFrame(dlg,text='Mediciones reales tomadas con regla/calibrador')
        datos.pack(fill='x',padx=15,pady=10)
        dx=tk.StringVar(value='');dy=tk.StringVar(value='');reserva=tk.StringVar(value='2')
        for i,(label,var) in enumerate([('Distancia física desde origen a X+ (mm)',dx),
                                       ('Distancia física desde origen a Y+ (mm)',dy),
                                       ('Reserva adicional en extremos positivos (mm)',reserva)]):
            ttk.Label(datos,text=label).grid(row=i,column=0,sticky='w',padx=10,pady=7)
            ttk.Entry(datos,textvariable=var,width=15).grid(row=i,column=1,padx=10)
        ttk.Label(dlg,text='ANTES de aplicar, vuelve al origen (0,0). Debe estar apartado de los topes negativos.\nLa reserva se descuenta SOLO del extremo positivo.\n'
            'Si cambian los micropasos/mm, la posición queda NO REFERENCIADA: vuelve a fijar origen inferior DERECHO.',
            wraplength=710,foreground='#884c28').pack(anchor='w',padx=15,pady=8)
        def calcular():
            try:
                if self.extremo_x_pasos is None or self.extremo_y_pasos is None:
                    raise ValueError('Registra los dos extremos antes de calcular.')
                if not self.position_known or self.pending or self.pos_x!=0 or self.pos_y!=0:
                    raise ValueError('Regresa a (0,0) y espera a que termine antes de guardar. Evita perder la referencia estando lejos del origen.')
                mx=float(dx.get().replace(',','.'));my=float(dy.get().replace(',','.'))
                margen=float(reserva.get().replace(',','.'))
                if not all(math.isfinite(v) for v in (mx,my,margen)) or min(mx,my)<=0 or margen<0 or margen>=min(mx,my):
                    raise ValueError('Distancias y reserva inválidas.')
                kx=self.extremo_x_pasos/mx;ky=self.extremo_y_pasos/my
                ux=mx-margen;uy=my-margen
                if max(ux*kx,uy*ky)>20000:
                    raise ValueError('El área calculada supera los 20 000 micropasos del VHDL.')
                resumen=(f'X: {self.extremo_x_pasos} / {mx:.3f} = {kx:.6f} micropasos/mm\n'
                         f'Y: {self.extremo_y_pasos} / {my:.3f} = {ky:.6f} micropasos/mm\n'
                         f'Área útil desde origen: {ux:.2f} × {uy:.2f} mm\n'
                         '¿Aplicar y guardar? El origen quedará NO REFERENCIADO.')
                if not messagebox.askyesno('Calibración calculada',resumen,parent=dlg):return
                self.spm_x.set(f'{kx:.6f}');self.spm_y.set(f'{ky:.6f}')
                self.config_vars['ancho'].set(f'{ux:.3f}');self.config_vars['alto'].set(f'{uy:.3f}')
                self.guardar_config()
                self.position_known=False
                self.pos_var.set('Posición: NO REFERENCIADA (calibración actualizada)')
                self.extremo_x_pasos=None;self.extremo_y_pasos=None
                self.log('Calibración de 3 puntos guardada: vuelve físicamente al origen y fija cero.')
                dlg.destroy()
            except Exception as e:messagebox.showerror('Calibración',str(e),parent=dlg)
        ttk.Button(dlg,text='Calcular pasos/mm y guardar área útil',command=calcular).pack(pady=10)
        ttk.Button(dlg,text='Cerrar',command=dlg.destroy).pack(pady=4)

    # ---------- Herramienta dibujo: completamente separada de Braille ----------
    def _tab_dibujo(self):
        from dibujo_v12 import TrazoDibujo
        self.tab_dibujo=ttk.Frame(self.tabs,padding=10)
        self.tabs.add(self.tab_dibujo,text='Dibujo en relieve: imagen / G-code')
        self._dibujo_trazos=[]
        self._dibujar_after=None
        self._dib_anim_idx=0
        self._dib_anim_puntos=[]
        self._dib_archivo=tk.StringVar(value='Ninguna imagen o G-code cargado')
        self._dib_estado=tk.StringVar(value='Vista previa sin FPGA. Selecciona una imagen o abre un G-code de trazos.')
        self.status_braille.trace_add('write',self._espejo_estado_relieve)
        self._confirmacion_dibujo=tk.StringVar(value='Punzón: sin confirmar')
        self._dib_mostrar=tk.BooleanVar(value=True)
        self._dib_mostrar_estadisticas=tk.BooleanVar(value=False)
        self._dib_redraw_id=None
        # El editor geometrico solo aplica al dibujo; nunca a Braille.
        self._dib_pos_x=tk.StringVar(value='0')
        self._dib_pos_y=tk.StringVar(value='0')
        self._dib_ancho=tk.StringVar(value='0')
        self._dib_alto=tk.StringVar(value='0')
        self._dib_bloqueo=tk.BooleanVar(value=True)
        self._dib_interaccion=None
        self._dib_applied_wh=None
        self._dib_vel=self.config_vars['dib_velocidad']
        marco=ttk.Frame(self.tab_dibujo);marco.pack(fill='both',expand=True)
        panel=ttk.Frame(marco,width=390);panel.pack(side='left',fill='y',padx=(0,10))
        vista=ttk.Frame(marco);vista.pack(side='left',fill='both',expand=True)
        entrada=ttk.LabelFrame(panel,text='1. Imagen o G-code para el relieve');entrada.pack(fill='x',pady=4)
        ttk.Button(entrada,text='Abrir imagen PNG/JPG/BMP',command=self._abrir_imagen_dibujo).pack(fill='x',padx=7,pady=4)
        ttk.Button(entrada,text='Abrir G-code de trazos (M3/M5)',command=self._abrir_gcode_dibujo).pack(fill='x',padx=7,pady=4)
        ttk.Label(entrada,textvariable=self._dib_archivo,wraplength=350).pack(anchor='w',padx=8,pady=4)
        estilos=ttk.LabelFrame(panel,text='2. Vectorización / optimización');estilos.pack(fill='x',pady=4)
        opciones=[('dib_modo','Modo artístico',['contorno limpio','línea central','mixto','hatch','mixto + relleno']),
            ('dib_detalle','Detalle',['bajo','medio','alto']),
            ('dib_orden','Optimizador',['V7.3 avanzado seguro (vpype + 2-opt)','Recorrido corto','Lectura izquierda a derecha','Original'])]
        for i,(clave,etiqueta,values) in enumerate(opciones):
            ttk.Label(estilos,text=etiqueta).grid(row=i,column=0,sticky='w',padx=6,pady=5)
            ttk.Combobox(estilos,textvariable=self.config_vars[clave],values=values,state='readonly',width=33).grid(row=i,column=1,padx=4,pady=5)
        for i,(clave,etiqueta) in enumerate([('dib_simplificacion','Simplificación (mm)'),('dib_margen','Margen dibujo (mm)'),('dib_hatch','Rayado (mm)'),('dib_umbral','Umbral oscuro')],start=3):
            ttk.Label(estilos,text=etiqueta).grid(row=i,column=0,sticky='w',padx=6,pady=3)
            ttk.Entry(estilos,textvariable=self.config_vars[clave],width=12).grid(row=i,column=1,sticky='w',padx=5,pady=3)
        self._dib_btn_procesar=ttk.Button(estilos,text='Procesar imagen / Generar trayectorias',command=self._procesar_imagen_dibujo)
        self._dib_btn_procesar.grid(row=8,column=0,columnspan=2,sticky='ew',padx=7,pady=8)
        self._dib_progreso=ttk.Progressbar(estilos,mode='indeterminate',length=240)
        self._dib_progreso.grid(row=10,column=0,columnspan=2,sticky='ew',padx=7,pady=(0,4))
        self._dib_progreso.grid_remove()
        self._dib_procesando=False
        ttk.Button(estilos,text='Exportar G-code relieve (M300)',command=self._guardar_gcode_dibujo).grid(row=9,column=0,columnspan=2,sticky='ew',padx=7,pady=3)
        editar=ttk.LabelFrame(vista,text='Ubicar y dimensionar el dibujo (mm)')
        editar.pack(fill='x',pady=4)
        for fila,(etiqueta,var) in enumerate([
            ('X desde derecha',self._dib_pos_x),('Y inferior',self._dib_pos_y),
            ('Ancho',self._dib_ancho),('Alto',self._dib_alto)]):
            ttk.Label(editar,text=etiqueta).grid(row=fila//2,column=(fila%2)*2,sticky='w',padx=4,pady=3)
            ttk.Entry(editar,textvariable=var,width=9).grid(row=fila//2,column=(fila%2)*2+1,sticky='w',padx=4,pady=3)
        ttk.Checkbutton(editar,text='Mantener proporciones',variable=self._dib_bloqueo).grid(row=2,column=0,columnspan=4,sticky='w',padx=4)
        ttk.Button(editar,text='Aplicar posición / tamaño',command=self._dib_aplicar_editor).grid(row=3,column=0,columnspan=2,sticky='ew',padx=5,pady=3)
        ttk.Button(editar,text='Restaurar',command=self._dib_reiniciar_editor).grid(row=3,column=2,columnspan=2,sticky='ew',padx=5,pady=3)
        ttk.Label(editar,text='Arrastra para mover · esquina naranja inferior izquierda para escalar · X+ izquierda',
                  foreground='#46637a').grid(row=4,column=0,columnspan=4,sticky='w',padx=5,pady=2)
        # V32: el plumón y el servo se sustituyen por el punzón Braille.
        z=ttk.LabelFrame(panel,text='3. Relieve · punzón Braille');z.pack(fill='x',pady=4)
        ttk.Label(z,text='Paso entre puntos (mm)').grid(row=0,column=0,sticky='w',padx=5,pady=4)
        ttk.Entry(z,textvariable=self.config_vars['dib_paso_relieve'],width=10).grid(row=0,column=1,sticky='w',padx=5)
        ttk.Button(z,text='Actualizar puntos',command=self._dib_solicitar_redibujado).grid(row=0,column=2,padx=5,pady=4)
        self._dib_relieve_info=tk.StringVar(value='Sin dibujo: 0 puntos.')
        ttk.Label(z,textvariable=self._dib_relieve_info,wraplength=340,foreground='#186387').grid(row=1,column=0,columnspan=3,sticky='w',padx=5,pady=3)
        ttk.Label(z,text='Usa la misma duración de pulso y espera del punzón que Braille (Calibración). '
                  '2–3 mm se siente como línea continua; menos de 2 mm puede romper el papel.',
                  wraplength=340,foreground='#805b16').grid(row=2,column=0,columnspan=3,sticky='w',padx=5,pady=3)
        ttk.Button(z,text='Guardar calibración',command=self.guardar_config).grid(row=3,column=0,columnspan=3,padx=5,pady=5,sticky='ew')
        # V35.3: el relieve se coloca en la HOJA (como Braille), con márgenes propios.
        hz=ttk.LabelFrame(panel,text='Hoja para el relieve');hz.pack(fill='x',pady=4)
        ttk.Label(hz,text='Formato').grid(row=0,column=0,sticky='w',padx=5,pady=3)
        ttk.Combobox(hz,textvariable=self.formato_hoja,values=list(FORMATOS_PAPEL),state='readonly',width=26).grid(row=0,column=1,columnspan=2,sticky='w',padx=5)
        ttk.Button(hz,text='Aplicar',command=lambda:(self.aplicar_formato_hoja(),self._dib_solicitar_redibujado())).grid(row=0,column=3,padx=5)
        for fila,(a,b,texto) in enumerate((('hoja_ancho','hoja_alto','Hoja ancho × alto (mm)'),
                                           ('dib_margen_x','dib_margen_y','Margen X / Y (mm)')),start=1):
            ttk.Label(hz,text=texto).grid(row=fila,column=0,sticky='w',padx=5,pady=3)
            ttk.Entry(hz,textvariable=self.config_vars[a],width=8).grid(row=fila,column=1,sticky='w',padx=5)
            ttk.Entry(hz,textvariable=self.config_vars[b],width=8).grid(row=fila,column=2,sticky='w',padx=5)
        ubic=ttk.Frame(hz);ubic.grid(row=3,column=0,columnspan=4,sticky='ew',padx=3,pady=3)
        ttk.Button(ubic,text='Ajustar a la hoja',command=lambda:self._relieve_ubicar(True)).pack(side='left',fill='x',expand=True,padx=2)
        ttk.Button(ubic,text='Centrar en la hoja',command=lambda:self._relieve_ubicar(False)).pack(side='left',fill='x',expand=True,padx=2)
        ttk.Checkbutton(hz,text='Espejo para punzonar por el reverso (el mismo ajuste que Braille)',
                        variable=self.config_vars['invertir_x']).grid(row=4,column=0,columnspan=4,sticky='w',padx=5,pady=3)
        ttk.Label(hz,text='Arrastra el dibujo para moverlo y usa la esquina naranja para escalarlo. Trazo celeste = '
                  'como se leerá; puntos azules = perforaciones físicas. Con espejo la salida se voltea, igual que Braille.',
                  wraplength=340,foreground='#326b59').grid(row=5,column=0,columnspan=4,sticky='w',padx=5,pady=3)
        for clave in ('dib_paso_relieve','invertir_x','hoja_ancho','hoja_alto','dib_margen_x','dib_margen_y'):
            self.config_vars[clave].trace_add('write',lambda *_:self._dib_solicitar_redibujado())
        ttk.Button(panel,text='Confirmar punzón instalado (sin disparar)',
                   command=self._confirmar_punzon_relieve).pack(fill='x',padx=7,pady=4)
        ttk.Label(panel,textvariable=self._confirmacion_dibujo).pack(anchor='w',padx=7)
        accion=ttk.LabelFrame(panel,text='4. Ejecutar dibujo en relieve');accion.pack(fill='x',pady=4)
        linea=ttk.Frame(accion);linea.pack(fill='x',padx=6,pady=5)
        ttk.Label(linea,text='Velocidad (0–7)').pack(side='left')
        ttk.Combobox(linea,textvariable=self._dib_vel,values=[str(i) for i in range(8)],state='readonly',width=6).pack(side='left',padx=7)
        ttk.Label(accion,text='Al finalizar correctamente regresa automáticamente a (0,0). El espejo Braille también voltea el dibujo.',
                  wraplength=350,foreground='#326b59').pack(anchor='w',padx=6)
        ttk.Button(accion,text='Iniciar dibujo en relieve (FPGA + punzón)',command=self._iniciar_relieve).pack(fill='x',padx=7,pady=5)
        ttk.Button(accion,text='Cancelar / STOP',command=self.cancelar_braille).pack(fill='x',padx=7,pady=5)
        ttk.Label(accion,text='No usa servo. Origen arriba a la derecha y Y+ hacia abajo, igual que Braille.',wraplength=350,foreground='#9b451c').pack(padx=6,pady=4)
        # Barra compacta para aprovechar el espacio de visualización.
        cab=ttk.Frame(vista);cab.pack(fill='x',pady=(2,1))
        ttk.Checkbutton(cab,text='Vista',variable=self._dib_mostrar,command=self._toggle_dibujo_vista).pack(side='left',padx=(0,6))
        ttk.Button(cab,text='Animar sin FPGA',command=self._animar_dibujo).pack(side='left',padx=2)
        ttk.Button(cab,text='Detener',command=self._detener_animacion_dibujo).pack(side='left',padx=2)
        ttk.Button(cab,text='Ver original',command=lambda:self._dib_cambiar_vista('original')).pack(side='left',padx=(12,2))
        ttk.Button(cab,text='Ver resultado / G-code',command=lambda:self._dib_cambiar_vista('resultado')).pack(side='left',padx=2)
        ttk.Checkbutton(cab,text='Estadísticas',variable=self._dib_mostrar_estadisticas,
                        command=self._dib_toggle_estadisticas).pack(side='right',padx=4)
        ttk.Label(vista,textvariable=self._dib_estado,wraplength=900).pack(anchor='w',pady=(0,2))
        self._dib_estad_frame=ttk.LabelFrame(vista,text='Estadísticas del optimizador · original vs. salida')
        self._dib_reporte=tk.StringVar(value='Procesa una imagen para comparar el recorrido original con la ruta optimizada.')
        ttk.Label(self._dib_estad_frame,textvariable=self._dib_reporte,justify='left',
                  font=('Consolas',9),wraplength=900).pack(anchor='w',padx=6,pady=4)
        # Oculto inicialmente; se puede expandir sin alterar las trayectorias ni el G-code.

        self._dib_canvas=tk.Canvas(vista,bg='#fcfcfc',height=520,highlightthickness=1,highlightbackground='#aaa')
        self._dib_canvas.pack(fill='both',expand=True)
        self._dib_canvas.bind('<Configure>',lambda e:self._dib_solicitar_redibujado())
        # El tamaño del marco sigue los límites X/Y guardados en calibración.
        for clave in ('ancho','alto'):
            self.config_vars[clave].trace_add('write',lambda *_:self._dib_solicitar_redibujado())
        self._dib_canvas.bind('<ButtonPress-1>',self._dib_press)
        self._dib_canvas.bind('<B1-Motion>',self._dib_drag)
        self._dib_canvas.bind('<ButtonRelease-1>',self._dib_release)

    def _abrir_imagen_dibujo(self):
        if self.impresion_braille or self.dibujo_activo or getattr(self,'_dib_procesando',False):return
        ruta=filedialog.askopenfilename(filetypes=[('Imagen','*.png *.jpg *.jpeg *.bmp'),('Todos','*.*')])
        if ruta:self._dib_imagen=ruta;self._dib_archivo.set(Path(ruta).name);self._dib_estado.set('Imagen cargada. Pulsa Procesar imagen.')

    def _procesar_imagen_dibujo(self):
        """Procesamiento pesado fuera del hilo de Tk; GUI/FPGA solo en hilo principal."""
        if self.impresion_braille or self.dibujo_activo or getattr(self,'_dib_procesando',False):return
        if not getattr(self,'_dib_imagen',None):return messagebox.showinfo('Imagen','Selecciona una imagen primero.')
        try:
            geo=self._geometry()
            from dibujo_v12 import TrazoDibujo, validar_trazos
            parametros=dict(
                ruta=self._dib_imagen, ancho_mm=geo.ancho, alto_mm=geo.alto,
                detalle=self.config_vars['dib_detalle'].get(), minimo_puntos=4,
                simplificacion_mm=float(self.config_vars['dib_simplificacion'].get()),
                margen_mm=float(self.config_vars['dib_margen'].get()),
                modo=self.config_vars['dib_modo'].get(),
                separacion_sombreado_mm=float(self.config_vars['dib_hatch'].get()),
                umbral_sombreado=int(self.config_vars['dib_umbral'].get()),
                separacion_relleno_mm=float(self.config_vars['dib_pasos_relleno'].get()),
                umbral_relleno=int(self.config_vars['dib_umbral'].get()),
                orden_trazos=self.config_vars['dib_orden'].get(),
                patron_relleno='Barrido bidireccional',
                max_trazos=8000,max_puntos=160000)
            spmx=float(self.spm_x.get());spmy=float(self.spm_y.get())
        except Exception as exc:
            return messagebox.showerror('Vectorización',str(exc))
        self._dib_procesando=True
        self._dib_btn_procesar.configure(state='disabled')
        self._dib_progreso.grid();self._dib_progreso.start(12)
        self._dib_estado.set('Procesando imagen y optimizando trayectorias… La ventana sigue disponible.')
        def trabajo():
            try:
                from trayectorias import extraer_imagen
                diagnostico={}
                trazos=extraer_imagen(**parametros,diagnostico=diagnostico)
                trazos=[TrazoDibujo(list(t.puntos)) for t in trazos]
                validar_trazos(trazos,geo.ancho,geo.alto,spmx,spmy)
                originales=[TrazoDibujo(list(t.puntos)) for t in diagnostico.get('trazos_base',[])]
                self.after(0,lambda t=trazos,o=originales:self._dib_fin_procesamiento(t,o,None))
            except Exception as exc:
                mensaje=str(exc)
                self.after(0,lambda m=mensaje:self._dib_fin_procesamiento(None,None,m))
        threading.Thread(target=trabajo,daemon=True,name='VectorizacionV20').start()

    def _dib_fin_procesamiento(self,trazos,originales,error):
        self._dib_procesando=False
        self._dib_btn_procesar.configure(state='normal')
        self._dib_progreso.stop();self._dib_progreso.grid_remove()
        if error:
            self._dib_estado.set('No se pudieron generar trayectorias: '+error)
            return messagebox.showerror('Vectorización',error)
        # Evitamos sustituir las rutas si comenzó otro trabajo durante el cálculo.
        if self.impresion_braille or self.dibujo_activo:
            self._dib_estado.set('Procesamiento finalizado; no se aplicó por existir una impresión activa.')
            return
        # El vectorizador entrega X de imagen creciente hacia la derecha.
        # La máquina utiliza X+ hacia la IZQUIERDA desde el origen derecho.
        # Reflejar las coordenadas de la imagen una sola vez al importarla
        # evita que la vista previa parezca invertida con «Espejo» desactivado.
        from dibujo_v12 import TrazoDibujo
        anchura=self._geometry().ancho
        def imagen_a_x_maquina(lista):
            return [TrazoDibujo([(anchura-x,y) for x,y in t.puntos]) for t in lista]
        self._dibujo_trazos=[]
        self._dib_base=imagen_a_x_maquina(trazos)
        self._dib_original_base=imagen_a_x_maquina(originales)
        self._dib_vista='resultado'
        self._dib_inicializar_editor()
        # La imagen importada se ajusta a la hoja con márgenes de seguridad.
        self._relieve_ubicar(True)
        self._dib_actualizar_estadisticas()
        self._dib_estado.set(f'{len(trazos)} trazos; {sum(len(t.puntos) for t in trazos)} vértices; listo para simular.')
        self._redibujar_dibujo()

    def _abrir_gcode_dibujo(self):
        if getattr(self,'_dib_procesando',False):return messagebox.showinfo('Dibujo','Espera a que termine la vectorización.')
        p=filedialog.askopenfilename(filetypes=[('G-code','*.gcode *.nc *.tap *.txt'),('Todos','*.*')])
        if p:self._cargar_gcode_dibujo(p)

    def _cargar_gcode_dibujo(self,p):
        from dibujo_v12 import importar_dibujo,validar_trazos
        if self.impresion_braille or self.dibujo_activo:raise ValueError('Otro trabajo en curso')
        try:
            trazos=importar_dibujo(Path(p).read_text(encoding='utf-8-sig'))
            geo=self._geometry()
            validar_trazos(trazos,geo.ancho,geo.alto,float(self.spm_x.get()),float(self.spm_y.get()))
            self._dib_base=[type(trazos[0])(list(t.puntos)) for t in trazos] if trazos else []
            self._dib_original_base=[]
            self._dib_vista='resultado'
            self._dib_archivo.set(Path(p).name)
            self._dib_inicializar_editor()
            self._dib_actualizar_estadisticas()
            self._dib_estado.set(f'Importados {len(trazos)} trazos de dibujo. M3/M5 convertidos a servo.')
            self._redibujar_dibujo()
        except Exception as exc:messagebox.showerror('G-code dibujo',str(exc))

    def _guardar_gcode_dibujo(self):
        """V32: exporta el relieve como G-code Braille (G0 + M300 por punto).
        Se puede volver a abrir desde la pestaña Braille con «Abrir G-code Braille»."""
        if not self._dibujo_trazos:return messagebox.showinfo('G-code','No hay dibujo listo')
        try:
            puntos=self._relieve_puntos_fisicos()
            plan=Plan([],[Punto(x,y,0,i,0) for i,(x,y) in enumerate(puntos)],'Dibujo en relieve',1,len(puntos))
            texto=exportar_gcode(plan,int(self.config_vars['duracion_punzon'].get()))
        except Exception as exc:
            return messagebox.showerror('G-code relieve',str(exc))
        p=filedialog.asksaveasfilename(defaultextension='.gcode',filetypes=[('G-code','*.gcode')])
        if p:
            Path(p).write_text(texto,encoding='utf-8')
            self._dib_estado.set(f'G-code de relieve exportado: {len(puntos)} puntos M300.')

    # ---------------------------------------------------------- V32 relieve
    def _relieve_paso(self):
        paso=float(self.config_vars['dib_paso_relieve'].get().replace(',','.'))
        if not (0.5<=paso<=20):raise ValueError('Paso entre puntos de relieve: usa 0.5–20 mm.')
        return paso

    def _relieve_puntos_hoja(self):
        """V35.4: puntos en coordenadas de LECTURA de la hoja (u→derecha, v↓ desde arriba, mm),
        tomados de donde el usuario colocó el dibujo en el editor (la hoja está arriba a la derecha)."""
        if not self._dibujo_trazos:return []
        geo=self._geometry()
        clave=(id(self._dibujo_trazos),len(self._dibujo_trazos),self._relieve_paso(),geo.alto,geo.hoja_ancho)
        cache=getattr(self,'_relieve_cache',None)
        if cache and cache[0]==clave:return cache[1]
        # editor: x desde la derecha, y desde abajo del área -> u = hoja_ancho - x, v = alto - y
        trazos=[[(geo.hoja_ancho-x,geo.alto-y) for x,y in t.puntos] for t in self._dibujo_trazos if t.puntos]
        puntos=puntos_relieve(trazos,self._relieve_paso())
        self._relieve_cache=(clave,puntos)
        return puntos

    def _relieve_util(self):
        geo=self._geometry()
        mx=float(self.config_vars['dib_margen_x'].get().replace(',','.'))
        my=float(self.config_vars['dib_margen_y'].get().replace(',','.'))
        if mx<0 or my<0 or geo.hoja_ancho-2*mx<=1 or geo.hoja_alto-2*my<=1:
            raise ValueError('Los márgenes del relieve no dejan espacio en la hoja.')
        return geo,mx,my

    def _relieve_ubicar(self,escalar):
        """Coloca el dibujo en el área útil de la hoja (una sola vez; luego se puede arrastrar)."""
        if not getattr(self,'_dib_base',None):
            return self._dib_estado.set('Primero procesa una imagen o abre un G-code de trazos.')
        try:
            geo,mx,my=self._relieve_util()
            w=float(self._dib_ancho.get().replace(',','.'));h=float(self._dib_alto.get().replace(',','.'))
            util_w=geo.hoja_ancho-2*mx;util_h=geo.hoja_alto-2*my
            if escalar:
                k=min(util_w/w,util_h/h);w*=k;h*=k
            elif w>util_w+1e-6 or h>util_h+1e-6:
                raise ValueError('El dibujo supera el área imprimible. Usa «Ajustar a la hoja» para reducirlo.')
            # editor: x desde la derecha del área (= de la hoja), y desde abajo del área
            x=mx+(util_w-w)/2
            y=(geo.alto-geo.hoja_alto)+my+(util_h-h)/2
            self._dib_pos_x.set(f'{x:.4f}');self._dib_pos_y.set(f'{y:.4f}')
            self._dib_ancho.set(f'{w:.4f}');self._dib_alto.set(f'{h:.4f}')
            self._dib_applied_wh=(w,h)
            self._dib_aplicar_editor()
        except Exception as exc:
            messagebox.showerror('Ubicar en la hoja',str(exc))

    def _relieve_fuera_de_hoja(self):
        """Rechaza puntos fuera del rectángulo IMPRIMIBLE, incluidos los márgenes.

        Las coordenadas de lectura (u,v) son independientes del espejo físico.
        """
        geo,mx,my=self._relieve_util()
        eps=1e-5
        return [p for p in self._relieve_puntos_hoja()
                if not (mx-eps<=p[0]<=geo.hoja_ancho-mx+eps
                        and my-eps<=p[1]<=geo.hoja_alto-my+eps)]

    def _relieve_puntos_fisicos(self):
        """Coordenadas físicas idénticas a braille_motor:
        sin espejo se lee normal (X+ izquierda desde el origen derecho);
        con espejo se invierte solo la coordenada horizontal."""
        geo=self._geometry()
        res=[]
        for u,v in self._relieve_puntos_hoja():
            x=geo.hoja_ancho-u if geo.invertir_x!=geo.origen_derecho else u
            y=v if geo.origen_superior else geo.hoja_alto-v
            res.append((round(x,4),round(y,4)))
        return res

    def _relieve_puntos_dibujo(self):
        """Para la vista del editor (X desde la derecha, Y desde abajo del área)."""
        geo=self._geometry()
        return [(x,round(geo.alto-y,4)) for x,y in self._relieve_puntos_fisicos()]

    def _estimar_relieve_s(self,puntos):
        try:
            pulso=int(self.config_vars['duracion_punzon'].get());espera=int(self.config_vars['recuperacion_punzon'].get())
            vel=RATES[int(self._dib_vel.get())]/max(0.001,float(self.spm_x.get()))
        except (ValueError,IndexError):
            return None
        viaje=sum(math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip([(0.,0.)]+puntos,puntos+[(0.,0.)]))
        return len(puntos)*(pulso+espera)/1000+viaje/vel

    def _dib_actualizar_info_relieve(self,puntos):
        if not hasattr(self,'_dib_relieve_info'):return
        if not puntos:
            return self._dib_relieve_info.set('Sin dibujo: 0 puntos.')
        try:
            fuera=len(self._relieve_fuera_de_hoja())
            geo,mx,my=self._relieve_util()
            en_margen=sum(1 for u,v in self._relieve_puntos_hoja()
                          if not (mx<=u<=geo.hoja_ancho-mx and my<=v<=geo.hoja_alto-my))
        except Exception:
            fuera=en_margen=0
        if fuera:
            return self._dib_relieve_info.set(f'⚠ {fuera} puntos fuera del área imprimible (márgenes incluidos). Usa «Ajustar a la hoja».')
        t=self._estimar_relieve_s(puntos)
        tiempo=f' · ≈ {t/60:.0f} min' if t and t>=90 else (f' · ≈ {t:.0f} s' if t else '')
        extra=f' · {en_margen} en el margen' if en_margen else ''
        self._dib_relieve_info.set(f'{len(puntos)} puntos en relieve{tiempo}{extra}')

    def _espejo_estado_relieve(self,*_):
        if getattr(self,'_trabajo_relieve',False) and hasattr(self,'_dib_estado'):
            self._dib_estado.set(self.status_braille.get())

    def _vel_trabajo(self):
        return int((self._dib_vel if self._trabajo_relieve else self.velocidad_braille).get())

    def _confirmar_punzon_relieve(self):
        self.confirmar_herramienta_braille()
        if self.herramienta_confirmada=='braille':
            self._confirmacion_dibujo.set('Punzón confirmado (el mismo de Braille)')

    def _iniciar_relieve(self, desde_boton=False):
        if getattr(self,'_dib_procesando',False):
            return messagebox.showinfo('Relieve','Espera a que termine el procesamiento de la imagen.')
        if self.impresion_braille or self.dibujo_activo or self.job_running or self.pending:
            return messagebox.showerror('Relieve','Hay una operación en curso.')
        if self._esperando_hoja:
            return messagebox.showerror('Relieve','Hay un documento Braille a medio imprimir. Termínalo o cancélalo antes del dibujo.')
        if not self._dibujo_trazos:
            return self._dib_estado.set('Procesa una imagen o abre un G-code de trazos primero.')
        if self.herramienta_confirmada!='braille':
            return self._dib_estado.set('Confirma una vez que el punzón está instalado (botón «Confirmar punzón instalado»).')
        if not self.serial_port or not self.position_known or not self.motores_habilitados:
            return messagebox.showerror('Relieve','Conecta, habilita X/Y y fija físicamente el origen antes de imprimir.')
        if self.pos_x or self.pos_y:
            return messagebox.showerror('Relieve','Regresa al origen físico (0,0) antes de imprimir.')
        if not self._direccion_y_comprobada:
            if not messagebox.askyesno('Confirmación de origen y motor Y',
                    'El relieve usa la misma convención que Braille: (0,0) ARRIBA a la DERECHA y Y+ hacia ABAJO.\n\n'
                    '¿Comprobaste con JOG de 1 mm, sin papel ni punzón, que Y+ BAJA y X+ va a la izquierda?'):
                return
            self._direccion_y_comprobada=True
        try:
            sx=float(self.spm_x.get());sy=float(self.spm_y.get())
            if self._relieve_fuera_de_hoja():
                raise ValueError('Hay puntos fuera del área imprimible (marco punteado interior). Pulsa «Ajustar a la hoja» y verifica la vista previa.')
            trabajo=[];vistos=set()
            for x,y in self._relieve_puntos_fisicos():
                q=(half_away(x*sx),half_away(y*sy))
                if q in vistos:continue
                vistos.add(q);trabajo.append(q)
            if not trabajo:raise ValueError('El dibujo no genera puntos de relieve.')
            for x,y in trabajo:self._validar_destino(x,y)
            self._duraciones_punzon()
            self._cancelar_esperas_braille()
            self._trabajo_relieve=True
            self.trabajo_braille=trabajo
            self.impresion_braille=True;self.paso_braille=0
            self._braille_regresando=False
            self.status_braille.set(f'Iniciando dibujo en relieve: {len(trabajo)} puntos (solo X/Y + punzón)...')
            self._braille_next()
        except Exception as exc:
            self._trabajo_relieve=False
            messagebox.showerror('Dibujo en relieve',str(exc))

    def _dib_bbox(self,trazos):
        pts=[pt for t in trazos for pt in t.puntos]
        if not pts:return (0.,0.,0.,0.)
        return min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts)

    def _dib_inicializar_editor(self):
        if not self._dib_base:return
        x,y,x2,y2=self._dib_bbox(self._dib_base)
        self._dib_base_bbox=(x,y,x2,y2)
        self._dib_applied_wh=None
        self._dib_pos_x.set(f'{x:.3f}');self._dib_pos_y.set(f'{y:.3f}')
        self._dib_ancho.set(f'{x2-x:.3f}');self._dib_alto.set(f'{y2-y:.3f}')
        self._dib_aplicar_editor()

    def _dib_reiniciar_editor(self):
        if not self._dib_base:return
        x,y,x2,y2=self._dib_base_bbox
        self._dib_pos_x.set(f'{x:.3f}');self._dib_pos_y.set(f'{y:.3f}')
        self._dib_ancho.set(f'{x2-x:.3f}');self._dib_alto.set(f'{y2-y:.3f}')
        self._dib_aplicar_editor()

    def _dib_aplicar_editor(self,mostrar_error=True,actualizar_metricas=True):
        if not self._dib_base:return False
        if self.dibujo_activo or self.impresion_braille or self.job_running or self.pending:
            if mostrar_error:messagebox.showwarning('Editor','Espera a que termine el trabajo activo.')
            return False
        try:
            from dibujo_v12 import TrazoDibujo,validar_trazos
            x=float(self._dib_pos_x.get().replace(',','.'))
            y=float(self._dib_pos_y.get().replace(',','.'))
            w=float(self._dib_ancho.get().replace(',','.'))
            h=float(self._dib_alto.get().replace(',','.'))
            if not all(math.isfinite(v) for v in (x,y,w,h)) or w<=0 or h<=0:
                raise ValueError('X/Y deben ser números; ancho y alto deben ser positivos.')
            bx,by,bx2,by2=self._dib_base_bbox
            bw=bx2-bx;bh=by2-by
            if self._dib_bloqueo.get() and self._dib_applied_wh and bw>0 and bh>0:
                viejo_w,viejo_h=self._dib_applied_wh
                cambio_w=abs(w-viejo_w)>0.0005
                cambio_h=abs(h-viejo_h)>0.0005
                if cambio_h and not cambio_w:w=h*bw/bh
                elif cambio_w:h=w*bh/bw
                elif cambio_w and cambio_h:h=w*bh/bw
                self._dib_ancho.set(f'{w:.4f}')
                self._dib_alto.set(f'{h:.4f}')
            if bw<=0 or bh<=0:raise ValueError('El dibujo tiene ancho o alto nulo.')
            def transformar(trazos):
                return [TrazoDibujo([(x+(px-bx)*w/bw,y+(py-by)*h/bh) for px,py in t.puntos]) for t in trazos]
            nuevos=transformar(self._dib_base)
            geo=self._geometry()
            validar_trazos(nuevos,geo.ancho,geo.alto,float(self.spm_x.get()),float(self.spm_y.get()))
            self._dibujo_trazos=nuevos
            self._dib_applied_wh=(w,h)
            self._dib_original=transformar(self._dib_original_base)
            if actualizar_metricas:
                self._detener_animacion_dibujo()
                self._dib_actualizar_estadisticas()
            self._dib_solicitar_redibujado()
            if actualizar_metricas:self._dib_estado.set(f'Dibujo ubicado en X={x:.2f}, Y={y:.2f} mm; tamaño {w:.2f} × {h:.2f} mm. El G-code usará esta geometría.')
            return True
        except Exception as e:
            if mostrar_error:messagebox.showerror('Ubicar dibujo',str(e))
            return False

    def _dib_espejo_efectivo(self):
        """El editor refleja puntos solo si la transformación física invierte X.

        Se usa la misma condición que _relieve_puntos_fisicos, no simplemente
        el valor del checkbox: así caja, tirador, clic y puntos coinciden.
        """
        geo=self._geometry()
        return geo.invertir_x == geo.origen_derecho

    def _dib_bbox_visible(self):
        """Caja REAL de los puntos finales de punzonado, en coordenadas del canvas.

        Nunca agrandamos esta caja por comodidad del ratón: únicamente el
        tirador tiene una zona de clic independiente de 14 px.
        """
        puntos=self._relieve_puntos_dibujo()
        if not puntos:return None
        xmin=min(p[0] for p in puntos);xmax=max(p[0] for p in puntos)
        ymin=min(p[1] for p in puntos);ymax=max(p[1] for p in puntos)
        ox,oy,ss=self._dib_transform
        geo=self._geometry()
        return (ox+(geo.ancho-xmax)*ss,oy-ymax*ss,
                ox+(geo.ancho-xmin)*ss,oy-ymin*ss)

    def _dib_pintar_marco(self,canvas,bbox):
        if not bbox:return
        izq,arr,der,aba=bbox
        # La esquina de escalado es la del extremo x+w del editor; el
        # reflejo físico cambia qué lado se ve en la pantalla.
        hx=der if self._dib_espejo_efectivo() else izq
        hx+=14 if self._dib_espejo_efectivo() else -14
        hy=aba+14
        canvas.create_rectangle(izq,arr,der,aba,
                outline='#d78522',dash=(5,3),width=2,tags='marco_rect')
        canvas.create_rectangle(hx-6,hy-6,hx+6,hy+6,
                fill='#d78522',outline='#8b4a0a',tags='marco_handle')

    def _dib_press(self,event):
        if (not self._dibujo_trazos or self._dib_vista=='original'
                or self.dibujo_activo or self.pending or self.impresion_braille):return
        try:
            bbox=self._dib_bbox_visible()
            if bbox is None:return
            izq,arr,der,aba=bbox
            espejo=self._dib_espejo_efectivo()
            hx=(der+14) if espejo else (izq-14)
            hy=aba+14
            # Si la geometría ocupa menos de un píxel, sigue siendo seleccionable
            # mediante el punto medio, pero sin alterar sus dimensiones reales.
            if abs(event.x-hx)<=10 and abs(event.y-hy)<=10:
                tipo='escalar'
            elif izq-4<=event.x<=der+4 and arr-4<=event.y<=aba+4:
                tipo='mover'
            else:return
            x=float(self._dib_pos_x.get());y=float(self._dib_pos_y.get())
            w=float(self._dib_ancho.get());h=float(self._dib_alto.get())
            self._dib_interaccion=(tipo,event.x,event.y,x,y,w,h)
            self._dib_preview_delta=(0.0,0.0)
        except (ValueError,AttributeError,tk.TclError):return

    def _dib_drag(self,event):
        """Arrastre sin recalcular puntos hasta ButtonRelease; respeta espejo."""
        if not self._dib_interaccion:return
        tipo,ex,ey,x,y,w,h=self._dib_interaccion
        ss=self._dib_transform[2]
        if ss<=0:return
        espejo=self._dib_espejo_efectivo()
        dx=((event.x-ex)/ss if espejo else -(event.x-ex)/ss)
        dy=-(event.y-ey)/ss
        try:
            geo,mx,my=self._relieve_util()
            maxx=min(geo.hoja_ancho-mx,20000/float(self.spm_x.get()))
            maxy=min(geo.alto-my,20000/float(self.spm_y.get()))
            minx=mx
            miny=geo.alto-geo.hoja_alto+my
            if tipo=='mover':
                nw,nh=w,h
                nx=max(minx,min(x+dx,maxx-w)) if w<=maxx-minx else x
                ny=max(miny,min(y+dy,maxy-h)) if h<=maxy-miny else y
            else:
                nx,ny=x,y
                nw=max(.1,w+dx)
                nh=(h*nw/w if self._dib_bloqueo.get() else max(.1,h-dy))
                if self._dib_bloqueo.get():
                    nw=min(nw,max(.1,maxx-x),max(.1,(maxy-y)*w/h))
                    nh=h*nw/w
                else:
                    nw=min(nw,max(.1,maxx-x))
                    nh=min(nh,max(.1,maxy-y))
            if not (minx-1e-6<=nx and miny-1e-6<=ny
                    and nx+nw<=maxx+1e-6 and ny+nh<=maxy+1e-6):return
            self._dib_pos_x.set(f'{nx:.4f}');self._dib_pos_y.set(f'{ny:.4f}')
            self._dib_ancho.set(f'{nw:.4f}');self._dib_alto.set(f'{nh:.4f}')
            c=self._dib_canvas
            ox,oy,scale=self._dib_transform
            if tipo=='mover':
                viejo=getattr(self,'_dib_preview_delta',(0.0,0.0))
                nuevo=(((nx-x) if espejo else (x-nx))*scale,(y-ny)*scale)
                delta=(nuevo[0]-viejo[0],nuevo[1]-viejo[1])
                for tag in ('dib_contenido','marco_rect','marco_handle'):
                    c.move(tag,*delta)
                self._dib_preview_delta=nuevo
            else:
                # El marco sigue una estimación transformada durante el gesto.
                # La caja exacta se reconstruye desde los puntos al soltar.
                if espejo:
                    # Reflejo físico alrededor del ancho de la hoja
                    a=geo.hoja_ancho-(nx+nw);b=geo.hoja_ancho-nx
                else:
                    a=nx;b=nx+nw
                izq=ox+(geo.ancho-b)*scale
                der=ox+(geo.ancho-a)*scale
                arr=oy-(ny+nh)*scale
                aba=oy-ny*scale
                c.coords('marco_rect',izq,arr,der,aba)
                hx=(der+14) if espejo else (izq-14)
                hy=aba+14
                c.coords('marco_handle',hx-6,hy-6,hx+6,hy+6)
        except (ValueError,ZeroDivisionError,tk.TclError):return

    def _dib_release(self,event):
        if self._dib_interaccion:
            self._dib_interaccion=None
            if not self._dib_aplicar_editor():
                # Si el editor rechaza los valores, se redibuja la última
                # geometría válida en lugar de dejar una caja desplazada.
                self._dib_inicializar_editor_desde_trazos()
            self._redibujar_dibujo()

    def _dib_inicializar_editor_desde_trazos(self):
        if not self._dibujo_trazos:return
        x,y,x2,y2=self._dib_bbox(self._dibujo_trazos)
        self._dib_pos_x.set(f'{x:.4f}');self._dib_pos_y.set(f'{y:.4f}')
        self._dib_ancho.set(f'{x2-x:.4f}');self._dib_alto.set(f'{y2-y:.4f}')

    def _dib_toggle_estadisticas(self):
        if self._dib_mostrar_estadisticas.get():
            self._dib_estad_frame.pack(fill='x',padx=2,pady=2,before=self._dib_canvas)
        else:
            self._dib_estad_frame.pack_forget()
        self._dib_solicitar_redibujado()

    def _dib_solicitar_redibujado(self):
        # Reagrupar eventos de arrastre/redimensionamiento para evitar repintados redundantes.
        if not hasattr(self,'_dib_canvas'):return
        if self._dib_redraw_id is not None:
            try:self.after_cancel(self._dib_redraw_id)
            except Exception:pass
        self._dib_redraw_id=self.after(35,self._dib_redraw_pendiente)

    def _dib_redraw_pendiente(self):
        self._dib_redraw_id=None
        self._redibujar_dibujo()

    def _toggle_dibujo_vista(self):
        self._detener_animacion_dibujo()
        if self._dib_mostrar.get():self._dib_canvas.pack(fill='both',expand=True);self._redibujar_dibujo()
        else:self._dib_canvas.pack_forget()

    def _dib_actualizar_estadisticas(self):
        from metricas_dibujo import medir_trayectorias, comparar_metricas, formatear_reporte
        final=medir_trayectorias(self._dibujo_trazos)
        if self._dib_original:
            original=medir_trayectorias(self._dib_original)
            texto=formatear_reporte(original,final)
        else:
            texto=('G-code importado; no hay rutas previas para comparar.\n'
                   +formatear_reporte(None,final))
        self._dib_reporte.set(texto)

    def _dib_cambiar_vista(self,modo):
        if modo=='original' and not self._dib_original:
            return messagebox.showinfo('Comparación','Procesa una imagen para obtener las rutas originales.')
        self._detener_animacion_dibujo()
        self._dib_vista=modo
        self._redibujar_dibujo()
        if modo=='original':
            self._dib_estado.set('Vista ORIGINAL solo informativa. La impresión y el G-code usan el resultado optimizado.')
        else:
            self._dib_estado.set('Vista RESULTADO. Esta es la trayectoria usada por el G-code y la FPGA.')

    def _redibujar_dibujo(self):
        if not hasattr(self,'_dib_canvas') or not self._dib_mostrar.get():return
        c=self._dib_canvas;c.delete('all')
        try:geo=self._geometry()
        except Exception:return
        w=max(350,c.winfo_width());h=max(320,c.winfo_height())
        # Reservar espacio exterior para las etiquetas calibradas de ambos ejes.
        scale=min((w-90)/geo.ancho,(h-88)/geo.alto)
        self._dib_transform=(52,34+geo.alto*scale,scale)   # V35.4: anclado arriba
        x0,y0,s=self._dib_transform
        c.create_rectangle(x0,y0-geo.alto*s,x0+geo.ancho*s,y0,outline='#536b81',width=2)
        c.create_text(x0+geo.ancho*s,y0+15,text='(0,0)',anchor='e',fill='#36556f')
        c.create_text(x0,y0-geo.alto*s-10,text=f'Y+ {geo.alto:g} mm',anchor='w',fill='#36556f')
        c.create_text(x0,y0+15,text=f'X+ {geo.ancho:g} mm (izquierda)',anchor='w',fill='#36556f')
        self._dib_anim_puntos=[]
        previo=(0.,0.)
        trazos_vista=(self._dib_original if self._dib_vista=='original' and self._dib_original else self._dibujo_trazos)
        # Solo se simplifica la REPRESENTACIÓN del lienzo, jamás el G-code.
        # Reducir la densidad visual evita redibujar cientos de miles de puntos.
        total_vertices=sum(len(t.puntos) for t in trazos_vista)
        salto_visual=max(1,(total_vertices+45000-1)//45000)
        for trazo in trazos_vista:
            if len(trazo.puntos)<2:continue
            inicio=trazo.puntos[0]
            c.create_line(x0+(geo.ancho-previo[0])*s,y0-previo[1]*s,x0+(geo.ancho-inicio[0])*s,y0-inicio[1]*s,fill='#d5dbe3',dash=(4,3),tags='dib_contenido')
            coords=[]
            pts=trazo.puntos
            visibles=pts if salto_visual==1 else (pts[::salto_visual]+([pts[-1]] if (len(pts)-1)%salto_visual else []))
            # Para microtrazos, conservar siempre ambos extremos.
            if len(visibles)<2:visibles=[pts[0],pts[-1]]
            for x,y in visibles:
                coords.extend((x0+(geo.ancho-x)*s,y0-y*s))
                self._dib_anim_puntos.append((x0+(geo.ancho-x)*s,y0-y*s))
            c.create_line(*coords,fill='#bcd7ea' if self._dib_vista!='original' else '#136f8c',width=1 if self._dib_vista!='original' else 2,tags='dib_contenido')
            previo=trazo.puntos[-1]
        if self._dib_vista!='original':
            # V35.3: hoja (como en Braille) y área útil con márgenes
            try:
                mx=float(self.config_vars['dib_margen_x'].get().replace(',','.'))
                my=float(self.config_vars['dib_margen_y'].get().replace(',','.'))
                hx0=x0+(geo.ancho-geo.hoja_ancho)*s;hy0=y0-geo.alto*s
                c.create_rectangle(hx0+3,hy0+4,x0+geo.ancho*s+3,hy0+geo.hoja_alto*s+4,fill='#e3eef8',outline='')
                c.create_rectangle(hx0,hy0,x0+geo.ancho*s,hy0+geo.hoja_alto*s,fill='#ffffff',outline='#16a34a',width=2)
                c.create_rectangle(hx0+mx*s,hy0+my*s,x0+(geo.ancho-mx)*s,hy0+(geo.hoja_alto-my)*s,outline='#9fd0ee',dash=(4,3))
                c.create_text(x0+geo.ancho*s,hy0-8,text='(0,0) hoja',anchor='e',fill='#36556f')
                if self.config_vars['invertir_x'].get():
                    c.create_text(hx0,hy0-8,text='espejo ↔',anchor='w',fill='#b45309')
            except (ValueError,tk.TclError):
                pass
        if self._dib_vista!='original' and self._dibujo_trazos:
            # V36: muestra los puntos físicos; la opción espejo invierte su X.
            try:puntos=self._relieve_puntos_dibujo()
            except ValueError:puntos=[]
            r=max(1.4,0.42*s)
            # Vista ligera: muestreamos los puntos SOLO al dibujar, nunca al imprimir.
            salto_puntos=max(1, (len(puntos)+5999)//6000)
            for x,y in puntos[::salto_puntos]:
                px=x0+(geo.ancho-x)*s;py=y0-y*s
                c.create_oval(px-r,py-r,px+r,py+r,fill='#155a9a',outline='',tags='dib_contenido')
            self._dib_anim_puntos=[(x0+(geo.ancho-x)*s,y0-y*s) for x,y in puntos]
            self._dib_actualizar_info_relieve(puntos)
        if self._dibujo_trazos and self._dib_vista!='original':
            # V37: selección coherente con las perforaciones finales,
            # también en modo espejo y en dibujos muy pequeños.
            self._dib_pintar_marco(c,self._dib_bbox_visible())

    def _animar_dibujo(self):
        self._detener_animacion_dibujo()
        if not self._dib_mostrar.get():self._dib_mostrar.set(True);self._toggle_dibujo_vista()
        self._dib_vista='resultado'
        self._redibujar_dibujo();self._dib_anim_idx=0
        def tick():
            if self._dib_anim_idx>=len(self._dib_anim_puntos):
                self._dibujar_after=None;self._dib_estado.set('Simulación de dibujo completada sin FPGA.');return
            x,y=self._dib_anim_puntos[self._dib_anim_idx]
            self._dib_canvas.delete('anim_dibujo')
            self._dib_canvas.create_oval(x-5,y-5,x+5,y+5,fill='#ed8c21',tags='anim_dibujo')
            self._dib_anim_idx+=1
            self._dibujar_after=self.after(35,tick)
        tick()

    def _detener_animacion_dibujo(self):
        ident=getattr(self,'_dibujar_after',None)
        if ident:
            try:self.after_cancel(ident)
            except Exception:pass
        self._dibujar_after=None

    def _prueba_servo_dibujo(self,clave):
        if self.impresion_braille or self.dibujo_activo:return messagebox.showerror('Servo','Trabajo en curso')
        if self.herramienta_confirmada!='dibujo':
            if not messagebox.askyesno('Instalar plumón','¿Está instalado el plumón, el punzón desconectado y libre el recorrido?'):return
            self.herramienta_confirmada='dibujo'
        try:
            angulo=int(self.config_vars[clave].get())
            if not 0<=angulo<=180:raise ValueError('Ángulo fuera de 0–180 grados')
            if not self.send(0x08,angulo,tag='dibujo_prueba'):raise ValueError('Conecta FPGA y termina la orden anterior')
        except Exception as exc:messagebox.showerror('Servo de plumón',str(exc))

    def confirmar_herramienta_dibujo(self):
        """Confirmacion separada para arrancar desde boton fisico sin dialogos."""
        if self.dibujo_activo or self.impresion_braille or self.job_running or self.pending:
            self.log('No se puede cambiar herramienta con un trabajo en curso.')
            return
        if messagebox.askyesno('Herramienta de dibujo',
                '¿Instalaste físicamente el plumón, retiraste/desconectaste el punzón y comprobaste el recorrido?\n'
                'Los ángulos de dibujo guardados se utilizarán sin repetir pruebas de contacto.'):
            self.herramienta_confirmada='dibujo'
            self._confirmacion_dibujo.set('Herramienta de dibujo confirmada')

    def on_button_event(self, code):
        """Evento pulsador UART 5A B1/B2/B3; siempre en hilo Tk."""
        nombres={0xB1:'Grabar voz',0xB2:'Detener/transcribir',0xB3:'Ejecutar modo activo'}
        self.log('BOTON FPGA: '+nombres.get(code,hex(code)))
        # V42: en la pestaña de Miku, B1/B2 graban y detienen la voz del chat.
        chat=getattr(self,'_miku_chat_v39',None)
        en_miku=chat is not None and self.tabs.select()==str(getattr(self,'tab_ia',''))
        if en_miku and code in (0xB1,0xB2):
            if code==0xB1:
                if self.impresion_braille or self.dibujo_activo or self.job_running:
                    chat._append('Sistema','No grabo mientras la máquina trabaja.');return
                chat.start_recording()
            else:
                chat.stop_recording()
            return
        if code==0xB1:
            if self.impresion_braille or self.dibujo_activo or self.job_running:
                self.voice_status.set('No se inicia grabacion mientras la maquina ejecuta un trabajo.')
                return
            self.iniciar_audio()
        elif code==0xB2:
            if not self.audio_activo and not getattr(self, '_voz_intro', False):
                self.voice_status.set('Boton Detener: no existe una grabacion en curso.')
                return
            self.detener_audio()
        elif code==0xB3:
            if self.audio_activo or self.gemini_ocupado:
                self.log('Boton Imprimir ignorado: grabacion/transcripcion en curso.')
                return
            if chat is not None and (chat.recording or chat.busy):
                self.log('Boton Imprimir ignorado: Miku está grabando o pensando.')
                return
            seleccion=self.tabs.select()
            if seleccion not in (str(self.tab_braille),str(self.tab_dibujo)):
                self._imprimir_armado()     # V42: lo último que preparó Miku
                return
            if seleccion==str(self.tab_braille):
                self.iniciar_braille()
            elif seleccion==str(self.tab_dibujo):
                if self.herramienta_confirmada!='braille':
                    self._dib_estado.set('Confirma primero el punzón instalado desde la interfaz.')
                    return
                self._iniciar_relieve(desde_boton=True)
            else:
                self.log('Boton Imprimir: selecciona antes la pestaña Braille o Dibujo.')

    def _iniciar_dibujo(self, desde_boton=False):
        if getattr(self,'_dib_procesando',False):
            return messagebox.showinfo('Dibujo','Espera a que termine el procesamiento de la imagen.')
        if self.impresion_braille or self.dibujo_activo or self.job_running or self.pending:
            return messagebox.showerror('Dibujo','Hay una operación en curso.')
        if not self.serial_port or not self.position_known or not self.motores_habilitados:
            return messagebox.showerror('Dibujo','Conecta, habilita X/Y, y fija físicamente el origen antes de dibujar.')
        if self.pos_x or self.pos_y:
            return messagebox.showerror('Dibujo','Regresa al origen físico (0,0) antes de imprimir el G-code.')
        try:
            from dibujo_v12 import validar_trazos
            geo=self._geometry();sx=float(self.spm_x.get());sy=float(self.spm_y.get())
            validar_trazos(self._dibujo_trazos,geo.ancho,geo.alto,sx,sy)
            for clave in ('dib_servo_arriba','dib_servo_contacto','dib_servo_abajo'):
                if not 0<=int(self.config_vars[clave].get())<=180:raise ValueError('Servo fuera de 0–180°')
            if not self.config_vars['dib_velocidad'].get() in [str(i) for i in range(8)]:raise ValueError('Velocidad 0..7')
            if self.herramienta_confirmada!='dibujo':
                self._dib_estado.set('Confirma una vez el plumón instalado desde la pestaña Dibujo. No es necesario repetir pruebas de subir/bajar/contacto.')
                return
            self.herramienta_confirmada='dibujo'
            self.dibujo_activo=True;self._dibujo_indice=0
            self._dib_estado.set('Iniciando dibujo. Plumón a posición levantada...')
            if not self.send(0x08,int(self.config_vars['dib_servo_arriba'].get()),tag='dibujo_iniciar'):
                self._fallo_dibujo('No se pudo habilitar el servo')
        except Exception as exc:messagebox.showerror('Dibujo',str(exc))

    def _dibujo_siguiente(self):
        if not self.dibujo_activo or self.pending or self.job_running:return
        if self._dibujo_indice>=len(self._dibujo_trazos):
            if not self.position_known:
                self._fallo_dibujo('No se puede regresar: referencia perdida');return
            if self.pos_x or self.pos_y:
                self._dib_estado.set('Dibujo completo; plumón arriba y regresando a origen...')
                if not self.send(0x01,-self.pos_x,-self.pos_y,rate=int(self._dib_vel.get()),tag='dibujo_regreso'):
                    self._fallo_dibujo('Error regreso a origen')
                return
            self.dibujo_activo=False
            self._dib_estado.set('Dibujo terminado. Servo arriba; herramienta en reposo.')
            return
        from dibujo_v12 import convertir_trazo_pasos
        trazo=self._dibujo_trazos[self._dibujo_indice]
        origen,movimientos=convertir_trazo_pasos(trazo,float(self.spm_x.get()),float(self.spm_y.get()),int(self._dib_vel.get()))
        self._dibujo_movs=movimientos
        dx=origen[0]-self.pos_x;dy=origen[1]-self.pos_y
        self._dib_estado.set(f'Trazo {self._dibujo_indice+1}/{len(self._dibujo_trazos)}: desplazamiento con plumón arriba.')
        if dx or dy:
            if not self.send(0x01,dx,dy,rate=int(self._dib_vel.get()),tag='dibujo_viaje'):
                self._fallo_dibujo('No se pudo trasladar plumón')
        else:self._dibujo_bajar()

    def _dibujo_bajar(self):
        if not self.dibujo_activo:return
        if not self.send(0x08,int(self.config_vars['dib_servo_abajo'].get()),tag='dibujo_bajar'):
            self._fallo_dibujo('No se pudo bajar el plumón')

    def _dibujo_trazar(self):
        if not self.dibujo_activo:return
        if not self._dibujo_movs:
            self._dibujo_terminar_trazo();return
        self.queue=deque(self._dibujo_movs)
        self.job_running=True;self.job_started=False;self.job_buffered=0
        self.job_sent_x=self.job_sent_y=0;self.retry_move=None
        self.job_total_steps=sum(max(abs(m.dx),abs(m.dy)) for m in self.queue)
        self.send_next()

    def _dibujo_terminar_trazo(self):
        if self.dibujo_activo and not self.job_running and not self.pending:
            if not self.send(0x08,int(self.config_vars['dib_servo_arriba'].get()),tag='dibujo_subir'):
                self._fallo_dibujo('No se pudo subir plumón')

    def _respuesta_dibujo(self,cmd,code,tag):
        if tag=='dibujo_prueba':return
        if not self.dibujo_activo:return
        if code:
            self._fallo_dibujo(f'FPGA error 0x{code:02X}; hay que referenciar de nuevo');return
        if tag=='dibujo_iniciar':self.after(0,self._dibujo_siguiente)
        elif tag=='dibujo_viaje':self.after(0,self._dibujo_bajar)
        elif tag=='dibujo_bajar':self.after(0,self._dibujo_trazar)
        elif tag=='dibujo_subir':
            self._dibujo_indice+=1
            self.after(0,self._dibujo_siguiente)
        elif tag=='dibujo_regreso':
            self.dibujo_activo=False
            self._dib_estado.set('Dibujo finalizado; regresó a (0,0), servo arriba.')

    def _fallo_dibujo(self,texto):
        self.dibujo_activo=False;self.position_known=False
        self._dib_estado.set('DIBUJO DETENIDO: '+texto)
        self.log('Dibujo: '+texto)
        self.after(0,lambda:self.emergency(0x05))

    def _tab_simulacion(self):
        tab=ttk.Frame(self.tabs,padding=10);self.tabs.add(tab,text='Simulación')
        sup=ttk.Frame(tab);sup.pack(fill='x')
        ttk.Checkbutton(sup,text='Mostrar simulación',variable=self.sim_mostrada,
                        command=self._alternar_simulacion).pack(side='left',padx=6,pady=5)
        ttk.Button(sup,text='Ver puntos Braille',command=lambda:self.actualizar_simulacion('braille')).pack(side='left',padx=5)
        ttk.Button(sup,text='Ver trayectoria G-code',command=lambda:self.actualizar_simulacion('gcode')).pack(side='left',padx=5)
        ttk.Button(sup,text='Animar recorrido (sin mover FPGA)',command=self.animar_simulacion).pack(side='left',padx=5)
        self.sim_info=tk.StringVar(value='Vista previa; no mueve motores ni solenoide.')
        ttk.Label(tab,textvariable=self.sim_info).pack(anchor='w',pady=4)
        self.sim_canvas=tk.Canvas(tab,bg='#fcfcfb',highlightbackground='#aab1bb',highlightthickness=1)
        self.sim_canvas.pack(fill='both',expand=True,padx=5,pady=5)
        self._sim_gcode_movs=[]
        self._sim_tipo='braille'
        self._sim_anim_id=None
        self._sim_anim_index=0
        self._sim_puntos=[]
        self.sim_canvas.bind('<Configure>',lambda e:self.actualizar_simulacion())

    def detener_animacion(self):
        if getattr(self,'_sim_anim_id',None) is not None:
            try:self.after_cancel(self._sim_anim_id)
            except ValueError:pass
            self._sim_anim_id=None

    def animar_simulacion(self):
        self.detener_animacion()
        if not self.sim_mostrada.get():self.sim_mostrada.set(True);self._alternar_simulacion()
        self.actualizar_simulacion()
        if not self._sim_puntos:
            self.sim_info.set('No hay puntos o trayectoria cargados para simular.')
            return
        self._sim_anim_index=0
        def tick():
            if not self.sim_mostrada.get():return
            if self._sim_anim_index>=len(self._sim_puntos):
                self._sim_anim_id=None
                self.sim_info.set('Simulación completada. La FPGA no se movió.')
                return
            x,y=self._sim_puntos[self._sim_anim_index]
            self.sim_canvas.delete('marcador_sim')
            self.sim_canvas.create_oval(x-5,y-5,x+5,y+5,fill='#d97706',outline='#a75b05',tags='marcador_sim')
            self._sim_anim_index+=1
            self._sim_anim_id=self.after(65,tick)
        tick()

    def _alternar_simulacion(self):
        self.detener_animacion()
        if self.sim_mostrada.get():
            self.sim_canvas.pack(fill='both',expand=True,padx=5,pady=5)
            self.actualizar_simulacion()
        else:self.sim_canvas.pack_forget()

    def actualizar_simulacion(self,tipo=None):
        self.detener_animacion()
        if tipo:self._sim_tipo=tipo
        if not self.sim_mostrada.get():return
        c=self.sim_canvas;c.delete('all')
        try:geo=self._geometry()
        except Exception:return
        width=max(400,c.winfo_width());height=max(310,c.winfo_height())
        scl=min((width-80)/geo.ancho,(height-70)/geo.alto)
        x0,y0=40,22
        x1=x0+geo.ancho*scl;y1=y0+geo.alto*scl
        c.create_rectangle(x0,y0,x1,y1,outline='#526b81',width=2)
        c.create_rectangle(x0+(geo.ancho-geo.hoja_ancho)*scl,y0,x1,y0+geo.hoja_alto*scl,outline='#16a34a',width=2)
        c.create_text(x1,y0-12,text='(0,0) hoja',anchor='e',fill='#334155')
        c.create_text(x0,y1+17,text=f'X+  {geo.ancho:g} mm',anchor='w',fill='#334155')
        c.create_text(x0,y0-12,text=f'Y+  {geo.alto:g} mm',anchor='w',fill='#334155')
        if self._sim_tipo=='gcode':
            px=py=0;points=[(px,py)]
            for movimiento in self._sim_gcode_movs:
                px+=movimiento.dx;py+=movimiento.dy
                points.append((px/max(0.001,float(self.spm_x.get())),py/max(0.001,float(self.spm_y.get()))))
            self._sim_puntos=[(x0+(geo.ancho-x)*scl,y1-y*scl) for x,y in points]
            if len(points)>1:
                coords=[]
                for x,y in points:coords.extend([x0+(geo.ancho-x)*scl,y1-y*scl])
                c.create_line(*coords,fill='#0e7490',width=2)
            self.sim_info.set(f'Dibujo: {len(self._sim_gcode_movs)} segmentos; recorrido ilustrativo en milímetros.')
        else:
            points=self.plan.puntos if self.plan else []
            self._sim_puntos=[(x0+(geo.ancho-pt.x)*scl,y0+pt.y*scl) for pt in points]
            for pt in points:
                x=x0+(geo.ancho-pt.x)*scl;y=y0+pt.y*scl
                r=max(2,0.6*scl)
                c.create_oval(x-r,y-r,x+r,y+r,fill='#235fa5',outline='')
            self.sim_info.set(f'Braille: {len(points)} puntos; origen superior derecho. Marco verde = hoja. Verifica movimiento físico Y+ hacia abajo.')

    def asistente_calibracion(self):
        pop=tk.Toplevel(self);pop.title('Calibración micropasos/mm');pop.geometry('570x270')
        eje=tk.StringVar(value='X');pasos=tk.StringVar(value='800');medido=tk.StringVar(value='20')
        ttk.Label(pop,text='1) Mueve con la cruceta una distancia conocida. 2) Mide el avance REAL con una regla.\n3) Introduce los micropasos realmente enviados y los mm medidos. El cálculo no mueve el motor.',wraplength=530).grid(row=0,column=0,columnspan=2,padx=12,pady=10)
        for i,(label,var) in enumerate([('Eje (X / Y):',eje),('Micropasos STEP enviados:',pasos),('Distancia real medida (mm):',medido)]):
            ttk.Label(pop,text=label).grid(row=i+1,column=0,padx=12,pady=10,sticky='w')
            ttk.Entry(pop,textvariable=var,width=14).grid(row=i+1,column=1,pady=10)
        def calc():
            try:
                p=int(pasos.get());d=float(medido.get().replace(',','.'))
                if p<=0 or d<=0:raise ValueError('Datos deben ser positivos')
                val=p/d;key='micropasos_x' if eje.get().upper()=='X' else 'micropasos_y'
                self.config_vars[key].set(f'{val:.6f}')
                if key=='micropasos_x':self.spm_x.set(f'{val:.6f}')
                else:self.spm_y.set(f'{val:.6f}')
                pop.destroy()
                messagebox.showinfo('Calibración',f'Valor calculado: {val:.4f} micropasos/mm. Guarda la configuración después.')
            except Exception as err:messagebox.showerror('Datos',str(err))
        ttk.Button(pop,text='Calcular (sin mover hardware)',command=calc).grid(row=4,column=0,columnspan=2,pady=10)

    def iniciar_braille(self):
        if self.dibujo_activo or self.job_running or self.pending:
            messagebox.showerror('Herramientas','Existe una operación en curso; no se puede iniciar Braille.');return
        if self.herramienta_confirmada!='braille':
            self.status_braille.set('Pulsa «Confirmar herramienta Braille (sin disparar)» en esta pestaña. Se requiere comprobar el cambio físico.')
            return
        if self.impresion_braille:return
        if not self._decidir_hoja_inicial():return
        if not self.serial_port or self.pending is not None or self.job_running:
            messagebox.showerror('Braille','Conecta la FPGA y termina cualquier otra orden/cola.');return
        if not self.position_known:
            messagebox.showerror('Braille','Fija primero el origen físico X=Y=0. No tenemos homing.');return
        if not self.motores_habilitados:
            messagebox.showerror('Braille','Pulsa Habilitar X/Y en la pestaña de control y espera confirmación de la FPGA.');return
        if not self._direccion_y_comprobada:
            if not messagebox.askyesno('Confirmación obligatoria de origen y motor Y',
                'ADVERTENCIA: el código Braille V31 asume que (0,0) está ARRIBA a la DERECHA de la HOJA y que un movimiento Y+ avanza físicamente ABAJO.\n\n'
                'Este ZIP no modifica la FPGA/VHDL. Comprueba primero SIN PAPEL NI PUNZÓN, con JOG de 1 mm y zona libre, que Y+ baja y X+ va a la izquierda. '
                'Si Y+ sube, cancela e invierte DIR Y en el firmware correcto.\n\n'
                '¿Has comprobado físicamente que Y+ BAJA y que el cabezal está en el origen superior derecho de la hoja?'):
                return
            self._direccion_y_comprobada=True
        try:
            sx=float(self.spm_x.get());sy=float(self.spm_y.get())
            self._validate_plan(self.plan)
            self.trabajo_braille=[(half_away(p.x*sx),half_away(p.y*sy)) for p in self.plan.puntos]
            # Dos puntos distintos podrían redondear a la misma posición con pocos pasos/mm.
            if len(set(self.trabajo_braille))!=len(self.trabajo_braille):
                raise ValueError('La resolución en micropasos/mm es insuficiente: varios puntos coinciden en el mismo micropaso.')
            for x,y in self.trabajo_braille:self._validar_destino(x,y)
            duracion,recuperacion=self._duraciones_punzon()
            # Braille no usa el servo. Prueba de punzón opcional; ajustes tomados en vivo.
            self._cancelar_esperas_braille()
            self._reanudando=self.hoja_actual>0
            self._esperando_hoja=False
            self._hoja_interrumpida=None
            self.impresion_braille=True;self.paso_braille=0
            self._braille_regresando=False
            self._mostrar_hoja(self.hoja_actual)
            n=len(self.paginas) or 1
            if self._trabajo_relieve:
                self.status_braille.set('Iniciando dibujo en relieve (solo X/Y + punzón)...')
            elif n>1:
                self.status_braille.set(f'{"Reanudando" if self._reanudando else "Iniciando"} hoja {self.hoja_actual+1} de {n} (solo X/Y + punzón)...')
            else:
                self.status_braille.set('Iniciando secuencia Braille (solo X/Y + punzón)...')
            self._braille_next()
        except Exception as exc:messagebox.showerror('Impresión Braille',str(exc))

    def _decidir_hoja_inicial(self):
        """V32: elige qué hoja imprimir. Devuelve False si hay que cancelar."""
        texto=self.editor.get('1.0','end-1c')
        pendiente=self._esperando_hoja or self._hoja_interrumpida is not None
        cambio=(not self._gcode_plan and (texto!=self._texto_paginas or self._geometria_plan!=self._geometry()))
        if pendiente and cambio:
            if not messagebox.askyesno('Texto modificado',
                    'Cambiaste el texto o la geometría a mitad del documento.\n'
                    '¿Empezar de nuevo desde la hoja 1 con los cambios?'):
                return False
            self._olvidar_progreso_hojas()
            pendiente=False
        if self._esperando_hoja:
            self.plan=self.paginas[self.hoja_actual]
            return True
        if self._hoja_interrumpida is not None and self._hoja_interrumpida>0:
            h=self._hoja_interrumpida
            r=messagebox.askyesnocancel('Continuar documento',
                f'La impresión se detuvo en la hoja {h+1} de {len(self.paginas)}.\n\n'
                f'Sí: reimprimir desde la hoja {h+1} (coloca papel nuevo).\nNo: empezar desde la hoja 1.')
            if r is None:return False
            self._hoja_interrumpida=None
            self.hoja_actual=h if r else 0
            self.plan=self.paginas[self.hoja_actual]
            return True
        self._hoja_interrumpida=None
        if not (getattr(self,'_gcode_plan',False) and self.plan is not None):
            if not self.preparar():return False
        elif not self._gcode_plan and self._geometria_plan!=self._geometry():
            if not self.preparar():return False
        if not self.paginas:self.paginas=[self.plan]
        self.hoja_actual=0
        self.plan=self.paginas[0]
        return True

    def _braille_next(self):
        if not self.impresion_braille or self.pending:return
        if self.paso_braille>=len(self.trabajo_braille):
            if (not self._braille_regresando and (self.pos_x or self.pos_y)):
                if not self.position_known:
                    self._braille_fail('No es posible regresar: se perdió la referencia.');return
                self._braille_regresando=True
                self.status_braille.set('Puntos terminados. Regresando simultáneamente X/Y a (0,0)...')
                if not self.send(0x01,-self.pos_x,-self.pos_y,
                                 rate=self._vel_trabajo(),tag='braille_regreso'):
                    self._braille_fail('No se pudo ordenar el regreso al origen')
                return
            if self._trabajo_relieve:
                self._trabajo_relieve=False
                self.impresion_braille=False
                self.status_braille.set(f'Finalizados {self.paso_braille} puntos de relieve; retorno a origen completado.')
                self._dib_estado.set(f'Dibujo terminado: {self.paso_braille} puntos en relieve; regresó a (0,0).')
                return
            if len(self.paginas)>1 and self.hoja_actual+1<len(self.paginas):
                # Fin de una hoja intermedia: pausa hasta que el usuario cambie el papel.
                self._hojas_impresas.add(self.hoja_actual)
                self.hoja_actual+=1
                self._esperando_hoja=True
                self.impresion_braille=False
                self._actualizar_hoja_var()
                self.status_braille.set(f'Hoja {self.hoja_actual} de {len(self.paginas)} terminada. '
                    f'Coloca la hoja {self.hoja_actual+1} con su esquina en el origen y pulsa «Imprimir Braille» (o B3).')
                self.log(f'Braille: cambio de hoja ({self.hoja_actual}/{len(self.paginas)}).')
                return
            n=len(self.paginas)
            self._hojas_impresas.add(self.hoja_actual)
            self.impresion_braille=False
            self.hoja_actual=0
            self._esperando_hoja=False
            self._actualizar_hoja_var()
            extra=f' Documento completo: {n} hojas.' if n>1 else ''
            self.status_braille.set(f'Finalizados {self.paso_braille} puntos; retorno a origen completado. Servo sin intervenir.{extra}')
            return
        destino_x,destino_y=self.trabajo_braille[self.paso_braille]
        dx=destino_x-self.pos_x;dy=destino_y-self.pos_y
        self.status_braille.set(f'Punto {self.paso_braille+1}/{len(self.trabajo_braille)}. Destino X={destino_x}, Y={destino_y} micropasos.')
        if dx or dy:
            # Divide movimientos largos si es necesario, conservando la posición esperada.
            if abs(dx)>32000 or abs(dy)>32000:
                self._braille_fail('Desplazamiento excesivo; hace falta dividirlo en varios tramos.');return
            if not self.send(0x01,dx,dy,rate=self._vel_trabajo(),tag='braille_move'):
                self._braille_fail('No se pudo enviar el movimiento')
        else:
            self._braille_pulse()

    def _braille_pulse(self):
        ms=int(self.config_vars['duracion_punzon'].get())
        if not self.send(0x09,ms,tag='braille_punch'):
            self._braille_fail('No se pudo enviar el pulso del punzón')

    def _on_braille_response(self,cmd,code,x,y,tag):
        if cmd==0x03 and code in (0,0xE8):self.motores_habilitados=True
        if cmd in (0x04,0x05):
            self.motores_habilitados=False if cmd==0x04 else self.motores_habilitados
            self.impresion_braille=False
        if tag.startswith('dibujo_'):
            self._respuesta_dibujo(cmd,code,tag)
            return
        if tag=='job_barrier' and self.dibujo_activo:
            if code==0:self.after(0,self._dibujo_terminar_trazo)
            else:self._fallo_dibujo('Error en ejecución de cola V6')
            return
        if not tag.startswith('braille_'):return
        if code!=0:
            if tag=='braille_prueba_punzon':
                self._estado_punzon(f'FPGA rechazó punzón (0x{code:02X}). 0xE7: controlador ocupado/en enfriamiento; 0xE3: parámetro no válido.',True)
                return
            self._braille_fail(f'FPGA devolvió 0x{code:02X}; comprueba referencia antes de reiniciar')
            return
        if tag=='braille_move':self.after(1,self._braille_pulse)
        if tag=='braille_regreso':self.after(1,self._braille_next)
        if tag=='braille_punch':
            self.paso_braille+=1
            espera=int(self.config_vars['recuperacion_punzon'].get())
            self.status_braille.set(f'Punto {self.paso_braille}/{len(self.trabajo_braille)}: esperando retracción {espera} ms antes de mover X/Y...')
            self._braille_recovery_id=self.after(espera,self._braille_next)
        if tag=='braille_prueba_punzon':
            self._estado_punzon('FPGA confirmó fin del pulso. Comprueba retracción física y temperatura antes de repetir.')

    def _marcar_interrupcion(self):
        if self._trabajo_relieve:
            self._trabajo_relieve=False
            if hasattr(self,'_dib_estado') and not self._dib_estado.get().startswith('DIBUJO EN RELIEVE DETENIDO'):
                self._dib_estado.set('DIBUJO EN RELIEVE DETENIDO: referencia desconocida; revisa antes de repetir.')
            return
        if len(self.paginas)>1 and (self.impresion_braille or self._esperando_hoja):
            self._hoja_interrumpida=self.hoja_actual
        self._esperando_hoja=False
        self._actualizar_hoja_var()

    def _braille_fail(self,text):
        self._cancelar_esperas_braille()
        if self._trabajo_relieve and hasattr(self,'_dib_estado'):
            self._dib_estado.set('DIBUJO EN RELIEVE DETENIDO: '+text)
        self._marcar_interrupcion()
        self.impresion_braille=False
        self._braille_regresando=False
        self.position_known=False
        self.pos_var.set('Posición NO REFERENCIADA después del error')
        self.status_braille.set('IMPRESIÓN DETENIDA: '+text)
        self.log('Braille: '+text)

    def cancelar_braille(self):
        self._cancelar_esperas_braille()
        self._marcar_interrupcion()
        self.impresion_braille=False
        self.status_braille.set('Cancelado: referencia desconocida; revisar eje antes de continuar.')
        self.emergency(0x05)

    def send(self,command,x=0,y=0,z=0,rate=None,tag='manual'):
        if getattr(self,'dibujo_activo',False) and command==0x09:
            self.log('SEGURIDAD: pulso punzón rechazado en modo dibujo')
            return False
        if command==0x08 and not tag.startswith('dibujo_'):
            self.log('SEGURIDAD: servo exclusivo de DIBUJO; orden externa bloqueada')
            return False
        return super().send(command,x,y,z,rate,tag)

    def _tab_asistente_ia(self):
        """V39: chat en módulo independiente; no modifica las rutinas de impresión V37."""
        tab=ttk.Frame(self.tabs,padding=10)
        self.tab_ia=tab
        self.tabs.add(tab,text='Miku · Asistente IA')
        from miku_conversacional_v39 import construir
        construir(self,tab)

    def _ia_norm(self,texto):
        texto=(texto or '').strip().lower()
        texto=''.join(c for c in unicodedata.normalize('NFD',texto) if unicodedata.category(c)!='Mn')
        return re.sub(r'\s+',' ',texto)

    def _ia_responder(self,texto,hablar=True):
        self._ia_ultima_respuesta=texto
        self._ia_estado.set(texto)
        if hablar and self._ia_hablar.get():
            self.after(20,lambda t=texto:self._ia_hablar_respuesta(t))
        return texto

    def _ia_ejecutar_desde_ui(self):
        comando=self._ia_texto.get('1.0','end-1c').strip()
        if not comando:
            return self._ia_responder('Escribe una orden primero.',hablar=False)
        try:
            self._ia_interpretar_comando(comando)
        except Exception as exc:
            self._ia_responder('No pude completar la orden: '+str(exc),hablar=False)

    def _ia_poner_respuesta_en_editor(self):
        if not self._ia_ultima_respuesta:
            return
        if hasattr(self,'editor'):
            self.editor.delete('1.0','end')
            self.editor.insert('1.0',self._ia_ultima_respuesta)
            self.tabs.select(self.tab_braille)
            self._ia_responder('Coloqué la última respuesta en el editor Braille. Ahora puedes generar la vista previa o imprimir.',hablar=False)

    def _ia_hablar_respuesta(self,texto):
        # V41: la voz siempre pasa por el chat de Miku (Edge/Fish, reproducción interna,
        # sin abrir el reproductor de Windows).
        chat=getattr(self,'_miku_chat_v39',None)
        if chat is not None:
            chat._speak(texto)
            return
        clave=self.fish_api_key.get().strip()
        if not clave:
            self._ia_estado.set(self._ia_estado.get()+'\n\nFish Audio no se ejecutó porque falta la API key.')
            return
        try:
            url='https://api.fish.audio/v1/tts'
            payload={'text':texto,'format':'mp3'}
            ref=self.fish_voice_id.get().strip()
            if ref:
                payload['reference_id']=ref
            data=json.dumps(payload,ensure_ascii=False).encode('utf-8')
            req=urllib.request.Request(url,data=data,method='POST')
            req.add_header('Authorization','Bearer '+clave)
            req.add_header('Content-Type','application/json')
            req.add_header('model',self.fish_model.get().strip() or 's3-pro-free')
            with urllib.request.urlopen(req,timeout=60) as resp:
                audio=resp.read()
            destino=Path(tempfile.gettempdir())/'plotter_braille_fish_tts.mp3'
            destino.write_bytes(audio)
            try:
                if sys.platform.startswith('win'):
                    os.startfile(str(destino))
                elif sys.platform=='darwin':
                    subprocess.Popen(['open',str(destino)])
                else:
                    subprocess.Popen(['xdg-open',str(destino)])
                self._ia_estado.set(self._ia_estado.get()+f'\n\nFish Audio generó audio en: {destino}')
            except Exception:
                self._ia_estado.set(self._ia_estado.get()+f'\n\nFish Audio generó audio en: {destino} (ábrelo manualmente si tu sistema no lo reprodujo solo).')
        except urllib.error.HTTPError as exc:
            detalle=exc.read().decode('utf-8','ignore')
            self._ia_estado.set(self._ia_estado.get()+f'\n\nError Fish Audio HTTP {exc.code}: {detalle[:260]}')
        except Exception as exc:
            self._ia_estado.set(self._ia_estado.get()+f'\n\nError Fish Audio: {exc}')

    def _ia_aliases_parametros(self):
        return {
            'margen x':'margen_x','margen horizontal':'margen_x','margen braille x':'margen_x',
            'margen y':'margen_y','margen vertical':'margen_y','margen braille y':'margen_y',
            'separacion puntos':'separacion_puntos','separacion de puntos':'separacion_puntos',
            'avance celda':'avance_celda','avance de celda':'avance_celda',
            'avance linea':'avance_linea','avance de linea':'avance_linea',
            'ancho':'ancho','alto':'alto','ancho area':'ancho','alto area':'alto',
            'ancho hoja':'hoja_ancho','alto hoja':'hoja_alto',
            'micropasos x':'micropasos_x','micropasos y':'micropasos_y',
            'duracion punzon':'duracion_punzon','pulso punzon':'duracion_punzon',
            'recuperacion punzon':'recuperacion_punzon','espera punzon':'recuperacion_punzon',
            'paso relieve':'dib_paso_relieve','separacion relieve':'dib_paso_relieve',
            'margen dibujo x':'dib_margen_x','margen relieve x':'dib_margen_x',
            'margen dibujo y':'dib_margen_y','margen relieve y':'dib_margen_y',
            'margen dibujo':'dib_margen','margen interno dibujo':'dib_margen',
            'simplificacion':'dib_simplificacion','rayado':'dib_hatch','hatch':'dib_hatch',
            'umbral':'dib_umbral','relleno':'dib_pasos_relleno','pasos relleno':'dib_pasos_relleno',
            'velocidad jog':'velocidad_jog','jog mm':'jog_mm','distancia jog':'jog_mm',
            'velocidad braille':'velocidad_braille','velocidad dibujo':'dib_velocidad',
        }

    def _ia_validar_valor_parametro(self,clave,valor):
        if clave in ('velocidad_jog','velocidad_braille','dib_velocidad'):
            iv=int(round(valor))
            if not 0<=iv<=7: raise ValueError('La velocidad debe estar entre 0 y 7.')
            return str(iv)
        if clave=='duracion_punzon':
            iv=int(round(valor))
            if not 1<=iv<=1500: raise ValueError('El pulso del punzón debe estar entre 1 y 1500 ms.')
            return str(iv)
        if clave=='recuperacion_punzon':
            iv=int(round(valor))
            if not 100<=iv<=5000: raise ValueError('La recuperación del punzón debe estar entre 100 y 5000 ms.')
            return str(iv)
        if clave=='dib_paso_relieve' and not 0.5<=valor<=20:
            raise ValueError('El paso de relieve debe estar entre 0.5 y 20 mm.')
        if clave in ('micropasos_x','micropasos_y') and valor<=0:
            raise ValueError('Los micropasos por mm deben ser positivos.')
        if clave in ('ancho','alto','hoja_ancho','hoja_alto','avance_celda','avance_linea','separacion_puntos','jog_mm','dib_hatch','dib_pasos_relleno','dib_margen_x','dib_margen_y','dib_margen','dib_simplificacion','margen_x','margen_y') and valor<0:
            raise ValueError('Ese parámetro no puede ser negativo.')
        return f'{valor:g}'

    def _ia_aplicar_parametro(self,clave,valor):
        anterior=self.config_vars[clave].get()
        nuevo=self._ia_validar_valor_parametro(clave,valor)
        self.config_vars[clave].set(nuevo)
        try:
            self._geometry()
            if clave=='dib_paso_relieve':
                self._relieve_paso()
            if self._dibujo_trazos:
                self._dib_aplicar_editor(mostrar_error=False,actualizar_metricas=False)
                self._dib_solicitar_redibujado()
            if getattr(self,'editor',None) is not None and self.editor.get('1.0','end-1c').strip() and self.tab_braille is not None:
                try:self.preparar()
                except Exception:pass
            return anterior,nuevo
        except Exception:
            self.config_vars[clave].set(anterior)
            raise

    def _ia_parametro_por_texto(self,normalizado):
        alias=sorted(self._ia_aliases_parametros().items(),key=lambda kv: len(kv[0]),reverse=True)
        for nombre,clave in alias:
            if nombre in normalizado:
                return nombre,clave
        return None,None

    def _ia_mover_relativo_mm(self,dx_mm,dy_mm):
        if not self._ia_control_activo.get():
            raise ValueError('Activa «modo de control IA» antes de permitir movimientos.')
        if not self._ia_auto_movimientos.get():
            raise ValueError('La autoejecución de movimientos está desactivada.')
        if self.impresion_braille or self.dibujo_activo or self.job_running or self.pending:
            raise ValueError('Hay otra operación en curso; espera a que termine.')
        if self.serial_port is None:
            raise ValueError('Conecta la FPGA antes de mover.')
        if not self.position_known:
            raise ValueError('No hay referencia física activa. Primero fija el origen para poder validar límites.')
        sx=float(self.spm_x.get());sy=float(self.spm_y.get())
        dx=half_away(dx_mm*sx);dy=half_away(dy_mm*sy)
        if not dx and not dy:
            raise ValueError('El desplazamiento es menor que un micropaso; aumenta la distancia.')
        if not (-32768<=dx<=32767 and -32768<=dy<=32767):
            raise ValueError('El desplazamiento es demasiado grande para una sola orden.')
        self._validar_destino(self.pos_x+dx,self.pos_y+dy)
        # V45: una sola orden con X e Y juntos, igual que los botones diagonales (↙ X+ Y+, etc.).
        if not self.send(0x01,dx,dy,rate=int(self.velocidad_jog.get()),tag='ia_jog'):
            raise ValueError('No se pudo enviar la orden de movimiento.')
        return dx,dy

    def _ia_mover_por_ejes(self,dx,dy,tag):
        """V44: X y luego Y en órdenes separadas (como los botones manuales).
        Cada orden espera la respuesta de la FPGA; STOP cancela la secuencia."""
        pasos=[(x,y) for x,y in ((dx,0),(0,dy)) if x or y]
        if not pasos:return
        token=object();self._ia_secuencia=token
        def enviar(i):
            if getattr(self,'_ia_secuencia',None) is not token:return      # STOP o nueva orden
            if i>=len(pasos):
                self._ia_secuencia=None;return
            if self.pending or self.job_running or self.impresion_braille or self.dibujo_activo:
                self.after(60,lambda:enviar(i));return
            if not self.position_known or not self.motores_habilitados:
                self._ia_secuencia=None
                self.log('IA: movimiento interrumpido (sin referencia o motores deshabilitados).');return
            x,y=pasos[i]
            if not self.send(0x01,x,y,rate=int(self.velocidad_jog.get()),tag=tag):
                self._ia_secuencia=None
                self.log('IA: no se pudo enviar el movimiento del eje '+('X' if x else 'Y'));return
            self.after(80,lambda:enviar(i+1))
        enviar(0)

    def _imprimir_armado(self):
        """V42: imprime lo que Miku dejó listo (B3 o botón «Imprimir» del chat).
        Las comprobaciones físicas son las mismas de los botones originales."""
        modo=getattr(self,'_impresion_armada',None)
        chat=getattr(self,'_miku_chat_v39',None)
        def decir(t):
            if chat is not None:chat._append('Miku',t);chat._speak(t)
            else:self.log(t)
        if modo=='braille':
            if not self.paginas and not self.editor.get('1.0','end-1c').strip():
                return decir('No hay texto Braille preparado. Dime qué quieres escribir ♪')
            decir('¡Imprimiendo Braille!' if not self._esperando_hoja else '¡Reanudando con la siguiente hoja!')
            self.iniciar_braille()
        elif modo=='relieve':
            if not self._dibujo_trazos:
                return decir('No hay dibujo en relieve cargado.')
            if self.herramienta_confirmada!='braille':
                return decir('Primero confirma que el punzón está instalado. Dime «confirma la herramienta».')
            decir('¡Imprimiendo el relieve!')
            self._iniciar_relieve(desde_boton=True)
        else:
            decir('Todavía no hay nada listo para imprimir. Pídeme un texto en Braille o un dibujo en relieve.')

    def _repintar_pestana_visible(self):
        try:
            actual=self.tabs.select()
            if actual==str(getattr(self,'tab_braille','')) and self.paginas:
                self._mostrar_hoja(self.hoja_vista)
            elif actual==str(getattr(self,'tab_dibujo','')) and self._dibujo_trazos:
                self._dib_solicitar_redibujado()
        except Exception:
            pass

    @staticmethod
    def _figura_puntos(figura):
        """V43: contorno de la figura con Y hacia ARRIBA (como el editor), centrado en 0,0."""
        tau=2*math.pi
        def poligono(n,r=1.0,a0=math.pi/2):
            return [(r*math.cos(a0+i*tau/n),r*math.sin(a0+i*tau/n)) for i in range(n)]
        if figura=='estrella':
            pts=[((1.0 if i%2==0 else 0.42)*math.cos(math.pi/2+i*math.pi/5),
                  (1.0 if i%2==0 else 0.42)*math.sin(math.pi/2+i*math.pi/5)) for i in range(10)]
        elif figura=='circulo':
            pts=poligono(96)
        elif figura=='cuadrado':
            pts=[(-1,-1),(1,-1),(1,1),(-1,1)]
        elif figura=='rectangulo':
            pts=[(-1,-0.6),(1,-0.6),(1,0.6),(-1,0.6)]
        elif figura=='triangulo':
            pts=poligono(3)
        elif figura=='rombo':
            pts=[(0,1),(0.7,0),(0,-1),(-0.7,0)]
        elif figura in ('pentagono','hexagono','octagono'):
            pts=poligono({'pentagono':5,'hexagono':6,'octagono':8}[figura])
        elif figura=='corazon':
            pts=[]
            for i in range(120):
                t=i*tau/120
                pts.append((16*math.sin(t)**3,13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t)))
        elif figura=='flor':
            pts=[((0.62+0.38*math.cos(5*t))*math.cos(t),(0.62+0.38*math.cos(5*t))*math.sin(t))
                 for t in (i*tau/200+math.pi/2 for i in range(200))]
        elif figura=='luna':
            ext=[(math.cos(math.radians(a)),math.sin(math.radians(a))) for a in range(60,301,4)]
            cx,ri=0.9,math.hypot(0.5-0.9,0.866)
            a1=math.degrees(math.atan2(-0.866,0.5-cx))%360;a2=math.degrees(math.atan2(0.866,0.5-cx))
            pasos=40
            inte=[(cx+ri*math.cos(math.radians(a1+(a2-a1)*k/pasos)),ri*math.sin(math.radians(a1+(a2-a1)*k/pasos)))
                  for k in range(pasos+1)]
            pts=ext+inte
        else:
            raise ValueError('Figura no disponible: '+str(figura))
        return pts+[pts[0]]

    def _ia_crear_figura(self,figura='estrella',lado_mm=50.0,centrada=True):
        """Crea una figura vectorial para el dibujo en relieve (no necesita imagen)."""
        from dibujo_v12 import TrazoDibujo,validar_trazos
        lado=max(5.0,float(lado_mm))
        pts=self._figura_puntos(figura)
        xs=[p[0] for p in pts];ys=[p[1] for p in pts]
        minx,maxx,miny,maxy=min(xs),max(xs),min(ys),max(ys)
        k=lado/max(maxx-minx,maxy-miny)
        pts=[((maxx-px)*k,(py-miny)*k) for px,py in pts]   # el editor mide X desde la derecha
        ancho=(maxx-minx)*k;alto=(maxy-miny)*k
        geo=self._geometry()
        x=(geo.hoja_ancho-ancho)/2;y=(geo.alto-geo.hoja_alto)+(geo.hoja_alto-alto)/2
        tr=TrazoDibujo([(x+px,y+py) for px,py in pts])
        validar_trazos([tr],geo.ancho,geo.alto,float(self.spm_x.get()),float(self.spm_y.get()))
        self._dib_base=[TrazoDibujo(list(tr.puntos))]
        self._dib_original_base=[]
        self._dib_vista='resultado'
        self._dib_archivo.set(f'{figura.capitalize()} generada por Miku ({lado:g} mm)')
        self._dib_inicializar_editor()
        # Si no cabe en el área útil, se ajusta en lugar de fallar.
        try:
            geo2,mx,my=self._relieve_util()
            cabe=ancho<=geo2.hoja_ancho-2*mx+1e-6 and alto<=geo2.hoja_alto-2*my+1e-6
        except Exception:
            cabe=True
        self._relieve_ubicar(not cabe if centrada else True)
        self._dib_actualizar_estadisticas()
        self._redibujar_dibujo()
        self.tabs.select(self.tab_dibujo)
        self.after(120,self._dib_solicitar_redibujado)
        return lado

    def _ia_crear_estrella(self,lado_mm=50.0,centrada=True):
        return self._ia_crear_figura('estrella',lado_mm,centrada)

    def _ia_extraer_texto_braille(self,comando):
        m=re.search(r'(?:braille|texto braille)(?:[: ]+| en modo texto braille )(.+)',comando,re.I|re.S)
        if m:
            return m.group(1).strip(' .')
        m=re.search(r'(?:imprime|imprimir|genera(?:r)?(?: la)? vista previa(?: de)?)(.+)',comando,re.I|re.S)
        if m:
            return m.group(1).strip(' .')
        raise ValueError('No pude extraer el texto Braille de la orden.')

    def _ia_preparar_braille(self,texto,imprimir=False):
        self.editor.delete('1.0','end')
        self.editor.insert('1.0',texto)
        self.tabs.select(self.tab_braille)
        if not self.preparar():
            raise ValueError('No se pudo generar la vista previa Braille.')
        if imprimir:
            if self.herramienta_confirmada!='braille':
                raise ValueError('La herramienta Braille no está confirmada. Confírmala físicamente y vuelve a pedir la impresión.')
            if self.serial_port is None:
                raise ValueError('Conecta la FPGA antes de imprimir.')
            if not self.position_known:
                raise ValueError('Primero referencia el origen físico antes de imprimir.')
            self.imprimir_braille()
            return self._ia_responder(f'Generé la vista previa del texto Braille «{texto}» y lancé la impresión. Si cambias de pestaña, la vista previa ya quedó cargada.',hablar=True)
        return self._ia_responder(f'Generé la vista previa del texto Braille «{texto}». Si ahora entras al modo Braille, la vista previa ya estará ahí.',hablar=True)

    def _ia_preparar_estrella(self,lado,imprimir=False):
        lado=self._ia_crear_estrella(lado,centrada=True)
        if imprimir:
            if self.herramienta_confirmada!='braille':
                raise ValueError('El punzón Braille no está confirmado. Confirma físicamente la herramienta antes de imprimir relieve.')
            if self.serial_port is None:
                raise ValueError('Conecta la FPGA antes de imprimir el relieve.')
            if not self.position_known:
                raise ValueError('Primero referencia el origen físico antes de imprimir el relieve.')
            self._iniciar_relieve()
            return self._ia_responder(f'Generé una estrella de {lado:g} mm en relieve, centrada en la hoja, y lancé la impresión. La vista previa ya quedó cargada en la pestaña de dibujo.',hablar=True)
        return self._ia_responder(f'Generé una estrella de {lado:g} mm en relieve y dejé la vista previa lista en la pestaña de dibujo.',hablar=True)

    def _ia_interpretar_comando(self,comando):
        bruto=comando.strip()
        n=self._ia_norm(bruto)

        # 1) movimiento manual en lenguaje natural
        patrones=[
            r'mueve\s+([-+]?\d+(?:[.,]\d+)?)\s*mm\s+en\s*([xy])\s*([+-])',
            r'mueve\s*([xy])\s*([+-])\s*([-+]?\d+(?:[.,]\d+)?)\s*mm',
        ]
        for patron in patrones:
            m=re.search(patron,n)
            if m:
                if patron==patrones[0]:
                    dist=float(m.group(1).replace(',','.')); eje=m.group(2); signo=m.group(3)
                else:
                    eje=m.group(1); signo=m.group(2); dist=float(m.group(3).replace(',','.'))
                dist=abs(dist) * (1 if signo=='+' else -1)
                dx=dist if eje=='x' else 0.0
                dy=dist if eje=='y' else 0.0
                self._ia_mover_relativo_mm(dx,dy)
                return self._ia_responder(f'Movimiento enviado: {dx:g} mm en X y {dy:g} mm en Y. Se respetaron los límites configurados.',hablar=True)

        # 2) texto Braille
        if ('braille' in n or 'texto' in n) and any(w in n for w in ('imprime','imprimir','vista previa','previsualiza','genera')):
            texto=self._ia_extraer_texto_braille(bruto)
            return self._ia_preparar_braille(texto,imprimir=('imprime' in n or 'imprimir' in n))

        # 3) estrella en relieve
        if 'estrella' in n and ('relieve' in n or 'dibujo' in n or 'imprime' in n or 'vista previa' in n or 'genera' in n):
            m=re.search(r'(\d+(?:[.,]\d+)?)\s*mm',n)
            lado=float(m.group(1).replace(',','.')) if m else 50.0
            return self._ia_preparar_estrella(lado,imprimir=('imprime' in n or 'imprimir' in n))

        # 4) vista previa del Braille actual
        if 'vista previa' in n and 'braille' not in n and 'estrella' not in n:
            if self.tabs.index(self.tabs.select())==self.tabs.index(self.tab_dibujo) and self._dibujo_trazos:
                self._redibujar_dibujo()
                return self._ia_responder('Actualicé la vista previa del dibujo/relieve actual. Si cambias a la pestaña de dibujo, ya estará visible.',hablar=True)
            if self.editor.get('1.0','end-1c').strip() and self.preparar():
                self.tabs.select(self.tab_braille)
                return self._ia_responder('Regeneré la vista previa Braille del texto actual. Al abrir esa pestaña ya la verás lista.',hablar=True)

        # 5) cambios de parámetros
        nombre,clave=self._ia_parametro_por_texto(n)
        if clave:
            m=re.search(r'(?:pon|cambia|ajusta|configura|establece|modifica|fija) .*?([-+]?\d+(?:[.,]\d+)?)',n)
            rel=None
            if m:
                valor=float(m.group(1).replace(',','.'))
            else:
                m2=re.search(r'(aumenta|incrementa|sube|disminuye|reduce|baja).*?([-+]?\d+(?:[.,]\d+)?)',n)
                if not m2:
                    raise ValueError('Encontré el parámetro, pero no el valor numérico.')
                delta=float(m2.group(2).replace(',','.'))
                if m2.group(1) in ('disminuye','reduce','baja'):
                    delta*=-1
                actual=float(str(self.config_vars[clave].get()).replace(',','.'))
                valor=actual+delta
            anterior,nuevo=self._ia_aplicar_parametro(clave,valor)
            return self._ia_responder(f'Cambié {nombre} ({clave}) de {anterior} a {nuevo}.',hablar=True)

        # 6) origen / ayuda
        if 'origen' in n and any(w in n for w in ('ir','ve','regresa','regresar')):
            dx_mm=-(self.pos_x/float(self.spm_x.get()))
            dy_mm=-(self.pos_y/float(self.spm_y.get()))
            self._ia_mover_relativo_mm(dx_mm,dy_mm)
            return self._ia_responder('Ordené el regreso a (0,0) usando la referencia actual y respetando los límites.',hablar=True)

        raise ValueError('No entendí la orden. Prueba con: «mueve 5 mm en Y+», «genera la vista previa en modo texto braille hola», «imprime en modo texto braille hola» o «genera una estrella de 50 mm en relieve».')

    def connect(self):
        self._cancelar_esperas_braille()
        self.impresion_braille=False
        self.motores_habilitados=False
        super().connect()

    def emergency(self,command):
        self._ia_secuencia=None          # V44: cancela movimientos de Miku pendientes
        self._cancelar_esperas_braille()
        if self.impresion_braille:self._marcar_interrupcion()
        self.dibujo_activo=False
        if hasattr(self,'_dibujar_after') and self._dibujar_after:
            self.after_cancel(self._dibujar_after);self._dibujar_after=None
        self.impresion_braille=False
        self.motores_habilitados=False if command==0x04 else self.motores_habilitados
        super().emergency(command)

    def poll(self):
        super().poll()
        if self.impresion_braille and (not self.position_known or self.serial_port is None):
            self._braille_fail('Comunicación o referencia perdida durante el trabajo; STOP y revisar antes de continuar.')

    def close(self):
        self._detener_braille_local()
        self._detener_animacion_dibujo()
        self.detener_animacion()
        if self.audio_stream is not None:
            try:
                self.audio_stream.stop()
                self.audio_stream.close()
            except Exception:
                pass
            self.audio_stream=None
        super().close()

if __name__=='__main__':
    # Tema visual AVANXE (solo apariencia). Si no está disponible, se abre la interfaz original.
    try:
        from tema_avanxe import ejecutar
    except Exception:
        BrailleApp().mainloop()
    else:
        ejecutar(BrailleApp)
