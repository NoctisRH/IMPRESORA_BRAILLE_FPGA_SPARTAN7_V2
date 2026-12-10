// Figuras listas para el dibujo en relieve (traducción de _figura_puntos de Python V48).
const TAU = 2 * Math.PI;
const poligono = (n, r = 1, a0 = Math.PI / 2) => Array.from({ length: n }, (_, i) => [r * Math.cos(a0 + (i * TAU) / n), r * Math.sin(a0 + (i * TAU) / n)]);

export const NOMBRES_FIGURAS = ['estrella', 'circulo', 'cuadrado', 'rectangulo', 'triangulo', 'rombo', 'pentagono', 'hexagono', 'octagono', 'corazon', 'flor', 'luna'];

/** Contorno cerrado con Y hacia ARRIBA, centrado en 0,0. */
export function figuraPuntos(figura) {
  let pts;
  if (figura === 'estrella') pts = Array.from({ length: 10 }, (_, i) => { const r = i % 2 === 0 ? 1 : 0.42, a = Math.PI / 2 + (i * Math.PI) / 5; return [r * Math.cos(a), r * Math.sin(a)]; });
  else if (figura === 'circulo') pts = poligono(96);
  else if (figura === 'cuadrado') pts = [[-1, -1], [1, -1], [1, 1], [-1, 1]];
  else if (figura === 'rectangulo') pts = [[-1, -0.6], [1, -0.6], [1, 0.6], [-1, 0.6]];
  else if (figura === 'triangulo') pts = poligono(3);
  else if (figura === 'rombo') pts = [[0, 1], [0.7, 0], [0, -1], [-0.7, 0]];
  else if (['pentagono', 'hexagono', 'octagono'].includes(figura)) pts = poligono({ pentagono: 5, hexagono: 6, octagono: 8 }[figura]);
  else if (figura === 'corazon') pts = Array.from({ length: 120 }, (_, i) => { const t = (i * TAU) / 120; return [16 * Math.sin(t) ** 3, 13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t)]; });
  else if (figura === 'flor') pts = Array.from({ length: 200 }, (_, i) => { const t = (i * TAU) / 200 + Math.PI / 2, r = 0.62 + 0.38 * Math.cos(5 * t); return [r * Math.cos(t), r * Math.sin(t)]; });
  else if (figura === 'luna') {
    const ext = []; for (let a = 60; a <= 300; a += 4) ext.push([Math.cos((a * Math.PI) / 180), Math.sin((a * Math.PI) / 180)]);
    const cx = 0.9, ri = Math.hypot(0.5 - cx, 0.866), grad = (r) => (r * 180) / Math.PI;
    const a1 = ((grad(Math.atan2(-0.866, 0.5 - cx)) % 360) + 360) % 360, a2 = grad(Math.atan2(0.866, 0.5 - cx));
    const inte = Array.from({ length: 41 }, (_, k) => { const a = ((a1 + ((a2 - a1) * k) / 40) * Math.PI) / 180; return [cx + ri * Math.cos(a), ri * Math.sin(a)]; });
    pts = [...ext, ...inte];
  } else throw new Error('Figura no disponible: ' + figura);
  return [...pts, pts[0]];
}

/** Figura de `lado` mm, centrada en la hoja, en coordenadas físicas (X desde la derecha, Y desde arriba). */
export function crearFigura(figura, lado, hojaAncho, hojaAlto) {
  lado = Math.max(5, Number(lado) || 50);
  const pts = figuraPuntos(figura);
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const minx = Math.min(...xs), maxx = Math.max(...xs), miny = Math.min(...ys), maxy = Math.max(...ys);
  const k = lado / Math.max(maxx - minx, maxy - miny);
  const w = (maxx - minx) * k, h = (maxy - miny) * k;
  const x0 = (hojaAncho - w) / 2, y0 = (hojaAlto - h) / 2;
  // X física crece a la izquierda y Y hacia abajo: así la figura se ve derecha sobre la hoja.
  return [pts.map(([px, py]) => [x0 + (maxx - px) * k, y0 + (maxy - py) * k])];
}
