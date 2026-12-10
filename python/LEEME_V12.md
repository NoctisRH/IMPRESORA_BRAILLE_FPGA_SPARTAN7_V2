# Plotter Braille + dibujo V12 (Python)

Base: Python V11, UART/VHDL V6 sin cambios. Conversión de imágenes y V7.3 del archivo original 28BYJ, reutilizadas en `trayectorias.py`, `optimizacion_v65.py`, `rellenos_v74.py`.

## Modos separados

- **Braille:** teclado/Gemini/OCR → puntos → X/Y → solenoide `0x09`. El servo puede permanecer tensado. Se conserva el simulador Braille de V11. G-code Braille `M300` se abre exclusivamente en pestaña Braille.
- **Dibujo:** imagen PNG/JPG/BMP o G-code con `M3/M5` → contornos/trazos → servo `0x08` subir/bajar → movimientos X/Y con cola V6 por trazo. El punzón `0x09` está BLOQUEADO durante dibujo. El servo se mantiene abajo dentro de cada trazo y sube entre trazos. Vista previa y animación PROPIAS, sin FPGA.
- El cambio de herramienta es **manual**; al iniciar cada trabajo se exige confirmación de montaje y calibración. No se detecta la herramienta físicamente.

## Flujo de dibujo

1. Conectar FPGA, habilitar X/Y, referenciar origen físico (0,0). Calibrar pasos/mm y área.
2. Cambiar a plumón y retirar/desconectar punzón. Configurar ángulos **arriba/contacto/abajo**. Probar bajo supervisión, sin papel inicialmente.
3. En pestaña `Dibujo: imagen / G-code`, abrir PNG/JPG/BMP y elegir modo, detalle, simplificación y optimizador. La opción predeterminada es **V7.3 avanzado seguro (vpype + 2-opt)** y necesita el paquete `vpype` (que incluye su comando de consola).
4. Procesar la imagen. Se calcula un conjunto de trazos y se verifica dentro de los límites calibrados.
5. Previsualizar/animar **sin FPGA**; exportar G-code si se desea.
6. Iniciar dibujo: elevar servo → viajar a inicio de trazo → bajar servo → cola V6 continua en ese trazo → elevar servo → siguiente trazo. Regresar opcionalmente a origen con plumón arriba.

## Sintaxis admitida para G-code de dibujo

`G0/G1`, `G20/G21`, `G90/G91`, `M3` (=plumón abajo), `M5` (=plumón arriba), `F` ignorado (velocidad se selecciona en GUI). Se rechazan `M300`, `G2/G3`, `Z`, `G92` y movimientos G0 con el plumón abajo. Un G-code antiguo sin M3/M5 puede abrirse en el panel principal, pero no controla la herramienta.

## Nota sobre continuidad

La cola V6 une los pequeños segmentos **dentro de cada trazo**. Entre trazos se espera confirmación y se sube el plumón; esto es intencional. La simulación refleja geometría, no tiempo exacto del servo ni aceleraciones. Sin finales de carrera y encoders, el movimiento es de lazo abierto.

## Instalación

`py -m pip install -r requirements.txt` y `py aplicacion_braille.py`. Si `vpype` no está disponible, cambiar el optimizador a `Recorrido corto` (no se cambia silenciosamente). Se conservan Gemini y OCR opcionales.

## Precauciones

No se ha probado en la FPGA real. Verifica respuesta UART, límites y ángulos del servo sin plumón en contacto antes de trazar. Un STOP invalida el origen; verificar la posición y volver a referenciar. La salida de FPGA es lógica, no fuente de alimentación del servo/solenoide.

## Animaciones independientes

- En la propia pestaña **Braille**, usa `Animar Braille (sin FPGA)` y `Detener animación`. Su vista previa de puntos no afecta al dibujo.
- En **Dibujo**, usa `Mostrar vista previa`, `Animar sin FPGA` y `Detener animación`. Las líneas azules representan trazo con plumón abajo y las discontinuas grises los viajes con plumón levantado.
- Existe asimismo la pestaña general de Simulación heredada de V11; ambas vistas específicas pueden ocultarse por separado.

## Compatibilidad / pruebas realizadas

- Compilación sintáctica de Python y 13 pruebas heredadas de Braille/UART.
- Parser `M3/M5`, exportación/importación reversible, límites y rechazo explícito de `M300` en dibujo.
- Vectorización de imagen sintética con optimizador `Recorrido corto` (el motor V7.3 requiere instalar vpype).
- Arranque Tkinter y las dos animaciones sin FPGA.
- Prueba de UART **simulada** con dos trazos: cada tramo utilizó una cola V6 con barrera, cambio de ángulo y regreso al origen. **No apareció ningún CMD 0x09** durante el modo dibujo.

**No se han validado físicamente los movimientos del plumón ni las tensiones del servo.** El optimizador V7.3 es la opción predeterminada, pero no se probó ejecutándolo en este entorno porque `vpype` no estaba instalado. No se ha comprobado aquí la síntesis VHDL, la cual permanece sin cambios respecto a V6.
