// Vectorización de imágenes para el plumón (equivalente web de trayectorias.py + optimizacion_v65.py).
// JavaScript puro (sin OpenCV): umbral de Otsu, umbral adaptativo, contornos con huecos,
// esqueleto Zhang-Suen recorrido como grafo, rayado por barrido y optimizador de recorrido.
// Las coordenadas de salida están en mm con el ORIGEN ABAJO A LA DERECHA (V30): X+ izquierda, Y+ arriba.
// La vista previa muestra la hoja física, así que el dibujo NO sale reflejado.

export const MODOS = ['contorno limpio', 'línea central', 'mixto', 'hatch', 'mixto + relleno'];
export const ORDENES = ['Avanzado (unión + 2-opt)', 'Recorrido corto', 'Lectura izquierda a derecha', 'Original'];
export const RESOLUCION = { bajo: 700, medio: 1000, alto: 1300 };

// ---------------- imagen ----------------
/** RGBA → gris (coeficientes de OpenCV), con la transparencia sobre fondo blanco. */
export function aGris({ width, height, data }) {
  const g = new Uint8ClampedArray(width * height);
  for (let i = 0, j = 0; j < g.length; i += 4, j++) {
    const a = data[i + 3] / 255;
    const v = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
    g[j] = Math.round(v * a + 255 * (1 - a));
  }
  return g;
}

export function desenfoque(src, w, h, sigma) {
  if (sigma <= 0) return Float32Array.from(src);
  const r = Math.max(1, Math.ceil(sigma * 3));
  const k = new Float32Array(2 * r + 1);
  let s = 0;
  for (let i = -r; i <= r; i++) { k[i + r] = Math.exp(-(i * i) / (2 * sigma * sigma)); s += k[i + r]; }
  for (let i = 0; i < k.length; i++) k[i] /= s;
  const tmp = new Float32Array(w * h), out = new Float32Array(w * h);
  for (let y = 0; y < h; y++) {
    const fila = y * w;
    for (let x = 0; x < w; x++) {
      let acc = 0;
      for (let i = -r; i <= r; i++) { const xx = Math.min(w - 1, Math.max(0, x + i)); acc += src[fila + xx] * k[i + r]; }
      tmp[fila + x] = acc;
    }
  }
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      let acc = 0;
      for (let i = -r; i <= r; i++) { const yy = Math.min(h - 1, Math.max(0, y + i)); acc += tmp[yy * w + x] * k[i + r]; }
      out[y * w + x] = acc;
    }
  }
  return out;
}

export function otsu(valores) {
  const hist = new Float64Array(256);
  for (const v of valores) hist[Math.max(0, Math.min(255, Math.round(v)))]++;
  const total = valores.length;
  let suma = 0; for (let i = 0; i < 256; i++) suma += i * hist[i];
  let sumB = 0, wB = 0, mejor = 0, umbral = 127;
  for (let t = 0; t < 256; t++) {
    wB += hist[t]; if (!wB) continue;
    const wF = total - wB; if (!wF) break;
    sumB += t * hist[t];
    const mB = sumB / wB, mF = (suma - sumB) / wF;
    const entre = wB * wF * (mB - mF) ** 2;
    if (entre > mejor) { mejor = entre; umbral = t; }
  }
  return umbral;
}

/** Máscara de tinta (1 = oscuro) por Otsu, como THRESH_BINARY_INV + THRESH_OTSU. */
export function mascaraOtsu(gris, w, h, sigma = 0.65) {
  const b = desenfoque(gris, w, h, sigma);
  const t = otsu(b);
  const m = new Uint8Array(w * h);
  for (let i = 0; i < m.length; i++) m[i] = Math.round(b[i]) <= t ? 1 : 0;
  return m;
}

/** Umbral adaptativo gaussiano (bloque 17, C 8), como cv2.adaptiveThreshold INV. */
export function mascaraAdaptativa(gris, w, h, bloque = 17, C = 8) {
  const sigma = 0.3 * ((bloque - 1) * 0.5 - 1) + 0.8;
  const media = desenfoque(gris, w, h, sigma);
  const m = new Uint8Array(w * h);
  for (let i = 0; i < m.length; i++) m[i] = gris[i] <= media[i] - C ? 1 : 0;
  return m;
}

