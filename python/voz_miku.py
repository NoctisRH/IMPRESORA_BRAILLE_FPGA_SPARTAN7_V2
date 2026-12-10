"""V41 — Voz de Miku: síntesis (Edge TTS gratis o Fish Audio) y reproducción INTERNA.

- Nunca abre el reproductor de Windows: en Windows usa MCI (winmm), que reproduce
  MP3/WAV en segundo plano sin ventana. Fuera de Windows intenta ffplay/aplay.
- La configuración de voz (motor, voz, tono, Fish key/modelo/voice id) se guarda
  en la carpeta del usuario: ~/.plotter_braille_voz.json (no dentro del proyecto).

Motores:
    'edge'  Microsoft Edge TTS (pip install edge-tts). Gratis, sin clave, ~1 s.
    'fish'  Fish Audio (API REST, requiere clave). Más expresivo, más lento.
    'nada'  Sin voz.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

ARCHIVO = Path.home() / '.plotter_braille_voz.json'
CARPETA = Path(tempfile.gettempdir()) / 'plotter_braille_voz'

PREDETERMINADO = {
    'motor': 'edge',
    'edge_voz': 'es-MX-DaliaNeural',
    'edge_tono': '+25',          # Hz: más agudo = más «anime»
    'edge_velocidad': '+8',      # %
    'fish_key': '',
    'fish_modelo': 's3-pro-free',
    'fish_voz': '',
}
VOCES_EDGE = ['es-MX-DaliaNeural', 'es-MX-RenataNeural', 'es-MX-NuriaNeural', 'es-ES-ElviraNeural',
              'es-AR-ElenaNeural', 'es-CO-SalomeNeural', 'ja-JP-NanamiNeural']


def cargar():
    datos = dict(PREDETERMINADO)
    try:
        guardado = json.loads(ARCHIVO.read_text(encoding='utf-8'))
        if isinstance(guardado, dict):
            datos.update({k: str(v) for k, v in guardado.items() if k in PREDETERMINADO})
    except (FileNotFoundError, ValueError, OSError):
        pass
    return datos


def guardar(datos):
    try:
        ARCHIVO.write_text(json.dumps({k: str(datos.get(k, '')) for k in PREDETERMINADO},
                                      ensure_ascii=False, indent=1), encoding='utf-8')
        try:
            os.chmod(ARCHIVO, 0o600)
        except OSError:
            pass
        return True
    except OSError:
        return False


def preparar_texto(texto, limite=420):
    """Quita símbolos que se leen mal y recorta a una o dos frases para que hable rápido."""
    t = ' '.join(str(texto).replace('*', ' ').replace('#', ' ').replace('`', ' ').split())
    if len(t) <= limite:
        return t
    corte = max(t.rfind('. ', 0, limite), t.rfind('! ', 0, limite), t.rfind('? ', 0, limite))
    return t[:corte + 1] if corte > 60 else t[:limite]


def _ruta(ext):
    CARPETA.mkdir(parents=True, exist_ok=True)
    # Alterna dos nombres para no escribir sobre el archivo que aún suena.
    _ruta.n = (getattr(_ruta, 'n', 0) + 1) % 2
    return CARPETA / f'miku_{_ruta.n}.{ext}'


def _signo(v, unidad):
    v = str(v).strip().replace(unidad, '') or '0'
    if not v.startswith(('+', '-')):
        v = '+' + v
    return v + unidad


def sintetizar_edge(texto, cfg):
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError('Falta edge-tts. Instálalo con:  py -3.12 -m pip install edge-tts') from exc
    destino = _ruta('mp3')
    com = edge_tts.Communicate(texto, cfg.get('edge_voz') or 'es-MX-DaliaNeural',
                               rate=_signo(cfg.get('edge_velocidad', '0'), '%'),
                               pitch=_signo(cfg.get('edge_tono', '0'), 'Hz'))
    asyncio.run(com.save(str(destino)))
    return destino


def sintetizar_fish(texto, cfg):
    clave = cfg.get('fish_key', '').strip()
    if not clave:
        raise RuntimeError('Falta la API key de Fish Audio.')
    cuerpo = {'text': texto, 'format': 'mp3'}
    if cfg.get('fish_voz', '').strip():
        cuerpo['reference_id'] = cfg['fish_voz'].strip()
    req = urllib.request.Request('https://api.fish.audio/v1/tts', method='POST',
                                 data=json.dumps(cuerpo, ensure_ascii=False).encode())
    for k, v in (('Authorization', 'Bearer ' + clave), ('Content-Type', 'application/json'),
                 ('model', cfg.get('fish_modelo') or 's3-pro-free')):
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=40) as resp:
        audio = resp.read()
    destino = _ruta('mp3')
    destino.write_bytes(audio)
    return destino


def sintetizar(texto, cfg):
    motor = cfg.get('motor', 'edge')
    texto = preparar_texto(texto)
    if not texto or motor == 'nada':
        return None
    if motor == 'fish':
        return sintetizar_fish(texto, cfg)
    return sintetizar_edge(texto, cfg)


class Reproductor:
    """Reproduce sin abrir programas externos. Llamar desde el hilo de Tk."""

    ALIAS = 'miku_voz'

    def __init__(self):
        self._proc = None

    def detener(self):
        if sys.platform.startswith('win'):
            try:
                import ctypes
                ctypes.windll.winmm.mciSendStringW(f'close {self.ALIAS}', None, 0, None)
            except Exception:
                pass
        if self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None

    def reproducir(self, ruta):
        self.detener()
        ruta = str(ruta)
        if sys.platform.startswith('win'):
            import ctypes
            mci = ctypes.windll.winmm.mciSendStringW
            tipo = 'mpegvideo' if ruta.lower().endswith('.mp3') else 'waveaudio'
            if mci(f'open "{ruta}" type {tipo} alias {self.ALIAS}', None, 0, None) == 0:
                mci(f'play {self.ALIAS}', None, 0, None)
                return True
            if ruta.lower().endswith('.wav'):
                import winsound
                winsound.PlaySound(ruta, winsound.SND_FILENAME | winsound.SND_ASYNC)
                return True
            return False
        for cmd in (['ffplay', '-nodisp', '-autoexit', '-loglevel', 'quiet', ruta],
                    ['mpg123', '-q', ruta], ['afplay', ruta]):
            if shutil.which(cmd[0]):
                self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
        return False


def hablar(app, texto, cfg, reproductor, al_error=None):
    """Sintetiza en un hilo y reproduce en el hilo de Tk. No bloquea la interfaz."""
    def trabajo():
        try:
            ruta = sintetizar(texto, cfg)
            if ruta is not None:
                app.after(0, lambda: reproductor.reproducir(ruta))
        except Exception as exc:
            msg = str(exc)
            if al_error:
                app.after(0, lambda: al_error(msg))
    threading.Thread(target=trabajo, daemon=True).start()
