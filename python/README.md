# Aplicación Python V48 · Plotter Braille + Relieve

Interfaz de escritorio (Tkinter) del Plotter Braille del Equipo 3. Usa el mismo protocolo UART V6 y el mismo bitstream que la carpeta [`../vhdl`](../vhdl/).

## Instalar y ejecutar (Windows, Python 3.12)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe aplicacion_braille.py
```

También puedes hacer doble clic en `iniciar_windows.bat`. Para el OCR de imágenes instala además Tesseract con el idioma español.

## Qué incluye

| Archivo | Función |
|:--|:--|
| `aplicacion_braille.py` | Programa principal: pestañas, impresión Braille en varias hojas, relieve, calibración y botones B1/B2/B3 |
| `core_v6.py` | Paquetes `A5 … XOR`, envío, respuestas `5A STATUS`, cola V6 y tiempos límite |
| `braille_motor.py` | Tabla Braille (`ALFABETO`), renglones, hojas, coordenadas con espejo y puntos de relieve |
| `miku_conversacional_v39.py`, `voz_miku.py` | Miku: Gemini, reglas locales, validación de acciones, modo automático y voz (Edge TTS o Fish Audio) |
| `panel_braille_cute.py`, `kit_cute.py`, `tema_avanxe.py` | Interfaz de la pestaña Braille y tema visual |
| `trayectorias.py`, `optimizacion_v65.py`, `rellenos_v74.py`, `dibujo_v12.py` | Imagen → trayectorias y orden del recorrido |
| `extraccion.py`, `transcripcion_gemini.py` | Texto desde PDF/OCR y voz a texto con Gemini |
| `test_*.py`, `pruebas_sin_fpga.py` | Pruebas sin la máquina conectada |
| `LEEME_V*.md / .txt` | Historial de cambios por versión |

## Convenciones

- Origen (0,0) en la esquina **superior derecha** de la hoja; X+ hacia la izquierda y Y+ hacia abajo.
- El Braille y el relieve se punzonan en espejo (se leen por la otra cara).
- Miku nunca imprime: deja el trabajo listo y se imprime con el botón físico B3.
- La clave de Gemini se guarda solo si lo pides, en `~/.plotter_braille_gemini.json`.