// ---------------- geometría ----------------
function rdp(pts, eps) {
  if (pts.length < 3) return pts.slice();
  const keep = new Uint8Array(pts.length); keep[0] = keep[pts.length - 1] = 1;
  const pila = [[0, pts.length - 1]];
  while (pila.length) {
    const [a, b] = pila.pop();
    const [ax, ay] = pts[a], [bx, by] = pts[b];
    const dx = bx - ax, dy = by - ay, L = Math.hypot(dx, dy);
    let maxD = -1, idx = -1;
    for (let i = a + 1; i < b; i++) {
      const [px, py] = pts[i];
      const d = L < 1e-12 ? Math.hypot(px - ax, py - ay) : Math.abs(dy * px - dx * py + bx * ay - by * ax) / L;
      if (d > maxD) { maxD = d; idx = i; }
    }
    if (maxD > eps) { keep[idx] = 1; pila.push([a, idx], [idx, b]); }
  }
  return pts.filter((_, i) => keep[i]);
}

/** Simplifica un polígono cerrado partiendo en el punto más lejano del inicio. */
function rdpCerrado(pts, eps) {
  if (pts.length < 4) return pts.slice();
  let lejos = 0, dmax = -1;
  for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i][0] - pts[0][0], pts[i][1] - pts[0][1]); if (d > dmax) { dmax = d; lejos = i; } }
  const a = rdp(pts.slice(0, lejos + 1), eps), b = rdp(pts.slice(lejos).concat([pts[0]]), eps);
  return a.concat(b.slice(1, -1));
}

const longitud = (t) => { let s = 0; for (let i = 1; i < t.length; i++) s += Math.hypot(t[i][0] - t[i - 1][0], t[i][1] - t[i - 1][1]); return s; };
const cerrado = (t) => t.length > 3 && Math.hypot(t[0][0] - t.at(-1)[0], t[0][1] - t.at(-1)[1]) <= 0.002;

// ---------------- contornos con huecos (contorno limpio) ----------------
/** Recorre todos los bordes tinta/papel (exteriores y huecos) como polígonos cerrados. */
export function contornos(m, w, h) {
  // Aristas dirigidas entre esquinas de píxel, con la tinta a la izquierda.
  const W = w + 1;
  const salidas = new Map(); // vértice → lista de vértices destino
  const agregar = (a, b) => { const l = salidas.get(a); if (l) l.push(b); else salidas.set(a, [b]); };
  const px = (x, y) => (x >= 0 && y >= 0 && x < w && y < h ? m[y * w + x] : 0);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      if (!m[y * w + x]) continue;
      if (!px(x, y - 1)) agregar(y * W + x + 1, y * W + x);             // arriba: derecha→izquierda
      if (!px(x - 1, y)) agregar(y * W + x, (y + 1) * W + x);           // izquierda: arriba→abajo
      if (!px(x, y + 1)) agregar((y + 1) * W + x, (y + 1) * W + x + 1); // abajo: izquierda→derecha
      if (!px(x + 1, y)) agregar((y + 1) * W + x + 1, y * W + x + 1);   // derecha: abajo→arriba
    }
  }
  const lazos = [];
  for (const [inicio] of salidas) {
    while (salidas.get(inicio)?.length) {
      const verts = [inicio];
      let actual = inicio, previo = null;
      for (let guard = 0; guard < 4 * w * h + 8; guard++) {
        const lista = salidas.get(actual);
        if (!lista || !lista.length) break;
        let k = 0;
        if (lista.length > 1 && previo !== null) {
          // Esquina diagonal ambigua: girar a la izquierda mantiene separadas las regiones.
          const dx0 = (actual % W) - (previo % W), dy0 = Math.floor(actual / W) - Math.floor(previo / W);
          let mejor = -Infinity;
          lista.forEach((d, i) => {
            const dx1 = (d % W) - (actual % W), dy1 = Math.floor(d / W) - Math.floor(actual / W);
            const giro = dx0 * dy1 - dy0 * dx1; // < 0 = izquierda en coordenadas de imagen
            if (-giro > mejor) { mejor = -giro; k = i; }
          });
        }
        const sig = lista.splice(k, 1)[0];
        if (!lista.length) salidas.delete(actual);
        previo = actual; actual = sig;
        if (actual === inicio) break;
        verts.push(actual);
      }
      if (verts.length >= 4) {
        // Puntos medios de cada arista: diagonales suaves en lugar de escalones.
        const pts = verts.map((v, i) => {
          const n = verts[(i + 1) % verts.length];
          return [((v % W) + (n % W)) / 2, (Math.floor(v / W) + Math.floor(n / W)) / 2];
        });
        lazos.push(pts);
      }
      if (!salidas.has(inicio)) break;
    }
  }
  return lazos;
}

