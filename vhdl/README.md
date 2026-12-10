# Controlador VHDL · FPGA Spartan-6 (AVANXE)

Proyecto ISE `PROYECTO_FINAL_V5_TMCC2208.xise` con top `TOP_PLOTTER_CNC`. Reloj único de 50 MHz.

| Archivo | Función |
|:--|:--|
| `TOP_PLOTTER_CNC.vhd` | Top: USB o Bluetooth (switch S3), respuestas y eventos de botón |
| `C1_RECEPCION_UART.vhd` | Receptor UART 8N1 (115 200 USB, 9 600 Bluetooth) |
| `C2_INTERPRETE_COMANDOS.vhd` | Paquete `A5 CMD XH XL YH YL ZH ZL RATE XOR` |
| `C3_CONTROL_PLOTTER_TMC2208.vhd` | Estados, origen, límites (20 000 micropasos) y cola de 64 tramos |
| `C4_INTERPOLADOR_DDA.vhd` | Interpolación X/Y y rampa trapezoidal |
| `C5_CONTROL_MOTOR_X.vhd`, `C6_CONTROL_MOTOR_Y.vhd` | STEP 5 µs, DIR y EN para los TMC2208 (1/8 de paso) |
| `C7_CONTROL_SERVO.vhd` | PWM de 50 Hz |
| `C8_TRANSMISION_UART.vhd` | Respuesta `5A STATUS` |
| `C9_CONTROL_PUNZON.vhd` | Pulso del solenoide (gate del MOSFET), 1–1 500 ms + 100 ms de enfriamiento |
| `C10_BOTON_EVENTO.vhd` | Antirrebote de 25 ms para B1, B2 y B3 |
| `TOP_PLOTTER_CNC_AVANXE.ucf` | Pines de la tarjeta |
| `bitstream/TOP_PLOTTER_CNC.bit` | Bitstream generado, listo para programar |

Verifica los pines del UCF con tu tarjeta antes de programar. La salida `activar_punzon` es de 3.3 V y solo debe ir a la compuerta del MOSFET, nunca a la bobina.
