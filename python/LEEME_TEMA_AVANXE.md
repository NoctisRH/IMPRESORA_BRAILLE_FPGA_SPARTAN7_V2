# Tema AVANXE + avisos de voz (Equipo 3 · Proyecto final)

Solo cambia la apariencia y agrega avisos de voz. **No se modificó ninguna función** de control, UART, Braille, dibujo ni simulación.

## Archivos

- `tema_avanxe.py`: tema visual (barra superior, menú lateral, tarjetas, scroll, nieve).
- `avisos_voz.py`: avisos de voz de Kasane Teto.
- `assets/`: imágenes y `assets/voz/*.wav`.
- `aplicacion_braille.py`: solo cambió el bloque final `if __name__=='__main__'`. Si faltan los módulos nuevos, se abre la interfaz original.

## Avisos de voz

| Acción | Qué pasa |
|---|---|
| «Grabar voz (inicio)» o B1 | Suena «Iniciando grabación» y, al terminar, empieza a grabar (el aviso no se graba). |
| «Detener y transcribir» o B2 | Se cierra el micrófono y suena «Finalizando grabación». |
| Inicia la impresión Braille o el dibujo (botón o B3) | «Iniciando impresión». |
| Termina bien la impresión o el dibujo | «Impresión terminada». No suena si se detuvo por STOP o por un error. |

Se pueden apagar con la casilla **♪ Avisos de voz** de la barra inferior. En Windows usa `winsound`, incluido en Python; no hay que instalar nada.
Para cambiar una voz, reemplaza el `.wav` en `assets/voz/` con el mismo nombre (WAV PCM).

## Interfaz

- Barra superior: «Plotter Braille» · «EQUIPO 3 · PROYECTO FINAL» · FPGA / UART / Bluetooth, con nieve animada.
- Panel de estado tipo impresora 3D: conexión, estado, posición y progreso.
- Personajes: Teto y Miku cuando está desconectado; Miku con gorrito cuando está conectado.
- Cada pestaña se desplaza con la rueda del ratón o con la barra de la derecha cuando la información no cabe.
- Títulos de las tarjetas en forma de pastilla con el número en un círculo.
- Menú lateral con Miku (sin letras) a todo el ancho y nieve.
