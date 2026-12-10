// Dibujo de las vistas en canvas. V31+: (0,0) ARRIBA a la DERECHA, X+ izquierda, Y+ abajo (igual que Python V48).

const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const altoContraste = () => document.documentElement.dataset.contraste === 'alto';
const colores = () => (altoContraste()
  ? { fondo: '#000', marco: '#fff', texto: '#fff', punto: '#ffef00', trazo: '#00e5ff', viaje: '#888', marcoDib: '#ffef00', cabezal: '#ff6b6b', original: '#bbb' }
  : { fondo: '#fcfcfb', marco: '#536b81', texto: '#36556f', punto: '#155a9a', trazo: '#136f8c', viaje: '#b9bec7', marcoDib: '#d78522', cabezal: '#e8590c', original: '#8892a0' });

export function prepararLienzo(canvas) {
  const r = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  const w = Math.max(200, r.width), h = Math.max(200, r.height);
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
  }
  const g = canvas.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { g, w, h };
}

/** Dibuja la hoja y devuelve la transformación mm → pantalla. */
export function hoja(canvas, ancho, alto, { margen = [56, 30, 44, 34], papel = null } = {}) {
  const { g, w, h } = prepararLienzo(canvas);
  const c = colores();
  const [izq, arr, der, aba] = margen;
  const s = Math.min((w - izq - der) / ancho, (h - arr - aba) / alto);
  const x0 = izq, y0 = arr;
  g.fillStyle = altoContraste() ? '#000' : '#fff'; g.fillRect(0, 0, w, h);
  g.fillStyle = c.fondo; g.fillRect(x0, y0, ancho * s, alto * s);
  g.strokeStyle = c.marco; g.lineWidth = 2; g.strokeRect(x0, y0, ancho * s, alto * s);
  // Hoja de papel: su esquina superior derecha coincide con el origen (0,0).
  if (papel) {
    const [pw, ph] = papel;
    g.fillStyle = altoContraste() ? '#111' : '#ffffff';
    g.fillRect(x0 + (ancho - pw) * s, y0, pw * s, ph * s);
    g.strokeStyle = altoContraste() ? '#7CFC00' : '#16a34a'; g.lineWidth = 2;
    g.strokeRect(x0 + (ancho - pw) * s, y0, pw * s, ph * s);
  }
  g.fillStyle = c.texto; g.font = '13px "Segoe UI", system-ui, sans-serif';
  g.textAlign = 'right'; g.fillText('(0,0)', x0 + ancho * s, y0 - 9);
  g.textAlign = 'left'; g.fillText(`X+ ${+ancho.toFixed(1)} mm (izquierda)`, x0, y0 - 9);
  g.fillText(`Y+ ${+alto.toFixed(1)} mm (abajo)`, x0, y0 + alto * s + 18);
  // Marca del origen
  g.fillStyle = c.marcoDib; g.beginPath(); g.arc(x0 + ancho * s, y0, 5, 0, Math.PI * 2); g.fill();
  const T = { g, x0, y0, s, ancho, alto, w, h, c };
  T.px = (x, y) => [x0 + (ancho - x) * s, y0 + y * s];
  T.mm = (sx, sy) => [ancho - (sx - x0) / s, (sy - y0) / s];
  return T;
}

export function vistaBraille(canvas, ancho, alto, plan, resaltado = -1, papel = null) {
  const T = hoja(canvas, ancho, alto, { papel });
  if (!plan) return T;
  const r = Math.max(2.2, 0.65 * T.s);
  T.g.fillStyle = T.c.punto;
  for (const p of plan.puntos) { const [x, y] = T.px(p.x, p.y); T.g.beginPath(); T.g.arc(x, y, r, 0, Math.PI * 2); T.g.fill(); }
  if (resaltado >= 0 && plan.puntos[resaltado]) {
    const [x, y] = T.px(plan.puntos[resaltado].x, plan.puntos[resaltado].y);
    T.g.strokeStyle = T.c.cabezal; T.g.lineWidth = 3; T.g.beginPath(); T.g.arc(x, y, 8, 0, Math.PI * 2); T.g.stroke();
  }
  return T;
}

