# Guía de accesibilidad

Esta guía explica cómo usar el Plotter Braille sin ver la pantalla. Todo lo que hace la interfaz se puede hacer con teclado, con lector de pantalla o con los tres botones de la placa FPGA.

## Antes de empezar

- **Navegador:** Chrome o Edge en computadora (Windows, macOS o Linux). Son los que permiten conectar la máquina por cable o Bluetooth.
- **Lector de pantalla:** funciona con NVDA, JAWS, Narrador y VoiceOver. La página tiene encabezados por sección, así que con NVDA o JAWS puedes saltar entre ellos con la tecla <kbd>H</kbd>.
- **Sin lector de pantalla:** activa el botón **Guía por voz**. La página leerá en voz alta los avisos, los diálogos y el avance.
- Si usas lector de pantalla, deja la guía por voz apagada para no escuchar todo dos veces.

## Moverse por la página

- El primer enlace es **Saltar al contenido**; el segundo botón es **STOP**.
- <kbd>Alt</kbd>+<kbd>1</kbd> a <kbd>Alt</kbd>+<kbd>7</kbd> abren Control, Movimiento manual, Braille, Dibujo, Calibración, Simulación y Ayuda; <kbd>Alt</kbd>+<kbd>8</kbd> abre a Miku, la asistente con IA. El foco va al título de la sección.
- <kbd>Alt</kbd>+<kbd>R</kbd> dice el estado: conexión, motores, posición en milímetros y avance del trabajo.
- <kbd>Alt</kbd>+<kbd>0</kbd> detiene la máquina en cualquier momento.
- En Mac, usa <kbd>Option</kbd> en lugar de <kbd>Alt</kbd>.

## Imprimir Braille paso a paso

1. **Conectar.** En Control, elige el tipo de conexión y pulsa Conectar. Para practicar sin máquina, elige «FPGA simulada».
2. **Preparar la máquina.** Pulsa Habilitar X/Y. Coloca el cabezal en la esquina superior derecha de la hoja y pulsa Fijar origen; se pide confirmación. Y+ avanza hacia abajo y X+ hacia la izquierda.
3. **Escribir el texto.** En Braille hay cuatro formas:
   - Escribir en el cuadro de texto con el teclado normal.
   - Activar **Escritura Perkins** (<kbd>Alt</kbd>+<kbd>K</kbd>) y escribir por puntos: <kbd>F</kbd> <kbd>D</kbd> <kbd>S</kbd> son los puntos 1, 2 y 3, y <kbd>J</kbd> <kbd>K</kbd> <kbd>L</kbd> los puntos 4, 5 y 6. Pulsa las teclas de una celda a la vez y suéltalas: se anuncia la letra. Los signos de mayúscula (puntos 4 6) y de número (puntos 3 4 5 6) funcionan como en Braille.
   - **Dictar:** <kbd>Alt</kbd>+<kbd>G</kbd> o el botón B1 de la placa. Suena «Iniciando grabación» y después empieza a escuchar. Para terminar, <kbd>Alt</kbd>+<kbd>T</kbd> o B2.
   - **Abrir un archivo:** texto, audio, imagen o PDF. Las imágenes y los PDF escaneados se leen con OCR.
4. **Revisar.** «Leer el texto en voz alta» lee el contenido. En **Celdas Braille**, usa las flechas para recorrer cada celda; se anuncian la fila, la celda, el carácter y sus puntos.
5. **Imprimir.** Pulsa Confirmar herramienta Braille una vez y luego Imprimir Braille, <kbd>Alt</kbd>+<kbd>I</kbd> o el botón B3 de la placa. Se anuncia el avance cada 10 % y, al terminar, suena «Impresión terminada».
6. **Documentos largos.** Si el texto no cabe en una hoja se reparte en varias. Al terminar cada hoja el cabezal vuelve al origen y suena «Cambio de hoja»: coloca la hoja siguiente y pulsa B3 (o <kbd>Alt</kbd>+<kbd>I</kbd>); suena «Reanudando impresión». Si algo falla a media hoja, al volver a imprimir se ofrece repetir desde esa hoja.

## Miku: pedirlo todo con la voz

En **Miku · Asistente IA** (<kbd>Alt</kbd>+<kbd>8</kbd>) puedes escribir o hablar: B1 (o <kbd>Alt</kbd>+<kbd>G</kbd>) empieza a grabar y B2 (o <kbd>Alt</kbd>+<kbd>T</kbd>) envía lo que dijiste. Ejemplos: «escribe "Hola, buenas tardes" en Braille», «investiga cuatro estados de México y ponlos en Braille», «haz una estrella de 60 mm», «mueve 40 mm en X y 40 en Y», «regresa al origen», «confirma la herramienta».

- La conversación es una región viva: cada respuesta se anuncia y, si está activado «Responder con voz», Miku la dice en voz alta.
- En modo automático las órdenes se aplican solas, salvo **imprimir** y la **prueba del punzón**: Miku deja la impresión lista y te recuerda pulsar el botón físico B3.
- Sin clave de Gemini, Miku entiende las órdenes más comunes con reglas locales.

## Avisos importantes

- Los errores se anuncian de inmediato (región de alerta), por ejemplo «La FPGA respondió 0xE4: fuera de límites del área».
- Después de STOP, un error o una desconexión, la posición queda **no referenciada**: hay que volver a fijar el origen.
- Los diálogos de confirmación dejan el foco en **No, cancelar** para evitar movimientos accidentales. <kbd>Escape</kbd> también cancela.

## Ajustes visuales

- **Alto contraste:** fondo negro, texto blanco y amarillo.
- **Texto grande:** dos niveles de aumento (grande y enorme).
- **Nieve:** se puede apagar. Si el sistema pide reducir el movimiento, empieza apagada.
- Todo se guarda en el navegador.

## Dibujo sin ver la pantalla

El dibujo es más visual, pero la sección es usable con teclado:

- Tras procesar una imagen se anuncia un **resumen**: número de trazos, milímetros de tinta y en qué parte de la hoja queda.
- Con la vista del dibujo enfocada, las flechas lo mueven 1 mm (5 mm con <kbd>Mayús</kbd>) y <kbd>+</kbd> y <kbd>−</kbd> cambian su tamaño; cada cambio se anuncia.
- También puedes escribir la posición y el tamaño en milímetros en los campos «X desde la derecha», «Y desde abajo», «Ancho» y «Alto».
