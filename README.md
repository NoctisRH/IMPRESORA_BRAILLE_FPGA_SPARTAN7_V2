<div align="center">

<img src="./assets/img/personajes_desconectado.png" alt="Ilustración de Teto y Miku usada en la interfaz" width="200">

# Plotter Braille · Equipo 3

**PROYECTO FINAL - IMPRESORA BRAILLE Y DIBUJO EN RELIEVE CON FPGA SPARTAN 6**

**FPGA Spartan-6 · VHDL · Python · JavaScript · IA (Gemini) · Web Serial · Bluetooth · Impresión 3D · Accesibilidad**

[**Abrir interfaz web**](https://noctisrh.github.io/IMPRESORA_BRAILLE_FPGA_SPARTAN7_V2/) · [**App Python V48**](./python/) · [**VHDL**](./vhdl/) · [**Piezas 3D**](./modelos_3d/) · [**Guía de accesibilidad**](./docs/accesibilidad.md) · [**Pruebas**](./tests/)

</div>

---

## Sobre el proyecto

Proyecto final que reúne **transcripción a Braille**, **dibujo en relieve**, **inteligencia artificial**, **comunicación serial** y **control digital de motores a pasos**. El texto se convierte en puntos Braille y las imágenes o figuras en líneas de puntos; un solenoide los punzona uno a uno sobre el papel. Todo se ejecuta mediante comandos binarios que interpreta una FPGA Spartan-6 (tarjeta AVANXE).

Es un **proyecto social**: la interfaz está pensada para que **una persona ciega pueda usarla sola**, con lector de pantalla, solo con teclado, con la voz o con los tres botones físicos de la placa. Con **Miku**, la asistente con IA, basta con pedirlo: «escribe "Hola" en Braille», «haz una estrella de 60 mm», «mueve 40 mm en X y 40 en Y»… y para imprimir se pulsa el botón físico.

La **interfaz web** se ejecuta desde el navegador y hace lo mismo que la **aplicación Python V48**: escribir, dictar o leer documentos, generar el Braille en varias hojas, dibujar en relieve, conversar con Miku, calibrar, simular y enviar las órdenes por un puerto serial (cable o Bluetooth).

## Galería

<div align="center">
  <table>
    <tr>
      <td align="center" width="50%">
        <img src="./assets/galeria/miku.jpg" width="400" alt="Sección de Miku con la conversación y el botón Imprimir B3">
        <br>
        <sub>Miku · Asistente IA</sub>
      </td>
      <td align="center" width="50%">
        <img src="./assets/galeria/braille.jpg" width="400" alt="Vista previa Braille de un documento de dos hojas">
        <br>
        <sub>Braille en varias hojas y explorador de celdas</sub>
      </td>
    </tr>
    <tr>
      <td align="center">
        <img src="./assets/galeria/dibujo.jpg" width="400" alt="Estrella en relieve dentro de una hoja carta">
        <br>
        <sub>Dibujo en relieve con punzón</sub>
      </td>
      <td align="center">
        <img src="./assets/galeria/manual.jpg" width="400" alt="Cruceta de movimiento con diagonales">
        <br>
        <sub>Movimiento manual (origen arriba a la derecha)</sub>
      </td>
    </tr>
    <tr>
      <td align="center">
        <img src="./assets/galeria/control.jpg" width="400" alt="Sección de control conectada a la FPGA simulada">
        <br>
        <sub>Control y conexión UART</sub>
      </td>
      <td align="center">
        <img src="./assets/galeria/simulacion.jpg" width="400" alt="Simulación del recorrido del relieve">
        <br>
        <sub>Simulación sin mover la máquina</sub>
      </td>
    </tr>
    <tr>
      <td align="center">
        <img src="./assets/galeria/alto_contraste.jpg" width="400" alt="Interfaz en modo de alto contraste">
        <br>
        <sub>Modo de alto contraste</sub>
      </td>
      <td align="center">
        <img src="./assets/galeria/movil.jpg" width="200" alt="Interfaz en un teléfono">
        <br>
        <sub>Vista en teléfono</sub>
      </td>
    </tr>
  </table>
</div>

## Las partes del sistema

| Parte | Carpeta | ¿Qué hace? |
|:--|:--|:--|
| **Interfaz web** | raíz (`index.html`, `js/`) | Lo mismo que la app Python V48 desde el navegador, accesible para personas ciegas, por Web Serial o Bluetooth. |
| **Aplicación Python V48** | [`python/`](./python/) | Interfaz de escritorio: Braille en varias hojas, relieve, Miku con Gemini y voz, OCR, calibración y simulación. |
| **Controlador VHDL** | [`vhdl/`](./vhdl/) | Recibe comandos UART, valida límites, interpola X/Y, mueve los TMC2208, el servo y el punzón, y reporta los botones B1/B2/B3. |
| **Piezas 3D** | [`modelos_3d/`](./modelos_3d/) | Soportes, carro del solenoide y extremos del eje Y en STL. |

```mermaid
flowchart LR
    A["Texto, voz, PDF, imagen o figura"] --> B["Interfaz web o Python"]
    M["Miku (Gemini)"] -. "acciones validadas" .-> B
    B --> C["Braille en hojas o puntos de relieve"]
    C --> D["Comandos binarios UART V6"]
    D --> E["FPGA Spartan-6"]
    E --> F["TMC2208 · NEMA 17 X/Y"]
    E --> G["Solenoide (punzón)"]
    E --> H["Servo (plumón)"]
    E -. "botones B1 B2 B3" .-> B
```

## Novedades de la versión V48

| Función | Qué cambió |
|:--|:--|
| **Origen arriba a la derecha** | (0,0) está en la esquina **superior derecha** de la hoja: X+ hacia la izquierda y **Y+ hacia abajo**. Las vistas, la cruceta y los textos usan esta convención. |
| **Varias hojas** | El texto que no cabe se reparte en hojas. Al terminar cada una suena «cambio de hoja»; con B3 sigue y suena «reanudando impresión». Si falla a media hoja, se ofrece repetir desde esa hoja. |
| **Hoja de papel** | Carta, oficio, A4, A5 y más, vertical u horizontal, o medidas personalizadas, con márgenes. |
| **Dibujo en relieve** | Imágenes y 12 figuras (estrella, corazón, flor, luna…) se convierten en puntos cada 2.5 mm y se punzonan con el mismo espejo que el Braille. «Ajustar a la hoja», «Centrar» y arrastrar con el ratón. |
| **Miku · Asistente IA** | Chat por texto o voz (B1 graba, B2 envía). Gemini entiende frases aproximadas y genera contenido («investiga cuatro estados de México»); la app valida cada acción con una lista blanca. |
| **Modo automático** | Las acciones se aplican solas; **imprimir nunca lo hace la IA**: queda listo y se imprime con el botón físico B3 o «Imprimir (B3)». |
| **Movimiento en diagonal** | «Mueve 40 mm en X y 40 en Y» envía una sola orden con X e Y juntos, como los botones diagonales. |
| **Gemini 2.x y 3.x** | Ajusta automáticamente cómo pide respuestas rápidas según el modelo y muestra el motivo real si Gemini falla. |

## Miku · Asistente IA

<div align="center">
<img src="./assets/img/miku_saludo.webp" alt="" width="140">
</div>

1. Escribe o habla (botón **Grabar (B1)** y **Detener y enviar (B2)**, o los botones físicos).
2. Gemini devuelve un JSON `{"reply", "actions"}`. Si no hay clave o falla, se usan **reglas locales** con las órdenes más comunes.
3. La app **valida** cada acción: tipos permitidos, máximo 100 mm por eje, de 1 a 5 golpes de prueba, figuras de 5 a 300 mm, texto de hasta 5 000 caracteres y nunca ajustes críticos (micropasos, VREF, límites).
4. En **modo automático** se ejecuta todo menos imprimir y la prueba del punzón, que piden tu confirmación.

| Ejemplo | Resultado |
|:--|:--|
| «Escribe "Hola, buenas tardes" en Braille» | Texto en la sección Braille con su vista previa |
| «Investiga cuatro estados de México e imprímelos» | Gemini escribe los estados y deja la impresión lista para B3 |
| «Haz un corazón de 4 cm» | Figura en relieve centrada en la hoja |
| «Mueve 40 mm en X y 40 en Y» · «Regresa al origen» | Una orden MOVE diagonal · regreso a (0,0) |
| «Confirma la herramienta y haz una prueba del punzón tres veces» | Confirma y pide autorización antes de disparar |

La clave de Gemini solo viaja de tu navegador a Google; se guarda en el navegador solo si lo pides. Las letras de canciones con derechos de autor no se copian: Miku escribe versos originales.

## Accesibilidad

<div align="center">
<img src="./assets/img/miku_conectado.png" alt="" width="120">
</div>

| Función | Para qué sirve |
|:--|:--|
| **Lector de pantalla y teclado** | Encabezados por sección, etiquetas en cada campo, regiones de aviso y foco controlado en los diálogos (WCAG AA). |
| **Guía por voz** | Lee en voz alta los avisos, diálogos y el avance, sin necesidad de lector de pantalla. |
| **Miku con voz** | Conversación anunciada y leída en voz alta; se le puede pedir todo hablando. |
| **Escritura Perkins** | Teclas F D S J K L como los 6 puntos de una máquina Perkins; anuncia cada letra. |
| **Explorador de celdas** | Recorre el Braille con las flechas: «Fila 1, celda 3: o, puntos 1 3 5». |
| **Dictado y OCR** | Dictado gratis en Chrome y Edge (o Gemini) y lectura de imágenes y PDF. |
| **Avance hablado** | Anuncia cada 10 % y, con <kbd>Alt</kbd>+<kbd>R</kbd>, el estado completo. |
| **Avisos de voz** | «Iniciando grabación», «Iniciando impresión», «Cambio de hoja», «Reanudando impresión» e «Impresión terminada». |
| **Visual** | Alto contraste, texto grande o enorme, foco muy visible, nieve que respeta «reducir movimiento». |

| Atajo | Acción |
|:--|:--|
| <kbd>Alt</kbd>+<kbd>1</kbd> … <kbd>7</kbd> · <kbd>Alt</kbd>+<kbd>8</kbd> | Ir a cada sección · Miku |
| <kbd>Alt</kbd>+<kbd>0</kbd> | **STOP** |
| <kbd>Alt</kbd>+<kbd>G</kbd> · <kbd>Alt</kbd>+<kbd>T</kbd> · <kbd>Alt</kbd>+<kbd>I</kbd> | Grabar · Detener y enviar · Imprimir (como B1, B2 y B3) |
| <kbd>Alt</kbd>+<kbd>R</kbd> | Decir el estado |
| <kbd>Alt</kbd>+<kbd>K</kbd> | Activar o desactivar Perkins |

Más detalles en la [guía de accesibilidad](./docs/accesibilidad.md).

## Interfaz web

**Para usarla:** abre la [página web](https://noctisrh.github.io/IMPRESORA_BRAILLE_FPGA_SPARTAN7_V2/) en **Chrome o Edge de escritorio** (necesarios para Web Serial). Elige el tipo de conexión, pulsa Conectar, habilita los motores y fija el origen con el cabezal **arriba a la derecha de la hoja**. Después escribe o dicta un texto y pulsa Imprimir Braille, o pídeselo a Miku y pulsa B3.

La conexión Bluetooth clásica (HC-05) requiere que el módulo esté emparejado y aparezca como puerto serial en el sistema operativo. La FPGA simulada, la vectorización, Miku, la vista previa y la exportación de G-code funcionan en cualquier navegador moderno.

| Sección | Funciones |
|:--|:--|
| **Control y G-code** | Cable FTDI 115200 o Bluetooth HC-05 9600, habilitar, deshabilitar, STOP, fijar origen, cola **G-code V6** (precarga de 48 tramos y reintento de cola llena), registro. |
| **Movimiento manual** | Cruceta JOG con diagonales (también con flechas), avance y velocidad, volver a (0,0). |
| **Braille** | Texto, Perkins, dictado, audio, OCR, `.txt`; documentos de varias hojas con navegación ◀ ▶; celdas Unicode; G-code M300; impresión punto a punto con recuperación del punzón y regreso al origen. |
| **Dibujo relieve** | Imagen, figura o G-code; relieve con punzón o plumón con servo; ajustar y centrar en la hoja; contorno limpio, línea central, mixto, hatch; optimizador de recorrido; estadísticas. |
| **Calibración** | Formato de hoja, geometría Braille, espejo, área y micropasos/mm, punzón real o simulado, calibración de 3 puntos, exportar e importar la configuración. |
| **Simulación** | Puntos, relieve, dibujo o G-code animados sin mover la máquina; con la FPGA simulada, el cabezal en tiempo real. |
| **Miku · Asistente IA** | Chat por texto o voz, modo automático, «Imprimir (B3)», voz y modelo de Gemini. |

## Controlador VHDL

Proyecto ISE `PROYECTO_FINAL_V5_TMCC2208` para la Spartan-6 de la tarjeta AVANXE, con un solo reloj de 50 MHz y sin relojes derivados. El bitstream listo está en [`vhdl/bitstream/`](./vhdl/bitstream/).

| Módulo | Función |
|:--|:--|
| `TOP_PLOTTER_CNC` | Conecta todo, elige USB o Bluetooth con el switch S3 y envía los eventos de botón |
| `C1_RECEPCION_UART` | Receptor 8N1 con sincronizador de 2 flip-flops y muestreo en el centro de cada bit |
| `C2_INTERPRETE_COMANDOS` | Arma el paquete de 10 bytes y verifica el XOR |
| `C3_CONTROL_PLOTTER_TMC2208` | Estados, origen, límites de 0 a 20 000 micropasos y cola circular de 64 tramos |
| `C4_INTERPOLADOR_DDA` | DDA tipo Bresenham, acumulador de fase y rampa trapezoidal (12 000 pasos/s²) con anticipación de esquinas |
| `C5` / `C6_CONTROL_MOTOR` | Pulso STEP de 5 µs, DIR y EN (activo en bajo) para cada TMC2208 |
| `C7_CONTROL_SERVO` | PWM de 50 Hz, pulso de 1 a 2 ms |
| `C8_TRANSMISION_UART` | Respuesta `5A STATUS` |
| `C9_CONTROL_PUNZON` | Pulso del solenoide de 1 a 1 500 ms y 100 ms de enfriamiento; solo maneja el gate del MOSFET |
| `C10_BOTON_EVENTO` | Antirrebote de 25 ms para B1, B2 y B3 |

- **UART:** 8N1 a 115 200 baudios por USB (434 ciclos por bit, error 0.006 %) y 9 600 por Bluetooth.
- **Micropasos:** TMC2208 con MS1 = MS2 = GND → 1/8 de paso (1 600 micropasos por vuelta). Con 40 micropasos/mm: 0.025 mm de resolución, 500 mm de recorrido dentro del límite de 20 000 y hasta 200 mm/s.

## Protocolo UART V6

Trama de orden `A5 CMD XH XL YH YL ZH ZL RATE XOR` y respuesta `5A STATUS`. Los botones físicos llegan como `5A B1`, `5A B2` y `5A B3`.

| CMD | Orden | CMD | Orden |
|:--|:--|:--|:--|
| `0x01` | Mover (con origen) | `0x08` | Servo (solo dibujo) |
| `0x02` | Fijar origen | `0x09` | Pulso del punzón (Braille y relieve) |
| `0x03` | Habilitar | `0x0B` | Apagar PWM del servo |
| `0x04` | Deshabilitar | `0x0C` | Encolar tramo V6 |
| `0x05` | STOP | `0x0D` | Barrera: esperar el fin real |
| `0x06` | Consultar | `0x0E` | Iniciar ejecución continua |
| `0x07` | JOG sin referencia | | |

Velocidades 0 a 7: 200, 400, 800, 1600, 3200, 4800, 6400 y 8000 pulsos/s. Límite de la FPGA: 20 000 micropasos por eje.

**Sistema de coordenadas V31+:** (0,0) en la esquina **superior derecha** de la hoja, X+ hacia la izquierda y Y+ hacia abajo. El Braille se punzona en espejo porque se lee por la otra cara.

## Aplicación Python V48

```powershell
cd python
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe aplicacion_braille.py
```

O ejecuta `python/iniciar_windows.bat`. Más detalles en [`python/README.md`](./python/README.md).

## Piezas 3D

| Archivo | Pieza |
|:--|:--|
| `1_RaftMount_agujeros_6.6mm.STL` | Soporte de la base con agujeros de 6.6 mm para varillas de aluminio de 1/4" |
| `2_PenSlider_cajita_solenoide_v12.STL` | Carro deslizante con la cajita del solenoide (punzón) |
| `3_Y-Pen-End_6.85mm_v2.STL` | Extremo del eje Y con tope al ras, agujeros de 6.85 mm |
| `4_Y-Servo-Housing_agujeros_6.85mm.STL` | Alojamiento del servo del eje Y, agujeros de 6.85 mm |

## Estructura del repositorio

```text
.
├── index.html, manifest.webmanifest   Interfaz web (GitHub Pages)
├── css/estilo.css
├── js/
│   ├── protocolo.mjs         Tramas, G-code V6 y redondeo (core_v6.py)
│   ├── braille.mjs           Braille español, varias hojas, relieve y Perkins (braille_motor.py)
│   ├── miku.mjs              Planificador de Miku y llamada a Gemini (miku_conversacional_v39.py)
│   ├── figuras.mjs           Figuras para relieve
│   ├── dibujo.mjs            G-code M3/M5, validación y métricas (dibujo_v12.py)
│   ├── maquina.mjs           Estados, cola V6, documentos, relieve y dibujo (Panel + BrailleApp)
│   ├── transporte.mjs        Web Serial y FPGA simulada
│   ├── vectorizar.mjs        Vectorización y optimizador (trayectorias.py)
│   └── voz, ocr, vistas, nieve, ui, config, app
├── python/          Aplicación de escritorio V48
├── vhdl/            Fuentes VHDL, UCF, proyecto ISE y bitstream
├── modelos_3d/      Piezas STL
├── assets/          Personajes, Miku, íconos, avisos de voz y galería
├── tests/           Pruebas sin hardware y referencia de Python V48
├── docs/            Guía de accesibilidad
└── README.md
```

## Pruebas sin hardware

| Prueba | Qué comprueba |
|:--|:--|
| `node tests/paridad.test.mjs` | 279 comparaciones contra la app Python V48: tramas, Braille en varias hojas, relieve, reglas de Miku, G-code y dibujo dan **resultados idénticos**. |
| `node tests/v48.test.mjs` | Documento de 4 hojas con pausa, reanudación e interrupción, relieve con un golpe por punto, MOVE diagonal, validación de Miku y Gemini 3.x simulado. |
| `node tests/maquina.test.mjs` | Braille, cola V6 de 151 tramos con cola llena, dibujo, STOP y botones con la FPGA simulada. |
| `node tests/vectorizar.test.mjs` | Vectorización de una imagen sintética con contornos y huecos. |
| `python tests/generar_referencia_python.py python` | Vuelve a generar la referencia desde la app Python. |

Para probar en local: `python -m http.server` en la carpeta y abre `http://localhost:8000`.

## Calibración y seguridad

El software convierte los milímetros en micropasos con una escala de **micropasos/mm** por eje. El sistema es de **lazo abierto**: el conteo de pasos no comprueba la posición física, y no hay finales de carrera ni homing. STOP, DESHABILITAR, un error o una desconexión dejan la posición **no referenciada**.

Antes de imprimir, comprueba con JOG de 1 mm y sin papel que **Y+ baja y X+ va a la izquierda**, el origen (arriba a la derecha), los límites y el pulso del solenoide. La salida GPIO es de 3.3 V: no alimentes la bobina ni el servo desde la FPGA; el solenoide se conmuta con un MOSFET. **STOP por software no reemplaza una parada de emergencia física.**

## Referencias y créditos

- [Briuwu — Automatic-IG-Drawing](https://github.com/Briuwu/automatic-ig-drawing): referencia conceptual del tratamiento de imágenes.
- [Chrome for Developers — Web Serial](https://developer.chrome.com/docs/capabilities/serial?hl=es-419): documentación de la API Web Serial.
- [Google AI — Gemini API](https://ai.google.dev/gemini-api/docs): modelos usados por Miku y la transcripción.
- [Tesseract.js](https://github.com/naptha/tesseract.js) y [pdf.js](https://mozilla.github.io/pdf.js/): OCR y lectura de PDF en el navegador.
- Avisos de voz con Kasane Teto (uso no comercial; revisa las condiciones de TWINDRILL). Personajes Hatsune Miku y Kasane Teto usados sin fines comerciales, para un proyecto escolar.

---

<div align="center">

**Plotter Braille — Equipo 3 · Proyecto final**

<sub>Repositorio mantenido por NoctisRH</sub>

</div>
