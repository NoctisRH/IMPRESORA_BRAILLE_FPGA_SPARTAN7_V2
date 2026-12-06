// Prueba de extremo a extremo de la lógica de la máquina con la FPGA simulada.
// Ejecutar: node tests/maquina.test.mjs
import assert from 'node:assert/strict';
import { Maquina } from '../js/maquina.mjs';
import { FPGASimulada } from '../js/transporte.mjs';
import { planificar, GEOMETRIA_PREDETERMINADA } from '../js/braille.mjs';
import { parseGcode, halfAway } from '../js/protocolo.mjs';

const cfg = {
  spm_x: 40, spm_y: 40, ancho: 160, alto: 230, velocidad: 2, velocidad_braille: 7, velocidad_jog: 7,
  duracion_punzon: 12, recuperacion_punzon: 100, dib_servo_arriba: 45, dib_servo_contacto: 90,
  dib_servo_abajo: 94, dib_velocidad: 7,
};
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
async function hasta(cond, ms = 20000, txt = 'condición') {
  const t0 = Date.now();
  while (!cond()) { if (Date.now() - t0 > ms) throw new Error('Tiempo agotado: ' + txt); await espera(5); }
}
const m = new Maquina(() => cfg);
const fpga = new FPGASimulada({ escalaTiempo: 0.02, capacidadCola: 64 });
const trabajos = [], botones = [], errores = [];
m.addEventListener('trabajo', (e) => trabajos.push(e.detail));
m.addEventListener('boton', (e) => botones.push(e.detail.code));
m.addEventListener('log', (e) => { if (e.detail.nivel === 'error') errores.push(e.detail.msg); });

await m.conectar(fpga, 115200);
assert.ok(m.conectado);
// Fijar origen sin habilitar → E2, no referencia
m.fijarOrigen(); await hasta(() => !m.pending);
assert.equal(m.positionKnown, false);
m.habilitar(); await hasta(() => !m.pending);
assert.ok(m.motoresHabilitados, 'E8 cuenta como habilitado');
m.fijarOrigen(); await hasta(() => !m.pending);
assert.ok(m.positionKnown);

// JOG con referencia y regreso al origen
m.jog(1, 1, 2); await hasta(() => !m.pending);
assert.deepEqual([m.posX, m.posY], [80, 80]);
assert.throws(() => m.jog(-1, 0, 10), /Fuera de área/);
m.volverOrigen(); await hasta(() => !m.pending);
assert.deepEqual([m.posX, m.posY], [0, 0]);

// Braille: requiere herramienta confirmada
const plan = planificar('Hola 12', { ...GEOMETRIA_PREDETERMINADA });
assert.throws(() => m.iniciarBraille(plan), /herramienta Braille/);
m.confirmarHerramienta('braille');
m.iniciarBraille(plan);
await hasta(() => !m.impresionBraille, 30000, 'fin Braille');
assert.equal(m.pasoBraille, plan.puntos.length);
assert.deepEqual([m.posX, m.posY], [0, 0], 'regresa al origen');
assert.equal(trabajos.at(-1).fase, 'fin_ok');

// Servo bloqueado fuera de dibujo y punzón bloqueado en dibujo
assert.equal(m.send(0x08, 90), false);

// STOP a media impresión: pierde referencia y no regresa
m.iniciarBraille(plan);
await hasta(() => m.pasoBraille >= 3);
m.stop(); await hasta(() => !m.pending);
assert.equal(m.impresionBraille, false);
assert.equal(m.positionKnown, false);
assert.equal(trabajos.at(-1).fase, 'fallo');

// Re-referenciar y ejecutar una cola G-code larga (> 48 tramos y > capacidad 64 → reintentos E9)
m.fijarOrigen(); await hasta(() => !m.pending);
let g = 'G21\nG90\n';
for (let i = 0; i < 150; i++) g += `G1 X${(10 + (i % 20) * 3).toFixed(1)} Y${(10 + Math.floor(i / 20) * 4).toFixed(1)}\n`;
g += 'G1 X0 Y0\n';
const movs = parseGcode(g, cfg.spm_x, cfg.spm_y, 7, halfAway(160 * 40), halfAway(230 * 40));
m.iniciarCola(movs);
await hasta(() => !m.jobRunning && !m.pending, 60000, 'cola G-code');
assert.deepEqual([m.posX, m.posY], [0, 0], 'la cola termina en el origen');
assert.equal(trabajos.at(-1).tipo, 'gcode');

// Dibujo: dos trazos, sube/baja servo y vuelve a (0,0)
m.confirmarHerramienta('dibujo');
const trazos = [[[20, 20], [40, 20], [40, 40], [20, 20]], [[60, 60], [80, 90]]];
m.iniciarDibujo(trazos);
await hasta(() => !m.pending);
assert.equal(m.send(0x09, 12, 0, 0, null, 'manual'), false, 'punzón bloqueado durante el dibujo');
await hasta(() => !m.dibujoActivo, 60000, 'fin dibujo');
assert.equal(trabajos.at(-1).tipo, 'dibujo'); assert.equal(trabajos.at(-1).fase, 'fin_ok');
assert.deepEqual([m.posX, m.posY], [0, 0]);
assert.equal(fpga.servo, cfg.dib_servo_arriba, 'termina con el plumón arriba');

// Botones físicos B1/B2/B3
fpga.pulsarBoton(0xB1); fpga.pulsarBoton(0xB3);
await espera(10);
assert.deepEqual(botones, [0xB1, 0xB3]);

await m.desconectar();
assert.equal(m.conectado, false);
clearInterval(m._reloj);
console.log(`OK máquina con FPGA simulada (Braille ${plan.puntos.length} puntos, cola ${movs.length} tramos, dibujo, STOP, botones). Errores registrados esperados: ${errores.length}`);
