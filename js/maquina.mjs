// Lógica de la máquina, traducida de core_v6.Panel y aplicacion_braille.BrailleApp (V48).
// V31+: (0,0) arriba a la DERECHA de la hoja, X+ izquierda, Y+ abajo. V32: documentos de varias hojas y relieve con punzón.
// No tiene interfaz: emite eventos y la UI decide cómo mostrarlos/anunciarlos.
// Las confirmaciones de seguridad (diálogos) las hace la UI ANTES de llamar a estos métodos.
import { CMD, STATUS, packet, halfAway, hex, LIMITE_FPGA, BOTONES } from './protocolo.mjs';
import { convertirTrazoPasos, validarTrazos } from './dibujo.mjs';

const ahora = () => performance.now() / 1000;

export class Maquina extends EventTarget {
  /** @param {() => object} obtenerConfig devuelve los valores numéricos actuales de configuración */
  constructor(obtenerConfig) {
    super();
    this.cfg = obtenerConfig;
    this.transporte = null;
    this.pending = null; this.deadline = 0; this.rxBuf = [];
    this.queue = []; this.jobRunning = false; this.jobStarted = false; this.jobBuffered = 0;
    this.jobSentX = 0; this.jobSentY = 0; this.retryMove = null; this.jobTotalSteps = 0;
    this.positionKnown = false; this.posX = 0; this.posY = 0;
    this.motoresHabilitados = false; this.herramienta = null;
    // Braille
    this.plan = null; this.trabajoBraille = []; this.pasoBraille = 0; this.impresionBraille = false;
    this.brailleRegresando = false; this._recuperacion = null; this.trabajoTipo = 'braille';
    // Documento de varias hojas (V32)
    this.paginas = []; this.hojaActual = 0; this.esperandoHoja = false; this.hojaInterrumpida = null;
    // Dibujo
    this.trazos = []; this.dibujoActivo = false; this.dibujoIndice = 0; this.dibujoMovs = [];
    this.estado = 'Desconectado';
    this._reloj = setInterval(() => this._vigilar(), 50);
  }

  get conectado() { return this.transporte !== null; }
  get ocupado() { return this.pending !== null || this.jobRunning || this.impresionBraille || this.dibujoActivo; }

  // ---------------- eventos ----------------
  _emit(tipo, detalle = {}) { this.dispatchEvent(new CustomEvent(tipo, { detail: detalle })); }
  log(msg, nivel = 'info') { this._emit('log', { msg, nivel }); }
  _estado(texto) { this.estado = texto; this._emit('estado', { texto }); }
  _cambio() { this._emit('cambio'); }
  _braille(texto, nivel = 'info') { this._emit('braille', { texto, nivel }); }
  _dibujo(texto, nivel = 'info') { this._emit('dibujo', { texto, nivel }); }
  get textoPosicion() {
    return this.positionKnown ? `Posición estimada: X=${this.posX}, Y=${this.posY} micropasos` : 'Posición: NO REFERENCIADA';
  }

  // ---------------- conexión ----------------
  async conectar(transporte, baudios) {
    if (this.transporte) await this.desconectar();
    this._cancelarEsperasBraille();
    this.impresionBraille = false; this.motoresHabilitados = false;
    transporte.alRecibir = (bytes) => this._recibir(bytes);
    transporte.alCerrar = (err) => this._perdida(err);
    await transporte.abrir(baudios);
    this.transporte = transporte;
    this._estado(`Conectado a ${transporte.nombre}${baudios ? ' / ' + baudios : ''}`);
    this.log('Conexión abierta. EN no se presume habilitado.');
    this._cambio();
  }

  async desconectar() {
    const t = this.transporte;
    this.transporte = null;
    this.pending = null; this.jobRunning = false; this.jobStarted = false; this.queue = [];
    this.positionKnown = false; this.impresionBraille = false; this.dibujoActivo = false; this.motoresHabilitados = false;
    this._cancelarEsperasBraille();
    if (t) {
      try { await t.escribir(packet(CMD.DISABLE)); } catch { /* ya cerrado */ }
      try { await t.cerrar(); } catch { /* nada */ }
    }
    this._estado('Desconectado; estado de EN desconocido');
    this._cambio();
  }

  _perdida(err) {
    if (!this.transporte) return;
    this.log(`Error UART: ${err?.message || err}`, 'error');
    this.transporte = null; this.pending = null; this.jobRunning = false; this.positionKnown = false;
    if (this.impresionBraille) this._brailleFail('Comunicación perdida durante el trabajo; STOP y revisar antes de continuar.');
    if (this.dibujoActivo) { this.dibujoActivo = false; this._dibujo('DIBUJO DETENIDO: comunicación perdida', 'error'); this._emit('trabajo', { tipo: 'dibujo', fase: 'fallo' }); }
    this._estado('Conexión perdida');
    this._cambio();
  }

