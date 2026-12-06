// Protocolo UART V6 de la FPGA AVANXE (idéntico a core_v6.py de la app Python V30).
// Trama de orden:    A5 CMD XH XL YH YL ZH ZL RATE XOR
// Trama de respuesta: 5A STATUS   (5A B1/B2/B3 = botones físicos de la FPGA)

export const RATES = [200, 400, 800, 1600, 3200, 4800, 6400, 8000];

export const CMD = Object.freeze({
  MOVE: 0x01,        // movimiento relativo con origen fijado (respeta límites)
  ZERO: 0x02,        // fijar origen X=Y=0
  ENABLE: 0x03,      // habilitar TMC2208
  DISABLE: 0x04,     // deshabilitar
  STOP: 0x05,        // STOP
  STATUS: 0x06,      // consultar
  JOG: 0x07,         // movimiento sin referencia
  SERVO: 0x08,       // ángulo servo (solo dibujo)
  PUNCH: 0x09,       // pulso de punzón en ms (solo Braille)
  SERVO_OFF: 0x0B,   // desactivar PWM del servo
  ENQUEUE: 0x0C,     // encolar tramo de la cola V6
  BARRIER: 0x0D,     // esperar fin real de todos los tramos
  JOB_START: 0x0E,   // iniciar ejecución continua de la cola
});

export const STATUS = Object.freeze({
  0x00: 'Operación completada',
  0xE0: 'Comando desconocido',
  0xE1: 'Checksum incorrecto',
  0xE2: 'Sin habilitar o sin origen',
  0xE3: 'Parámetro inválido',
  0xE4: 'Fuera de límites del área',
  0xE5: 'Movimiento cancelado',
  0xE6: 'FPGA ocupada',
  0xE7: 'Esperar al servo/solenoide',
  0xE8: 'Habilitado, falta fijar origen',
  0xE9: 'Cola FPGA llena (reintentando)',
});

export const BOTONES = Object.freeze({ 0xB1: 'Grabar voz', 0xB2: 'Detener y transcribir', 0xB3: 'Ejecutar modo activo' });

export const LIMITE_FPGA = 20000; // micropasos por eje desde el origen

export const hex = (n) => '0x' + n.toString(16).toUpperCase().padStart(2, '0');

/** Redondeo simétrico determinista (half away from zero), como half_away() de Python. */
export function halfAway(x) {
  const r = Math.floor(Math.abs(x) + 0.5);
  return x < 0 ? -r : r;
}

/** Trama binaria de 10 bytes. */
export function packet(cmd, x = 0, y = 0, z = 0, rate = 0) {
  for (const v of [x, y, z]) {
    if (!Number.isInteger(v) || v < -32768 || v > 32767) throw new RangeError('Coordenada fuera del rango de 16 bits');
  }
  if (!Number.isInteger(rate) || rate < 0 || rate > 255) throw new RangeError('Velocidad fuera de rango');
  if (!Number.isInteger(cmd) || cmd < 0 || cmd > 255) throw new RangeError('Comando inválido');
  const a = new Uint8Array(10);
  a[0] = 0xA5; a[1] = cmd;
  let i = 2;
  for (const v of [x, y, z]) { const u = v & 0xFFFF; a[i++] = u >> 8; a[i++] = u & 0xFF; }
  a[8] = rate;
  let xor = 0;
  for (let k = 0; k < 9; k++) xor ^= a[k];
  a[9] = xor;
  return a;
}

/** Divide un desplazamiento largo conservando exactamente cada eje. */
export function* splitLine(dx, dy, limit = 32000) {
  const n = Math.max(1, Math.ceil(Math.max(Math.abs(dx), Math.abs(dy)) / limit));
  let px = 0, py = 0;
  for (let i = 1; i <= n; i++) {
    const nx = halfAway(dx * i / n), ny = halfAway(dy * i / n);
    yield [nx - px, ny - py];
    px = nx; py = ny;
  }
}

export const jobMove = (dx, dy, rate, source = 'G-code') => ({ dx, dy, rate, source });

const PALABRA = /([A-Z])\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))/g;

/** G0/G1 modales, G90/G91, G20/G21. Sin arcos ni Z (parse_gcode de core_v6). */
export function parseGcode(content, stepsX, stepsY, rate, maxX = 20000, maxY = 20000) {
  if (!(stepsX > 0) || !(stepsY > 0)) throw new Error('Los pasos/mm deben ser mayores que cero');
  let absolute = true, metric = true, motion = null;
  let idealX = 0, idealY = 0, lastX = 0, lastY = 0;
  const moves = [];
  const lines = content.split(/\r\n|\r|\n/);
  for (let n = 0; n < lines.length; n++) {
    const lineNo = n + 1, original = lines[n];
    const clean = original.replace(/\([^)]*\)/g, '').split(';', 1)[0].toUpperCase().trim();
    if (!clean || clean.startsWith('%')) continue;
    const words = [...clean.matchAll(PALABRA)].map((m) => [m[1], m[2]]);
    const remainder = clean.replace(PALABRA, '').trim();
    if (remainder || !words.length) throw new Error(`Línea ${lineNo}: instrucción no soportada: ${original.trim()}`);
    const params = {}, gcodes = [];
    for (const [letter, number] of words) {
      if (letter === 'G') gcodes.push(Math.trunc(parseFloat(number)));
      else if ('XYF'.includes(letter)) params[letter] = parseFloat(number);
      else if (letter === 'N') { /* número de línea */ }
      else throw new Error(`Línea ${lineNo}: ${letter} no soportado`);
    }
    for (const g of gcodes) {
      if (g === 90) absolute = true;
      else if (g === 91) absolute = false;
      else if (g === 21) metric = true;
      else if (g === 20) metric = false;
      else if (g === 0 || g === 1) motion = g;
      else if (g === 92) throw new Error(`Línea ${lineNo}: G92 requiere sincronizar origen físico; no se admite`);
      else throw new Error(`Línea ${lineNo}: G${g} sin soporte (arcos, Z, M-code)`);
    }
    if (!('X' in params) && !('Y' in params)) continue;
    if (motion === null) throw new Error(`Línea ${lineNo}: X/Y antes de G0 o G1`);
    const unit = metric ? 1 : 25.4;
    const newX = absolute ? ('X' in params ? params.X : idealX / unit) * unit : idealX + (params.X ?? 0) * unit;
    const newY = absolute ? ('Y' in params ? params.Y : idealY / unit) * unit : idealY + (params.Y ?? 0) * unit;
    if (!Number.isFinite(newX) || !Number.isFinite(newY)) throw new Error(`Línea ${lineNo}: coordenada no finita`);
    const destX = halfAway(newX * stepsX), destY = halfAway(newY * stepsY);
    if (!(destX >= 0 && destX <= maxX && destY >= 0 && destY <= maxY)) {
      throw new Error(`Línea ${lineNo}: fuera del área (0..${maxX}, 0..${maxY}) micropasos`);
    }
    for (const [mx, my] of splitLine(destX - lastX, destY - lastY)) {
      if (mx || my) moves.push(jobMove(mx, my, rate, `Línea ${lineNo}`));
    }
    idealX = newX; idealY = newY; lastX = destX; lastY = destY;
  }
  return moves;
}
