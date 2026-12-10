"""Avisos de voz (Kasane Teto) para la aplicación Braille + Dibujo.

No modifica ninguna función original. Funciona así:
- iniciar_audio (botón «Grabar voz» o B1 de la FPGA): primero suena
  «Iniciando grabación» y, cuando el audio termina, se llama a la función
  ORIGINAL para empezar a grabar (así el aviso no se cuela en la grabación).
- detener_audio (botón «Detener» o B2): se llama a la función ORIGINAL y,
  ya con el micrófono cerrado, suena «Finalizando grabación».
- Impresión Braille / dibujo (botón de la interfaz o B3): un vigilante de solo
  lectura detecta cuando empieza («Iniciando impresión») y cuando termina bien
  («Impresión terminada»). Si se detiene por STOP o error, no suena el final.

Windows: usa winsound (incluido en Python). Otros sistemas: sounddevice.
Si no hay audio disponible, la app funciona igual, solo que sin avisos.
"""
from __future__ import annotations

import queue
import threading
import tkinter as tk
import wave
from pathlib import Path

CARPETA = Path(__file__).resolve().parent / 'assets' / 'voz'
SONIDOS = {
    'iniciando_grabacion': 'iniciando_grabacion.wav',
    'finalizando_grabacion': 'finalizando_grabacion.wav',
    'iniciando_impresion': 'iniciando_impresion.wav',
    'impresion_terminada': 'impresion_terminada.wav',
    'cambio_de_hoja': 'cambio_de_hoja.wav',              # V32
    'reanudando_impresion': 'reanudando_impresion.wav',  # V32
}


def _reproducir_bloqueante(ruta: Path):
    try:
        import winsound
        winsound.PlaySound(str(ruta), winsound.SND_FILENAME | winsound.SND_NODEFAULT)
        return
    except ImportError:
        pass
    import numpy as np
    import sounddevice as sd
    with wave.open(str(ruta), 'rb') as wf:
        datos = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
        canales, tasa = wf.getnchannels(), wf.getframerate()
    if canales > 1:
        datos = datos.reshape(-1, canales)
    sd.play(datos, tasa, blocking=True)


class Reproductor:
    """Cola de sonidos en un hilo; nunca bloquea la interfaz."""

    def __init__(self, app):
        self.app = app
        self.cola = queue.Queue()
        self.hilo = threading.Thread(target=self._trabajar, daemon=True, name='AvisosVoz')
        self.hilo.start()

    def reproducir(self, nombre, al_terminar=None):
        ruta = CARPETA / SONIDOS.get(nombre, nombre)
        if not ruta.exists():
            if al_terminar:
                al_terminar()
            return
        self.cola.put((ruta, al_terminar))

    def _trabajar(self):
        while True:
            ruta, al_terminar = self.cola.get()
            try:
                _reproducir_bloqueante(ruta)
            except Exception as exc:
                print('Aviso de voz no reproducido:', exc)
            if al_terminar:
                try:
                    self.app.after(0, al_terminar)
                except Exception:
                    pass


class AvisosVozMixin:
    """Se combina con BrailleApp por herencia; llama siempre a las funciones originales."""

    def _voz_preparar(self):
        self._voz_activa = tk.BooleanVar(master=self, value=True)
        self._voz = Reproductor(self)
        self._voz_intro = False
        self._voz_cancelada = False
        self._voz_prev_braille = False
        self._voz_prev_dibujo = False

    def _voz_on(self):
        try:
            return bool(self._voz_activa.get())
        except Exception:
            return False

    # --- grabación ------------------------------------------------------------
    def iniciar_audio(self):
        if not hasattr(self, '_voz') or not self._voz_on():
            return super().iniciar_audio()
        if self._voz_intro:
            return                          # ya está sonando el aviso
        if getattr(self, 'audio_activo', False) or getattr(self, 'gemini_ocupado', False):
            return super().iniciar_audio()  # la original muestra su aviso
        self._voz_intro = True
        self._voz_cancelada = False
        try:
            self.voice_status.set('Escucha el aviso… la grabación empieza al terminar.')
        except Exception:
            pass
        self._voz.reproducir('iniciando_grabacion', self._voz_tras_intro)

    def _voz_tras_intro(self):
        self._voz_intro = False
        if self._voz_cancelada:
            self._voz_cancelada = False
            return
        if (getattr(self, 'impresion_braille', False) or getattr(self, 'dibujo_activo', False)
                or getattr(self, 'job_running', False)):
            return
        super().iniciar_audio()

    def detener_audio(self):
        if getattr(self, '_voz_intro', False):
            self._voz_cancelada = True      # se pulsó Detener durante el aviso
            try:
                self.voice_status.set('Grabación cancelada antes de empezar.')
            except Exception:
                pass
            return
        estaba = getattr(self, 'audio_activo', False)
        resultado = super().detener_audio()
        if estaba and hasattr(self, '_voz') and self._voz_on():
            self._voz.reproducir('finalizando_grabacion')
        return resultado

    # --- impresión / dibujo (solo lectura del estado) --------------------------
    def _voz_monitor(self):
        try:
            braille = bool(getattr(self, 'impresion_braille', False))
            dibujo = bool(getattr(self, 'dibujo_activo', False))
            if self._voz_on():
                if braille and not self._voz_prev_braille:
                    # V32: la hoja 2, 3... de un documento dice «Reanudando impresión».
                    if getattr(self, '_reanudando', False) and not getattr(self, '_trabajo_relieve', False):
                        self._voz.reproducir('reanudando_impresion')
                    else:
                        self._voz.reproducir('iniciando_impresion')
                if not braille and self._voz_prev_braille:
                    estado = self.status_braille.get() if hasattr(self, 'status_braille') else ''
                    if getattr(self, '_esperando_hoja', False):
                        self._voz.reproducir('cambio_de_hoja')
                    elif estado.startswith('Finalizados'):
                        self._voz.reproducir('impresion_terminada')
                if dibujo and not self._voz_prev_dibujo:
                    self._voz.reproducir('iniciando_impresion')
                if not dibujo and self._voz_prev_dibujo:
                    estado = self._dib_estado.get() if hasattr(self, '_dib_estado') else ''
                    if estado.startswith(('Dibujo terminado', 'Dibujo finalizado')):
                        self._voz.reproducir('impresion_terminada')
            self._voz_prev_braille = braille
            self._voz_prev_dibujo = dibujo
        except Exception:
            pass
        try:
            self.after(150, self._voz_monitor)
        except tk.TclError:
            pass