  // ---------------- envío ----------------
  send(command, x = 0, y = 0, z = 0, rate = null, tag = 'manual') {
    // Reglas de seguridad de BrailleApp.send
    if (this.dibujoActivo && command === CMD.PUNCH) { this.log('SEGURIDAD: pulso punzón rechazado en modo dibujo', 'error'); return false; }
    if (command === CMD.SERVO && !tag.startsWith('dibujo_')) { this.log('SEGURIDAD: servo exclusivo de DIBUJO; orden externa bloqueada', 'error'); return false; }
    if (!this.transporte) { this._estado('Conecta un puerto primero'); return false; }
    if (this.pending !== null) { this._estado('Hay una orden pendiente; utiliza STOP si necesitas cancelarla'); return false; }
    if (rate === null) rate = this.cfg().velocidad;
    let data;
    try { data = packet(command, x, y, z, rate); } catch (e) { this._estado(`Error de transmisión: ${e.message}`); return false; }
    this.rxBuf = [];
    this.pending = { cmd: command, x, y, tag };
    const major = (command === CMD.MOVE || command === CMD.JOG) ? Math.max(Math.abs(x), Math.abs(y)) : 0;
    this.deadline = ahora() + (command === CMD.BARRIER ? Math.max(30, this.jobTotalSteps / 200 + 30) : Math.max(3, major / 200 + 10));
    this.transporte.escribir(data).catch((e) => this._perdida(e));
    this._estado(`Enviado CMD=${hex(command)}, esperando respuesta`);
    this._cambio();
    return true;
  }

  emergency(command) {
    this._cancelarEsperasBraille();
    const habiaDibujo = this.dibujoActivo, habiaBraille = this.impresionBraille;
    this.dibujoActivo = false; this.impresionBraille = false;
    if (command === CMD.DISABLE) this.motoresHabilitados = false;
    this.jobRunning = false; this.jobStarted = false; this.queue = [];
    this.positionKnown = false;
    this._emit('posicion', { texto: 'Posición DESCONOCIDA tras STOP/DISABLE; recalibrar origen' });
    if (habiaBraille) { this._marcarInterrupcion(); this._emit('trabajo', { tipo: this.trabajoTipo, fase: 'fallo' }); }
    if (habiaDibujo) this._emit('trabajo', { tipo: 'dibujo', fase: 'fallo' });
    if (!this.transporte) { this._estado('FPGA no conectada: corta la alimentación externa si hace falta'); this._cambio(); return; }
    this.rxBuf = [];
    this.transporte.escribir(packet(command)).catch((e) => this._perdida(e));
    this.pending = { cmd: command, x: 0, y: 0, tag: 'emergencia' };
    this.deadline = ahora() + 3;
    this.log('STOP/DISABLE enviado; no equivale a parada de emergencia eléctrica', 'aviso');
    this._cambio();
  }

  // ---------------- recepción (Panel.poll) ----------------
  _recibir(bytes) {
    for (const b of bytes) this.rxBuf.push(b);
    while (this.rxBuf.length >= 2) {
      if (this.rxBuf[0] !== 0x5A) { this.rxBuf.shift(); continue; }
      const code = this.rxBuf[1];
      this.rxBuf.splice(0, 2);
      if (code === 0xB1 || code === 0xB2 || code === 0xB3) { this.log('BOTÓN FPGA: ' + BOTONES[code]); this._emit('boton', { code }); continue; }
      if (this.pending === null) { this.log(`Respuesta UART no solicitada: ${hex(code)}`); continue; }
      this._respuesta(code);
    }
  }

