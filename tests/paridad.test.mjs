// Comprueba que el núcleo JS produce lo mismo que la app Python V48 (carpeta python/).
// Ejecutar: node tests/paridad.test.mjs   (referencia: python tests/generar_referencia_python.py python)
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { packet, parseGcode, halfAway } from '../js/protocolo.mjs';
import { planificar, planificarPaginas, puntosRelieve, exportarGcode, GEOMETRIA_PREDETERMINADA } from '../js/braille.mjs';
import { localPlan, validateActions } from '../js/miku.mjs';
import { importarDibujo, convertirTrazoPasos, exportarDibujo } from '../js/dibujo.mjs';

const ref = JSON.parse(readFileSync(new URL('./referencia_python.json', import.meta.url)));
let n = 0;
for (const [v, r] of ref.half) { assert.equal(halfAway(v), r, `half ${v}`); n++; }
for (const [c, x, y, z, r, bytes] of ref.packets) { assert.deepEqual([...packet(c, x, y, z, r)], bytes); n++; }
for (const caso of ref.braille) {
  const g = { ...GEOMETRIA_PREDETERMINADA, origen_derecho: false, invertir_x: false, ...caso.g };
  let plan, err;
  try { plan = planificar(caso.t, g); } catch (e) { err = e; }
  assert.equal(!err, caso.ok, `Braille ${JSON.stringify(caso.t)} ok=${caso.ok} ${err}`);
  if (caso.ok) {
    assert.deepEqual(plan.puntos.map((p) => [p.x, p.y, p.linea, p.columna, p.numero]), caso.puntos, `puntos ${caso.t}`);
    assert.equal(plan.vista_unicode, caso.vista); assert.equal(plan.filas, caso.filas); assert.equal(plan.columnas, caso.columnas);
    assert.equal(exportarGcode(plan, 12).replace('la app traduce', 'Python traduce'), caso.gcode);
  }
  n++;
}
for (const caso of ref.paginas) {
  const g = { ...GEOMETRIA_PREDETERMINADA, ...caso.g };
  const largo = Array(220).fill('palabra').join(' ') + '\n\n\nFin del documento 2026.';
  let ps, err;
  try { ps = planificarPaginas(largo, g); } catch (e) { err = e; }
  assert.equal(!err, caso.ok, `páginas ${err}`);
  if (caso.ok) {
    assert.deepEqual(ps.map((p) => p.puntos.map((q) => [q.x, q.y, q.linea, q.columna, q.numero])), caso.hojas, 'hojas');
    assert.deepEqual(ps.map((p) => p.vista_unicode), caso.vistas);
  }
  n++;
}
for (const caso of ref.relieve) { assert.deepEqual(puntosRelieve(caso.t, caso.paso), caso.p, `relieve paso ${caso.paso}`); n++; }
for (const caso of ref.miku) {
  let a, err;
  try { const lp = localPlan(caso.f); a = lp.length ? validateActions(lp) : []; } catch (e) { err = e; }
  assert.equal(!err, caso.ok, `Miku «${caso.f}» ${err}`);
  if (caso.ok) assert.deepEqual(a, caso.a, `Miku «${caso.f}»`); else assert.equal(err.message, caso.err);
  n++;
}
for (const caso of ref.gcode) {
  const max = [Math.min(20000, halfAway(160 * caso.sx)), Math.min(20000, halfAway(230 * caso.sy))];
  let m, err;
  try { m = parseGcode(caso.g, caso.sx, caso.sy, 2, ...max); } catch (e) { err = e; }
  assert.equal(!err, caso.ok, `G-code ${JSON.stringify(caso.g)} ${err}`);
  if (caso.ok) assert.deepEqual(m.map((q) => [q.dx, q.dy, q.rate, q.source]), caso.m);
  n++;
}
for (const caso of ref.dibujo) {
  let t, err;
  try { t = importarDibujo(caso.d); } catch (e) { err = e; }
  assert.equal(!err, caso.ok, `Dibujo ${JSON.stringify(caso.d)} ${err}`);
  if (caso.ok) {
    assert.deepEqual(t, caso.t);
    assert.deepEqual(t.map((tr) => { const c = convertirTrazoPasos(tr, 37.3, 41.9, 3); return [c.origen, c.movimientos.map((q) => [q.dx, q.dy])]; }), caso.c);
    assert.equal(exportarDibujo(t).replace('; Origen (0,0) arriba a la DERECHA: X+ izquierda, Y+ abajo\n', ''), caso.exp);
  }
  n++;
}
const c = convertirTrazoPasos([[0, 0], [900, 10], [905, 640]], 40, 40, 2);
assert.deepEqual([c.origen, c.movimientos.map((q) => [q.dx, q.dy])], ref.dibujo_largo); n++;
console.log(`OK paridad con Python V48: ${n} comprobaciones`);
