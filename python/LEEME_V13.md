# Plotter Braille + Dibujo V13 — Regreso automático y dictado optimizado

Se basa en V12. No se modifica la lógica RTL ni los comandos UART de V6.

## Cambios de finalización

- **Braille:** al terminar el último punto, con la posición aún referenciada, retorna de forma coordinada en X/Y al origen (0,0). Después manda al servo a reposo **solo si** el servo automático estaba habilitado. Punzón desactivado durante el regreso.
- **Dibujo:** al terminar todos los trazos y subir el plumón, retorna automáticamente a (0,0) mediante el DDA. Plumón permanece arriba.
- Se eliminaron las casillas de retorno opcional. No se realizan regresos automáticos después de STOP, error UART o pérdida de referencia. Antes de imprimir, debe haber origen físico seguro y trayectoria de retorno libre.
- El regreso automático **no es homing**: depende de la posición estimada.

## Dictado de voz

Hay un selector **Servicio de voz** en la pestaña Braille:

**Gemini rápido (predeterminado):** reutiliza la clave `GEMINI_API_KEY` o el campo de la aplicación; los audios de hasta 8 MiB (incluidas las grabaciones directas WAV mono 16 kHz) se envían directamente en un solo `generate_content()` síncrono. No se utiliza Batch ni se crea trabajo de cola. Para archivos más grandes se conserva `files.upload()` como alternativa. Mantiene modelos seleccionables y reintentos si Google devuelve 429/503. Puede seguir habiendo latencia por la red, capacidad o modelo.

**Google Cloud Speech-to-Text (opcional):** usa la API independiente Cloud Speech-to-Text para clips de **menos de 60 segundos**, en modo síncrono, idioma `es-MX` y puntuación automática. Necesita credenciales ADC, habilitar la API en Google Cloud, permisos y **revisar facturación**; la API key de AI Studio **no** sirve para este proveedor. Usa `google-cloud-speech` y un proyecto Cloud propio. Puede ser más ágil en ciertos audios, pero no se garantiza menor latencia. Si el archivo no es WAV mono PCM 16 kHz, el programa requiere FFmpeg instalado para convertirlo.

Instalación opcional:

```powershell
python -m pip install -r requirements_cloud_opcional.txt
gcloud auth application-default login
```

También hace falta crear o seleccionar un proyecto en Google Cloud y habilitar Cloud Speech-to-Text (puede tener cargos). No pases claves de servicio por la conversación ni las guardes en el repositorio.

### Lo que NO cambia

- El micrófono ya grababa a **16,000 Hz, mono, PCM de 16 bits**, así que no hemos tenido que cambiar esa parte.
- No se añade Google Cloud StreamingRecognize (transcripción palabra a palabra): esta V13 opera con audios completos al pulsar **Detener y transcribir**.
- La selección de región de Cloud Speech-to-Text no se automatiza; esta implementación utiliza el cliente síncrono por defecto. El modelo Gemini tampoco permite inferir una región próxima solo por elegir AI Studio.
- OCR/PDF, conversor Braille, optimizador de dibujo V7.3, animaciones sin FPGA, calibración y controles manuales siguen intactos.

## Arranque Windows

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe aplicacion_braille.py
```

Se retiró `vpype-cli>=1.13` del `requirements.txt`: no existe como paquete separado de la instalación `vpype` en este proyecto.

## Seguridad y validación

Validado: compilación Python, pruebas heredadas de Braille/UART y V12, prueba simulada de envío corto Gemini (sin `files.upload`). Falta validar la API real Cloud, la red de Gemini y secuencia de retorno real de FPGA con servos y herramientas montadas. La posición se estima, no se mide; sin finales de carrera ni homing debe comprobarse físicamente el recorrido y liberar la trayectoria de regreso.