  _respuesta(code) {
    const { cmd, x, y, tag } = this.pending;
    this.pending = null;
    this._estado(`Respuesta ${hex(code)}: ${STATUS[code] || 'Desconocido'}`);
    this.log(`CMD ${hex(cmd)} → ${hex(code)} ${STATUS[code] || ''}`, code === 0 ? 'info' : 'aviso');
    this._emit('respuesta', { cmd, code, tag });
    if (tag === 'job_enqueue') {
      if (code === 0) {
        this.jobBuffered++; this.jobSentX += x; this.jobSentY += y; this.retryMove = null;
        queueMicrotask(() => this.sendNext());
      } else if (code === 0xE9 && this.retryMove) {
        this.queue.unshift(this.retryMove); this.retryMove = null;
        setTimeout(() => this.sendNext(), 15);
      } else {
        this.positionKnown = false; this.jobRunning = false; this.queue = [];
        this.log('Cola interrumpida; enviando STOP y perdiendo origen', 'error');
        setTimeout(() => this.emergency(CMD.STOP), 0);
      }
    } else if (tag === 'job_start') {
      if (code === 0) { this.jobStarted = true; queueMicrotask(() => this.sendNext()); }
      else { this.jobRunning = false; this.positionKnown = false; this.queue = []; setTimeout(() => this.emergency(CMD.STOP), 0); }
    } else if (tag === 'job_barrier') {
      this.jobRunning = false;
      if (code === 0) {
        this.posX += this.jobSentX; this.posY += this.jobSentY;
        this.log('V6: todos los segmentos completados');
        if (!this.dibujoActivo) this._emit('trabajo', { tipo: 'gcode', fase: 'fin_ok' });
      } else { this.positionKnown = false; setTimeout(() => this.emergency(CMD.STOP), 0); }
    } else if (code === 0) {
      if (cmd === CMD.ZERO) { this.posX = 0; this.posY = 0; this.positionKnown = true; }
      if (cmd === CMD.MOVE || cmd === CMD.JOG) { this.posX += x; this.posY += y; }
    } else if (cmd === CMD.MOVE || cmd === CMD.JOG || tag === 'job') {
      this.positionKnown = false; this.jobRunning = false; this.queue = [];
    }
    if (cmd === CMD.DISABLE || cmd === CMD.STOP) this.positionKnown = false;
    this._onBrailleResponse(cmd, code, tag);
    this._emit('posicion', { texto: this.textoPosicion });
    this._cambio();
  }

  _vigilar() {
    if (this.pending && ahora() > this.deadline) {
      const cmd = this.pending.cmd;
      this.log('TIMEOUT: posición y estado del equipo inciertos; no repetir orden automáticamente', 'error');
      this.pending = null; this.jobRunning = false; this.queue = []; this.positionKnown = false;
      this._emit('posicion', { texto: 'Posición: NO REFERENCIADA' });
      if (cmd !== CMD.DISABLE && cmd !== CMD.STOP) setTimeout(() => this.emergency(CMD.STOP), 0);
      this._cambio();
    }
    if (this.impresionBraille && (!this.positionKnown || !this.transporte)) {
      this._brailleFail('Comunicación o referencia perdida durante el trabajo; STOP y revisar antes de continuar.');
    }
  }

  // ---------------- órdenes básicas ----------------
  habilitar() { return this.send(CMD.ENABLE); }
  deshabilitar() { this.emergency(CMD.DISABLE); }
  stop() {
    if (this.impresionBraille) this._braille('Cancelado: referencia desconocida; revisar eje antes de continuar.', 'aviso');
    this.emergency(CMD.STOP);
  }
  consultar() { return this.send(CMD.STATUS); }
  /** La UI debe haber confirmado que la herramienta está físicamente en (0,0). */
  fijarOrigen() {
    if (this.pending || this.jobRunning) return false;
    return this.send(CMD.ZERO);
  }

  _limitesSoftware() {
    const c = this.cfg();
    return [Math.min(LIMITE_FPGA, halfAway(c.spm_x * c.ancho)), Math.min(LIMITE_FPGA, halfAway(c.spm_y * c.alto))];
  }
  validarDestino(x, y) {
    const [mx, my] = this._limitesSoftware();
    if (!(x >= 0 && x <= mx && y >= 0 && y <= my)) throw new Error(`Fuera de área software: X=0..${mx}, Y=0..${my} micropasos`);
  }

  /** JOG en mm (dirX/dirY ∈ -1,0,1). Sin referencia la UI debe haber confirmado. */
  jog(dirX, dirY, mm) {
    if (this.impresionBraille || this.jobRunning || this.pending !== null) throw new Error('Espera a que termine el trabajo o la orden pendiente.');
    if (!this.transporte) throw new Error('Conecta la FPGA antes de mover.');
    if (!(mm > 0)) throw new Error('El tamaño de JOG debe ser positivo.');
    const c = this.cfg();
    const x = halfAway(mm * dirX * c.spm_x), y = halfAway(mm * dirY * c.spm_y);
    if (!x && !y) throw new Error('El avance es menor que un micropaso. Aumenta los mm de JOG.');
    if (Math.abs(x) > 32767 || Math.abs(y) > 32767) throw new Error('Avance demasiado grande para una orden.');
    if (this.positionKnown) this.validarDestino(this.posX + x, this.posY + y);
    return this.send(this.positionKnown ? CMD.MOVE : CMD.JOG, x, y, 0, c.velocidad_jog);
  }

