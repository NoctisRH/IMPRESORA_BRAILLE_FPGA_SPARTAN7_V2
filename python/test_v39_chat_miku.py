"""Pruebas de V39; ejecutar con xvfb-run -a python test_v39_chat_miku.py (Linux)."""
from miku_conversacional_v39 import local_plan, validate_actions
import tkinter.messagebox as mb
mb.showerror=lambda *x,**k: None
mb.showwarning=lambda *x,**k: None
mb.showinfo=lambda *x,**k: None
from aplicacion_braille import BrailleApp

a=BrailleApp()
a._ia_control_activo.set(True)
c=a._miku_chat_v39
query='Cambia la hoja a 170 mm de ancho y prepara una estrella de 4 cm en relieve.'
acts=validate_actions(local_plan(query))
assert len(acts)==2 and acts[0]['value']==170 and acts[1]['size_mm']==40
c._propose(acts,'test');c.apply()
assert a.config_vars['hoja_ancho'].get()=='160' and not a._dibujo_trazos
# Emulación de una máquina cuyo área ya fue calibrada a 180 mm; la IA NO cambia límites.
a.config_vars['ancho'].set('180')
c._propose(acts,'test');c.apply()
assert a.config_vars['hoja_ancho'].get()=='170'
assert a._dibujo_trazos and not a._relieve_fuera_de_hoja()
c._propose(validate_actions(local_plan('genera la vista previa en modo texto braille hola')),'test');c.apply()
assert a.plan is not None and a.editor.get('1.0','end-1c')=='hola'
assert local_plan('mueve 5 mm en y+')[0]['dy']==5
try: a._ia_mover_relativo_mm(0,5)
except ValueError: pass
else: raise AssertionError('JOG sin FPGA no debería funcionar')
a.destroy()
print('V39 OK: chat, orden compuesta, límites, estrella, Braille y bloqueo de JOG sin FPGA')
