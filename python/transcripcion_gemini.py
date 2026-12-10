"""Transcripción de audio al español mediante la API oficial Google GenAI.
El audio sale de la computadora hacia Google; la clave permanece en memoria.
"""
from pathlib import Path
import shutil
import tempfile
import time

MODELO_GEMINI = "gemini-3.5-flash"
EXTENSIONES_AUDIO = {".wav", ".mp3", ".m4a", ".webm", ".flac"}
TIPOS_AUDIO = {
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
    ".webm": "audio/webm", ".flac": "audio/flac",
}


def crear_cliente(api_key):
    if not api_key or not api_key.strip():
        raise ValueError("Introduce una clave API de Gemini válida.")
    from google import genai
    from google.genai import types
    return genai.Client(api_key=api_key.strip(), http_options=types.HttpOptions(timeout=60000))


def modelos_disponibles(api_key):
    """Devuelve los modelos del proyecto que admiten generateContent.
    IMPORTANTE: generateContent no garantiza compatibilidad con audio.
    """
    cliente = crear_cliente(api_key)
    try:
        modelos = []
        for m in cliente.models.list():
            acciones = getattr(m, "supported_actions", None) or []
            if "generateContent" in acciones:
                nombre = m.name.removeprefix("models/")
                if nombre and nombre not in modelos:
                    modelos.append(nombre)
        return modelos
    finally:
        cliente.close()


def _es_error_temporal(exc):
    codigo = getattr(exc, "code", None)
    try:
        if int(codigo) in (429, 500, 502, 503, 504):
            return True
    except (TypeError, ValueError):
        pass
    s = str(exc).upper()
    return any(m in s for m in ("503 UNAVAILABLE", "502 BAD_GATEWAY", "504 DEADLINE_EXCEEDED", "429 RESOURCE_EXHAUSTED"))


def _intentar(accion, progreso=None, etapa="Solicitud"):
    for intento in range(3):
        try:
            return accion()
        except Exception as exc:
            if not _es_error_temporal(exc) or intento == 2:
                raise
            espera = (2, 5)[intento]
            if progreso:
                progreso(f"{etapa}: error temporal; reintento {intento + 1}/2 en {espera} s...")
            time.sleep(espera)


def transcribir_audio(ruta, api_key, modelo=MODELO_GEMINI, progreso=None):
    ruta = Path(ruta)
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el audio: {ruta}")
    ext = ruta.suffix.lower()
    if ext not in EXTENSIONES_AUDIO:
        raise ValueError("Formato admitido: WAV, MP3, M4A, WEBM o FLAC.")
    if not ruta.stat().st_size:
        raise ValueError("El archivo de audio está vacío.")
    if not modelo or not modelo.strip():
        raise ValueError("Selecciona un modelo de Gemini.")

    cliente = crear_cliente(api_key)
    temporal = None
    archivo = None
    try:
        instrucciones = (
            "Transcribe fielmente este audio en español. Conserva palabras, "
            "nombres propios, números, tildes, letra ñ y puntuación natural. "
            "No traduzcas, no inventes, no resumas, no agregues explicaciones. "
            "Devuelve únicamente el texto transcrito."
        )
        # Para clips cortos evitamos la subida independiente con files.upload().
        # generate_content es una petición síncrona, NO una tarea Batch.
        if ruta.stat().st_size <= 8 * 1024 * 1024:
            from google.genai import types
            if progreso: progreso(f"Enviando audio corto directamente a {modelo}...")
            parte = types.Part.from_bytes(data=ruta.read_bytes(), mime_type=TIPOS_AUDIO[ext])
        else:
            temporal = tempfile.TemporaryDirectory(prefix="gemini_audio_")
            copia = Path(temporal.name) / ("audio" + ext)
            shutil.copyfile(ruta, copia)
            if progreso: progreso("Subiendo audio grande a Gemini...")
            archivo = _intentar(lambda: cliente.files.upload(file=str(copia)), progreso, "Subida")
            parte = archivo
        if progreso: progreso(f"Esperando transcripción síncrona de {modelo}...")
        respuesta = _intentar(
            lambda: cliente.models.generate_content(
                model=modelo.strip(), contents=[instrucciones, parte]
            ), progreso, "Transcripción"
        )
        texto = (getattr(respuesta, "text", None) or "").strip()
        if not texto:
            raise RuntimeError("Gemini no devolvió texto. Comprueba el audio y el modelo.")
        return texto
    finally:
        if archivo is not None:
            try:
                cliente.files.delete(name=archivo.name)
            except Exception:
                pass
        if temporal is not None:
            temporal.cleanup()
        cliente.close()