  /** V45: movimiento relativo en mm con X e Y JUNTOS en una sola orden (igual que los botones diagonales). */
  moverMm(dxMm, dyMm, tag = 'ia_jog') {
    if (this.impresionBraille || this.jobRunning || this.dibujoActivo || this.pending !== null) throw new Error('Espera a que termine el trabajo o la orden pendiente.');
    if (!this.transporte) throw new Error('Conecta la FPGA antes de mover.');
    if (!this.positionKnown) throw new Error('Primero fija el origen (0,0): sin referencia no puedo validar los límites.');
    if (!this.motoresHabilitados) throw new Error('Habilita los motores X/Y primero.');
    const c = this.cfg();
    const dx = halfAway(dxMm * c.spm_x), dy = halfAway(dyMm * c.spm_y);
    if (!dx && !dy) throw new Error('El movimiento es menor que un micropaso.');
    if (Math.abs(dx) > 32767 || Math.abs(dy) > 32767) throw new Error('Movimiento demasiado grande para una orden.');
    this.validarDestino(this.posX + dx, this.posY + dy);
    if (!this.send(CMD.MOVE, dx, dy, 0, c.velocidad_jog, tag)) throw new Error('No se pudo enviar la orden de movimiento.');
    return [dx, dy];
  }

  volverOrigen() {
    if (!this.positionKnown) throw new Error('No se conoce (0,0). Necesitas una referencia válida; no hay homing.');
    if (!this.transporte || this.pending || this.jobRunning || this.impresionBraille) throw new Error('Conecta y espera a que termine la orden o el trabajo.');
    if (this.posX === 0 && this.posY === 0) { this._estado('Ya estamos en el origen estimado (0,0).'); return false; }
    const dx = -this.posX, dy = -this.posY;
    if (Math.abs(dx) > 32767 || Math.abs(dy) > 32767) throw new Error('Recorrido demasiado largo para una orden UART.');
    return this.send(CMD.MOVE, dx, dy, 0, this.cfg().velocidad_jog, 'regreso_manual');
  }

  // ---------------- cola G-code V6 ----------------
  iniciarCola(movimientos) {
    if (!this.positionKnown) throw new Error('Primero ubica la herramienta en (0,0) y pulsa Fijar origen');
    if (this.pending || !this.transporte || !movimientos.length) throw new Error('Conecta, espera la orden pendiente y carga un G-code');
    if (this.posX !== 0 || this.posY !== 0) throw new Error('La cola usa coordenadas desde (0,0). Vuelve al origen físico y fija ZERO.');
    this.queue = movimientos.map((m) => ({ ...m }));
    this._prepararCola();
    this.log('V6: preparando cola (hasta 48 segmentos antes de arrancar)');
    this.sendNext();
  }

  _prepararCola() {
    this.jobRunning = true; this.jobStarted = false; this.jobBuffered = 0;
    this.jobSentX = 0; this.jobSentY = 0; this.retryMove = null;
    this.jobTotalSteps = this.queue.reduce((s, m) => s + Math.max(Math.abs(m.dx), Math.abs(m.dy)), 0);
    this.jobInicial = this.queue.length;
  }

  sendNext() {
    if (!this.jobRunning || this.pending) return;
    if (!this.jobStarted && (this.jobBuffered >= 48 || !this.queue.length)) {
      if (this.send(CMD.JOB_START, 0, 0, 0, null, 'job_start')) this.log('V6: inicio de ejecución continua');
      return;
    }
    if (this.queue.length) {
      const item = this.queue.shift();
      this.retryMove = item;
      if (!this.send(CMD.ENQUEUE, item.dx, item.dy, 0, item.rate, 'job_enqueue')) { this.queue.unshift(item); this.jobRunning = false; }
      return;
    }
    if (this.jobStarted && this.send(CMD.BARRIER, 0, 0, 0, null, 'job_barrier')) this.log('V6: esperando fin real de todos los tramos');
  }

  get progresoCola() { return this.jobInicial ? 1 - this.queue.length / this.jobInicial : 0; }

  // ---------------- Braille ----------------
  confirmarHerramienta(tipo) {
    if (this.impresionBraille || this.dibujoActivo || this.jobRunning || this.pending) throw new Error('Espera a que termine la operación antes de cambiar de herramienta.');
    this.herramienta = tipo;
    this._cambio();
  }

  _cancelarEsperasBraille() { if (this._recuperacion) { clearTimeout(this._recuperacion); this._recuperacion = null; } }

