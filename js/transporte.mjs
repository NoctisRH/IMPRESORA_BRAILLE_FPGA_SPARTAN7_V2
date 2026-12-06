// Transportes con la misma interfaz:
//   await t.abrir(baudios) · await t.escribir(Uint8Array) · await t.cerrar()
//   t.alRecibir = (Uint8Array) => {} · t.alCerrar = (error|null) => {}
import { CMD, RATES, LIMITE_FPGA } from './protocolo.mjs';

export const webSerialDisponible = () => typeof navigator !== 'undefined' && 'serial' in navigator;

/** Puerto serie real (cable FTDI 115200 o Bluetooth HC-05 9600 emparejado como puerto COM). */
export class TransporteSerial {
  constructor() { this.puerto = null; this.lector = null; this.escritor = null; this.alRecibir = null; this.alCerrar = null; this.nombre = 'Puerto serie'; }

  async abrir(baudios) {
    if (!webSerialDisponible()) throw new Error('Este navegador no tiene Web Serial. Usa Chrome o Edge de escritorio, o el modo FPGA simulada.');
    this.puerto = await navigator.serial.requestPort();
    await this.puerto.open({ baudRate: baudios, dataBits: 8, stopBits: 1, parity: 'none', flowControl: 'none' });
    const info = this.puerto.getInfo?.() || {};
    this.nombre = info.usbVendorId ? `USB ${info.usbVendorId.toString(16)}:${(info.usbProductId || 0).toString(16)}` : 'Puerto serie / Bluetooth';
    this.escritor = this.puerto.writable.getWriter();
    this._leer();
  }

  async _leer() {
    let error = null;
    try {
      while (this.puerto?.readable) {
        this.lector = this.puerto.readable.getReader();
        try {
          for (;;) {
            const { value, done } = await this.lector.read();
            if (done) break;
            if (value?.length) this.alRecibir?.(value);
          }
        } finally { this.lector.releaseLock(); this.lector = null; }
        if (this._cerrando) break;
      }
    } catch (e) { error = e; }
    if (!this._cerrando) this.alCerrar?.(error || new Error('El puerto se cerró'));
  }

  async escribir(bytes) {
    if (!this.escritor) throw new Error('Puerto cerrado');
    await this.escritor.write(bytes);
  }

  async cerrar() {
    this._cerrando = true;
    try { await this.lector?.cancel(); } catch { /* nada */ }
    try { this.escritor?.releaseLock(); } catch { /* nada */ }
    try { await this.puerto?.close(); } catch { /* nada */ }
    this.puerto = null; this.escritor = null;
  }
}

/**
 * FPGA simulada: responde a las mismas tramas que el VHDL (5A STATUS), con tiempos
 * aproximados según la velocidad. NUNCA toca hardware. Sirve para practicar,
 * demostrar la app y probar sin la máquina. `escalaTiempo` < 1 acelera la demo.
 */
export class FPGASimulada {
  constructor({ escalaTiempo = 0.35, capacidadCola = 64 } = {}) {
    this.nombre = 'FPGA simulada';
    this.escalaTiempo = escalaTiempo;
    this.capacidad = capacidadCola;
    this.alRecibir = null; this.alCerrar = null; this.alMover = null;
    this._reiniciar();
  }

  _reiniciar() {
    this.habilitada = false; this.referenciada = false; this.x = 0; this.y = 0;
    this.cola = []; this.ejecutando = false; this.barrera = false; this.ocupada = false;
    this.servo = null; this.punzon = false; this._timers = new Set(); this._abierta = false;
  }

  async abrir() { this._reiniciar(); this._abierta = true; }
  async cerrar() { for (const t of this._timers) clearTimeout(t); this._abierta = false; }

  _tras(ms, fn) {
    const t = setTimeout(() => { this._timers.delete(t); if (this._abierta) fn(); }, Math.max(0, ms * this.escalaTiempo));
    this._timers.add(t);
  }
  _responder(code, ms = 2) { this._tras(ms, () => this.alRecibir?.(new Uint8Array([0x5A, code]))); }
  _avisar() { this.alMover?.({ x: this.x, y: this.y, servo: this.servo, punzon: this.punzon, habilitada: this.habilitada }); }

  /** Pulsa un botón físico simulado (0xB1, 0xB2 o 0xB3). */
  pulsarBoton(code) { if (this._abierta) this.alRecibir?.(new Uint8Array([0x5A, code])); }

  _duracion(dx, dy, rate) {
    const pps = RATES[Math.min(7, Math.max(0, rate))] || 800;
    return 40 + (Math.max(Math.abs(dx), Math.abs(dy)) / pps) * 1000;
  }

