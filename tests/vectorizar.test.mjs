// node tests/vectorizar.test.mjs                       → imagen sintética (anillo + barra con hueco)
// node tests/vectorizar.test.mjs <archivo.rgba> <ancho> <alto> [salida.json]
import { readFileSync, writeFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { vectorizar, MODOS } from '../js/vectorizar.mjs';
import { validarTrazos, medirTrayectorias } from '../js/dibujo.mjs';
const [, , ruta, W, H, salida] = process.argv;
function sintetica(w = 600, h = 400) {
  const d = new Uint8ClampedArray(w * h * 4).fill(255);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const r = Math.hypot(x - 150, y - 150), barra = y > 300 && y < 360 && x > 40 && x < 560 && !(x > 60 && x < 110 && y > 315 && y < 345);
    if ((r < 110 && r > 50) || barra) { const i = (y * w + x) * 4; d[i] = d[i + 1] = d[i + 2] = 0; }
  }
  return { width: w, height: h, data: d };
}
const imagen = ruta ? { width: +W, height: +H, data: new Uint8ClampedArray(readFileSync(ruta)) } : sintetica();
const p = { ancho_mm: 160, alto_mm: 230, margen_mm: 2, simplificacion_mm: 0.12, separacion_sombreado_mm: 1.6,
  umbral_sombreado: 140, separacion_relleno_mm: 0.7, umbral_relleno: 140, orden: 'Avanzado (unión + 2-opt)', max_trazos: 8000, max_puntos: 160000 };
const res = {};
for (const modo of MODOS) {
  const t0 = Date.now();
  try {
    const r = vectorizar(imagen, { ...p, modo });
    validarTrazos(r.trazos, 160, 230, 40, 40);
    const mb = medirTrayectorias(r.base), mf = medirTrayectorias(r.trazos);
    assert.ok(Math.abs(mb.tinta_mm - mf.tinta_mm) / mb.tinta_mm < 0.02, 'el optimizador no cambia la tinta');
    res[modo] = r.trazos;
    console.log(modo.padEnd(16), `${r.trazos.length} trazos, ${mf.vertices} vért., tinta ${mf.tinta_mm.toFixed(0)} mm, vacío ${mb.vacio_mm.toFixed(0)}→${mf.vacio_mm.toFixed(0)} mm, ${Date.now() - t0} ms`);
  } catch (e) { console.log(modo.padEnd(16), 'ERROR:', e.message, `${Date.now() - t0} ms`); res[modo] = null; }
}
if (salida) writeFileSync(salida, JSON.stringify(res));
if (!ruta) { assert.equal(res['contorno limpio'].length, 4, 'anillo (2) + barra con hueco (2)'); console.log('OK vectorización sintética'); }