  /** Valida un plan contra el área de Python y los límites VHDL. */
  validarPlan(plan) {
    const c = this.cfg();
    if (!(c.spm_x > 0) || !(c.spm_y > 0)) throw new Error('Calibra micropasos/mm de ambos ejes');
    for (const p of plan.puntos) {
      if (!(p.x >= 0 && p.x <= c.ancho && p.y >= 0 && p.y <= c.alto)) throw new Error(`El punto (${p.x}, ${p.y}) excede el área (${c.ancho} × ${c.alto} mm).`);
      const px = halfAway(p.x * c.spm_x), py = halfAway(p.y * c.spm_y);
      if (!(px >= 0 && px <= LIMITE_FPGA && py >= 0 && py <= LIMITE_FPGA)) throw new Error(`La coordenada (${p.x}, ${p.y}) excede los límites VHDL (20 000 micropasos por eje).`);
    }
  }

  /** Comprueba todo lo necesario para imprimir; devuelve un texto con el motivo o null. */
  motivoNoImprimir() {
    if (this.dibujoActivo || this.jobRunning || this.pending) return 'Existe una operación en curso.';
    if (this.herramienta !== 'braille') return 'Confirma primero la herramienta Braille (botón «Confirmar herramienta Braille»).';
    if (!this.transporte) return 'Conecta la FPGA.';
    if (!this.positionKnown) return 'Fija primero el origen físico X=Y=0 (no hay homing).';
    if (!this.motoresHabilitados) return 'Pulsa «Habilitar X/Y» y espera la confirmación de la FPGA.';
    return null;
  }

  /** V32: imprime un documento hoja por hoja, con pausa para cambiar el papel entre hojas. */
  iniciarDocumento(paginas, desde = 0) {
    if (!paginas?.length) throw new Error('No hay hojas que imprimir.');
    if (!(desde >= 0 && desde < paginas.length)) throw new Error('Hoja fuera del documento.');
    const motivo = this.motivoNoImprimir();
    if (motivo) throw new Error(motivo);
    this.paginas = paginas; this.hojaActual = desde; this.esperandoHoja = false; this.hojaInterrumpida = null;
    this.iniciarBraille(paginas[desde]);
  }

  /** Tras cambiar el papel: sigue con la hoja pendiente (botón Imprimir o B3). */
  continuarDocumento() {
    if (!this.esperandoHoja) throw new Error('No hay ninguna hoja pendiente.');
    const motivo = this.motivoNoImprimir();
    if (motivo) throw new Error(motivo);
    this._emit('hoja', { fase: 'reanudar', hoja: this.hojaActual, total: this.paginas.length });
    this.esperandoHoja = false;
    this.iniciarBraille(this.paginas[this.hojaActual]);
  }

  cancelarDocumento() { this.paginas = []; this.hojaActual = 0; this.esperandoHoja = false; this.hojaInterrumpida = null; this._cambio(); }

  _marcarInterrupcion() {
    if (this.trabajoTipo === 'braille' && this.paginas.length > 1) this.hojaInterrumpida = this.hojaActual;
    this.esperandoHoja = false;
  }

  /** Dibujo en relieve: mismos golpes de punzón que el Braille. `puntos` en mm físicos [[x, y], ...]. */
  iniciarRelieve(puntos) {
    if (this.impresionBraille) return;
    if (this.esperandoHoja) throw new Error('Hay un documento Braille a medio imprimir. Termínalo o cancélalo antes del relieve.');
    const motivo = this.motivoNoImprimir();
    if (motivo) throw new Error(motivo);
    if (this.posX || this.posY) throw new Error('Regresa al origen físico (0,0) antes de imprimir el relieve.');
    if (!puntos?.length) throw new Error('El dibujo no genera puntos de relieve.');
    const plan = { celdas: [], puntos: puntos.map(([x, y], i) => ({ x, y, linea: 0, columna: i, numero: 0 })), vista_unicode: '', filas: 1, columnas: puntos.length };
    this.iniciarBraille(plan, 'relieve', true);
  }