// ---------------- esqueleto (línea central) ----------------
export function zhangSuen(mascara, w, h) {
  const m = Uint8Array.from(mascara);
  for (let x = 0; x < w; x++) { m[x] = 0; m[(h - 1) * w + x] = 0; }
  for (let y = 0; y < h; y++) { m[y * w] = 0; m[y * w + w - 1] = 0; }
  let candidatos = [];
  for (let i = 0; i < m.length; i++) if (m[i]) candidatos.push(i);
  let cambio = true;
  const borrar = [];
  while (cambio) {
    cambio = false;
    for (let paso = 0; paso < 2; paso++) {
      borrar.length = 0;
      for (const i of candidatos) {
        if (!m[i]) continue;
        const p2 = m[i - w], p3 = m[i - w + 1], p4 = m[i + 1], p5 = m[i + w + 1], p6 = m[i + w], p7 = m[i + w - 1], p8 = m[i - 1], p9 = m[i - w - 1];
        const B = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9;
        if (B < 2 || B > 6) continue;
        const A = (!p2 && p3) + (!p3 && p4) + (!p4 && p5) + (!p5 && p6) + (!p6 && p7) + (!p7 && p8) + (!p8 && p9) + (!p9 && p2);
        if (A !== 1) continue;
        if (paso === 0 ? (p2 * p4 * p6 || p4 * p6 * p8) : (p2 * p4 * p8 || p2 * p6 * p8)) continue;
        borrar.push(i);
      }
      if (borrar.length) { cambio = true; for (const i of borrar) m[i] = 0; }
    }
    candidatos = candidatos.filter((i) => m[i]);
  }
  return m;
}

/** Recorre el esqueleto como grafo sin repetir aristas (_trazos_centrales de Python). */
export function trazosEsqueleto(esq, w, h) {
  const pix = [];
  for (let i = 0; i < esq.length; i++) if (esq[i]) pix.push(i);
  if (!pix.length) return [];
  const on = (x, y) => x >= 0 && y >= 0 && x < w && y < h && esq[y * w + x];
  const vecinos = new Map();
  const MOV = [[-1, -1], [-1, 0], [-1, 1], [0, -1], [0, 1], [1, -1], [1, 0], [1, 1]];
  for (const p of pix) {
    const y = Math.floor(p / w), x = p - y * w, nb = [];
    for (const [dy, dx] of MOV) {
      if (!on(x + dx, y + dy)) continue;
      if (dy && dx && (on(x, y + dy) || on(x + dx, y))) continue; // evita triángulos diagonales
      nb.push((y + dy) * w + x + dx);
    }
    vecinos.set(p, nb.sort((a, b) => a - b));
  }
  const vistos = new Set();
  const arista = (a, b) => (a < b ? a * 4194304 + b : b * 4194304 + a);
  const seguir = (a, b) => {
    const ruta = [a, b]; vistos.add(arista(a, b));
    let ant = a, act = b;
    while (vecinos.get(act).length === 2) {
      const sig = vecinos.get(act).find((v) => v !== ant && !vistos.has(arista(act, v)));
      if (sig === undefined) break;
      vistos.add(arista(act, sig)); ruta.push(sig); ant = act; act = sig;
    }
    return ruta;
  };
  const rutas = [];
  for (const p of pix) { if (vecinos.get(p).length === 2) continue; for (const q of vecinos.get(p)) if (!vistos.has(arista(p, q))) rutas.push(seguir(p, q)); }
  for (const p of pix) for (const q of vecinos.get(p)) if (!vistos.has(arista(p, q))) rutas.push(seguir(p, q));
  return rutas.map((r) => r.map((i) => [i % w, Math.floor(i / w)]));
}

