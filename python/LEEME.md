# Plotter CNC Braille + Dibujo V14 — Gemini Live y Flash-Lite

## Qué cambió

- **Micrófono:** conexión en tiempo real a Gemini 3.5 Transcribe Live (`gemini-3.5-transcribe-live`). El audio mono PCM de 16 kHz se envía en fragmentos de ~100 ms y aparecen hipótesis parciales/finales durante el dictado.
- **Audio grabado:** transcripción convencional con Gemini Flash-Lite (`gemini-3.5-flash-lite` por defecto), con selector para otros modelos compatibles y envío directo de archivos cortos.
- **Se eliminó Google Cloud Speech-to-Text** de la interfaz y del proyecto; no requiere credenciales ADC ni el SDK `google-cloud-speech`.
- **Se mantiene el regreso automático a (0,0)** tras finalizar normalmente Braille o dibujo. NO se hace tras STOP, desconexión o pérdida de referencia.
- **Sin cambios en el bitstream V6** ni en comandos UART, motores, solenoide, servo, conversor Braille, optimizador V7.3 o simulaciones independientes.

## Preparación en Windows / Python 3.12

Dentro de la carpeta que contiene `aplicacion_braille.py`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe aplicacion_braille.py
```

**Nota:** se corrigió la dependencia errónea `vpype-cli`; solo se instala `vpype`.

## Dictado Live (micrófono)

1. Introduce la API key de Gemini (también admite la variable de entorno `GEMINI_API_KEY`).
2. Selecciona `Braille: teclado / voz / OCR`.
3. Pulsa **Iniciar dictado (Live)**. Una vez conectado, habla en español.
4. El texto parcial aparece en el editor y se actualiza mientras hablas. Las frases finales se consolidan al hacer pausas.
5. Pulsa **Detener dictado**. El sistema envía el fin de flujo y espera brevemente la respuesta final.
6. Revisa y corrige el texto; después genera la vista previa Braille. **La voz nunca inicia automáticamente una impresión física.**

El modelo Live usado es **fijo**: `gemini-3.5-transcribe-live`. No se debe elegir desde la lista de `generateContent`: utiliza otra API WebSocket y puede no figurar allí. Requiere acceso al modelo en tu proyecto, una conexión estable y respetar las cuotas/tarifas aplicables. Si Live devuelve un error de permisos/modelo, puedes utilizar un archivo grabado con Flash-Lite.

## Audio MP3/WAV/etc.

Pulsa **Abrir audio** y elige `gemini-3.5-flash-lite` en **Modelo para archivos de audio**. El archivo se transcribe mediante `generate_content()`. El modelo seleccionado no afecta el dictado Live. Gemini puede tardar o devolver errores 429/503 por cuotas/saturación; no equivale a una cola de trabajos Batch.

## Separación de herramientas

- **Braille:** servo de tensión + punzón en cada punto. Tiene vista previa y animación propia sin FPGA.
- **Dibujo:** servo que levanta/baja el plumón; el punzón está bloqueado. Tiene vista previa y animación propia sin FPGA.
- Ambos usan X/Y mediante UART hacia la FPGA V6; no se envía texto G-code directamente al hardware.

## Estado de validación

Se ejecutaron pruebas locales de sintaxis, las 13 pruebas de Braille/UART y las pruebas de G-code M3/M5. La interfaz se abrió sin hardware, y un simulador de sesión Live verificó la transmisión PCM, recepción de texto final y cierre de la conexión. **Aún falta una prueba real con tu API key y micrófono**, así como validación física de la V14 con la FPGA.

Referencia de protocolo Live: https://ai.google.dev/gemini-api/docs/live-api/live-transcribe