  iniciarBraille(plan, tipo = 'braille', sinDuplicados = false) {
    if (this.impresionBraille) return;
    const motivo = this.motivoNoImprimir();
    if (motivo) throw new Error(motivo);
    const c = this.cfg();
    this.validarPlan(plan);
    let trabajo = plan.puntos.map((p) => [halfAway(p.x * c.spm_x), halfAway(p.y * c.spm_y)]);
    if (sinDuplicados) { const vistos = new Set(); trabajo = trabajo.filter((t) => { const k = t.join(','); if (vistos.has(k)) return false; vistos.add(k); return true; }); }
    if (new Set(trabajo.map((t) => t.join(','))).size !== trabajo.length) throw new Error('La resolución en micropasos/mm es insuficiente: varios puntos coinciden en el mismo micropaso.');
    for (const [x, y] of trabajo) this.validarDestino(x, y);
    this.plan = plan; this.trabajoBraille = trabajo; this.trabajoTipo = tipo;
    if (tipo !== 'braille') { this.paginas = []; this.esperandoHoja = false; }
    this._cancelarEsperasBraille();
    this.impresionBraille = true; this.pasoBraille = 0; this.brailleRegresando = false;
    const n = this.paginas.length;
    this._braille(tipo === 'relieve' ? `Iniciando dibujo en relieve: ${trabajo.length} puntos (solo X/Y + punzón)...`
      : n > 1 ? `Imprimiendo hoja ${this.hojaActual + 1} de ${n} (solo X/Y + punzón)...` : 'Iniciando secuencia Braille (solo X/Y + punzón)...');
    this._emit('trabajo', { tipo, fase: 'inicio', total: trabajo.length, hoja: this.hojaActual, hojas: n });
    this._brailleNext();
  }

  _brailleNext() {
    if (!this.impresionBraille || this.pending) return;
    const total = this.trabajoBraille.length;
    if (this.pasoBraille >= total) {
      if (!this.brailleRegresando && (this.posX || this.posY)) {
        if (!this.positionKnown) return this._brailleFail('No es posible regresar: se perdió la referencia.');
        this.brailleRegresando = true;
        this._braille('Puntos terminados. Regresando simultáneamente X/Y a (0,0)...');
        if (!this.send(CMD.MOVE, -this.posX, -this.posY, 0, this.cfg().velocidad_braille, 'braille_regreso')) this._brailleFail('No se pudo ordenar el regreso al origen');
        return;
      }
      this.impresionBraille = false;
      if (this.trabajoTipo === 'braille' && this.paginas.length > 1 && this.hojaActual + 1 < this.paginas.length) {
        // Fin de una hoja intermedia: pausa hasta que el usuario cambie el papel.
        this.hojaActual++; this.esperandoHoja = true;
        this._braille(`Hoja ${this.hojaActual} de ${this.paginas.length} terminada. Coloca la hoja ${this.hojaActual + 1} con su esquina en el origen y pulsa Imprimir (o B3).`, 'exito');
        this.log(`Braille: cambio de hoja (${this.hojaActual}/${this.paginas.length}).`);
        this._emit('hoja', { fase: 'cambio', hoja: this.hojaActual, total: this.paginas.length });
        this._cambio();
        return;
      }
      const hojas = this.paginas.length;
      this._braille(this.trabajoTipo === 'relieve' ? `Finalizados ${this.pasoBraille} puntos de relieve; regresó a (0,0).`
        : `Finalizados ${this.pasoBraille} puntos; retorno a origen completado.${hojas > 1 ? ` Documento completo: ${hojas} hojas.` : ''}`, 'exito');
      if (this.trabajoTipo === 'braille') { this.paginas = []; this.hojaActual = 0; this.hojaInterrumpida = null; }
      this._emit('trabajo', { tipo: this.trabajoTipo, fase: 'fin_ok', total, hojas });
      this._cambio();
      return;
    }
    const [dx0, dy0] = this.trabajoBraille[this.pasoBraille];
    const dx = dx0 - this.posX, dy = dy0 - this.posY;
    this._braille(`Punto ${this.pasoBraille + 1} de ${total}. Destino X=${dx0}, Y=${dy0} micropasos.`);
    this._emit('progreso', { tipo: this.trabajoTipo, actual: this.pasoBraille, total });
    if (dx || dy) {
      if (Math.abs(dx) > 32000 || Math.abs(dy) > 32000) return this._brailleFail('Desplazamiento excesivo; hace falta dividirlo en varios tramos.');
      if (!this.send(CMD.MOVE, dx, dy, 0, this.cfg().velocidad_braille, 'braille_move')) this._brailleFail('No se pudo enviar el movimiento');
    } else this._braillePulse();
  }

  _braillePulse() {
    if (!this.send(CMD.PUNCH, this.cfg().duracion_punzon, 0, 0, null, 'braille_punch')) this._brailleFail('No se pudo enviar el pulso del punzón');
  }

