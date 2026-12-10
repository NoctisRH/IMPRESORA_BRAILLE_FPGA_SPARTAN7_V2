"""Panel experimental para FPGA AVANXE + 2 TMC2208 + servo + punzon.
Instalar: python -m pip install pyserial
Ejecutar: python plotter_braille.py
Protocolo legado: A5 CMD XH XL YH YL ZH ZL RATE XOR; respuesta 5A STATUS.
No convierte texto a Braille: esta etapa habilita el hardware y G-code G0/G1.
"""
from __future__ import annotations
import math
import re
import time
import tkinter as tk
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None
    list_ports = None

RATES = [200, 400, 800, 1600, 3200, 4800, 6400, 8000]
STATUS = {0: "Operación completada", 0xE0: "Comando desconocido",
          0xE1: "Checksum incorrecto", 0xE2: "Sin habilitar o sin origen",
          0xE3: "Parámetro inválido", 0xE4: "Fuera de límites del área",
          0xE5: "Movimiento cancelado", 0xE6: "FPGA ocupada",
          0xE7: "Esperar al servo/solenoide", 0xE8: "Habilitado, falta fijar origen",
          0xE9: "Cola FPGA llena (reintentando)"}


def packet(cmd: int, x: int = 0, y: int = 0, z: int = 0, rate: int = 0) -> bytes:
    for value in (x, y, z):
        if not -32768 <= value <= 32767:
            raise ValueError("Coordenada fuera del rango de 16 bits")
    if not 0 <= rate <= 255:
        raise ValueError("Velocidad fuera de rango")
    result = bytearray([0xA5, cmd])
    for value in (x, y, z):
        result.extend((value & 0xFFFF).to_bytes(2, "big"))
    result.append(rate)
    checksum = 0
    for byte in result:
        checksum ^= byte
    return bytes(result + bytearray([checksum]))


def half_away(x: float) -> int:
    """Redondeo simétrico determinista, no bankers rounding."""
    return math.copysign(math.floor(abs(x) + 0.5), x).__int__()


def split_line(dx: int, dy: int, limit: int = 32000):
    """Divide un desplazamiento largo conservando exactamente cada eje."""
    n = max(1, math.ceil(max(abs(dx), abs(dy)) / limit))
    px = py = 0
    for i in range(1, n + 1):
        nx = half_away(dx * i / n)
        ny = half_away(dy * i / n)
        yield nx-px, ny-py
        px, py = nx, ny


@dataclass
class JobMove:
    dx: int
    dy: int
    rate: int
    source: str = "G-code"