/** trazos: arreglo de polilíneas en mm. opciones: {marco:true, hasta:índice de vértice animado} */
export function vistaDibujo(canvas, ancho, alto, trazos, { marco = true, original = false, cabezal = null, papel = null, relieve = null, util = null } = {}) {
  const T = hoja(canvas, ancho, alto, { margen: [56, 30, 44, 36], papel });
  if (util) { // área útil del relieve (márgenes) con línea punteada
    const [ux1, uy1, ux2, uy2] = util, [ax, ay] = T.px(ux2, uy1), [bx, by] = T.px(ux1, uy2);
    T.g.setLineDash([3, 4]); T.g.strokeStyle = T.c.viaje; T.g.lineWidth = 1; T.g.strokeRect(ax, ay, bx - ax, by - ay); T.g.setLineDash([]);
  }
  const { g } = T;
  const total = trazos.reduce((s, t) => s + t.length, 0);
  const salto = Math.max(1, Math.ceil(total / 45000)); // solo simplifica la REPRESENTACIÓN
  let previo = [0, 0];
  g.lineJoin = 'round'; g.lineCap = 'round';
  for (const t of trazos) {
    if (t.length < 2) continue;
    g.setLineDash([4, 3]); g.strokeStyle = T.c.viaje; g.lineWidth = 1;
    g.beginPath(); g.moveTo(...T.px(...previo)); g.lineTo(...T.px(...t[0])); g.stroke();
    g.setLineDash([]); g.strokeStyle = original ? T.c.original : T.c.trazo; g.lineWidth = 1.8;
    g.beginPath(); g.moveTo(...T.px(...t[0]));
    for (let i = salto; i < t.length; i += salto) g.lineTo(...T.px(...t[i]));
    g.lineTo(...T.px(...t.at(-1)));
    if (relieve) { g.globalAlpha = 0.35; g.stroke(); g.globalAlpha = 1; } else g.stroke();
    previo = t.at(-1);
  }
  if (marco && trazos.length && !original) {
    let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity;
    for (const t of trazos) for (const [x, y] of t) { x1 = Math.min(x1, x); y1 = Math.min(y1, y); x2 = Math.max(x2, x); y2 = Math.max(y2, y); }
    const [ax, ay] = T.px(x2, y1), [bx, by] = T.px(x1, y2);
    g.setLineDash([5, 3]); g.strokeStyle = T.c.marcoDib; g.lineWidth = 2; g.strokeRect(ax, ay, bx - ax, by - ay); g.setLineDash([]);
    // Asa de escala: esquina inferior izquierda en pantalla = (x2, y2)
    const [hx, hy] = T.px(x2, y2);
    g.fillStyle = T.c.marcoDib; g.fillRect(hx - 7, hy - 7, 14, 14);
    T.asa = [hx, hy]; T.caja = [x1, y1, x2, y2];
  }
  if (relieve?.length) { // impactos del punzón
    const r = Math.max(1.6, 0.45 * T.s);
    g.fillStyle = T.c.punto;
    for (const [x, y] of relieve) { const [px, py] = T.px(x, y); g.beginPath(); g.arc(px, py, r, 0, Math.PI * 2); g.fill(); }
  }
  if (cabezal) dibujarCabezal(T, cabezal);
  return T;
}

export function dibujarCabezal(T, { x, y, abajo = false, punzon = false }) {
  const [px, py] = T.px(x, y), g = T.g;
  g.strokeStyle = T.c.cabezal; g.lineWidth = 2.5;
  g.beginPath(); g.arc(px, py, punzon ? 10 : 7, 0, Math.PI * 2); g.stroke();
  g.beginPath(); g.moveTo(px - 12, py); g.lineTo(px + 12, py); g.moveTo(px, py - 12); g.lineTo(px, py + 12); g.stroke();
  if (abajo || punzon) { g.fillStyle = T.c.cabezal; g.beginPath(); g.arc(px, py, 4, 0, Math.PI * 2); g.fill(); }
}

/** Recorrido de una cola de movimientos relativos (micropasos) convertido a mm. */
export function puntosDeMovimientos(movs, sx, sy) {
  let x = 0, y = 0;
  const pts = [[0, 0]];
  for (const m of movs) { x += m.dx; y += m.dy; pts.push([x / sx, y / sy]); }
  return pts;
}

export { colores, css };