  _onBrailleResponse(cmd, code, tag) {
    if (cmd === CMD.ENABLE && (code === 0 || code === 0xE8)) this.motoresHabilitados = true;
    if (cmd === CMD.DISABLE || cmd === CMD.STOP) {
      if (cmd === CMD.DISABLE) this.motoresHabilitados = false;
      this.impresionBraille = false;
    }
    if (tag.startsWith('dibujo_')) return this._respuestaDibujo(cmd, code, tag);
    if (tag === 'job_barrier' && this.dibujoActivo) {
      if (code === 0) setTimeout(() => this._dibujoTerminarTrazo(), 0);
      else this._falloDibujo('Error en ejecución de cola V6');
      return;
    }
    if (!tag.startsWith('braille_')) return;
    if (code !== 0) {
      if (tag === 'braille_prueba_punzon') {
        this._emit('punzon', { texto: `FPGA rechazó punzón (${hex(code)}). 0xE7: controlador ocupado/en enfriamiento; 0xE3: parámetro no válido.`, nivel: 'error' });
        return;
      }
      this._brailleFail(`FPGA devolvió ${hex(code)}; comprueba referencia antes de reiniciar`);
      return;
    }
    if (tag === 'braille_move') setTimeout(() => this._braillePulse(), 1);
    if (tag === 'braille_regreso') setTimeout(() => this._brailleNext(), 1);
    if (tag === 'braille_punch') {
      this.pasoBraille++;
      const espera = this.cfg().recuperacion_punzon;
      this._braille(`Punto ${this.pasoBraille} de ${this.trabajoBraille.length}: esperando retracción ${espera} ms antes de mover X/Y...`);
      this._emit('progreso', { tipo: this.trabajoTipo, actual: this.pasoBraille, total: this.trabajoBraille.length });
      this._recuperacion = setTimeout(() => { this._recuperacion = null; this._brailleNext(); }, espera);
    }
    if (tag === 'braille_prueba_punzon') this._emit('punzon', { texto: 'FPGA confirmó fin del pulso. Comprueba retracción física y temperatura antes de repetir.', nivel: 'exito' });
  }

  _brailleFail(texto) {
    this._cancelarEsperasBraille();
    const estaba = this.impresionBraille;
    this.impresionBraille = false; this.brailleRegresando = false; this.positionKnown = false;
    this._emit('posicion', { texto: 'Posición NO REFERENCIADA después del error' });
    if (estaba) this._marcarInterrupcion();
    this._braille((this.trabajoTipo === 'relieve' ? 'DIBUJO EN RELIEVE DETENIDO: ' : 'IMPRESIÓN DETENIDA: ') + texto, 'error');
    this.log('Braille: ' + texto, 'error');
    if (estaba) this._emit('trabajo', { tipo: this.trabajoTipo, fase: 'fallo' });
    this._cambio();
  }

  /** Prueba REAL del punzón (0x09). La UI confirma pulsos largos antes. */
  probarPunzon() {
    if (this.dibujoActivo || this.impresionBraille || this.pending || this.jobRunning) throw new Error('Prueba bloqueada: termina la impresión u orden UART pendiente.');
    if (!this.transporte) throw new Error('No hay conexión UART con la FPGA. Usa «Simular punzón» para probar sin hardware.');
    if (this.herramienta !== 'braille') throw new Error('Primero confirma la herramienta Braille instalada (no se requiere disparar).');
    const ms = this.cfg().duracion_punzon;
    if (!this.send(CMD.PUNCH, ms, 0, 0, null, 'braille_prueba_punzon')) throw new Error('La orden 0x09 no se envió. Revisa conexión y órdenes pendientes.');
    return ms;
  }

  // ---------------- Dibujo ----------------
  probarServo(angulo) {
    if (this.impresionBraille || this.dibujoActivo) throw new Error('Trabajo en curso');
    if (!(angulo >= 0 && angulo <= 180)) throw new Error('Ángulo fuera de 0–180 grados');
    if (!this.send(CMD.SERVO, angulo, 0, 0, null, 'dibujo_prueba')) throw new Error('Conecta la FPGA y termina la orden anterior');
  }

  motivoNoDibujar() {
    if (this.impresionBraille || this.dibujoActivo || this.jobRunning || this.pending) return 'Hay una operación en curso.';
    if (!this.transporte || !this.positionKnown || !this.motoresHabilitados) return 'Conecta, habilita X/Y y fija físicamente el origen antes de dibujar.';
    if (this.posX || this.posY) return 'Regresa al origen físico (0,0) antes de dibujar.';
    if (this.herramienta !== 'dibujo') return 'Confirma una vez el plumón instalado («Confirmar herramienta de dibujo»).';
    return null;
  }