// ---------------- rayado / relleno ----------------
/** Barrido rotado dentro de la máscara (_barrido_mascara, versión raster). Devuelve segmentos en px. */
export function barrido(m, w, h, anguloGrados, espPx, minimoPx, bidireccional = true) {
  const th = (anguloGrados * Math.PI) / 180, vx = Math.cos(th), vy = Math.sin(th), nx = -vy, ny = vx;
  const cx = (w - 1) / 2, cy = (h - 1) / 2, radio = Math.hypot(w, h) / 2 + 2;
  const segs = [];
  let fila = 0;
  for (let off = -radio; off <= radio + 0.01; off += Math.max(1, espPx), fila++) {
    let ini = null, prev = null;
    const linea = [];
    for (let t = -radio; t <= radio + 1; t += 1) {
      const x = Math.round(cx + nx * off + vx * t), y = Math.round(cy + ny * off + vy * t);
      const dentro = x >= 0 && x < w && y >= 0 && y < h && m[y * w + x];
      if (dentro && ini === null) ini = [x, y];
      if (!dentro && ini !== null) { linea.push([ini, prev]); ini = null; }
      if (dentro) prev = [x, y];
    }
    if (ini !== null) linea.push([ini, prev]);
    const validos = linea.filter(([a, b]) => Math.hypot(a[0] - b[0], a[1] - b[1]) >= minimoPx && (a[0] !== b[0] || a[1] !== b[1]));
    if (bidireccional && fila % 2) validos.reverse().forEach((s) => s.reverse());
    segs.push(...validos);
  }
  return segs;
}

// ---------------- optimizador (optimizacion_v65.py) ----------------
const d2 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

function rotarCerrado(t, anterior) {
  const p = t.slice(0, -1);
  let i = 0, mejor = Infinity;
  p.forEach((q, j) => { const d = d2(anterior, q); if (d < mejor) { mejor = d; i = j; } });
  return p.slice(i).concat(p.slice(0, i), [p[i]]);
}

function quitarDuplicados(rutas, precision = 0.002) {
  const vistos = new Set(), out = [];
  for (const t of rutas) {
    if (t.length < 2) continue;
    const a = t.map(([x, y]) => `${Math.round(x / precision)},${Math.round(y / precision)}`);
    const k1 = a.join(';'), k2 = a.slice().reverse().join(';');
    const key = k1 < k2 ? k1 : k2;
    if (!vistos.has(key)) { vistos.add(key); out.push(t); }
  }
  return out;
}

/** Une extremos prácticamente coincidentes con tangentes alineadas (_union_continua_segura). */
function unionContinua(rutas, tol = 0.008, anguloMax = 22) {
  if (rutas.length < 2) return rutas;
  const cubeta = new Map(), cell = Math.max(tol, 1e-6);
  rutas.forEach((t, i) => {
    if (t.length < 2 || cerrado(t)) return;
    [t[0], t.at(-1)].forEach((p, extremo) => {
      const k = `${Math.round(p[0] / cell)},${Math.round(p[1] / cell)}`;
      (cubeta.get(k) || cubeta.set(k, []).get(k)).push([i, extremo]);
    });
  });
  const paths = rutas.map((t) => t.slice()), borrado = new Uint8Array(rutas.length), usado = new Set();
  const tangente = (p, alInicio) => {
    const [a, b] = alInicio ? [p[0], p[1]] : [p.at(-1), p.at(-2)];
    const L = d2(a, b); return L < 1e-10 ? null : [(b[0] - a[0]) / L, (b[1] - a[1]) / L];
  };
  const cosMax = Math.cos((anguloMax * Math.PI) / 180);
  for (const cands of cubeta.values()) {
    if (cands.length !== 2) continue;
    const [[i, ei], [j, ej]] = cands;
    if (i === j || usado.has(i) || usado.has(j)) continue;
    const p = paths[i], q = paths[j];
    if (d2(ei ? p.at(-1) : p[0], ej ? q.at(-1) : q[0]) > tol) continue;
    const a = tangente(p, ei === 0), b = tangente(q, ej === 0);
    if (!a || !b || -(a[0] * b[0] + a[1] * b[1]) < cosMax) continue;
    const izq = ei === 1 ? p : p.slice().reverse(), der = ej === 0 ? q : q.slice().reverse();
    paths[i] = izq.concat(der.slice(1));
    usado.add(i); usado.add(j); borrado[j] = 1;
  }
  return paths.filter((_, i) => !borrado[i]);
}

