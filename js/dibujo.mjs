// G-code de dibujo (M3/M5 = servo del plumón), separado de Braille. Traducción de dibujo_v12.py
// y metricas_dibujo.py. Un trazo es un arreglo de puntos [x, y] en mm; V31+: X se mide desde el
// origen superior DERECHO (X+ hacia la izquierda) y Y+ hacia abajo, igual que la V48.
import { halfAway, splitLine, jobMove, LIMITE_FPGA } from './protocolo.mjs';

const NUM = '[-+]?(?:\\d+(?:\\.\\d*)?|\\.\\d+)';
const PALABRAS = new RegExp(`([A-Z])\\s*(${NUM})`, 'g');

export function importarDibujo(texto) {
  let absoluto = true, escala = 1, x = 0, y = 0, modo = null, abajo = false;
  const trazos = [];
  let actual = [];
  texto.split(/\r\n|\r|\n/).forEach((raw, i) => {
    const n = i + 1;
    const linea = raw.split(';', 1)[0].replace(/\([^)]*\)/g, '').toUpperCase().trim();
    if (!linea || linea.startsWith('%')) return;
    const items = [...linea.matchAll(PALABRAS)].map((m) => [m[1], m[2]]);
    if (!items.length || linea.replace(PALABRAS, '').trim()) throw new Error(`Línea ${n}: sintaxis no compatible: ${raw.trim()}`);
    const params = {}, gs = [], ms = [];
    for (const [letra, valor] of items) {
      const v = parseFloat(valor);
      if (!Number.isFinite(v)) throw new Error(`Línea ${n}: número inválido`);
      if (letra === 'G') { if (!Number.isInteger(v)) throw new Error(`Línea ${n}: G fraccionario`); gs.push(v); }
      else if (letra === 'M') { if (!Number.isInteger(v)) throw new Error(`Línea ${n}: M fraccionario`); ms.push(v); }
      else if (letra === 'X' || letra === 'Y' || letra === 'F') params[letra] = v;
      else if (letra === 'N') { /* nada */ }
      else throw new Error(`Línea ${n}: ${letra} no soportado para dibujo`);
    }
    for (const g of gs) {
      if (g === 90) absoluto = true;
      else if (g === 91) absoluto = false;
      else if (g === 20) escala = 25.4;
      else if (g === 21) escala = 1;
      else if (g === 0 || g === 1) modo = g;
      else throw new Error(`Línea ${n}: G${g} no compatible con dibujo`);
    }
    for (const m of ms) {
      if (m === 3) { if (!abajo) { actual = [[x, y]]; abajo = true; } }
      else if (m === 5) { if (abajo && actual.length >= 2) trazos.push(actual); actual = []; abajo = false; }
      else if (m === 300) throw new Error(`Línea ${n}: M300 es exclusivo del modo Braille`);
      else throw new Error(`Línea ${n}: M${m} no soportado`);
    }
    if ('X' in params || 'Y' in params) {
      if (modo === null) throw new Error(`Línea ${n}: falta G0/G1 antes de X/Y`);
      if (abajo && modo === 0) throw new Error(`Línea ${n}: G0 con plumón abajo; usa M5 antes del traslado`);
      const xx = absoluto ? ('X' in params ? params.X : x / escala) * escala : x + (params.X ?? 0) * escala;
      const yy = absoluto ? ('Y' in params ? params.Y : y / escala) * escala : y + (params.Y ?? 0) * escala;
      x = xx; y = yy;
      const ult = actual[actual.length - 1];
      if (abajo && (!actual.length || ult[0] !== x || ult[1] !== y)) actual.push([x, y]);
    }
  });
  if (abajo && actual.length >= 2) trazos.push(actual);
  return trazos;
}

export function exportarDibujo(trazos) {
  const lines = ['; M3/M5 = servo plumón; NUNCA M300 (Braille)', '; Origen (0,0) arriba a la DERECHA: X+ izquierda, Y+ abajo', 'G21', 'G90', 'M5'];
  for (const t of trazos) {
    if (t.length < 2) continue;
    lines.push(`G0 X${t[0][0].toFixed(4)} Y${t[0][1].toFixed(4)}`, 'M3');
    for (const [x, y] of t.slice(1)) lines.push(`G1 X${x.toFixed(4)} Y${y.toFixed(4)}`);
    lines.push('M5');
  }
  lines.push('G0 X0 Y0');
  return lines.join('\n') + '\n';
}