def parse_gcode(content: str, steps_x: float, steps_y: float, rate: int,
                max_x: int = 20000, max_y: int = 20000) -> list[JobMove]:
    """G0/G1 modales, G90/G91, G20/G21. Sin arcos ni ejes Z.
    Convierte objetivos absolutos ideales a pasos redondeados acumulativos;
    no redondea cada pequeño incremento independientemente.
    """
    if steps_x <= 0 or steps_y <= 0:
        raise ValueError("Los pasos/mm deben ser mayores que cero")
    absolute = True
    metric = True
    motion_mode = None
    ideal_x = ideal_y = 0.0
    last_x = last_y = 0
    moves = []
    for line_no, original in enumerate(content.splitlines(), 1):
        clean = re.sub(r"\([^)]*\)", "", original).split(";", 1)[0].upper().strip()
        if not clean or clean.startswith("%"):
            continue
        words = re.findall(r"([A-Z])\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))", clean)
        remainder = re.sub(r"([A-Z])\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))", "", clean).strip()
        if remainder or not words:
            raise ValueError(f"Línea {line_no}: instrucción no soportada: {original.strip()}")
        params = {}
        gcodes = []
        for letter, number in words:
            if letter == "G":
                gcodes.append(int(float(number)))
            elif letter in "XYF":
                params[letter] = float(number)
            elif letter == "N":
                pass
            else:
                raise ValueError(f"Línea {line_no}: {letter} no soportado")
        for g in gcodes:
            if g == 90:
                absolute = True
            elif g == 91:
                absolute = False
            elif g == 21:
                metric = True
            elif g == 20:
                metric = False
            elif g in (0, 1):
                motion_mode = g
            elif g == 92:
                raise ValueError(f"Línea {line_no}: G92 requiere sincronizar origen físico; no se admite")
            else:
                raise ValueError(f"Línea {line_no}: G{g} sin soporte (arcos, Z, M-code)")
        if "X" not in params and "Y" not in params:
            continue
        if motion_mode is None:
            raise ValueError(f"Línea {line_no}: X/Y antes de G0 o G1")
        unit = 1 if metric else 25.4
        new_x = (params.get("X", ideal_x/unit) * unit) if absolute else (ideal_x + params.get("X", 0) * unit)
        new_y = (params.get("Y", ideal_y/unit) * unit) if absolute else (ideal_y + params.get("Y", 0) * unit)
        if not math.isfinite(new_x) or not math.isfinite(new_y):
            raise ValueError(f"Línea {line_no}: coordenada no finita")
        dest_x = half_away(new_x * steps_x)
        dest_y = half_away(new_y * steps_y)
        if not (0 <= dest_x <= max_x and 0 <= dest_y <= max_y):
            raise ValueError(f"Línea {line_no}: fuera del área (0..{max_x}, 0..{max_y}) micropasos")
        for mx, my in split_line(dest_x-last_x, dest_y-last_y):
            if mx or my:
                moves.append(JobMove(mx, my, rate, f"Línea {line_no}"))
        ideal_x, ideal_y = new_x, new_y
        last_x, last_y = dest_x, dest_y
    return moves


