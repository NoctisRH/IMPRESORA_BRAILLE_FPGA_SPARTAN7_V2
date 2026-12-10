"""Pruebas puras del receptor de eventos de botones sobre protocolo 5A STATUS."""
from core_v6 import Panel

class Puerto:
    def __init__(self, datos):self.datos=bytearray(datos)
    @property
    def in_waiting(self):return len(self.datos)
    def read(self,n):
        b=bytes(self.datos[:n]);del self.datos[:n];return b

class Simulador:
    poll=Panel.poll
    def __init__(self,datos,pending=None):
        self.serial_port=Puerto(datos);self.pending=pending
        self.rx_buf=bytearray();self.deadline=999999999999.0
        self.events=[];self.scheduled=[];self.loglines=[]
        self.position_known=True;self.pos_x=10;self.pos_y=10
        self.job_running=False;self.queue=[]
        class Var:
            def set(self,v):pass
        self.state_var=Var();self.pos_var=Var()
    def on_button_event(self,code):self.events.append(code)
    def after(self,delay,callback):
        if delay==0:callback()
        else:self.scheduled.append(callback)
    def log(self,msg):self.loglines.append(msg)

r=Simulador([0x5A,0xB1,0x5A,0xB2,0x5A,0xB3]);r.poll()
assert r.events==[0xB1,0xB2,0xB3],r.events
assert r.pending is None
r=Simulador([0x5A,0xB1,0x5A,0x00],(0x01,5,0,'manual'));r.poll()
assert r.events==[0xB1] and r.pos_x==15 and r.pending is None
r=Simulador([0x5A,0xB3,0x5A,0xB3]);r.poll();assert len(r.events)==2
print('OK V21: eventos sin orden pendiente, con respuesta normal intercalada, duplicados visibles')