  /** Movimiento animado (actualiza la posición durante el recorrido). */
  _mover(dx, dy, rate, alTerminar) {
    const dur = this._duracion(dx, dy, rate), x0 = this.x, y0 = this.y, pasos = Math.max(1, Math.min(30, Math.round(dur / 40)));
    this.ocupada = true;
    for (let i = 1; i <= pasos; i++) {
      this._tras((dur * i) / pasos, () => {
        if (!this.ocupada) return;
        this.x = Math.round(x0 + (dx * i) / pasos); this.y = Math.round(y0 + (dy * i) / pasos); this._avisar();
        if (i === pasos) { this.ocupada = false; alTerminar(); }
      });
    }
  }

  _procesarCola() {
    if (!this.ejecutando || this.ocupada) return;
    const tramo = this.cola.shift();
    if (!tramo) {
      // La cola puede vaciarse un momento mientras la app sigue enviando tramos:
      // la ejecución continúa hasta que llega la barrera 0x0D.
      if (this.barrera) { this.barrera = false; this.ejecutando = false; this._responder(0x00); }
      return;
    }
    this._mover(tramo.dx, tramo.dy, tramo.rate, () => this._procesarCola());
  }

  async escribir(bytes) {
    if (!this._abierta) throw new Error('FPGA simulada desconectada');
    if (bytes.length !== 10 || bytes[0] !== 0xA5) return;
    let xor = 0; for (let i = 0; i < 9; i++) xor ^= bytes[i];
    if (xor !== bytes[9]) return this._responder(0xE1);
    const dv = new DataView(bytes.buffer, bytes.byteOffset, 10);
    const cmd = bytes[1], x = dv.getInt16(2), y = dv.getInt16(4), rate = bytes[8];
    const dentro = (px, py) => px >= 0 && px <= LIMITE_FPGA && py >= 0 && py <= LIMITE_FPGA;
    switch (cmd) {
      case CMD.ENABLE: this.habilitada = true; this._avisar(); return this._responder(this.referenciada ? 0x00 : 0xE8, 30);
      case CMD.DISABLE: this.habilitada = false; this.ocupada = false; this.cola = []; this.ejecutando = false; this._avisar(); return this._responder(0x00);
      case CMD.STOP:
        for (const t of this._timers) clearTimeout(t); this._timers.clear();
        this.ocupada = false; this.cola = []; this.ejecutando = false; this.barrera = false; this.punzon = false; this._avisar();
        return this._responder(0x00);
      case CMD.STATUS: return this._responder(this.ocupada ? 0xE6 : 0x00);
      case CMD.ZERO:
        if (!this.habilitada) return this._responder(0xE2);
        this.x = 0; this.y = 0; this.referenciada = true; this._avisar(); return this._responder(0x00);
      case CMD.MOVE:
        if (!this.habilitada || !this.referenciada) return this._responder(0xE2);
        if (this.ocupada || this.ejecutando) return this._responder(0xE6);
        if (!dentro(this.x + x, this.y + y)) return this._responder(0xE4);
        return this._mover(x, y, rate, () => this._responder(0x00));
      case CMD.JOG:
        if (!this.habilitada) return this._responder(0xE2);
        if (this.ocupada || this.ejecutando) return this._responder(0xE6);
        return this._mover(x, y, rate, () => this._responder(0x00));
      case CMD.SERVO:
        if (!(x >= 0 && x <= 180)) return this._responder(0xE3);
        this.servo = x; this._avisar(); return this._responder(0x00, 350);
      case CMD.SERVO_OFF: this.servo = null; this._avisar(); return this._responder(0x00);
      case CMD.PUNCH:
        if (!(x >= 1 && x <= 1500)) return this._responder(0xE3);
        if (this.punzon) return this._responder(0xE7);
        this.punzon = true; this._avisar();
        return this._tras(x, () => { this.punzon = false; this._avisar(); this._responder(0x00); });
      case CMD.ENQUEUE: {
        if (!this.habilitada || !this.referenciada) return this._responder(0xE2);
        if (this.cola.length >= this.capacidad) return this._responder(0xE9);
        this.cola.push({ dx: x, dy: y, rate });
        if (this.ejecutando) this._procesarCola();
        return this._responder(0x00, 1);
      }
      case CMD.JOB_START: this.ejecutando = true; this._procesarCola(); return this._responder(0x00, 1);
      case CMD.BARRIER:
        if (!this.ocupada && !this.cola.length) { this.ejecutando = false; return this._responder(0x00, 1); }
        this.barrera = true; this._procesarCola(); return undefined;
      default: return this._responder(0xE0);
    }
  }
}
