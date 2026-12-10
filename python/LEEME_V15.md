# Plotter Braille + Dibujo V15 — estadísticas y dictado convencional

## Cambios frente a V14

- Se quitó el dictado Live y su módulo. El micrófono graba WAV PCM mono a 16 kHz y, al pulsar **Detener y transcribir**, usa la API Gemini `generate_content` (modelo inicial `gemini-3.5-flash-lite`). Se conserva el selector de modelos y la importación de MP3/WAV.
- En **Dibujo: imagen / G-code**, las estadísticas muestran trazos, subidas/bajadas del plumón, vértices, distancia con tinta y recorrido con plumón levantado, incluyendo partida y regreso al origen. Se comparan rutas base (tras extracción y limpieza) con rutas de salida elegidas.
- **Ver original** y **Ver resultado/G-code** alternan la vista previa. Exportar G-code, simular y dibujar usan siempre el resultado, incluso si se está viendo el original.
- La comparación se calcula a partir de la misma extracción, evitando volver a vectorizar. Las cifras son geométricas y no equivalen al tiempo exacto del motor (rampas, latencias y servo).
- Para G-code importado, solo hay estadísticas finales, puesto que no se conoce su imagen o ruta original.
- No se modificó la lógica Braille, el control del punzón/servo ni el VHDL V6.

## Instalación Python 3.12 (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe aplicacion_braille.py
```

`vpype` contiene `vpype_cli` como módulo; **no** agregar `vpype-cli` a requirements.

## Pruebas seguras

Primero ejecuta previsualizaciones sin FPGA. Procesa la misma imagen con `Original`, luego con `V7.3 avanzado seguro`; comprueba métricas y que no se pierdan contornos. La velocidad real de dibujo no puede inferirse solo de esas métricas. Posteriormente verifica herramientas y retorno a origen con el mecanismo real y fuente desconectada del solenoide durante las primeras pruebas.
