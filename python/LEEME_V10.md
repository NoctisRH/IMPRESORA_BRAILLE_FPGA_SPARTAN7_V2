# Plotter Braille V10 — interfaz reorganizada (FPGA V6 sin cambios)

La V10 modifica exclusivamente Python. Requiere el bitstream V6 del proyecto existente.

## Pestañas
1. **Control e impresión G-code:** conexión USB/BT, Habilitar, Deshabilitar, STOP, fijar origen, estado y G-code. La velocidad G-code se selecciona **antes de abrir el archivo**, ya que la carga convierte los segmentos a la velocidad seleccionada. G0 y G1 utilizan ese nivel; el parámetro F del G-code no gobierna la velocidad de los 8 niveles.
2. **Movimiento manual:** cruceta X/Y, avance por pulsación de 0.1 a 20 mm (también editable) y velocidad independiente 0–7. No modifica los factores de calibración.
3. **Braille teclado/voz/OCR:** entradas, previa, impresión y velocidad Braille independiente (predeterminado nivel 3 = 1600 pulsos/s); controla únicamente la velocidad de movimiento XY entre punzonados, **no la duración de punzonado**.
4. **Calibración y límites:** pasos/mm X/Y, dimensión útil de la máquina, geometría Braille, ajustes de servo, duración solenoide, asistente de medición.

## Cómo calibrar (con correas/poleas y ambos motores montados)
1. Con **la máquina apagada**, termina las conexiones. Verifica que el motor y los topes mecánicos estén seguros.
2. Calcula pasos/mm iniciales: `(pasos completos por vuelta × micropasos)/(dientes polea × paso correa en mm)`. Ejemplo motor de 200 pasos, TMC2208 1/8, GT2 de 20 dientes: 200×8/(20×2) = **40 micropasos/mm**.
3. Conecta FPGA y fuente, habilita drivers desde Control. Sitúa el cabezal de forma segura, **sin acercarlo a topes**. Selecciona JOG de velocidad 0–1 y un recorrido pequeño (p.ej. 10 mm) en la cruceta.
4. Mide el desplazamiento real en la misma dirección usando regla/calibrador, **sin tomar el valor solicitado como medida**.
5. Ejemplo: solicitaste 10 mm a 40 micropasos/mm = 400 micropasos; mediste 9.8 mm. Pulsa `Calcular micropasos/mm desde medición`; introduce eje X, 400 y 9.8: obtendrás aprox. **40.816327 micropasos/mm**.
6. Repite para Y, guarda la configuración y fija nuevamente el origen físico X=Y=0. Tras cambiar pasos/mm, la posición software pasa a no referenciada cuando ya se había fijado.
7. Prueba desplazamientos de ida/vuelta y verifica la precisión. Solo entonces aumenta velocidad.

El asistente hace el cálculo matemático, no mueve el motor por sí mismo. Usa la cruceta para dar el movimiento de referencia y un instrumento para medirlo.

## Límites
- El VHDL V6 conserva 0..20000 micropasos por eje. Python usa el mínimo entre este límite y la dimensión configurada en mm multiplicada por los micropasos/mm, tanto para JOG referenciado como para **carga de G-code** y Braille.
- *Fijar origen* NO es homing: solo declara X=Y=0 donde está la máquina. Sin sensores de fin de carrera, un origen mal fijado puede provocar choque. Mantén el interruptor físico de alimentación al alcance.
- Con posición no referenciada, JOG solo se permite previa confirmación, pero no puede proteger de choques. Evita mover sin referenciar.

## Servo y punzón
Las pruebas y ajustes están en Calibración. El servo precisa fuente externa apta para su modelo; MOSFET logic-level apto para compuerta de 3.3 V y protección contra transitorios. No conectes solenoide ni servo directamente a la FPGA. La temporización 1–50 ms es experimental: no garantiza punto Braille adecuado ni temperatura aceptable.

## Puesta en marcha
`py -m pip install -r requirements.txt`
`py aplicacion_braille.py`

## Validación
Sintaxis Python, pruebas Braille/UART existentes y creación de interfaz gráfica en entorno virtual. Sin pruebas nuevas con FPGA, Gemini, OCR o actuadores. Se recomienda conservar copia de V9.