  iniciarDibujo(trazos) {
    const motivo = this.motivoNoDibujar();
    if (motivo) throw new Error(motivo);
    const c = this.cfg();
    validarTrazos(trazos, c.ancho, c.alto, c.spm_x, c.spm_y);
    for (const k of ['dib_servo_arriba', 'dib_servo_contacto', 'dib_servo_abajo']) if (!(c[k] >= 0 && c[k] <= 180)) throw new Error('Servo fuera de 0–180°');
    this.trazos = trazos; this.dibujoActivo = true; this.dibujoIndice = 0;
    this._dibujo('Iniciando dibujo. Plumón a posición levantada...');
    this._emit('trabajo', { tipo: 'dibujo', fase: 'inicio', total: trazos.length });
    if (!this.send(CMD.SERVO, c.dib_servo_arriba, 0, 0, null, 'dibujo_iniciar')) this._falloDibujo('No se pudo habilitar el servo');
    this._cambio();
  }

  _dibujoSiguiente() {
    if (!this.dibujoActivo || this.pending || this.jobRunning) return;
    const c = this.cfg();
    if (this.dibujoIndice >= this.trazos.length) {
      if (!this.positionKnown) return this._falloDibujo('No se puede regresar: referencia perdida');
      if (this.posX || this.posY) {
        this._dibujo('Dibujo completo; plumón arriba y regresando a origen...');
        if (!this.send(CMD.MOVE, -this.posX, -this.posY, 0, c.dib_velocidad, 'dibujo_regreso')) this._falloDibujo('Error regreso a origen');
        return;
      }
      this.dibujoActivo = false;
      this._dibujo('Dibujo terminado. Servo arriba; herramienta en reposo.', 'exito');
      this._emit('trabajo', { tipo: 'dibujo', fase: 'fin_ok' });
      this._cambio();
      return;
    }
    const { origen, movimientos } = convertirTrazoPasos(this.trazos[this.dibujoIndice], c.spm_x, c.spm_y, c.dib_velocidad);
    this.dibujoMovs = movimientos;
    const dx = origen[0] - this.posX, dy = origen[1] - this.posY;
    this._dibujo(`Trazo ${this.dibujoIndice + 1} de ${this.trazos.length}: desplazamiento con plumón arriba.`);
    this._emit('progreso', { tipo: 'dibujo', actual: this.dibujoIndice, total: this.trazos.length });
    if (dx || dy) { if (!this.send(CMD.MOVE, dx, dy, 0, c.dib_velocidad, 'dibujo_viaje')) this._falloDibujo('No se pudo trasladar el plumón'); }
    else this._dibujoBajar();
  }

  _dibujoBajar() {
    if (!this.dibujoActivo) return;
    if (!this.send(CMD.SERVO, this.cfg().dib_servo_abajo, 0, 0, null, 'dibujo_bajar')) this._falloDibujo('No se pudo bajar el plumón');
  }

  _dibujoTrazar() {
    if (!this.dibujoActivo) return;
    if (!this.dibujoMovs.length) return this._dibujoTerminarTrazo();
    this.queue = this.dibujoMovs.map((m) => ({ ...m }));
    this._prepararCola();
    this.sendNext();
  }

  _dibujoTerminarTrazo() {
    if (this.dibujoActivo && !this.jobRunning && !this.pending) {
      if (!this.send(CMD.SERVO, this.cfg().dib_servo_arriba, 0, 0, null, 'dibujo_subir')) this._falloDibujo('No se pudo subir el plumón');
    }
  }

  _respuestaDibujo(cmd, code, tag) {
    if (tag === 'dibujo_prueba' || !this.dibujoActivo) return;
    if (code) return this._falloDibujo(`FPGA error ${hex(code)}; hay que referenciar de nuevo`);
    if (tag === 'dibujo_iniciar') setTimeout(() => this._dibujoSiguiente(), 0);
    else if (tag === 'dibujo_viaje') setTimeout(() => this._dibujoBajar(), 0);
    else if (tag === 'dibujo_bajar') setTimeout(() => this._dibujoTrazar(), 0);
    else if (tag === 'dibujo_subir') { this.dibujoIndice++; setTimeout(() => this._dibujoSiguiente(), 0); }
    else if (tag === 'dibujo_regreso') {
      this.dibujoActivo = false;
      this._dibujo('Dibujo finalizado; regresó a (0,0), servo arriba.', 'exito');
      this._emit('trabajo', { tipo: 'dibujo', fase: 'fin_ok' });
    }
  }

  _falloDibujo(texto) {
    const estaba = this.dibujoActivo;
    this.dibujoActivo = false; this.positionKnown = false;
    this._dibujo('DIBUJO DETENIDO: ' + texto, 'error');
    this.log('Dibujo: ' + texto, 'error');
    if (estaba) this._emit('trabajo', { tipo: 'dibujo', fase: 'fallo' });
    setTimeout(() => this.emergency(CMD.STOP), 0);
  }
}
