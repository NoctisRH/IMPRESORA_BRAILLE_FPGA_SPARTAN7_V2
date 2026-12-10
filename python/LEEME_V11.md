# Plotter Braille V11 — calibración de tres puntos y simulación

Esta versión modifica **solo Python**. Usa el mismo bitstream **VHDL V6**, comandos UART A5/XOR, dispositivos TMC2208, servo y solenoide. Ningún ensayo con motores reales se ha realizado sobre esta versión.

## Calibración guiada de tres posiciones

**Las tres posiciones independientes son**: (1) esquina inferior izquierda segura (origen), (2) extremo X+ seguro con Y=0, y (3) extremo Y+ seguro con X=0. La diagonal no basta para hallar por separado los dos factores de escala. **No toques topes**: el cero debe estar a una distancia prudente de los límites negativos. No hay homing ni interruptores de fin de carrera.

1. Con la mecánica montada, comprobar dirección X+/Y+ y que exista recorrido libre. Usar JOG a velocidad 0 o 1.
2. Colocar la punta en la esquina inferior izquierda **segura** y pulsar «Fijar origen X=Y=0» en Control. El comando solo declara cero; no busca un sensor.
3. Ir a **Calibración y límites → Calibrar 3 puntos**, marcar «Registrar origen».
4. Mover **solo X+** con la cruceta hasta el último punto seguro (sin tocar los topes). Pulsar «Marcar extremo X+». La aplicación guarda la posición X estimada en **micropasos**, sin mover el eje.
5. Pulsar «Regresar a (0,0)» y esperar confirmación. El regreso es XY coordinado, aunque desde X+ puro solo se mueve X.
6. Mover **solo Y+** hasta el último punto seguro, marcar «Extremo Y+». Después volver a (0,0) y esperar confirmación.
7. Medir con regla/calibrador las **distancias reales** desde el origen hasta los extremos registrados. Escribir ambas distancias y una reserva adicional en el lado positivo (ejemplo 2 mm). Si el origen ya tiene reserva en el extremo negativo, **no descontarla de nuevo**.
8. El cálculo es `micropasos/mm X = micropasos X registrados / distancia real X` y análogo para Y. Área útil X = distancia medida X − reserva positiva, e ídem Y. No se aceptan valores que superen el límite VHDL de 20 000 micropasos.
9. Guardar invalida la referencia estimada: comprueba que la máquina está físicamente en la posición inicial segura y vuelve a pulsar «Fijar origen» en Control. Verifica con movimientos pequeños antes de imprimir.

Nota: durante la calibración siguen activos los límites configurados previamente en Python y en VHDL. Si no permiten llegar al extremo seguro, hay que revisar el rango permitido con cuidado y no intentar saltarse protecciones. Si se pierden pasos, el procedimiento no ofrece precisión fiable.

## Cruceta y vuelta al origen

En **Movimiento manual** se agregan cuatro diagonales, junto con los ejes X± e Y±, para mover ambos NEMA a la vez mediante el DDA V6. El botón **«Volver a (0,0) · X/Y simultáneos»** solicita un movimiento XY coordinado desde la posición estimada y requiere confirmación de ruta libre. No es homing, y no puede recuperar una posición perdida tras STOP/desconexión.

## Braille: regreso automático

La casilla «Regresar a origen (0,0) al completar Braille» está activada inicialmente. Al terminar el último punzonado, se envía un movimiento relativo XY hacia el origen y, si corresponde, después se ordena servo a reposo. Si hay error de comunicación o STOP, **no** se realiza el retorno autónomo: se invalida la referencia. No hay sensores físicos.

## Vista previa y simulación

- En Braille puedes mostrar u ocultar la vista previa de puntos y celdas Unicode.
- En la nueva pestaña **Simulación**, puedes mostrar/ocultar la representación de las trayectorias G-code o los puntos Braille.
- «Animar recorrido» reproduce una aproximación visual de los destinos, **no controla hardware, no simula dinámica ni valida la precisión física**.
- Para visualizar un dibujo carga primero un archivo G-code desde Control; para Braille genera la vista previa desde su pestaña.

## Ejecución

`py -m pip install -r requirements.txt`

`py aplicacion_braille.py`

Conserva una copia de tu V10 y de tu bitstream V6. La nueva V11 se validó por sintaxis, pruebas Python de Braille/UART y creación de la interfaz con vista previa en escritorio virtual. **Pendiente de probar con la FPGA real**.