function unionIterativa(rutas, pasadas = 5) {
  for (let k = 0; k < pasadas; k++) { const n = rutas.length; rutas = unionContinua(rutas, 0.003, 25); if (rutas.length === n) break; }
  return rutas;
}

/** Vecino más cercano con rejilla espacial (rápido aun con miles de trazos). */
function vecinoCercano(rutas) {
  const n = rutas.length;
  if (!n) return [];
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const t of rutas) for (const p of [t[0], t.at(-1)]) { minX = Math.min(minX, p[0]); minY = Math.min(minY, p[1]); maxX = Math.max(maxX, p[0]); maxY = Math.max(maxY, p[1]); }
  const celda = Math.max(1, Math.sqrt(((maxX - minX + 1) * (maxY - minY + 1)) / n) * 1.5);
  const rejilla = new Map(), clave = (x, y) => `${Math.floor((x - minX) / celda)},${Math.floor((y - minY) / celda)}`;
  const vivos = new Uint8Array(n).fill(1);
  rutas.forEach((t, i) => {
    const ptos = cerrado(t) ? t.slice(0, -1) : [t[0], t.at(-1)];
    const ks = new Set(ptos.map(([x, y]) => clave(x, y)));
    for (const k of ks) (rejilla.get(k) || rejilla.set(k, []).get(k)).push(i);
  });
  const orden = [];
  let actual = [0, 0], quedan = n;
  const gx = Math.ceil((maxX - minX + 1) / celda) + 1, gy = Math.ceil((maxY - minY + 1) / celda) + 1;
  while (quedan) {
    const cx = Math.floor((actual[0] - minX) / celda), cy = Math.floor((actual[1] - minY) / celda);
    let mejor = null;
    for (let r = 0; r <= Math.max(gx, gy) + 2; r++) {
      for (let ix = cx - r; ix <= cx + r; ix++) for (let iy = cy - r; iy <= cy + r; iy++) {
        if (Math.max(Math.abs(ix - cx), Math.abs(iy - cy)) !== r) continue;
        const lista = rejilla.get(`${ix},${iy}`);
        if (!lista) continue;
        for (const i of lista) {
          if (!vivos[i]) continue;
          const t = rutas[i];
          let d, inv = false, rot = false;
          if (cerrado(t)) { d = Math.min(...t.slice(0, -1).map((q) => d2(actual, q))); rot = true; }
          else { const a = d2(actual, t[0]), b = d2(actual, t.at(-1)); d = Math.min(a, b); inv = b < a; }
          if (!mejor || d < mejor.d) mejor = { d, i, inv, rot };
        }
      }
      // Con un candidato encontrado, basta revisar un anillo más para garantizar el más cercano.
      if (mejor && mejor.d <= r * celda) break;
    }
    if (!mejor) { const i = vivos.indexOf(1); mejor = { i, inv: false, rot: cerrado(rutas[i]) }; }
    vivos[mejor.i] = 0; quedan--;
    let t = rutas[mejor.i];
    if (mejor.rot) t = rotarCerrado(t, actual); else if (mejor.inv) t = t.slice().reverse();
    orden.push(t); actual = t.at(-1);
  }
  return orden;
}

