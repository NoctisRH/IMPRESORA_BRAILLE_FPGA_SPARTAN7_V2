<div align="center">

<img src="./assets/img/personajes_desconectado.png" alt="Ilustración de Teto y Miku usada en la interfaz" width="200">

# Plotter Braille · Equipo 3

**PROYECTO FINAL - IMPRESORA BRAILLE Y PLOTTER XY CON FPGA SPARTAN 6**

**FPGA Spartan-6 · VHDL · Python · JavaScript · G-code · Web Serial · Bluetooth · Accesibilidad**

[**Abrir interfaz web**](https://noctisrh.github.io/IMPRESORA_BRAILLE_FPGA_SPARTAN7_V2/) · [**Guía de accesibilidad**](./docs/accesibilidad.md) · [**Versión web anterior**](https://github.com/NoctisRH/plotter-avanxe-bluetoothV2) · [**Pruebas**](./tests/)

</div>

---

## Sobre el proyecto

Proyecto final que reúne **transcripción a Braille**, **procesamiento de imágenes**, **comunicación serial** y **control digital de motores a pasos**. El texto se convierte en puntos Braille, que se punzonan uno a uno con un solenoide; las imágenes se convierten en trayectorias que se dibujan con un plumón movido por un servo. Todo se ejecuta mediante comandos binarios interpretados por una FPGA.

Es un **proyecto social**: la interfaz está pensada para que **una persona ciega pueda usarla sola**, con lector de pantalla, solo con teclado, con guía por voz o con los tres botones físicos de la placa.

La interfaz web se ejecuta desde el navegador y hace lo mismo que la **aplicación Python V30**: escribir, dictar o leer documentos, generar el Braille, vectorizar imágenes, calibrar, simular y enviar las órdenes por un puerto serial (cable o Bluetooth).

## Galería

<div align="center">
  <table>
    <tr>
      <td align="center" width="50%">
        <img src="./assets/galeria/control.jpg" width="400" alt="Sección de control conectada a la FPGA simulada">
        <br>
        <sub>Control y conexión UART</sub>
      </td>
      <td align="center" width="50%">
        <img src="./assets/galeria/braille.jpg" width="400" alt="Vista previa Braille con explorador de celdas">
        <br>
        <sub>Vista previa Braille y explorador de celdas</sub>
      </td>
    </tr>
    <tr>
      <td align="center">
        <img src="./assets/galeria/dibujo.jpg" width="400" alt="Imagen vectorizada en modo mixto">
        <br>
        <sub>Vectorización de imágenes (modo mixto)</sub>
      </td>
      <td align="center">
        <img src="./assets/galeria/simulacion.jpg" width="400" alt="Simulación con el cabezal moviéndose en vivo">
        <br>
        <sub>Simulación en vivo con la FPGA simulada</sub>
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


## Las tres partes del sistema

| Parte | ¿Qué hace? |
|:--|:--|
| **Aplicación Python V30** | Interfaz de escritorio original: Braille, voz con Gemini, OCR, dibujo, calibración y simulación. |
| **Interfaz web (este repositorio)** | Lo mismo que la V30 desde el navegador, accesible para personas ciegas, por Web Serial o Bluetooth. |
| **Controlador VHDL** | Recibe comandos UART, valida límites, ejecuta la cola de movimientos, el servo, el punzón y los botones B1/B2/B3. |

```mermaid
flowchart LR
    A["Texto, voz, PDF o imagen"] --> B["Interfaz web o Python"]
    B --> C["Braille o trayectorias"]
    C --> D["Comandos binarios UART V6"]
    D --> E["FPGA Spartan-6"]
    E --> F["TMC2208 · NEMA 17 X/Y"]
    E --> G["Solenoide (punzón)"]
    E --> H["Servo (plumón)"]
    E -. "botones B1 B2 B3" .-> B
```

## Accesibilidad

<div align="center">
<img src="./assets/img/miku_conectado.png" alt="" width="120">
</div>

| Función | Para qué sirve |
|:--|:--|
| **Lector de pantalla y teclado** | Encabezados por sección, etiquetas en cada campo, regiones de aviso y foco controlado en los diálogos. Revisado con una auditoría automática de etiquetas y contraste (WCAG AA). |
| **Guía por voz** | Lee en voz alta los avisos, diálogos y el avance, sin necesidad de lector de pantalla. |
| **Escritura Perkins** | Teclas F D S J K L como los 6 puntos de una máquina Perkins; anuncia cada letra. |
| **Explorador de celdas** | Recorre el Braille con las flechas: «Fila 1, celda 3: o, puntos 1 3 5». |
| **Dictado y OCR** | Dictado gratis en Chrome y Edge (o Gemini) y lectura de imágenes y PDF. |
| **Avance hablado** | Anuncia cada 10 % y, con <kbd>Alt</kbd>+<kbd>R</kbd>, el estado completo. |
| **Avisos de Teto** | «Iniciando grabación», «Finalizando grabación», «Iniciando impresión» e «Impresión terminada». |
| **Visual** | Alto contraste, texto grande o enorme, foco muy visible, nieve que respeta «reducir movimiento». |

| Atajo | Acción |
|:--|:--|
| <kbd>Alt</kbd>+<kbd>1</kbd> … <kbd>7</kbd> | Ir a cada sección |
| <kbd>Alt</kbd>+<kbd>0</kbd> | **STOP** |
| <kbd>Alt</kbd>+<kbd>G</kbd> · <kbd>Alt</kbd>+<kbd>T</kbd> · <kbd>Alt</kbd>+<kbd>I</kbd> | Grabar · Detener y transcribir · Imprimir (como B1, B2 y B3) |
| <kbd>Alt</kbd>+<kbd>R</kbd> | Decir el estado |
| <kbd>Alt</kbd>+<kbd>K</kbd> | Activar o desactivar Perkins |

Más detalles en la [guía de accesibilidad](./docs/accesibilidad.md).

## Interfaz web

La interfaz incluye **conexión serial**, **FPGA simulada** para practicar sin hardware, movimiento manual, **impresión Braille**, **dibujo desde imágenes**, calibración (con el asistente de 3 puntos) y **simulación del recorrido**.

**Para usarla:** abre la [página web](https://noctisrh.github.io/IMPRESORA_BRAILLE_FPGA_SPARTAN7_V2/) en **Chrome o Edge de escritorio** (necesarios para Web Serial). Elige el tipo de conexión, pulsa Conectar, habilita los motores y fija el origen con el cabezal **abajo a la derecha**. Después escribe o dicta un texto y pulsa Imprimir Braille, o abre una imagen y pulsa Procesar.

La conexión Bluetooth clásica (HC-05) requiere que el módulo esté emparejado y aparezca como puerto serial en el sistema operativo. La FPGA simulada, la vectorización, la vista previa y la exportación de G-code funcionan en cualquier navegador moderno.

| Sección | Funciones |
|:--|:--|
| **Control y G-code** | Cable FTDI 115200 o Bluetooth HC-05 9600, habilitar, deshabilitar, STOP, fijar origen, cola **G-code V6** (precarga de 48 tramos y reintento de cola llena), registro. |
| **Movimiento manual** | Cruceta JOG (también con flechas), avance y velocidad, volver a (0,0). |
| **Braille** | Texto, Perkins, dictado, audio, OCR, `.txt`; vista previa, celdas Unicode, G-code M300; impresión punto a punto con recuperación del punzón y regreso al origen. |
| **Dibujo** | Contorno limpio, línea central, mixto, hatch y mixto + relleno; optimizador de recorrido; ubicar y escalar con ratón o teclado; servo; G-code M3/M5; estadísticas. |
| **Calibración** | Geometría Braille, espejo, área y micropasos/mm, punzón real o simulado, calibración de 3 puntos, exportar e importar la configuración. |
| **Simulación** | Puntos, dibujo o G-code animados sin mover la máquina; con la FPGA simulada, el cabezal en tiempo real. |

## Protocolo UART V6

Trama de orden `A5 CMD XH XL YH YL ZH ZL RATE XOR` y respuesta `5A STATUS`. Los botones físicos llegan como `5A B1`, `5A B2` y `5A B3`.

| CMD | Orden | CMD | Orden |
|:--|:--|:--|:--|
| `0x01` | Mover (con origen) | `0x08` | Servo (solo dibujo) |
| `0x02` | Fijar origen | `0x09` | Pulso del punzón (solo Braille) |
| `0x03` | Habilitar | `0x0B` | Apagar PWM del servo |
| `0x04` | Deshabilitar | `0x0C` | Encolar tramo V6 |
| `0x05` | STOP | `0x0D` | Barrera: esperar el fin real |
| `0x06` | Consultar | `0x0E` | Iniciar ejecución continua |
| `0x07` | JOG sin referencia | | |

Velocidades 0 a 7: 200, 400, 800, 1600, 3200, 4800, 6400 y 8000 pulsos/s. Límite de la FPGA: 20 000 micropasos por eje.

**Sistema de coordenadas V30:** (0,0) en la esquina inferior **derecha**, X+ hacia la izquierda y Y+ hacia arriba. Las vistas muestran la hoja física, así que el dibujo no sale reflejado.

## Estructura del repositorio

```text
.
├── index.html, manifest.webmanifest
├── css/estilo.css
├── js/
│   ├── protocolo.mjs         Tramas, G-code V6 y redondeo (core_v6.py)
│   ├── braille.mjs           Braille español, plan, M300 y Perkins (braille_motor.py)
│   ├── dibujo.mjs            G-code M3/M5, validación y métricas (dibujo_v12.py)
│   ├── maquina.mjs           Estados, cola V6, impresión y dibujo (Panel + BrailleApp)
│   ├── transporte.mjs        Web Serial y FPGA simulada
│   ├── vectorizar.mjs        Vectorización y optimizador (trayectorias.py)
│   ├── worker-vectorizar.mjs Procesamiento en segundo plano
│   └── voz, ocr, vistas, nieve, ui, config, app
├── assets/          Personajes, Miku, íconos, avisos de voz y galería
├── tests/           Pruebas sin hardware y referencia de Python V30
├── docs/            Guía de accesibilidad
└── README.md        Presentación del proyecto
```

## Pruebas sin hardware

| Prueba | Qué comprueba |
|:--|:--|
| `node tests/paridad.test.mjs` | 251 comparaciones contra la app Python V30: tramas, Braille, G-code y dibujo dan **resultados idénticos**. |
| `node tests/maquina.test.mjs` | Braille, cola V6 de 151 tramos con cola llena, dibujo, STOP y botones con la FPGA simulada. |
| `node tests/vectorizar.test.mjs` | Vectorización de una imagen sintética con contornos y huecos. |

Para probar en local: `python -m http.server` en la carpeta y abre `http://localhost:8000`.

## Calibración y seguridad

El software convierte los milímetros en micropasos con una escala de **micropasos/mm** por eje. El sistema es de **lazo abierto**: el conteo de pasos no comprueba la posición física, y no hay finales de carrera ni homing. STOP, DESHABILITAR, un error o una desconexión dejan la posición **no referenciada**.

Antes de imprimir, comprueba la calibración, el origen (abajo a la derecha), los límites, la altura del plumón y el pulso del solenoide. La salida GPIO es de 3.3 V: no alimentes la bobina ni el servo desde la FPGA. **STOP por software no reemplaza una parada de emergencia física.**

[**Guía de accesibilidad**](./docs/accesibilidad.md)

## Referencias y créditos

- [Briuwu — Automatic-IG-Drawing](https://github.com/Briuwu/automatic-ig-drawing): referencia conceptual del tratamiento de imágenes.
- [Chrome for Developers — Web Serial](https://developer.chrome.com/docs/capabilities/serial?hl=es-419): documentación de la API Web Serial.
- [Tesseract.js](https://github.com/naptha/tesseract.js) y [pdf.js](https://mozilla.github.io/pdf.js/): OCR y lectura de PDF en el navegador.
- Avisos de voz con Kasane Teto (uso no comercial; revisa las condiciones de TWINDRILL).

---

<div align="center">

**Plotter Braille — Equipo 3 · Proyecto final**

<sub>Repositorio mantenido por NoctisRH</sub>

</div>
