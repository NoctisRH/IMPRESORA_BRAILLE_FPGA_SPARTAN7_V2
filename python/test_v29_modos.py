"""Pruebas sin FPGA de V29. Ejecutar en entorno con Tk/Xvfb."""
from types import SimpleNamespace
from aplicacion_braille import BrailleApp
from braille_motor import Punto, Plan

app=BrailleApp()
try:
    assert not hasattr(app,'servo_automatico')
    assert app.config_vars['duracion_punzon'].get()
    # Casilla de seguridad no es un test del mecanismo ni requisito para pulsos cortos
    app.config_vars['duracion_punzon'].set('50')
    assert app._duraciones_punzon()[0]==50
    app.config_vars['duracion_punzon'].set('250')
    from unittest.mock import patch
    with patch('aplicacion_braille.messagebox.askyesno',return_value=False):
        try:app._duraciones_punzon()
        except ValueError as e:assert 'cancelado' in str(e)
        else:raise AssertionError('No se protegió el pulso largo')
    with patch('aplicacion_braille.messagebox.askyesno',return_value=True) as dialogo:
        assert app._duraciones_punzon()[0]==250
        assert dialogo.call_count==1
    assert app.pulso_largo_verificado.get()
    assert app._duraciones_punzon()[0]==250

    # La prueba de punzón NO debe enviar comando 0x08 del servo.
    calls=[]
    app.send=lambda cmd,*a,**kw: calls.append((cmd,a,kw)) or True
    app.herramienta_confirmada='braille'
    app.pending=None;app.job_running=False;app.impresion_braille=False;app.dibujo_activo=False
    app.serial_port=object()  # V30: la prueba REAL exige FPGA conectada
    app._punch_setup()
    assert [c[0] for c in calls]==[0x09],calls

    # Braille también solo envía movimiento 0x01 y pulso 0x09,
    # sin ensayo previo, conservando el retardo tras confirmar pulso.
    calls.clear()
    app.serial_port=object();app.position_known=True;app.motores_habilitados=True
    app.plan=Plan([['1']],[Punto(10,10,0,0,1)],'⠁',1,1)
    app._gcode_plan=True
    app._validate_plan=lambda plan:None
    app._validar_destino=lambda x,y:None
    app.pos_x=0;app.pos_y=0
    app.iniciar_braille()
    assert app.impresion_braille
    assert calls and calls[0][0]==0x01,calls
    assert not any(cmd==0x08 for cmd,a,kw in calls)
    calls.clear()
    app._on_braille_response(0x01,0,0,0,'braille_move')
    # manually call callback: Tk uses timer, we invoke pulse directly for deterministic testing
    app._cancelar_esperas_braille()
    app._braille_pulse()
    assert calls and calls[-1][0]==0x09
    app.paso_braille=0
    app._on_braille_response(0x09,0,0,0,'braille_punch')
    assert app.paso_braille==1 and app._braille_recovery_id is not None
    app._cancelar_esperas_braille()
    app.impresion_braille=False
    # Draw calibration values remain after mode switches; no requirement to retest.
    app.config_vars['dib_servo_arriba'].set('102')
    app.config_vars['dib_servo_abajo'].set('38')
    app.herramienta_confirmada='dibujo'
    assert (app.config_vars['dib_servo_arriba'].get(),app.config_vars['dib_servo_abajo'].get())==('102','38')
    print('OK V29: Braille sin servo, prueba opcional, seguridad pulso largo, recuperación y valores dibujo')
finally:
    app.destroy()