/** 2-opt sobre extremos con tiempo acotado: invierte bloques cuando acorta el viaje en vacío. */
function dosOpt(rutas, msMax = 1500, ventana = 60) {
  const n = rutas.length;
  if (n < 4) return rutas;
  const t0 = Date.now();
  let mejoro = true;
  while (mejoro && Date.now() - t0 < msMax) {
    mejoro = false;
    for (let i = 0; i < n - 2; i++) {
      const a = i === 0 ? [0, 0] : rutas[i - 1].at(-1), b = rutas[i][0];
      for (let j = i + 1; j < Math.min(n, i + ventana); j++) {
        const c = rutas[j].at(-1), d = j === n - 1 ? [0, 0] : rutas[j + 1][0];
        if (d2(a, c) + d2(b, d) + 1e-6 < d2(a, b) + d2(c, d)) {
          const bloque = rutas.slice(i, j + 1).reverse().map((t) => t.slice().reverse());
          rutas.splice(i, j - i + 1, ...bloque);
          mejoro = true;
          break;
        }
      }
      if (Date.now() - t0 > msMax) break;
    }
  }
  return rutas;
}

function rotarCiclos(rutas) {
  let actual = [0, 0];
  return rutas.map((t) => { const r = cerrado(t) ? rotarCerrado(t, actual) : t; actual = r.at(-1); return r; });
}

export function optimizar(trazos, modo = 'Avanzado (unión + 2-opt)') {
  let rutas = trazos.filter((t) => t.length >= 2).map((t) => t.slice());
  if (modo === 'Original') return rutas;
  if (modo === 'Lectura izquierda a derecha') {
    // Con X desde la derecha, "izquierda física" = X mayor.
    rutas.sort((a, b) => {
      const ka = Math.round(-Math.max(...a.map((p) => p[0])) * 10), kb = Math.round(-Math.max(...b.map((p) => p[0])) * 10);
      return ka - kb || Math.max(...b.map((p) => p[1])) - Math.max(...a.map((p) => p[1]));
    });
    let p = [0, 0];
    return rutas.map((t) => {
      let r = t;
      if (cerrado(t)) r = rotarCerrado(t, p); else if (d2(p, t.at(-1)) < d2(p, t[0])) r = t.slice().reverse();
      p = r.at(-1); return r;
    });
  }
  if (modo === 'Avanzado (unión + 2-opt)') rutas = unionIterativa(quitarDuplicados(rutas));
  let orden = vecinoCercano(rutas);
  orden = dosOpt(orden, modo === 'Recorrido corto' ? 400 : 1500);
  orden = rotarCiclos(orden);
  if (modo === 'Avanzado (unión + 2-opt)') orden = rotarCiclos(unionIterativa(orden));
  return orden;
}

function eliminarIdenticos(trazos, precision = 0.025) {
  return quitarDuplicados(trazos, precision);
}

// ---------------- canal principal ----------------
/**
 * @param imagen {width, height, data} RGBA ya reducida a la resolución de trabajo
 * @param p parámetros: ancho_mm, alto_mm, modo, simplificacion_mm, margen_mm, separacion_sombreado_mm,
 *          umbral_sombreado, separacion_relleno_mm, umbral_relleno, orden, max_trazos, max_puntos
 * @param progreso callback(texto)
 */
