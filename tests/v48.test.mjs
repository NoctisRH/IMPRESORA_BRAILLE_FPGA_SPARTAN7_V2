// Funciones nuevas de la V48 con la FPGA simulada: documento de varias hojas con pausa y reanudación,
// interrupción a media hoja, relieve con punzón, movimiento diagonal de Miku y validación de acciones.
// Ejecutar: node tests/v48.test.mjs
import assert from 'node:assert/strict';
import { Maquina } from '../js/maquina.mjs';
import { FPGASimulada } from '../js/transporte.mjs';
import { planificarPaginas, puntosRelieve, GEOMETRIA_PREDETERMINADA } from '../js/braille.mjs';
import { validateActions, validarTolerante, corregirMovimiento, geminiPlan } from '../js/miku.mjs';
import { crearFigura } from '../js/figuras.mjs';

const cfg = {
  spm_x: 40, spm_y: 40, ancho: 220, alto: 290, velocidad: 2, velocidad_braille: 7, velocidad_jog: 7,
  duracion_punzon: 12, recuperacion_punzon: 100, dib_servo_arriba: 45, dib_servo_contacto: 90, dib_servo_abajo: 94, dib_velocidad: 7,
};
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
async function hasta(cond, ms = 60000, txt = 'condición') {
  const t0 = Date.now();
  while (!cond()) { if (Date.now() - t0 > ms) throw new Error('Tiempo agotado: ' + txt); await espera(5); }
}
const m = new Maquina(() => cfg);
const fpga = new FPGASimulada({ escalaTiempo: 0.005 });
const hojas = [], trabajos = [], enviados = [];
m.addEventListener('hoja', (e) => hojas.push(e.detail));
m.addEventListener('trabajo', (e) => trabajos.push(e.detail));
await m.conectar(fpga, 115200);
const escribir = fpga.escribir.bind(fpga);
fpga.escribir = async (d) => { enviados.push([...d]); return escribir(d); };
m.habilitar(); await hasta(() => !m.pending);
m.fijarOrigen(); await hasta(() => !m.pending);
m.confirmarHerramienta('braille');

// 1) Documento de 3 hojas pequeñas: pausa entre hojas y reanudación
const g = { ...GEOMETRIA_PREDETERMINADA, ancho: 220, alto: 290, hoja_ancho: 60, hoja_alto: 40, origen_derecho: true };
const paginas = planificarPaginas('uno dos tres cuatro cinco seis siete ocho nueve diez once doce', g);
assert.ok(paginas.length >= 3, `se esperaban ≥3 hojas, hay ${paginas.length}`);
m.iniciarDocumento(paginas, 0);
await hasta(() => m.esperandoHoja, 60000, 'pausa hoja 1');
assert.equal(m.hojaActual, 1); assert.equal(hojas.at(-1).fase, 'cambio');
assert.deepEqual([m.posX, m.posY], [0, 0], 'vuelve a (0,0) antes de cambiar el papel');
m.continuarDocumento();
assert.equal(hojas.at(-1).fase, 'reanudar');
await hasta(() => m.esperandoHoja && m.hojaActual === 2, 60000, 'pausa hoja 2');
// 2) STOP a media hoja 3: se recuerda la hoja interrumpida
m.continuarDocumento();
await hasta(() => m.pasoBraille >= 2);
m.stop(); await hasta(() => !m.pending);
assert.equal(m.hojaInterrumpida, 2); assert.equal(m.esperandoHoja, false);
m.fijarOrigen(); await hasta(() => !m.pending);
// Reimprimir desde la hoja interrumpida hasta el final
m.iniciarDocumento(paginas, 2);
for (let i = 0; i < 20; i++) {
  await hasta(() => !m.impresionBraille && (m.esperandoHoja || trabajos.at(-1).fase === 'fin_ok'), 60000, 'fin de hoja');
  if (!m.esperandoHoja) break;
  m.continuarDocumento();
}
assert.equal(trabajos.at(-1).hojas, paginas.length); assert.equal(m.paginas.length, 0);

