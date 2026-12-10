"""V40: diálogo sin acciones, reglas seguras, y operaciones de V39 conservadas."""
import tkinter.messagebox as mb
mb.showerror=lambda *a,**k:None
mb.showwarning=lambda *a,**k:None
mb.showinfo=lambda *a,**k:None
from miku_conversacional_v39 import local_chat_reply,local_plan,validate_actions
from aplicacion_braille import BrailleApp
assert 'Hola' in local_chat_reply('Hola, ¿me escuchas?')
assert 'Miku' in local_chat_reply('Hola, ¿cómo te llamas?')
assert 'Spartan-6' in local_chat_reply('Háblame acerca del proyecto')
assert local_plan('Hola hola')==[]
assert local_plan('Hola, ¿cómo te llamas?')==[]
app=BrailleApp(); c=app._miku_chat_v39
c.use_gemini.set(False)
for cmd in ('Hola hola','Hola, ¿cómo te llamas?','Háblame acerca del proyecto'):
    c.prompt.insert(0,cmd);c.submit()
    assert not c.actions
    assert 'Conversación normal' in c.summary.get()
assert 'Miku' in c.history.get('1.0','end')
a=validate_actions(local_plan('Cambia la hoja a 170 mm de ancho y prepara una estrella de 4 cm en relieve.'))
assert len(a)==2 and a[0]['value']==170 and a[1]['size_mm']==40
assert c._preflight is not None
app.destroy()
print('V40 OK: conversación sin órdenes y planificador V39 conservado')