export function vectorizar(imagen, p, progreso = () => {}) {
  const { width: w, height: h } = imagen;
  if (!MODOS.includes(p.modo)) throw new Error(`Modo inválido: ${p.modo}`);
  if (!(p.umbral_sombreado >= 0 && p.umbral_sombreado <= 255)) throw new Error('El umbral oscuro debe estar entre 0 y 255');
  if (!(p.separacion_sombreado_mm > 0)) throw new Error('El rayado (mm) debe ser positivo');
  const dispX = p.ancho_mm - 2 * p.margen_mm, dispY = p.alto_mm - 2 * p.margen_mm;
  if (dispX <= 0 || dispY <= 0) throw new Error('El margen debe ser menor que la mitad del área de dibujo');
  progreso('Convirtiendo a escala de grises…');
  const gris = aGris(imagen);
  const escala = Math.min(dispX / w, dispY / h);
  const dx = (p.ancho_mm - w * escala) / 2, dy = (p.alto_mm - h * escala) / 2;
  // px → mm físicos: X desde la DERECHA (la imagen no sale reflejada), Y hacia arriba.
  const aMM = ([x, y]) => [Math.round((p.ancho_mm - (dx + x * escala)) * 1e4) / 1e4, Math.round((p.alto_mm - (dy + y * escala)) * 1e4) / 1e4];
  const simpl = p.simplificacion_mm;
  const trazos = [];
  const agregarPx = (ptsPx, esCerrado, eps) => {
    let s = esCerrado ? rdpCerrado(ptsPx, eps) : rdp(ptsPx, eps);
    let mm = [];
    for (const q of s.map(aMM)) { const u = mm.at(-1); if (!u || u[0] !== q[0] || u[1] !== q[1]) mm.push(q); }
    if (mm.length < 2) return;
    if (esCerrado && mm.length >= 3) mm.push(mm[0]);
    trazos.push(mm);
  };

  if (p.modo === 'contorno limpio') {
    progreso('Separando tinta y papel (Otsu)…');
    const m = mascaraOtsu(gris, w, h, 0.65);
    progreso('Siguiendo contornos y huecos…');
    for (const lazo of contornos(m, w, h)) {
      if (lazo.length < 4) continue;
      let per = 0; for (let i = 0; i < lazo.length; i++) per += d2(lazo[i], lazo[(i + 1) % lazo.length]);
      if (per * escala < 2 * simpl) continue;
      agregarPx(lazo, true, Math.max(0.5, simpl / escala));
    }
  }
  const centrales = (m, txt) => {
    progreso(txt);
    const esq = zhangSuen(m, w, h);
    progreso('Recorriendo el esqueleto sin repetir líneas…');
    const largoMin = Math.max(0.30, 2 * simpl);
    for (const ruta of trazosEsqueleto(esq, w, h)) {
      if (ruta.length < 2) continue;
      let L = 0; for (let i = 1; i < ruta.length; i++) L += d2(ruta[i - 1], ruta[i]) * escala;
      if (L < largoMin) continue;
      const cerr = ruta[0][0] === ruta.at(-1)[0] && ruta[0][1] === ruta.at(-1)[1];
      const eps = Math.max(0.15, simpl / escala);
      agregarPx(cerr ? ruta.slice(0, -1) : ruta, cerr, cerr ? eps : Math.min(eps, 2.5));
    }
  };
  if (p.modo === 'línea central') centrales(mascaraOtsu(gris, w, h, 0.65), 'Calculando la línea central…');
  if (p.modo === 'mixto' || p.modo === 'mixto + relleno') centrales(mascaraAdaptativa(gris, w, h), 'Calculando trazos con umbral adaptativo…');

  const rayar = (umbral, angulo, sepMm) => {
    const f = desenfoque(gris, w, h, 0.9);
    const m = new Uint8Array(w * h);
    for (let i = 0; i < m.length; i++) m[i] = f[i] < umbral ? 1 : 0;
    for (const [a, b] of barrido(m, w, h, angulo, sepMm / escala, 0.18 / escala)) {
      const A = aMM(a), B = aMM(b);
      if (A[0] !== B[0] || A[1] !== B[1]) trazos.push([A, B]);
    }
  };
  if (p.modo === 'hatch' || p.modo === 'mixto') {
    progreso('Generando rayado en zonas oscuras…');
    rayar(p.umbral_sombreado, 16, p.separacion_sombreado_mm);
    if (p.modo === 'hatch') rayar(Math.min(75, p.umbral_sombreado), 112, p.separacion_sombreado_mm * 1.4);
  }
  if (p.modo === 'mixto + relleno') {
    progreso('Rellenando zonas oscuras…');
    rayar(Math.min(p.umbral_relleno, p.umbral_sombreado), 0, p.separacion_relleno_mm);
  }

  const base = eliminarIdenticos(trazos);
  if (base.length > p.max_trazos) throw new Error(`Imagen demasiado compleja: ${base.length} trazos; máximo ${p.max_trazos}. Aumenta el rayado (mm), baja el detalle o usa otro modo.`);
  if (base.reduce((s, t) => s + t.length, 0) > p.max_puntos) throw new Error(`Demasiados vértices: máximo ${p.max_puntos}. Aumenta ligeramente la simplificación o el rayado.`);
  progreso('Optimizando el orden de los trazos…');
  const final = optimizar(base, p.orden).filter((t) => t.length >= 2 && longitud(t) > 0);
  return { trazos: final, base, escala_mm_px: escala };
}