// 3) Relieve con punzón: figura → puntos → golpes
const fig = crearFigura('estrella', 20, 60, 40);
const pts = puntosRelieve(fig, 2.5);
assert.ok(pts.length > 10);
const golpesAntes = enviados.filter((p) => p[1] === 0x09).length;
m.iniciarRelieve(pts);
await hasta(() => !m.impresionBraille, 60000, 'fin relieve');
assert.equal(trabajos.at(-1).tipo, 'relieve'); assert.equal(trabajos.at(-1).fase, 'fin_ok');
assert.equal(enviados.filter((p) => p[1] === 0x09).length - golpesAntes, pts.length, 'un golpe por punto');
assert.deepEqual([m.posX, m.posY], [0, 0]);

// 4) Miku: «mueve 40 mm en X y 40 en Y» = UNA orden MOVE con X e Y juntos
enviados.length = 0;
m.moverMm(40, 40); await hasta(() => !m.pending);
const mov = enviados.filter((p) => p[1] === 0x01);
assert.equal(mov.length, 1, 'una sola orden');
const s16 = (h, l) => ((h << 8) | l) << 16 >> 16;
assert.deepEqual([s16(mov[0][2], mov[0][3]), s16(mov[0][4], mov[0][5])], [1600, 1600]);
assert.deepEqual([m.posX, m.posY], [1600, 1600]);
m.volverOrigen(); await hasta(() => !m.pending);
assert.deepEqual([m.posX, m.posY], [0, 0]);

// 5) Validación de acciones (lista blanca, unión de impresiones y corrección de distancias)
assert.deepEqual(validateActions([{ type: 'braille', text: 'Puebla\nJalisco', print: true }, { type: 'print_braille' }]),
  [{ type: 'braille', text: 'Puebla\nJalisco', print: true }]);
assert.throws(() => validateActions([{ type: 'set_config', key: 'micropasos_x', value: 80 }]), /calibración física/);
const [ok, avisos] = validarTolerante([{ type: 'braille', text: 'Hola' }, { type: 'set_config', key: 'vref', value: 2 }]);
assert.equal(ok.length, 1); assert.equal(avisos.length, 1);
assert.deepEqual(corregirMovimiento('mueve 40mm en x y luego 40 en y', validateActions([{ type: 'jog', dx: 40, dy: 0 }])), [{ type: 'jog', dx: 40, dy: 40 }]);

// 6) Gemini: un 400 con thinkingLevel prueba la siguiente forma y recuerda la que funcionó
const vistos = [];
const falso = async (url, op) => {
  const cuerpo = JSON.parse(op.body); vistos.push(cuerpo.generationConfig.thinkingConfig || null);
  if (cuerpo.generationConfig.thinkingConfig?.thinkingLevel === 'minimal') return { ok: false, status: 400, text: async () => '{"error":{"message":"Request contains an invalid argument."}}' };
  return { ok: true, status: 200, text: async () => JSON.stringify({ candidates: [{ content: { parts: [{ text: '```json\n{"reply":"Listo","actions":[{"type":"braille","text":"Puebla","print":true}]}\n```' }] } }] }) };
};
const r = await geminiPlan('investiga un estado', 'clave', 'gemini-3.5-flash-lite', {}, [], { fetchImpl: falso });
assert.equal(r.reply, 'Listo'); assert.equal(r.actions[0].text, 'Puebla');
assert.deepEqual(vistos, [{ thinkingLevel: 'minimal' }, { thinkingLevel: 'low' }]);
vistos.length = 0;
await geminiPlan('otra', 'clave', 'gemini-3.5-flash-lite', {}, [], { fetchImpl: falso });
assert.deepEqual(vistos, [{ thinkingLevel: 'low' }], 'la segunda vez va directo');

await m.desconectar();
clearInterval(m._reloj);
console.log(`OK V48: documento de ${paginas.length} hojas con pausa/reanudación/interrupción, relieve de ${pts.length} puntos, MOVE diagonal, Miku y Gemini`);