export function validarTrazos(trazos, maxX, maxY, sx, sy) {
  if (!trazos.length) throw new Error('No se encontraron trazos para dibujar');
  if (!(sx > 0) || !(sy > 0)) throw new Error('Micropasos/mm deben ser positivos');
  const lmX = Math.min(LIMITE_FPGA, halfAway(maxX * sx)), lmY = Math.min(LIMITE_FPGA, halfAway(maxY * sy));
  trazos.forEach((t, k) => {
    if (t.length < 2) throw new Error(`Trazo ${k + 1} sin puntos suficientes`);
    for (const [x, y] of t) {
      if (!(Number.isFinite(x) && Number.isFinite(y))) throw new Error(`Trazo ${k + 1}: coordenada no finita`);
      const px = halfAway(x * sx), py = halfAway(y * sy);
      if (!(px >= 0 && px <= lmX && py >= 0 && py <= lmY)) throw new Error(`Trazo ${k + 1}: punto (${x.toFixed(3)},${y.toFixed(3)}) fuera del recorrido calibrado`);
    }
  });
  return [lmX, lmY];
}

export function convertirTrazoPasos(trazo, sx, sy, rate) {
  const destinos = trazo.map(([x, y]) => [halfAway(x * sx), halfAway(y * sy)]);
  const movs = [];
  let anterior = destinos[0];
  for (const nuevo of destinos.slice(1)) {
    for (const [dx, dy] of splitLine(nuevo[0] - anterior[0], nuevo[1] - anterior[1], 30000)) {
      if (dx || dy) movs.push(jobMove(dx, dy, rate, 'Dibujo'));
    }
    anterior = nuevo;
  }
  return { origen: destinos[0], movimientos: movs };
}

export function bbox(trazos) {
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity;
  for (const t of trazos) for (const [x, y] of t) {
    if (x < x1) x1 = x; if (y < y1) y1 = y; if (x > x2) x2 = x; if (y > y2) y2 = y;
  }
  return Number.isFinite(x1) ? [x1, y1, x2, y2] : [0, 0, 0, 0];
}

/** Coloca y escala los trazos base en (x, y) con tamaño (w, h). X desde la derecha. */
export function transformar(trazos, base, x, y, w, h) {
  const [bx, by, bx2, by2] = base;
  const bw = bx2 - bx, bh = by2 - by;
  if (!(bw > 0) || !(bh > 0)) throw new Error('El dibujo tiene ancho o alto nulo.');
  return trazos.map((t) => t.map(([px, py]) => [x + (px - bx) * w / bw, y + (py - by) * h / bh]));
}

// ---------- Métricas (metricas_dibujo.py) ----------
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

export function medirTrayectorias(trazos) {
  let tinta = 0, vacio = 0, n = 0, vertices = 0, anterior = [0, 0];
  for (const pts of trazos) {
    if (pts.length < 2) continue;
    n++; vertices += pts.length;
    vacio += dist(anterior, pts[0]);
    for (let i = 1; i < pts.length; i++) tinta += dist(pts[i - 1], pts[i]);
    anterior = pts[pts.length - 1];
  }
  const regreso = n ? dist(anterior, [0, 0]) : 0;
  return { trazos: n, vertices, tinta_mm: tinta, vacio_mm: vacio + regreso, elevaciones: n, regreso_mm: regreso };
}

export function formatearReporte(base, final) {
  const f = (v, d = 1) => v.toFixed(d);
  const filas = [
    ['Trazos / bajadas', base ? base.trazos : '—', final.trazos],
    ['Subidas de plumón', base ? base.elevaciones : '—', final.elevaciones],
    ['Vértices', base ? base.vertices : '—', final.vertices],
    ['Distancia dibujada (mm)', base ? f(base.tinta_mm) : '—', f(final.tinta_mm)],
    ['Plumón arriba (mm)*', base ? f(base.vacio_mm) : '—', f(final.vacio_mm)],
  ];
  let nota = '';
  if (base) {
    const ahorro = base.vacio_mm <= 1e-12 ? 0 : 100 * (base.vacio_mm - final.vacio_mm) / base.vacio_mm;
    nota = `Ahorro de recorrido sin tinta: ${ahorro >= 0 ? '+' : ''}${ahorro.toFixed(1)} %. Cambio de subidas: ${base.elevaciones - final.elevaciones}.`;
  }
  return { filas, nota };
}

/** Tiempo aproximado (s) a partir de micropasos y la velocidad 0..7. */
export function estimarSegundos(trazos, sx, sy, rateDibujo, rates) {
  const pps = rates[rateDibujo] || 800;
  let pasos = 0, prev = [0, 0];
  for (const t of trazos) {
    for (const p of t) { pasos += Math.max(Math.abs(p[0] - prev[0]) * sx, Math.abs(p[1] - prev[1]) * sy); prev = p; }
  }
  pasos += Math.max(prev[0] * sx, prev[1] * sy);
  return pasos / pps + trazos.length * 0.6; // + subidas y bajadas del servo
}