class Panel(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Plotter CNC + Braille V6 | FPGA Spartan-6")
        self.geometry("850x790")
        self.serial_port = None
        self.pending = None
        self.rx_buf = bytearray()
        self.deadline = 0.0
        self.queue = deque()
        self.job_running = False
        self.job_sent_x = self.job_sent_y = 0
        self.job_buffered = 0
        self.job_started = False
        self.retry_move = None
        self.job_total_steps = 0
        self.position_known = False
        self.pos_x = self.pos_y = 0
        self.port_var = tk.StringVar()
        self.link_var = tk.StringVar(value="Cable FTDI (115200)")
        self.state_var = tk.StringVar(value="Desconectado")
        self.pos_var = tk.StringVar(value="Posición: NO REFERENCIADA")
        self.x_var = tk.StringVar(value="10")
        self.y_var = tk.StringVar(value="0")
        self.spm_x = tk.StringVar(value="40")
        self.spm_y = tk.StringVar(value="40")
        self.rate_var = tk.StringVar(value="2")
        self.servo_var = tk.StringVar(value="90")
        self.punch_var = tk.StringVar(value="12")
        self.filename_var = tk.StringVar(value="Ningún archivo G-code cargado")
        self.log_text = None
        self._build()
        self.refresh_ports()
        self.after(3, self.poll)
        self.protocol("WM_DELETE_WINDOW", self.close)

    def _build(self):
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        root = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(root, text="Control / G-code V6")
        a = ttk.LabelFrame(root, text="1. Comunicación UART")
        a.pack(fill="x", pady=5)
        self.ports = ttk.Combobox(a, textvariable=self.port_var, width=22, state="readonly")
        self.ports.grid(row=0, column=0, padx=6, pady=7)
        ttk.Button(a, text="Actualizar", command=self.refresh_ports).grid(row=0, column=1, padx=4)
        ttk.Combobox(a, textvariable=self.link_var, width=24, state="readonly",
                     values=["Cable FTDI (115200)", "Bluetooth HC-05 (9600)"]).grid(row=0, column=2, padx=4)
        self.connect_btn = ttk.Button(a, text="Conectar", command=self.connect)
        self.connect_btn.grid(row=0, column=3, padx=6)
        ttk.Label(a, text="S3 debe coincidir con el enlace elegido. No cambiarlo durante un trabajo.").grid(
            row=1, column=0, columnspan=4, sticky="w", padx=7, pady=2)
        b = ttk.LabelFrame(root, text="2. Motores X/Y (TMC2208)")
        b.pack(fill="x", pady=5)
        for col, (title, action) in enumerate([
            ("Habilitar X/Y", lambda: self.send(0x03)),
            ("DESHABILITAR", lambda: self.emergency(0x04)),
            ("STOP", lambda: self.emergency(0x05)),
            ("Fijar origen X=Y=0", self.zero),
            ("Consultar", lambda: self.send(0x06))]):
            ttk.Button(b, text=title, command=action).grid(row=0, column=col, padx=4, pady=6)
        ttk.Label(b, text="Movimiento relativo X (mm):").grid(row=1, column=0, sticky="w", padx=6)
        ttk.Entry(b, textvariable=self.x_var, width=9).grid(row=1, column=1, sticky="w")
        ttk.Label(b, text="Y (mm):").grid(row=1, column=2, sticky="e")
        ttk.Entry(b, textvariable=self.y_var, width=9).grid(row=1, column=3, sticky="w")
        ttk.Button(b, text="Mover X/Y", command=self.manual_move).grid(row=1, column=4, pady=5)
        ttk.Label(b, text="Micropasos/mm X:").grid(row=2, column=0, sticky="w", padx=6)
        ttk.Entry(b, textvariable=self.spm_x, width=9).grid(row=2, column=1, sticky="w")
        ttk.Label(b, text="Y:").grid(row=2, column=2, sticky="e")
        ttk.Entry(b, textvariable=self.spm_y, width=9).grid(row=2, column=3, sticky="w")
        ttk.Label(b, text="Velocidad (0..7):").grid(row=3, column=0, sticky="w", padx=6)
        ttk.Combobox(b, textvariable=self.rate_var, values=[str(i) for i in range(8)],
                     state="readonly", width=7).grid(row=3, column=1, sticky="w")
        ttk.Label(b, text="0:200  1:400  2:800  3:1600  4:3200  5:4800  6:6400  7:8000 pulsos/s",
                  wraplength=560).grid(row=3, column=2, columnspan=3, sticky="w")
        ttk.Label(b, textvariable=self.pos_var).grid(row=4, column=0, columnspan=5, sticky="w", padx=6, pady=6)
        c = ttk.LabelFrame(root, text="3. Servo de cuerda y punzón (solo señales FPGA)")
        c.pack(fill="x", pady=5)
        ttk.Label(c, text="Ángulo servo (0–180°):").grid(row=0, column=0, padx=5, pady=7)
        ttk.Entry(c, textvariable=self.servo_var, width=8).grid(row=0, column=1)
        ttk.Button(c, text="Mover servo", command=self.servo).grid(row=0, column=2, padx=5)
        ttk.Button(c, text="Desactivar PWM servo", command=lambda: self.send(0x0B)).grid(row=0, column=3, padx=5)
        ttk.Label(c, text="Pulso punzón (1–1500 ms):").grid(row=1, column=0, padx=5, pady=7)
        ttk.Entry(c, textvariable=self.punch_var, width=8).grid(row=1, column=1)
        ttk.Button(c, text="PUNZAR 1 VEZ", command=self.punch).grid(row=1, column=2, padx=5)
        ttk.Label(c, text="La salida GPIO es de 3.3 V: NO alimentar bobina ni servo desde FPGA.",
                  foreground="#a54a22").grid(row=2, column=0, columnspan=4, sticky="w", padx=5, pady=5)
        d = ttk.LabelFrame(root, text="4. Ejecutar G-code (G0/G1 X/Y, G90/G91)")
        d.pack(fill="x", pady=5)
        ttk.Button(d, text="Abrir archivo .gcode", command=self.open_gcode).grid(row=0, column=0, padx=6, pady=8)
        ttk.Label(d, textvariable=self.filename_var, width=51).grid(row=0, column=1, sticky="w")
        ttk.Button(d, text="Iniciar cola V6", command=self.start_job).grid(row=1, column=0, pady=7)
        ttk.Button(d, text="Cancelar cola / STOP", command=lambda: self.emergency(0x05)).grid(row=1, column=1, sticky="w")
        ttk.Label(d, text="No ejecuta Z, M-codes, arcos G2/G3 ni conversión de Braille en esta primera versión.",
                  foreground="#a54a22").grid(row=2, column=0, columnspan=2, sticky="w", padx=6, pady=5)
        e = ttk.LabelFrame(root, text="5. Estado y registro")
        e.pack(fill="both", expand=True, pady=5)
        ttk.Label(e, textvariable=self.state_var, wraplength=790).pack(anchor="w", padx=5)
        self.log_text = tk.Text(e, height=10, width=95, state="disabled")
        self.log_text.pack(fill="both", expand=True, padx=5, pady=4)
        self.log("INICIO: verificar drivers, límites, fuente y pinout antes de habilitar.")

    def log(self, msg):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", time.strftime("%H:%M:%S ") + msg + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def refresh_ports(self):
        if list_ports is None:
            self.state_var.set("Instala pyserial: python -m pip install pyserial")
            return
        ports = [p.device for p in list_ports.comports()]
        self.ports["values"] = ports
        if ports and self.port_var.get() not in ports:
            self.port_var.set(ports[0])

    def connect(self):
        if self.serial_port:
            self.serial_port.close()
            self.serial_port = None
            self.pending = None
            self.job_running = False
            self.job_started = False
            self.queue.clear()
            self.position_known = False
            self.connect_btn.configure(text="Conectar")
            self.state_var.set("Desconectado; estado de EN desconocido")
            self.pos_var.set("Posición: NO REFERENCIADA")
            return
        if serial is None:
            messagebox.showerror("Dependencia", "Instala pyserial")
            return
        try:
            baud = 9600 if "Bluetooth" in self.link_var.get() else 115200
            self.serial_port = serial.Serial(self.port_var.get(), baudrate=baud,
                                             timeout=0, write_timeout=1)
            self.connect_btn.configure(text="Desconectar")
            self.state_var.set(f"Conectado a {self.port_var.get()} / {baud}")
            self.log("Conexión abierta. EN no se presume habilitado.")
        except Exception as exc:
            self.serial_port = None
            messagebox.showerror("Puerto", str(exc))

    def send(self, command: int, x=0, y=0, z=0, rate=None, tag="manual"):
        if not self.serial_port:
            self.state_var.set("Conecta un puerto primero")
            return False
        if self.pending is not None:
            self.state_var.set("Hay una orden pendiente; utiliza STOP si necesitas cancelarla")
            return False
        if rate is None:
            rate = int(self.rate_var.get())
        try:
            data = packet(command, x, y, z, rate)
            self.rx_buf.clear()
            self.serial_port.reset_input_buffer()
            self.serial_port.write(data)
            self.pending = (command, x, y, tag)
            # Timeout conservador: rampa empieza a 200 pulsos/s, pero no hay limite de tiempo fijo.
            major = max(abs(x), abs(y)) if command in (1, 7) else 0
            if command == 0x0D:
                self.deadline = time.monotonic() + max(30, self.job_total_steps/200 + 30)
            else:
                self.deadline = time.monotonic() + max(3, major/200 + 10)
            self.state_var.set(f"Enviado CMD=0x{command:02X}, esperando respuesta")
            return True
        except Exception as exc:
            self.state_var.set(f"Error de transmisión: {exc}")
            return False

    def emergency(self, command):
        self.job_running = False
        self.job_started = False
        self.queue.clear()
        self.position_known = False
        self.pos_var.set("Posición DESCONOCIDA tras STOP/DISABLE; recalibrar origen")
        if not self.serial_port:
            self.state_var.set("FPGA no conectada: corta la alimentación externa si hace falta")
            return
        try:
            self.rx_buf.clear()
            self.serial_port.reset_input_buffer()
            self.serial_port.write(packet(command))
            self.pending = (command, 0, 0, "emergencia")
            self.deadline = time.monotonic() + 3
            self.log("STOP/DISABLE enviado; no equivale a parada de emergencia eléctrica")
        except Exception as exc:
            self.log(str(exc))

    def zero(self):
        if self.pending or self.job_running:
            return
        if not messagebox.askyesno("Fijar cero", "¿La herramienta está físicamente en el origen X=0 Y=0?\nNo existe sensor de homing."):
            return
        self.send(0x02)

    def manual_move(self):
        try:
            x = half_away(float(self.x_var.get().replace(",", ".")) * float(self.spm_x.get()))
            y = half_away(float(self.y_var.get().replace(",", ".")) * float(self.spm_y.get()))
            if not (-32768 <= x <= 32767 and -32768 <= y <= 32767):
                raise ValueError("Movimiento excesivo: utiliza un tramo menor")
            if not self.position_known and not messagebox.askyesno(
                    "JOG sin referencia",
                    "Sin origen, JOG ignora límites de recorrido. ¿Mover lentamente bajo supervisión?"):
                return
            self.send(0x01 if self.position_known else 0x07, x, y)
        except ValueError as exc:
            messagebox.showerror("Movimiento", str(exc))

    def servo(self):
        try:
            a = int(self.servo_var.get())
            if not 0 <= a <= 180:
                raise ValueError("0..180 grados")
            self.send(0x08, a)
        except ValueError as exc:
            messagebox.showerror("Servo", str(exc))

    def punch(self):
        try:
            ms = int(self.punch_var.get())
            if not 1 <= ms <= 1500:
                raise ValueError("1..1500 ms")
            if messagebox.askyesno("Punzón", f"¿Área libre y punzón alineado?\nAplicar {ms} ms una vez."):
                self.send(0x09, ms)
        except ValueError as exc:
            messagebox.showerror("Punzón", str(exc))

    def open_gcode(self):
        path = filedialog.askopenfilename(filetypes=[("G-code", "*.gcode *.nc *.gco *.txt"), ("Todos", "*.*")])
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
            moves = parse_gcode(text, float(self.spm_x.get()), float(self.spm_y.get()), int(self.rate_var.get()))
            self.queue = deque(moves)
            self.filename_var.set(f"{Path(path).name}: {len(moves)} movimientos")
            self.log(f"G-code validado: {len(moves)} tramos; SIN movimientos Z/solenoide.")
        except Exception as exc:
            self.queue.clear()
            messagebox.showerror("G-code", str(exc))

    def start_job(self):
        if not self.position_known:
            messagebox.showerror("Origen", "Primero ubica la herramienta en (0,0) y pulsa Fijar origen")
            return
        if self.pending or not self.serial_port or not self.queue:
            self.state_var.set("Conecta, espera orden pendiente y carga G-code")
            return
        if self.pos_x != 0 or self.pos_y != 0:
            messagebox.showerror("Origen G-code", "La cola usa coordenadas desde (0,0). Vuelve al origen físico y fija ZERO.")
            return
        self.job_running = True
        self.job_started = False
        self.job_buffered = 0
        self.job_sent_x = self.job_sent_y = 0
        self.job_total_steps = sum(max(abs(m.dx), abs(m.dy)) for m in self.queue)
        self.retry_move = None
        self.log("V6: preparando cola (hasta 48 segmentos antes de arrancar)")
        self.send_next()

    def send_next(self):
        """Protocolo V6 con prebuffer, respuesta inmediata y barrera final."""
        if not self.job_running or self.pending:
            return
        if not self.job_started and (self.job_buffered >= 48 or not self.queue):
            if self.send(0x0E, tag="job_start"):
                self.log("V6: inicio de ejecucion continua")
            return
        if self.queue:
            item = self.queue.popleft()
            self.retry_move = item
            if not self.send(0x0C, item.dx, item.dy, rate=item.rate, tag="job_enqueue"):
                self.queue.appendleft(item)
                self.job_running = False
            return
        if self.job_started:
            if self.send(0x0D, tag="job_barrier"):
                self.log("V6: esperando fin real de todos los tramos")

    def poll(self):
        if self.serial_port is not None:
            try:
                count = self.serial_port.in_waiting
                if count:
                    self.rx_buf.extend(self.serial_port.read(count))
                while len(self.rx_buf) >= 2:
                    if self.rx_buf[0] != 0x5A:
                        del self.rx_buf[0]
                        continue
                    code = self.rx_buf[1]
                    del self.rx_buf[:2]
                    # Eventos asincronos del pulsador FPGA: misma trama 5A STATUS.
                    # No consumen la respuesta de una orden pendiente.
                    if code in (0xB1, 0xB2, 0xB3):
                        if hasattr(self, "on_button_event"):
                            self.after(0, lambda evento=code: self.on_button_event(evento))
                        continue
                    if self.pending is None:
                        self.log(f"Respuesta UART no solicitada: 0x{code:02X}")
                        continue
                    cmd, x, y, tag = self.pending
                    self.pending = None
                    self.state_var.set(f"Respuesta 0x{code:02X}: {STATUS.get(code, 'Desconocido')}")
                    self.log(f"CMD {cmd:02X} -> {code:02X} {STATUS.get(code, '')}")
                    if tag == "job_enqueue":
                        if code == 0:
                            self.job_buffered += 1
                            self.job_sent_x += x
                            self.job_sent_y += y
                            self.retry_move = None
                            self.after(0, self.send_next)
                        elif code == 0xE9 and self.retry_move is not None:
                            self.queue.appendleft(self.retry_move)
                            self.retry_move = None
                            self.after(15, self.send_next)
                        else:
                            self.position_known = False
                            self.job_running = False
                            self.queue.clear()
                            self.log("Cola interrumpida; enviando STOP y perdiendo origen")
                            self.after(0, lambda: self.emergency(0x05))
                    elif tag == "job_start":
                        if code == 0:
                            self.job_started = True
                            self.after(0, self.send_next)
                        else:
                            self.job_running = False
                            self.position_known = False
                            self.queue.clear()
                            self.after(0, lambda: self.emergency(0x05))
                    elif tag == "job_barrier":
                        self.job_running = False
                        if code == 0:
                            self.pos_x += self.job_sent_x
                            self.pos_y += self.job_sent_y
                            self.log("V6: todos los segmentos completados")
                        else:
                            self.position_known = False
                            self.after(0, lambda: self.emergency(0x05))
                    elif code == 0:
                        if cmd == 0x02:
                            self.pos_x = self.pos_y = 0
                            self.position_known = True
                        if cmd in (0x01, 0x07):
                            self.pos_x += x
                            self.pos_y += y
                    else:
                        if cmd in (1, 7) or tag == "job":
                            self.position_known = False
                            self.job_running = False
                            self.queue.clear()
                    if cmd in (4, 5):
                        self.position_known = False
                    if hasattr(self, "_on_braille_response"):
                        self._on_braille_response(cmd, code, x, y, tag)
                    self.pos_var.set((f"Posición estimada: X={self.pos_x}, Y={self.pos_y} micropasos"
                                      if self.position_known else "Posición: NO REFERENCIADA"))
                if self.pending and time.monotonic() > self.deadline:
                    cmd_timeout = self.pending[0]
                    self.log("TIMEOUT: posición y estado del equipo inciertos; no repetir orden automáticamente")
                    self.pending = None
                    self.job_running = False
                    self.queue.clear()
                    self.position_known = False
                    self.pos_var.set("Posición: NO REFERENCIADA")
                    if cmd_timeout not in (0x04, 0x05):
                        self.after(0, lambda: self.emergency(0x05))
            except Exception as exc:
                self.log(f"Error UART: {exc}")
                self.pending = None
                self.job_running = False
                self.position_known = False
                try: self.serial_port.close()
                except Exception: pass
                self.serial_port = None
        self.after(3, self.poll)

    def close(self):
        # No prometer que EN=HIGH si la UART ya se desconecto.
        if self.serial_port:
            try:
                self.serial_port.write(packet(4))
                self.serial_port.flush()
                self.serial_port.close()
            except Exception:
                pass
        self.destroy()


if __name__ == "__main__":
    Panel().mainloop()
