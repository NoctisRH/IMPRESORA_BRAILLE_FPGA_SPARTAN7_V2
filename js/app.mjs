// Plotter Braille · Equipo 3 — aplicación web (equivalente a la app Python V48).
import { $, $$, anunciar, locutor, confirmar, avisar, dialogo, estado, descargar, leerArchivoTexto } from './ui.mjs';
import { RATES, CMD, parseGcode, halfAway, LIMITE_FPGA, STATUS, hex } from './protocolo.mjs';
import { planificarPaginas, maxRenglones, puntosRelieve, exportarGcode, importarGcodeBraille, unicodeBraille, celdaATexto, describirPuntos } from './braille.mjs';
import { importarDibujo, exportarDibujo, validarTrazos, bbox, transformar, medirTrayectorias, formatearReporte, estimarSegundos } from './dibujo.mjs';
import { Maquina } from './maquina.mjs';
import { TransporteSerial, FPGASimulada, webSerialDisponible } from './transporte.mjs';
import { RESOLUCION } from './vectorizar.mjs';
import { cargar, guardar, validar, DEFAULTS, OPCIONES, FORMATOS_PAPEL, geometria, paraMaquina } from './config.mjs';
import { crearFigura, NOMBRES_FIGURAS } from './figuras.mjs';
import { localPlan, validarTolerante, corregirMovimiento, geminiPlan, respuestaLocal, describirAccion } from './miku.mjs';
import { vistaBraille, vistaDibujo, hoja, dibujarCabezal, puntosDeMovimientos } from './vistas.mjs';
import { avisos, GrabadorWav, DictadoNavegador, reconocimientoDisponible, modelosGemini, transcribirGemini } from './voz.mjs';
import { Nieve } from './nieve.mjs';

// ======================= estado general =======================
let cfg = cargar();
const maquina = new Maquina(() => paraMaquina(cfg));
let fpgaSim = null;                 // transporte simulado activo (si lo hay)
let cabezalSim = null;              // posición real reportada por la FPGA simulada
let seccion = 'control';
const prefs = JSON.parse(localStorage.getItem('plotter_braille_prefs') || '{}');
const guardarPrefs = () => localStorage.setItem('plotter_braille_prefs', JSON.stringify(prefs));
const sinRefConfirmado = { valor: false };

// Braille
let plan = null, paginas = [], hojaVista = 0, planDeGcode = false, textoPlan = null, geoPlan = null, celdaActiva = 0;
let animBraille = null;
// Dibujo
let dibBase = [], dibBaseBbox = null, dibOriginalBase = [], dibTrazos = [], dibOriginal = [], dibVista = 'resultado';
let dibAplicadoWH = null, procesando = false, imagenDibujo = null, animDibujo = null, Tdib = null, arrastre = null, relieveCache = null;
// G-code de Control
let colaGcode = [], simGcodeMovs = [];
// Voz
let grabador = null, dictado = null, enIntro = false, transcribiendo = false, destinoVoz = 'braille';
// Miku
let armado = null, mikuPendientes = [], mikuOcupada = false, mikuTurno = 0;
const mikuHist = [];
// Progreso
let ultimoDecil = -1;

// ======================= utilidades =======================
const mm = (pasos, eje) => (pasos / (eje === 'x' ? cfg.micropasos_x : cfg.micropasos_y)).toFixed(1);
const velocidadTexto = (i) => `${i} · ${RATES[i]} pulsos/s`;
function error(e, titulo = 'Aviso') { const msg = e?.message || String(e); anunciar(msg, { urgente: true }); return avisar(titulo, msg); }
const ocupadoAudio = () => enIntro || !!grabador?.activo || !!dictado?.activo || transcribiendo;

// ======================= configuración en formularios =======================
function poblarSelects() {
  for (const el of $$('select[data-cfg]')) {
    const k = el.dataset.cfg;
    if (OPCIONES[k]) el.innerHTML = OPCIONES[k].map((o) => `<option>${o}</option>`).join('');
    else if (/velocidad/.test(k)) el.innerHTML = RATES.map((_, i) => `<option value="${i}">${velocidadTexto(i)}</option>`).join('');
  }
}
function mostrarConfig() {
  for (const el of $$('[data-cfg]')) {
    const v = cfg[el.dataset.cfg];
    if (el.type === 'checkbox') el.checked = !!v; else el.value = v;
  }
}
function leerCampo(el) {
  const k = el.dataset.cfg;
  if (el.type === 'checkbox') return el.checked;
  if (typeof DEFAULTS[k] === 'number') { const n = parseFloat(String(el.value).replace(',', '.')); return /velocidad/.test(k) ? Math.round(n) : n; }
  return el.value;
}
function alCambiarConfig(el) {
  const k = el.dataset.cfg, nuevo = { ...cfg, [k]: leerCampo(el) };
  try {
    validar(nuevo);
    const cambiaEscala = (k === 'micropasos_x' || k === 'micropasos_y') && nuevo[k] !== cfg[k];
    cfg = nuevo; guardar(cfg);
    if (cambiaEscala && maquina.positionKnown) {
      maquina.positionKnown = false;
      maquina.log('Cambió micropasos/mm: vuelve a fijar físicamente el origen.', 'aviso');
      anunciar('Cambiaste los micropasos por milímetro: la posición queda no referenciada. Vuelve a fijar el origen.', { urgente: true });
      refrescar();
    }
    if (['ancho', 'alto', 'hoja_ancho', 'hoja_alto', 'margen_x', 'margen_y', 'separacion_puntos', 'avance_celda', 'avance_linea', 'invertir_x'].includes(k)) {
      if (plan && !planDeGcode) prepararBraille({ silencioso: true });
    }
    relieveCache = null; mostrarModoDibujo();
    redibujarDibujo(); redibujarSim();
  } catch (e) {
    estado('txt-config', e.message, 'error');
    anunciar(e.message, { urgente: true });
    if (el.type === 'checkbox') el.checked = !!cfg[k]; else el.value = cfg[k];
  }
}

// ======================= navegación y atajos =======================
function irA(nombre, { enfocar = true } = {}) {
  if (!$(`[data-seccion="${nombre}"]`)) nombre = 'control';
  seccion = nombre;
  for (const s of $$('[data-seccion]')) s.hidden = s.dataset.seccion !== nombre;
  for (const a of $$('.menu a')) { if (a.dataset.sec === nombre) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); }
  if (location.hash !== '#' + nombre) history.replaceState(null, '', '#' + nombre);
  const h = $(`#sec-${nombre} h2`);
  document.title = `${h.textContent} · Plotter Braille`;
  if (enfocar) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
  $('#principal').scrollTo?.(0, 0);
  requestAnimationFrame(() => { if (nombre === 'braille') dibujarBraille(); if (nombre === 'dibujo') redibujarDibujo(); if (nombre === 'simulacion') redibujarSim(); if (nombre === 'miku') bajarChat(); });
}

const SECCIONES = ['control', 'manual', 'braille', 'dibujo', 'calibracion', 'simulacion', 'ayuda', 'miku'];
document.addEventListener('keydown', (e) => {
  if (!e.altKey || e.ctrlKey || e.metaKey) return;
  const n = /^Digit(\d)$/.exec(e.code);
  if (n) {
    const d = +n[1];
    e.preventDefault();
    if (d === 0) return stopGlobal();
    if (SECCIONES[d - 1]) irA(SECCIONES[d - 1]);
    return;
  }
  const acciones = { KeyG: () => botonB1(), KeyT: () => botonB2(), KeyI: () => botonB3(), KeyR: () => decirEstado(), KeyK: () => alternarPerkins() };
  if (acciones[e.code]) { e.preventDefault(); acciones[e.code](); }
});

// ======================= barra superior y estado =======================
function fase() {
  const m = maquina;
  if (m.impresionBraille) return { texto: m.trabajoTipo === 'relieve' ? 'IMPRIMIENDO RELIEVE' : m.paginas.length > 1 ? `IMPRIMIENDO HOJA ${m.hojaActual + 1}/${m.paginas.length}` : 'IMPRIMIENDO BRAILLE', p: m.trabajoBraille.length ? m.pasoBraille / m.trabajoBraille.length : null };
  if (m.esperandoHoja) return { texto: `CAMBIO DE HOJA ${m.hojaActual + 1}/${m.paginas.length}`, p: null };
  if (m.dibujoActivo) return { texto: 'DIBUJANDO', p: m.trazos.length ? m.dibujoIndice / m.trazos.length : null };
  if (m.jobRunning) return { texto: 'EJECUTANDO G-CODE', p: m.progresoCola };
  if (procesando) return { texto: 'PROCESANDO IMAGEN', p: null };
  if (grabador?.activo || dictado?.activo) return { texto: 'GRABANDO VOZ', p: null };
  if (transcribiendo) return { texto: 'TRANSCRIBIENDO', p: null };
  if (m.conectado && m.pending) return { texto: 'ESPERANDO FPGA', p: null };
  if (m.conectado) return { texto: 'EN ESPERA', p: null };
  return { texto: 'SIN CONEXIÓN', p: null };
}

function refrescar() {
  const m = maquina, f = fase();
  $('#txt-conexion').textContent = m.conectado ? (fpgaSim ? 'CONECTADO (SIMULADA)' : 'CONECTADO') : 'DESCONECTADO';
  const led = $('#led'); led.className = 'led' + (m.conectado ? (f.texto === 'EN ESPERA' ? ' ok' : ' trabajando') : '');
  $('#txt-fase').textContent = f.p !== null && f.p !== undefined ? `${f.texto} ${Math.round(f.p * 100)} %` : f.texto;
  const prog = $('#barra-progreso');
  prog.classList.toggle('oculto', f.p === null || f.p === undefined);
  if (f.p !== null && f.p !== undefined) prog.value = Math.round(f.p * 100);
  const pos = m.textoPosicion;
  for (const id of ['txt-posicion', 'pos-control', 'pos-manual']) $('#' + id).textContent = pos;
  $('#txt-posicion').classList.toggle('ref', m.positionKnown);
  const img = $('#img-personaje');
  const quiero = m.conectado ? 'assets/img/miku_conectado.png' : 'assets/img/personajes_desconectado.png';
  if (!img.src.endsWith(quiero)) { img.src = quiero; img.classList.toggle('desc', !m.conectado); }
  $('#btn-conectar').textContent = m.conectado ? 'Desconectar' : 'Conectar';
  $('#sel-enlace').disabled = m.conectado;
  $('#botones-sim').classList.toggle('oculto', !fpgaSim);
  $('#txt-herr-braille').textContent = m.herramienta === 'braille' ? 'Herramienta Braille: confirmada (el solenoide no se ha disparado).' : 'Herramienta Braille: sin confirmar.';
  $('#txt-herr-dibujo').textContent = m.herramienta === 'dibujo' ? 'Herramienta de dibujo: confirmada.' : 'Herramienta de dibujo: sin confirmar.';
  $('#pie-estado').textContent = m.estado;
  $('#btn-procesar').disabled = procesando;
  $('#btn-grabar').disabled = ocupadoAudio();
  $('#btn-detener-voz').disabled = !(grabador?.activo || dictado?.activo || enIntro);
  $('#miku-grabar').disabled = ocupadoAudio() || mikuOcupada;
  $('#miku-detener').disabled = !(grabador?.activo || dictado?.activo || enIntro);
  $('#miku-armado').textContent = armado === 'braille' ? '✓ Braille listo · ' + (paginas.length || 1) + (paginas.length > 1 ? ' hojas' : ' hoja') : armado === 'relieve' ? '✓ Relieve listo' : m.esperandoHoja ? `Hoja ${m.hojaActual + 1} de ${m.paginas.length} pendiente` : 'Nada listo para imprimir.';
  $('#btn-cancelar-documento').hidden = !(m.esperandoHoja || m.hojaInterrumpida !== null);
  actualizarChips();
  const pausar = m.ocupado || procesando || !prefs.nieve;
  nieves.forEach((n) => { n.pausada = pausar; });
}

function decirEstado() {
  const m = maquina, f = fase();
  const partes = [m.conectado ? `Conectado${fpgaSim ? ' a la FPGA simulada' : ''}` : 'Sin conexión'];
  if (m.conectado) partes.push(m.motoresHabilitados ? 'motores habilitados' : 'motores sin habilitar');
  partes.push(m.positionKnown ? `posición referenciada: X ${mm(m.posX, 'x')} milímetros, Y ${mm(m.posY, 'y')} milímetros` : 'posición no referenciada');
  if (m.impresionBraille) partes.push(`imprimiendo ${m.trabajoTipo === 'relieve' ? 'relieve' : 'Braille'}, punto ${m.pasoBraille} de ${m.trabajoBraille.length}${m.paginas.length > 1 ? `, hoja ${m.hojaActual + 1} de ${m.paginas.length}` : ''}`);
  else if (m.esperandoHoja) partes.push(`esperando la hoja ${m.hojaActual + 1} de ${m.paginas.length}: colócala y pulsa B3`);
  else if (m.dibujoActivo) partes.push(`dibujando, trazo ${m.dibujoIndice + 1} de ${m.trazos.length}`);
  else if (f.texto !== 'EN ESPERA' && f.texto !== 'SIN CONEXIÓN') partes.push(f.texto.toLowerCase());
  if (m.herramienta) partes.push(`herramienta confirmada: ${m.herramienta}`);
  if (armado) partes.push(`${armado === 'braille' ? 'Braille' : 'relieve'} listo para imprimir con B3`);
  const t = partes.join('. ') + '.';
  anunciar(t, { urgente: true });
}

// ======================= eventos de la máquina =======================
const registro = $('#registro');
maquina.addEventListener('log', ({ detail }) => {
  const l = document.createElement('span');
  l.className = detail.nivel === 'error' ? 'error' : detail.nivel === 'aviso' ? 'aviso' : '';
  l.textContent = `${new Date().toLocaleTimeString()} ${detail.msg}\n`;
  registro.append(l);
  while (registro.childNodes.length > 600) registro.firstChild.remove();
  registro.scrollTop = registro.scrollHeight;
});
maquina.addEventListener('estado', ({ detail }) => { $('#txt-estado').textContent = detail.texto; $('#pie-estado').textContent = detail.texto; });
maquina.addEventListener('cambio', refrescar);
maquina.addEventListener('posicion', refrescar);
maquina.addEventListener('braille', ({ detail }) => {
  estado('txt-braille', detail.texto, detail.nivel);
  if (detail.nivel !== 'info') anunciar(detail.texto, { urgente: detail.nivel === 'error' });
});
maquina.addEventListener('dibujo', ({ detail }) => {
  estado('txt-dibujo', detail.texto, detail.nivel);
  if (detail.nivel !== 'info') anunciar(detail.texto, { urgente: detail.nivel === 'error' });
});
maquina.addEventListener('punzon', ({ detail }) => { estado('txt-punzon', detail.texto, detail.nivel); anunciar(detail.texto, { urgente: detail.nivel === 'error' }); });
maquina.addEventListener('respuesta', ({ detail }) => {
  const { cmd, code, tag } = detail;
  const normal = code === 0 || (cmd === CMD.ENABLE && code === 0xE8);
  if (!normal && tag !== 'job_enqueue') anunciar(`La FPGA respondió ${hex(code)}: ${STATUS[code] || 'desconocido'}`, { urgente: true });
  else if (normal) {
    const ok = { [CMD.ENABLE]: code === 0xE8 ? 'Motores habilitados. Falta fijar el origen.' : 'Motores habilitados.', [CMD.ZERO]: 'Origen fijado en X igual a cero, Y igual a cero.', [CMD.DISABLE]: 'Motores deshabilitados.', [CMD.STOP]: 'STOP confirmado por la FPGA.' }[cmd];
    if (ok) anunciar(ok);
    if (tag === 'regreso_manual') anunciar('Regresó al origen.');
  }
  if (cmd === CMD.MOVE || cmd === CMD.JOG) { if (!fpgaSim) cabezalSim = { x: maquina.posX / cfg.micropasos_x, y: maquina.posY / cfg.micropasos_y }; redibujarSim(); }
});
maquina.addEventListener('progreso', ({ detail }) => {
  const decil = Math.floor((detail.actual / Math.max(1, detail.total)) * 10);
  if (decil !== ultimoDecil && decil > 0 && decil < 10) { ultimoDecil = decil; anunciar(`${decil * 10} por ciento: ${detail.tipo === 'dibujo' ? 'trazo' : 'punto'} ${detail.actual} de ${detail.total}.`); }
  if (detail.tipo === 'braille' && seccion === 'braille' && maquina.plan) vistaBraille($('#cv-braille'), cfg.ancho, cfg.alto, maquina.plan, detail.actual, papel());
  if (detail.tipo === 'relieve' && seccion === 'dibujo') redibujarDibujo(cabezalSim);
  refrescar();
});
maquina.addEventListener('trabajo', ({ detail }) => {
  const frases = {
    braille: ['Impresión Braille iniciada', 'Impresión Braille terminada correctamente.', 'Impresión Braille detenida. La posición queda no referenciada.'],
    relieve: ['Dibujo en relieve iniciado', 'Dibujo en relieve terminado; regresó a (0,0).', 'Dibujo en relieve detenido. La posición queda no referenciada.'],
    dibujo: ['Dibujo iniciado', 'Dibujo terminado correctamente.', 'Dibujo detenido. La posición queda no referenciada.'],
    gcode: ['Cola G-code iniciada', 'Cola G-code terminada correctamente.', 'Cola G-code detenida. La posición queda no referenciada.'],
  }[detail.tipo];
  if (detail.fase === 'inicio') {
    ultimoDecil = 0;
    anunciar(`${frases[0]}${detail.hojas > 1 ? `, hoja ${detail.hoja + 1} de ${detail.hojas}` : ''}${detail.total ? `: ${detail.total} ${detail.tipo === 'dibujo' ? 'trazos' : 'puntos'}` : ''}.`);
    if (detail.tipo !== 'gcode' && !(detail.hoja > 0)) avisos.reproducir('iniciando_impresion');
    if (detail.tipo === 'braille') { hojaVista = detail.hoja || 0; if (paginas[hojaVista]) plan = paginas[hojaVista]; construirCeldas(); dibujarBraille(); }
  } else if (detail.fase === 'fin_ok') {
    anunciar(frases[1] + (detail.hojas > 1 ? ` Documento completo: ${detail.hojas} hojas.` : ''), { urgente: true });
    avisos.reproducir('impresion_terminada');
    if (detail.tipo === 'braille' || detail.tipo === 'relieve') mikuSistema(`${detail.tipo === 'relieve' ? 'Relieve' : 'Braille'} terminado ✓`);
  } else if (detail.fase === 'fallo') {
    anunciar(frases[2], { urgente: true });
  }
  refrescar();
});
maquina.addEventListener('hoja', ({ detail }) => {
  if (detail.fase === 'cambio') {
    hojaVista = detail.hoja; if (paginas[hojaVista]) plan = paginas[hojaVista];
    construirCeldas(); dibujarBraille();
    anunciar(`Hoja ${detail.hoja} de ${detail.total} terminada. Coloca la hoja ${detail.hoja + 1} y pulsa Imprimir o B3.`, { urgente: true });
    avisos.reproducir('cambio_de_hoja');
  } else if (detail.fase === 'reanudar') {
    anunciar(`Reanudando impresión: hoja ${detail.hoja + 1} de ${detail.total}.`);
    avisos.reproducir('reanudando_impresion');
  }
  refrescar();
});
maquina.addEventListener('boton', ({ detail }) => {
  if (detail.code === 0xB1) botonB1(true);
  else if (detail.code === 0xB2) botonB2(true);
  else if (detail.code === 0xB3) botonB3(true);
});

// ======================= conexión =======================
async function conectar() {
  if (maquina.conectado) {
    await maquina.desconectar();
    fpgaSim = null; cabezalSim = null; sinRefConfirmado.valor = false;
    anunciar('Desconectado.');
    refrescar(); redibujarSim();
    return;
  }
  const enlace = $('#sel-enlace').value;
  try {
    if (enlace === 'sim') {
      fpgaSim = new FPGASimulada({ escalaTiempo: 0.35 });
      fpgaSim.alMover = (e) => { cabezalSim = { x: e.x / cfg.micropasos_x, y: e.y / cfg.micropasos_y, abajo: e.servo !== null && e.servo >= cfg.dib_servo_contacto, punzon: e.punzon }; pedirSim(); };
      await maquina.conectar(fpgaSim, 0);
    } else {
      fpgaSim = null;
      await maquina.conectar(new TransporteSerial(), Number(enlace));
    }
    sinRefConfirmado.valor = false;
    anunciar(fpgaSim ? 'Conectado a la FPGA simulada. Ningún motor real se moverá.' : 'Conectado. Habilita los motores y fija el origen antes de imprimir.');
  } catch (e) {
    fpgaSim = null;
    if (e?.name === 'NotFoundError') return anunciar('No se eligió ningún puerto.');
    error(e, 'Puerto');
  }
  refrescar();
}

function stopGlobal() {
  detenerAnimaciones();
  maquina.stop();
  anunciar('STOP enviado. La posición queda no referenciada.', { urgente: true });
  refrescar();
}

// ======================= control y G-code =======================
async function abrirGcodeControl(archivo) {
  try {
    const contenido = await leerArchivoTexto(archivo);
    if (/^\s*M\s*300\b/im.test(contenido)) throw new Error('Este archivo contiene M300 de Braille. Ábrelo desde la sección Braille.');
    if (/^\s*M\s*(3|5)\b/im.test(contenido)) { await cargarGcodeDibujo(contenido, archivo.name); irA('dibujo'); return; }
    const max = [Math.min(LIMITE_FPGA, halfAway(cfg.ancho * cfg.micropasos_x)), Math.min(LIMITE_FPGA, halfAway(cfg.alto * cfg.micropasos_y))];
    colaGcode = parseGcode(contenido, cfg.micropasos_x, cfg.micropasos_y, cfg.velocidad, ...max);
    simGcodeMovs = colaGcode;
    $('#txt-gcode').textContent = `${archivo.name}: ${colaGcode.length} movimientos (sin pluma)`;
    maquina.log(`G-code XY sin M: ${colaGcode.length} movimientos; el servo NO se acciona.`);
    anunciar(`G-code cargado: ${colaGcode.length} movimientos.`);
  } catch (e) { colaGcode = []; error(e, 'G-code'); }
}

async function origen() {
  if (maquina.pending || maquina.jobRunning) return anunciar('Espera a que termine la orden en curso.');
  if (!(await confirmar('Fijar origen', '¿La herramienta está físicamente en el origen: esquina SUPERIOR DERECHA de la hoja, X=0 Y=0?\nNo existe sensor de homing.'))) return;
  sinRefConfirmado.valor = false;
  maquina.fijarOrigen();
}

// ======================= movimiento manual =======================
async function jog(dx, dy) {
  try {
    if (!maquina.positionKnown && !sinRefConfirmado.valor) {
      if (!(await confirmar('Movimiento sin origen', 'No hay referencia física: los límites de software NO pueden proteger el recorrido. ¿Continuar con movimientos sin referencia? (Se volverá a preguntar al fijar un nuevo origen.)'))) return;
      sinRefConfirmado.valor = true;
    }
    maquina.jog(dx, dy, cfg.jog_mm);
    const dir = [dx > 0 ? 'izquierda' : dx < 0 ? 'derecha' : '', dy > 0 ? 'abajo' : dy < 0 ? 'arriba' : ''].filter(Boolean).join(' y ');
    anunciar(`Moviendo ${cfg.jog_mm} milímetros hacia ${dir}.`);
  } catch (e) { error(e, 'JOG'); }
}

async function volverOrigen() {
  try {
    if (!maquina.positionKnown) throw new Error('No se conoce (0,0). Necesitas una referencia válida; no hay homing.');
    if (!(await confirmar('Regresar al origen', 'Mover simultáneamente X e Y hacia el cero registrado.\n¿El camino diagonal está libre de obstáculos?'))) return;
    maquina.volverOrigen();
  } catch (e) { error(e, 'Origen'); }
}

// ======================= Braille =======================
const papel = () => [cfg.hoja_ancho, cfg.hoja_alto];

function prepararBraille({ silencioso = false } = {}) {
  try {
    const texto = $('#editor').value;
    if (!texto.trim()) throw new Error('Escribe o importa un texto primero.');
    const g = geometria(cfg);
    const ps = planificarPaginas(texto, g);
    for (const p of ps) maquina.validarPlan(p);
    if (maquina.esperandoHoja || maquina.hojaInterrumpida !== null) {
      if (texto !== textoPlan || JSON.stringify(g) !== geoPlan) { maquina.cancelarDocumento(); anunciar('Cambiaste el texto o la geometría: el documento pendiente se reinicia desde la hoja 1.'); }
    }
    paginas = ps; hojaVista = Math.min(hojaVista, ps.length - 1); if (!maquina.esperandoHoja) hojaVista = 0;
    plan = ps[hojaVista]; planDeGcode = false; textoPlan = texto; geoPlan = JSON.stringify(g);
    const total = ps.reduce((sum, p) => sum + p.puntos.length, 0);
    const msg = ps.length === 1
      ? `${total} puntos, ${plan.columnas} celdas de ancho y ${plan.filas} ${plan.filas === 1 ? 'fila' : 'filas'}. Revisa la vista previa antes de imprimir.`
      : `${ps.length} hojas, ${total} puntos en total (${maxRenglones(g)} renglones por hoja). Revisa cada hoja con ◀ ▶ antes de imprimir.`;
    estado('txt-braille', msg);
    if (!silencioso) anunciar(msg);
    construirCeldas(); dibujarBraille(); redibujarSim(); refrescar();
    return true;
  } catch (e) {
    plan = null; paginas = []; construirCeldas(); dibujarBraille();
    estado('txt-braille', e.message, 'error');
    if (!silencioso) error(e, 'Braille');
    return false;
  }
}

function verHoja(delta) {
  if (!paginas.length) return anunciar('No hay documento.');
  hojaVista = Math.max(0, Math.min(paginas.length - 1, hojaVista + delta));
  plan = paginas[hojaVista];
  construirCeldas(); dibujarBraille();
  anunciar(`Hoja ${hojaVista + 1} de ${paginas.length}: ${plan.puntos.length} puntos.`);
}

function dibujarBraille(resaltado = -1) {
  const total = paginas.length || (plan ? 1 : 0);
  $('#txt-hoja').textContent = total ? `Hoja ${hojaVista + 1} de ${total}` : 'Sin hojas';
  $('#btn-hoja-ant').disabled = hojaVista <= 0; $('#btn-hoja-sig').disabled = hojaVista >= total - 1;
  if (seccion === 'braille') vistaBraille($('#cv-braille'), cfg.ancho, cfg.alto, plan, resaltado, papel());
}

function construirCeldas() {
  const cont = $('#celdas');
  cont.innerHTML = '';
  cont.removeAttribute('aria-activedescendant');
  if (!plan?.celdas?.length) { cont.textContent = plan ? plan.vista_unicode : ''; return; }
  let n = 0;
  plan.celdas.forEach((linea, li) => {
    const est = { numero: false, mayus: false };
    linea.forEach((celda, ci) => {
      const { descripcion } = celdaATexto([...celda], est);
      const op = document.createElement('span');
      op.id = 'celda-' + n++; op.setAttribute('role', 'option'); op.setAttribute('aria-selected', 'false');
      op.textContent = unicodeBraille(celda);
      op.setAttribute('aria-label', `Fila ${li + 1}, celda ${ci + 1}: ${descripcion}, ${describirPuntos(celda)}`);
      cont.append(op);
    });
    const salto = document.createElement('span'); salto.className = 'salto'; salto.setAttribute('aria-hidden', 'true'); cont.append(salto);
  });
  celdaActiva = 0;
}

function moverCelda(delta, absoluto = null) {
  const ops = $$('#celdas [role="option"]');
  if (!ops.length) return;
  ops[celdaActiva]?.setAttribute('aria-selected', 'false');
  celdaActiva = absoluto !== null ? absoluto : Math.max(0, Math.min(ops.length - 1, celdaActiva + delta));
  const op = ops[celdaActiva];
  op.setAttribute('aria-selected', 'true');
  $('#celdas').setAttribute('aria-activedescendant', op.id);
  op.scrollIntoView({ block: 'nearest' });
  locutor.decir(op.getAttribute('aria-label'), { interrumpir: true });
}

async function confirmarHerramientaBraille() {
  try {
    if (maquina.herramienta === 'braille') return anunciar('La herramienta Braille ya está confirmada.');
    if (!(await confirmar('Herramienta instalada', '¿Retiraste el plumón y colocaste físicamente el mecanismo Braille?\nComprueba la retracción del punzón y el papel. Este botón NO activa el solenoide.'))) return;
    maquina.confirmarHerramienta('braille');
    anunciar('Herramienta Braille confirmada. No se ha disparado el solenoide.');
  } catch (e) { error(e, 'Herramienta'); }
}

async function confirmarPulsoLargo() {
  if (cfg.duracion_punzon <= 50 || $('#pulso-largo').checked) return true;
  const ok = await confirmar('Pulso largo: confirmar seguridad', `Vas a activar el solenoide durante ${cfg.duracion_punzon} ms por punto.\n¿Comprobaste en la ficha técnica que la bobina, la alimentación y el ciclo de trabajo toleran este pulso?\n\nSe pregunta una vez por sesión. No hace falta una prueba de punzón.`);
  if (ok) $('#pulso-largo').checked = true;
  return ok;
}

async function imprimirBraille() {
  try {
    if (maquina.impresionBraille) return anunciar('Ya hay una impresión en curso.');
    const motivo = maquina.motivoNoImprimir();
    if (motivo) throw new Error(motivo);
    if (!(await confirmarPulsoLargo())) throw new Error('Pulso largo cancelado: primero verifica los límites térmicos y eléctricos del solenoide.');
    if (!(await confirmarDireccionY())) return;
    detenerAnimaciones();
    if (maquina.esperandoHoja) {
      if (!planDeGcode && (textoPlan !== $('#editor').value || geoPlan !== JSON.stringify(geometria(cfg)))) {
        if (!(await confirmar('Texto modificado', 'Cambiaste el texto o la geometría a mitad del documento.\n¿Empezar de nuevo desde la hoja 1 con los cambios?'))) return;
        maquina.cancelarDocumento();
      } else return maquina.continuarDocumento();
    }
    if (planDeGcode) return maquina.iniciarDocumento([plan], 0);
    if (!plan || textoPlan !== $('#editor').value || geoPlan !== JSON.stringify(geometria(cfg))) { if (!prepararBraille({ silencioso: true })) throw new Error($('#txt-braille').textContent); }
    let desde = 0;
    const h = maquina.hojaInterrumpida;
    if (h !== null && h > 0 && h < paginas.length) {
      const r = await dialogo({ titulo: 'Continuar documento', texto: `La impresión se detuvo en la hoja ${h + 1} de ${paginas.length}.`,
        botones: [{ texto: 'Cancelar', valor: null }, { texto: 'Empezar desde la hoja 1', valor: 0 }, { texto: `Reimprimir desde la hoja ${h + 1} (papel nuevo)`, valor: h, clase: 'primario' }] });
      if (r?.valor === null || r?.valor === undefined) return;
      desde = r.valor;
    }
    maquina.iniciarDocumento(paginas, desde);
  } catch (e) { estado('txt-braille', e.message, 'error'); error(e, 'Impresión Braille'); }
}

let direccionYComprobada = false;
async function confirmarDireccionY() {
  if (direccionYComprobada || fpgaSim) return true;
  const ok = await confirmar('Confirmación de origen y motor Y', 'Desde la V31 el origen (0,0) está ARRIBA a la DERECHA de la hoja y Y+ avanza hacia ABAJO.\n\n¿Comprobaste con JOG de 1 mm, sin papel ni punzón, que Y+ BAJA y X+ va a la izquierda, y el cabezal está en la esquina superior derecha de la hoja?');
  if (ok) direccionYComprobada = true;
  return ok;
}

function animarBrailleLocal() {
  detenerAnimaciones();
  if (!plan?.puntos.length) return avisar('Animación Braille', 'Genera o importa puntos Braille primero.');
  let i = 0;
  anunciar(`Animación sin FPGA de ${plan.puntos.length} puntos.`);
  animBraille = setInterval(() => {
    if (i >= plan.puntos.length) { clearInterval(animBraille); animBraille = null; dibujarBraille(); estado('txt-braille', 'Animación Braille completada. No se movió la FPGA.'); anunciar('Animación completada.'); return; }
    dibujarBraille(i);
    estado('txt-braille', `Animación Braille sin FPGA: punto ${i + 1} de ${plan.puntos.length}`);
    i++;
  }, 75);
}

async function abrirGcodeBraille(archivo) {
  try {
    const { plan: p, ms } = importarGcodeBraille(await leerArchivoTexto(archivo), geometria(cfg));
    maquina.validarPlan(p);
    plan = p; paginas = [p]; hojaVista = 0; planDeGcode = true; maquina.cancelarDocumento();
    if (ms !== null) { cfg = { ...cfg, duracion_punzon: ms }; guardar(cfg); mostrarConfig(); }
    construirCeldas(); dibujarBraille(); redibujarSim();
    const msg = `G-code Braille cargado: ${p.puntos.length} puntos. Revisa la vista previa.`;
    estado('txt-braille', msg); anunciar(msg);
  } catch (e) { error(e, 'Importar G-code'); }
}

// ---- Perkins (6 teclas) ----
const TECLAS_PERKINS = { KeyF: 1, KeyD: 2, KeyS: 3, KeyJ: 4, KeyK: 5, KeyL: 6 };
const perkins = { pulsadas: new Set(), acorde: new Set(), estado: { numero: false, mayus: false } };
function alternarPerkins() {
  const c = $('#perkins'); c.checked = !c.checked;
  anunciar(c.checked ? 'Escritura Perkins activada: F D S J K L.' : 'Escritura Perkins desactivada.');
  if (c.checked) $('#editor').focus();
}
function insertarEnEditor(txt) {
  const ed = $('#editor'), a = ed.selectionStart, b = ed.selectionEnd;
  ed.setRangeText(txt, a, b, 'end');
  ed.dispatchEvent(new Event('input'));
}
$('#editor').addEventListener('keydown', (e) => {
  if (!$('#perkins').checked || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.code in TECLAS_PERKINS) {
    e.preventDefault();
    perkins.pulsadas.add(e.code); perkins.acorde.add(TECLAS_PERKINS[e.code]);
  } else if (e.code === 'Space' && !perkins.pulsadas.size) {
    perkins.estado = { numero: false, mayus: false };
  } else if (e.key.length === 1 && !e.repeat) {
    e.preventDefault(); // en modo Perkins, el resto de letras no escribe
  }
});
$('#editor').addEventListener('keyup', (e) => {
  if (!$('#perkins').checked || !(e.code in TECLAS_PERKINS)) return;
  e.preventDefault();
  perkins.pulsadas.delete(e.code);
  if (perkins.pulsadas.size) return;
  const puntos = [...perkins.acorde]; perkins.acorde.clear();
  const { texto, descripcion } = celdaATexto(puntos, perkins.estado);
  if (texto === null) { anunciar(descripcion, { urgente: true }); return; }
  if (texto) insertarEnEditor(texto);
  locutor.decir(descripcion, { interrumpir: true });
  const r = $('#anuncio-cortes'); r.textContent = ''; setTimeout(() => { r.textContent = descripcion; }, 30);
});

// ---- Voz (B1 / B2) ----
async function botonB1(desdeFpga = false) {
  if (maquina.impresionBraille || maquina.dibujoActivo || maquina.jobRunning) {
    estado('txt-voz', 'No se inicia la grabación mientras la máquina ejecuta un trabajo.', 'error');
    return anunciar('No se inicia la grabación mientras la máquina trabaja.', { urgente: true });
  }
  if (ocupadoAudio()) return anunciar('Ya hay una grabación o transcripción en curso.');
  const motor = $('#sel-motor-voz').value;
  if (motor === 'gemini' && !$('#gemini-clave').value.trim()) return error(new Error('Introduce tu clave de Gemini o elige el reconocimiento del navegador.'), 'Voz');
  if (motor === 'navegador' && !reconocimientoDisponible()) return error(new Error('Este navegador no tiene dictado integrado. Usa Chrome o Edge, o elige Gemini.'), 'Voz');
  destinoVoz = seccion === 'miku' ? 'miku' : 'braille';
  if (desdeFpga && destinoVoz === 'braille' && seccion !== 'braille') irA('braille', { enfocar: false });
  if (destinoVoz === 'miku') mikuEstado('Escucha el aviso… la grabación empieza al terminar.');
  enIntro = true; refrescar();
  estado('txt-voz', 'Escucha el aviso… la grabación empieza al terminar.');
  locutor.callar();
  await avisos.reproducir('iniciando_grabacion');
  if (!enIntro) return; // se canceló con Detener durante el aviso
  enIntro = false;
  try {
    if (motor === 'navegador') {
      dictado = new DictadoNavegador();
      dictado.iniciar((parcial) => estado('txt-voz', 'Escuchando: ' + parcial));
    } else {
      grabador = new GrabadorWav();
      await grabador.iniciar();
    }
    estado('txt-voz', 'Grabando en español. Pulsa Detener y transcribir (B2 o Alt+T).');
    if (destinoVoz === 'miku') mikuEstado('Grabando… pulsa Detener y enviar (B2).');
  } catch (e) { grabador = null; dictado = null; error(e, 'Micrófono'); }
  refrescar();
}

async function botonB2() {
  if (enIntro) { enIntro = false; estado('txt-voz', 'Grabación cancelada antes de empezar.'); anunciar('Grabación cancelada.'); return refrescar(); }
  if (dictado?.activo) {
    const texto = await dictado.detener(); dictado = null; refrescar();
    avisos.reproducir('finalizando_grabacion');
    if (!texto) { if (destinoVoz === 'miku') mikuEstado('No te escuché bien. Intenta de nuevo.'); return estado('txt-voz', 'No se reconoció ninguna frase. Intenta de nuevo.', 'error'); }
    if (destinoVoz === 'miku') return mikuEnviar(texto);
    return recibirTexto(texto, 'Dictado recibido. Corrige el texto antes de convertirlo a Braille.');
  }
  if (grabador?.activo) {
    let blob;
    try { blob = await grabador.detener(); } catch (e) { grabador = null; refrescar(); return error(e, 'Dictado'); }
    grabador = null; refrescar();
    avisos.reproducir('finalizando_grabacion');
    return transcribir(blob, 'grabacion.wav');
  }
  estado('txt-voz', 'Botón Detener: no existe una grabación en curso.');
  anunciar('No hay una grabación en curso.');
}

async function transcribir(blob, nombre) {
  transcribiendo = true; refrescar();
  try {
    const texto = await transcribirGemini(blob, $('#gemini-clave').value, $('#gemini-modelo').value, (m) => estado('txt-voz', m), nombre);
    if (destinoVoz === 'miku') { destinoVoz = 'braille'; transcribiendo = false; refrescar(); return mikuEnviar(texto); }
    recibirTexto(texto, 'Transcripción recibida. Corrige el texto antes de convertirlo a Braille.');
  } catch (e) { estado('txt-voz', 'Falló la transcripción: ' + e.message, 'error'); error(e, 'Transcripción de voz'); }
  finally { transcribiendo = false; refrescar(); }
}

function recibirTexto(texto, aviso) {
  $('#editor').value = texto; planDeGcode = false;
  estado('txt-voz', aviso, 'exito');
  anunciar(aviso);
  prepararBraille({ silencioso: true });
}

function botonB3(desdeFpga = false) {
  if (ocupadoAudio() || mikuOcupada) { maquina.log('Botón Imprimir ignorado: grabación, transcripción o Miku en curso.'); return anunciar('Espera a que termine la grabación o Miku.'); }
  if (armado) return imprimirArmado();
  if (maquina.esperandoHoja) return imprimirBraille();
  if (seccion === 'braille') return imprimirBraille();
  if (seccion === 'dibujo') {
    const herr = cfg.dib_herramienta === 'relieve' ? 'braille' : 'dibujo';
    if (maquina.herramienta !== herr) { const t = herr === 'braille' ? 'Confirma primero la herramienta Braille (punzón) para el relieve.' : 'Confirma primero la herramienta de dibujo desde la interfaz.'; estado('txt-dibujo', t, 'error'); return anunciar(t, { urgente: true }); }
    return iniciarDibujo();
  }
  const t = 'Botón Imprimir: no hay nada listo. Pídeselo a Miku o abre la sección Braille o Dibujo.';
  maquina.log(t); anunciar(t, { urgente: desdeFpga });
}

// ======================= Dibujo =======================
const worker = new Worker(new URL('./worker-vectorizar.mjs', import.meta.url), { type: 'module' });
let idProceso = 0;
worker.onmessage = ({ data }) => {
  if (data.id !== idProceso) return;
  if (data.tipo === 'progreso') return estado('txt-dibujo', data.texto);
  procesando = false; $('#prog-vector').classList.add('oculto'); refrescar();
  if (data.tipo === 'error') { estado('txt-dibujo', 'No se pudieron generar trayectorias: ' + data.mensaje, 'error'); return error(new Error(data.mensaje), 'Vectorización'); }
  if (maquina.impresionBraille || maquina.dibujoActivo) return estado('txt-dibujo', 'Procesamiento terminado; no se aplicó porque hay una impresión activa.');
  try { validarTrazos(data.trazos, cfg.ancho, cfg.alto, cfg.micropasos_x, cfg.micropasos_y); } catch (e) { return error(e, 'Vectorización'); }
  [dibBase, dibOriginalBase] = voltear(data.trazos, data.base); dibVista = 'resultado';
  inicializarEditor();
  if (cfg.dib_herramienta === 'relieve') ubicarRelieve(!cabeEnUtil());
  const v = dibTrazos.reduce((s, t) => s + t.length, 0);
  const msg = `${dibTrazos.length} trazos y ${v} vértices en ${(data.ms / 1000).toFixed(1)} s. Listo para simular o dibujar.`;
  estado('txt-dibujo', msg, 'exito'); anunciar(msg);
};

async function abrirImagen(archivo) {
  try {
    const bmp = await createImageBitmap(archivo, { imageOrientation: 'from-image' });
    imagenDibujo = { bmp, nombre: archivo.name };
    $('#txt-archivo-dibujo').textContent = `${archivo.name} (${bmp.width} × ${bmp.height} px)`;
    const msg = 'Imagen cargada. Pulsa Procesar imagen.';
    estado('txt-dibujo', msg); anunciar(msg);
  } catch { error(new Error('No se pudo leer la imagen.'), 'Imagen'); }
}

function procesarImagen() {
  if (maquina.impresionBraille || maquina.dibujoActivo || procesando) return;
  if (!imagenDibujo) return avisar('Imagen', 'Selecciona una imagen primero.');
  const { bmp } = imagenDibujo;
  const f = Math.min(1, (RESOLUCION[cfg.dib_detalle] || 1000) / Math.max(bmp.width, bmp.height));
  const c = document.createElement('canvas');
  c.width = Math.max(2, Math.round(bmp.width * f)); c.height = Math.max(2, Math.round(bmp.height * f));
  const g = c.getContext('2d', { willReadFrequently: true });
  g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(bmp, 0, 0, c.width, c.height);
  const img = g.getImageData(0, 0, c.width, c.height);
  procesando = true; $('#prog-vector').classList.remove('oculto'); refrescar();
  estado('txt-dibujo', 'Procesando imagen y optimizando trayectorias… la página sigue disponible.');
  anunciar('Procesando imagen.');
  idProceso++;
  worker.postMessage({ id: idProceso, imagen: { width: img.width, height: img.height, data: img.data }, parametros: {
    ancho_mm: cfg.hoja_ancho, alto_mm: cfg.hoja_alto, modo: cfg.dib_modo, simplificacion_mm: cfg.dib_simplificacion, margen_mm: cfg.dib_margen,
    separacion_sombreado_mm: cfg.dib_hatch, umbral_sombreado: cfg.dib_umbral, separacion_relleno_mm: cfg.dib_pasos_relleno,
    umbral_relleno: cfg.dib_umbral, orden: cfg.dib_orden, max_trazos: 8000, max_puntos: 160000 } }, [img.data.buffer]);
}

async function cargarGcodeDibujo(texto, nombre) {
  if (maquina.impresionBraille || maquina.dibujoActivo) throw new Error('Otro trabajo en curso');
  const t = importarDibujo(texto);
  validarTrazos(t, cfg.ancho, cfg.alto, cfg.micropasos_x, cfg.micropasos_y);
  dibBase = t; dibOriginalBase = []; dibVista = 'resultado';
  $('#txt-archivo-dibujo').textContent = nombre;
  inicializarEditor();
  const msg = `Importados ${t.length} trazos de dibujo. M3/M5 convertidos a servo.`;
  estado('txt-dibujo', msg); anunciar(msg);
}

/** La imagen llega con Y hacia arriba; en V31+ Y crece hacia abajo: se voltea dentro de su caja para verse derecha. */
function voltear(...grupos) {
  let y1 = Infinity, y2 = -Infinity;
  for (const g of grupos) for (const t of g || []) for (const [, y] of t) { y1 = Math.min(y1, y); y2 = Math.max(y2, y); }
  const k = y1 + y2;
  return grupos.map((g) => (g || []).map((t) => t.map(([x, y]) => [x, k - y])));
}

function inicializarEditor() {
  if (!dibBase.length) return;
  dibBaseBbox = bbox(dibBase); dibAplicadoWH = null;
  const [x, y, x2, y2] = dibBaseBbox;
  escribirEditor(x, y, x2 - x, y2 - y);
  aplicarEditor({ mostrarError: true });
}
const escribirEditor = (x, y, w, h) => { $('#dib-x').value = +x.toFixed(3); $('#dib-y').value = +y.toFixed(3); $('#dib-w').value = +w.toFixed(3); $('#dib-h').value = +h.toFixed(3); };

function aplicarEditor({ mostrarError = true, metricas = true } = {}) {
  if (!dibBase.length) return false;
  if (maquina.dibujoActivo || maquina.impresionBraille || maquina.jobRunning || maquina.pending) { if (mostrarError) anunciar('Espera a que termine el trabajo activo.'); return false; }
  try {
    let [x, y, w, h] = ['#dib-x', '#dib-y', '#dib-w', '#dib-h'].map((s) => parseFloat($(s).value));
    if (![x, y, w, h].every(Number.isFinite) || w <= 0 || h <= 0) throw new Error('X/Y deben ser números; ancho y alto deben ser positivos.');
    const [bx, by, bx2, by2] = dibBaseBbox, bw = bx2 - bx, bh = by2 - by;
    if ($('#dib-proporcion').checked && dibAplicadoWH && bw > 0 && bh > 0) {
      const [vw, vh] = dibAplicadoWH;
      if (Math.abs(h - vh) > 0.0005 && Math.abs(w - vw) <= 0.0005) w = (h * bw) / bh; else h = (w * bh) / bw;
      $('#dib-w').value = +w.toFixed(4); $('#dib-h').value = +h.toFixed(4);
    }
    const nuevos = transformar(dibBase, dibBaseBbox, x, y, w, h);
    validarTrazos(nuevos, cfg.ancho, cfg.alto, cfg.micropasos_x, cfg.micropasos_y);
    dibTrazos = nuevos; dibAplicadoWH = [w, h];
    dibOriginal = dibOriginalBase.length ? transformar(dibOriginalBase, dibBaseBbox, x, y, w, h) : [];
    relieveCache = null;
    if (metricas) { detenerAnimaciones(); actualizarEstadisticas(); }
    redibujarDibujo(); redibujarSim();
    if (metricas) estado('txt-dibujo', `Dibujo en X=${x.toFixed(1)}, Y=${y.toFixed(1)} mm; tamaño ${w.toFixed(1)} × ${h.toFixed(1)} mm.`);
    return true;
  } catch (e) { if (mostrarError) error(e, 'Ubicar dibujo'); return false; }
}

function actualizarEstadisticas() {
  const final = medirTrayectorias(dibTrazos), base = dibOriginal.length ? medirTrayectorias(dibOriginal) : null;
  const { filas, nota } = formatearReporte(base, final);
  $('#tabla-estadisticas tbody').innerHTML = '<tr><th scope="col">Medida</th><th scope="col">Original</th><th scope="col">Resultado</th></tr>' +
    filas.map(([a, b, c]) => `<tr><th scope="row">${a}</th><td>${b}</td><td>${c}</td></tr>`).join('');
  const seg = estimarSegundos(dibTrazos, cfg.micropasos_x, cfg.micropasos_y, cfg.dib_velocidad, RATES);
  $('#nota-estadisticas').textContent = `${nota} Tiempo aproximado a la velocidad ${cfg.dib_velocidad}: ${Math.round(seg / 60)} min. (*) Incluye la salida desde (0,0) y el regreso.`;
  const [x1, y1, x2, y2] = bbox(dibTrazos);
  $('#txt-resumen-dibujo').textContent = dibTrazos.length
    ? `Resumen: ${final.trazos} trazos, ${Math.round(final.tinta_mm)} mm de línea. Ocupa de X ${x1.toFixed(0)} a ${x2.toFixed(0)} mm desde la derecha y de Y ${y1.toFixed(0)} a ${y2.toFixed(0)} mm desde arriba, en una hoja de ${cfg.hoja_ancho} × ${cfg.hoja_alto} mm.` + resumenRelieve()
    : '';
}

function redibujarDibujo(cabezal = null) {
  if (seccion !== 'dibujo') return;
  const original = dibVista === 'original' && dibOriginal.length;
  const rel = cfg.dib_herramienta === 'relieve';
  let pts = null;
  if (rel && !original) { try { pts = relieveFisico(); } catch { pts = null; } }
  Tdib = vistaDibujo($('#cv-dibujo'), cfg.ancho, cfg.alto, original ? dibOriginal : dibTrazos, { marco: !original, original, cabezal, papel: papel(),
    util: rel ? [cfg.dib_margen_x, cfg.dib_margen_y, cfg.hoja_ancho - cfg.dib_margen_x, cfg.hoja_alto - cfg.dib_margen_y] : null, relieve: pts });
}

// ---- Relieve con punzón (V32–V35) ----
/** Puntos físicos del relieve en mm, con la misma regla de espejo que el Braille. */
function relieveFisico() {
  if (!dibTrazos.length) return [];
  const clave = `${dibTrazos.length}|${dibTrazos[0]?.[0]}|${cfg.dib_paso_relieve}|${cfg.invertir_x}|${cfg.hoja_ancho}|${$('#dib-x').value},${$('#dib-y').value},${$('#dib-w').value}`;
  if (relieveCache?.clave === clave) return relieveCache.puntos;
  const base = puntosRelieve(dibTrazos, cfg.dib_paso_relieve);
  const puntos = base.map(([x, y]) => [cfg.invertir_x ? +(cfg.hoja_ancho - x).toFixed(4) : x, y]);
  relieveCache = { clave, puntos };
  return puntos;
}
function relieveFueraDeHoja() {
  return relieveFisico().some(([x, y]) => x < -1e-6 || y < -1e-6 || x > cfg.hoja_ancho + 1e-6 || y > cfg.hoja_alto + 1e-6);
}
function resumenRelieve() {
  if (cfg.dib_herramienta !== 'relieve') return '';
  try {
    const n = relieveFisico().length;
    const seg = n * (cfg.duracion_punzon + cfg.recuperacion_punzon) / 1000 + n * 2 * cfg.dib_paso_relieve * cfg.micropasos_x / RATES[cfg.dib_velocidad];
    return ` Relieve: ${n} puntos cada ${cfg.dib_paso_relieve} mm, unos ${Math.max(1, Math.round(seg / 60))} min.${relieveFueraDeHoja() ? ' ATENCIÓN: hay puntos fuera de la hoja; pulsa «Ajustar a la hoja».' : ''}`;
  } catch (e) { return ' ' + e.message; }
}
function cabeEnUtil() {
  if (!dibBase.length) return true;
  const [x1, y1, x2, y2] = bbox(dibBase);
  return x2 - x1 <= cfg.hoja_ancho - 2 * cfg.dib_margen_x + 1e-6 && y2 - y1 <= cfg.hoja_alto - 2 * cfg.dib_margen_y + 1e-6;
}
/** Coloca el dibujo dentro del área útil de la hoja (luego se puede arrastrar). */
function ubicarRelieve(escalar) {
  if (!dibBase.length) return estado('txt-dibujo', 'Primero procesa una imagen, crea una figura o abre un G-code de trazos.', 'error');
  const uw = cfg.hoja_ancho - 2 * cfg.dib_margen_x, uh = cfg.hoja_alto - 2 * cfg.dib_margen_y;
  if (uw <= 1 || uh <= 1) return error(new Error('Los márgenes del relieve no dejan espacio en la hoja.'), 'Relieve');
  let w = parseFloat($('#dib-w').value), h = parseFloat($('#dib-h').value);
  if (escalar || w > uw || h > uh) { const k = Math.min(uw / w, uh / h); w *= k; h *= k; }
  escribirEditor(cfg.dib_margen_x + (uw - w) / 2, cfg.dib_margen_y + (uh - h) / 2, w, h); dibAplicadoWH = [w, h];
  if (aplicarEditor()) anunciar(escalar ? 'Dibujo ajustado a la hoja.' : 'Dibujo centrado en la hoja.');
}
function mostrarModoDibujo() {
  const rel = cfg.dib_herramienta === 'relieve';
  for (const el of $$('[data-relieve]')) el.hidden = !rel;
  $('#btn-iniciar-dibujo').textContent = rel ? 'Imprimir relieve' : 'Iniciar dibujo con plumón';
}
function crearFiguraUI(figura, lado, { imprimir = false } = {}) {
  const tr = crearFigura(figura, lado, cfg.hoja_ancho, cfg.hoja_alto);
  validarTrazos(tr, cfg.ancho, cfg.alto, cfg.micropasos_x, cfg.micropasos_y);
  if (cfg.dib_herramienta !== 'relieve') { cfg = { ...cfg, dib_herramienta: 'relieve' }; guardar(cfg); mostrarConfig(); mostrarModoDibujo(); }
  dibBase = tr; dibOriginalBase = []; dibVista = 'resultado';
  $('#txt-archivo-dibujo').textContent = `${figura[0].toUpperCase() + figura.slice(1)} de ${lado} mm (sin imagen)`;
  inicializarEditor();
  if (!cabeEnUtil()) ubicarRelieve(true);
  redibujarDibujo();
  const msg = `${figura[0].toUpperCase() + figura.slice(1)} de ${lado} mm creada en el centro de la hoja: ${relieveFisico().length} puntos de relieve.`;
  estado('txt-dibujo', msg, 'exito');
  if (imprimir) armar('relieve');
  return msg;
}

function animarDibujoLocal() {
  detenerAnimaciones();
  if (!dibTrazos.length) return avisar('Animación', 'No hay un dibujo listo.');
  dibVista = 'resultado';
  const pts = dibTrazos.flat();
  const pasoPorCuadro = Math.max(1, Math.ceil(pts.length / 900));
  let i = 0;
  anunciar('Animación del dibujo sin FPGA.');
  const cuadro = () => {
    if (i >= pts.length) { animDibujo = null; redibujarDibujo(); estado('txt-dibujo', 'Simulación de dibujo completada sin FPGA.'); return anunciar('Animación terminada.'); }
    redibujarDibujo({ x: pts[i][0], y: pts[i][1], abajo: true });
    i += pasoPorCuadro;
    animDibujo = requestAnimationFrame(cuadro);
  };
  cuadro();
}

async function probarServo(clave) {
  try {
    if (maquina.impresionBraille || maquina.dibujoActivo) throw new Error('Trabajo en curso');
    if (maquina.herramienta !== 'dibujo') {
      if (!(await confirmar('Instalar plumón', '¿Está instalado el plumón, el punzón desconectado y libre el recorrido?'))) return;
      maquina.confirmarHerramienta('dibujo');
    }
    maquina.probarServo(cfg[clave]);
    anunciar(`Servo a ${cfg[clave]} grados.`);
  } catch (e) { error(e, 'Servo del plumón'); }
}

async function confirmarHerramientaDibujo() {
  try {
    if (!(await confirmar('Herramienta de dibujo', '¿Instalaste el plumón, retiraste o desconectaste el punzón y comprobaste el recorrido?\nLos ángulos guardados se usarán sin repetir pruebas de contacto.'))) return;
    maquina.confirmarHerramienta('dibujo');
    anunciar('Herramienta de dibujo confirmada.');
  } catch (e) { error(e, 'Herramienta'); }
}

async function iniciarDibujo() {
  try {
    if (procesando) throw new Error('Espera a que termine el procesamiento de la imagen.');
    if (!dibTrazos.length) throw new Error('No hay un dibujo listo: procesa una imagen, crea una figura o abre un G-code.');
    detenerAnimaciones();
    if (cfg.dib_herramienta === 'relieve') {
      const motivo = maquina.motivoNoImprimir();
      if (motivo) throw new Error(motivo);
      if (relieveFueraDeHoja()) throw new Error('Hay puntos fuera de la hoja. Pulsa «Ajustar a la hoja» y verifica la vista previa.');
      if (!(await confirmarPulsoLargo())) throw new Error('Pulso largo cancelado.');
      if (!(await confirmarDireccionY())) return;
      maquina.iniciarRelieve(relieveFisico());
    } else maquina.iniciarDibujo(dibTrazos);
  } catch (e) { estado('txt-dibujo', e.message, 'error'); error(e, 'Dibujo'); }
}

// Arrastre y teclado sobre el lienzo de dibujo
const cvDib = $('#cv-dibujo');
cvDib.addEventListener('pointerdown', (e) => {
  if (!dibTrazos.length || dibVista === 'original' || maquina.dibujoActivo || maquina.pending || maquina.impresionBraille || !Tdib?.caja) return;
  const r = cvDib.getBoundingClientRect(), sx = e.clientX - r.left, sy = e.clientY - r.top;
  const [x, y, w, h] = ['#dib-x', '#dib-y', '#dib-w', '#dib-h'].map((s) => parseFloat($(s).value));
  const [px, py] = Tdib.mm(sx, sy);
  let tipo = null;
  if (Math.abs(sx - Tdib.asa[0]) <= 14 && Math.abs(sy - Tdib.asa[1]) <= 14) tipo = 'escalar';
  else if (px >= x && px <= x + w && py >= y && py <= y + h) tipo = 'mover';
  if (!tipo) return;
  arrastre = { tipo, sx, sy, x, y, w, h };
  cvDib.setPointerCapture(e.pointerId);
});
cvDib.addEventListener('pointermove', (e) => {
  if (!arrastre) return;
  const r = cvDib.getBoundingClientRect(), s = Tdib.s;
  const dx = -((e.clientX - r.left) - arrastre.sx) / s, dy = ((e.clientY - r.top) - arrastre.sy) / s;
  let { x, y, w, h } = arrastre;
  if (arrastre.tipo === 'mover') { x += dx; y += dy; }
  else { w = Math.max(0.1, w + dx); h = $('#dib-proporcion').checked ? (arrastre.h * w) / arrastre.w : Math.max(0.1, h + dy); }
  const maxX = Math.min(cfg.ancho, LIMITE_FPGA / cfg.micropasos_x), maxY = Math.min(cfg.alto, LIMITE_FPGA / cfg.micropasos_y);
  if (x < 0 || y < 0 || x + w > maxX || y + h > maxY) return;
  escribirEditor(x, y, w, h); dibAplicadoWH = [w, h];
  aplicarEditor({ mostrarError: false, metricas: false });
});
cvDib.addEventListener('pointerup', () => { if (arrastre) { arrastre = null; aplicarEditor(); } });
cvDib.addEventListener('keydown', (e) => {
  if (!dibTrazos.length) return;
  const paso = e.shiftKey ? 5 : 1;
  let [x, y, w, h] = ['#dib-x', '#dib-y', '#dib-w', '#dib-h'].map((s) => parseFloat($(s).value));
  const mov = { ArrowLeft: [paso, 0], ArrowRight: [-paso, 0], ArrowUp: [0, -paso], ArrowDown: [0, paso] }[e.key];
  if (mov) { x += mov[0]; y += mov[1]; }
  else if (e.key === '+' || e.key === '=') { w *= 1.05; h *= 1.05; }
  else if (e.key === '-') { w /= 1.05; h /= 1.05; }
  else return;
  e.preventDefault();
  escribirEditor(x, y, w, h); dibAplicadoWH = [w, h];
  if (aplicarEditor({ mostrarError: false })) anunciar(`Dibujo en X ${x.toFixed(0)}, Y ${y.toFixed(0)}, tamaño ${w.toFixed(0)} por ${h.toFixed(0)} milímetros.`);
  else anunciar('No cabe en el área de trabajo.', { urgente: true });
});

// ======================= Calibración =======================
function simularPunzon() {
  if (maquina.impresionBraille || maquina.dibujoActivo) return estado('txt-punzon', 'Simulación bloqueada: hay una impresión activa.', 'error');
  const ms = cfg.duracion_punzon, espera = cfg.recuperacion_punzon;
  const fijar = (t, nivel) => { estado('txt-punzon', t, nivel); anunciar(t); };
  fijar(`SIMULACIÓN: punzón extendido durante ${ms} ms (sin corriente ni FPGA).`);
  setTimeout(() => fijar(`SIMULACIÓN: pulso terminado, recuperación de ${espera} ms.`), ms);
  setTimeout(() => fijar('SIMULACIÓN: retracción teórica terminada; siguiente punto habilitado. No comprueba el mecanismo real.', 'exito'), ms + espera);
}

async function punzonReal() {
  try {
    if (!(await confirmarPulsoLargo())) throw new Error('Pulso largo cancelado.');
    const ms = maquina.probarPunzon();
    estado('txt-punzon', `Enviado comando 0x09: ${ms} ms. Esperando la confirmación de la FPGA.`);
  } catch (e) { estado('txt-punzon', 'Prueba de punzón no realizada: ' + e.message, 'error'); error(e, 'Prueba del punzón'); }
}

async function asistenteCalibracion() {
  const r = await dialogo({
    titulo: 'Calibración de micropasos/mm',
    texto: '1) Mueve con la cruceta una distancia conocida. 2) Mide el avance REAL con una regla. 3) Escribe los micropasos enviados y los mm medidos. El cálculo no mueve el motor.',
    campos: [{ id: 'eje', etiqueta: 'Eje (X o Y)', valor: 'X' }, { id: 'pasos', etiqueta: 'Micropasos STEP enviados', valor: '800', tipo: 'number' }, { id: 'mm', etiqueta: 'Distancia real medida (mm)', valor: '20', tipo: 'number', paso: '0.01' }],
    botones: [{ texto: 'Cancelar', valor: false }, { texto: 'Calcular (sin mover hardware)', valor: true, clase: 'primario' }],
  });
  if (!r?.valor) return;
  try {
    const p = parseInt(r.campos.pasos, 10), d = parseFloat(r.campos.mm.replace(',', '.'));
    if (!(p > 0 && d > 0)) throw new Error('Los datos deben ser positivos.');
    const k = r.campos.eje.trim().toUpperCase() === 'Y' ? 'micropasos_y' : 'micropasos_x';
    const el = $(`#cfg-${k}`); el.value = (p / d).toFixed(6); alCambiarConfig(el);
    avisar('Calibración', `Valor calculado: ${(p / d).toFixed(4)} micropasos/mm para ${k.endsWith('x') ? 'X' : 'Y'}. Se guardó la configuración.`);
  } catch (e) { error(e, 'Datos'); }
}

// Calibración de 3 puntos (tarjeta en línea, permite usar la cruceta mientras tanto)
const tres = { origen: false, x: null, y: null };
function tresEstado(t, nivel) { estado('txt-tres', t, nivel); anunciar(t); }
function tresRegistrarOrigen() {
  if (!maquina.conectado || maquina.pending || maquina.jobRunning) return tresEstado('Conecta y espera el fin del movimiento.', 'error');
  if (!maquina.positionKnown || maquina.posX || maquina.posY) return tresEstado('Sitúa la herramienta en el origen seguro, pulsa «Fijar origen» en Control y vuelve aquí.', 'error');
  Object.assign(tres, { origen: true, x: null, y: null });
  tresEstado('Origen registrado. Mueve SOLO X+ hasta el extremo seguro y pulsa «Marcar extremo X+».');
}
function tresMarcarX() {
  const m = maquina;
  if (!tres.origen || !m.positionKnown || m.pending || m.posX <= 0 || m.posY !== 0) return tresEstado('Debes estar referenciado, con X mayor que 0 e Y igual a 0, sin movimiento pendiente.', 'error');
  tres.x = m.posX; tresEstado(`X+ (hacia la izquierda) registrado: ${m.posX} micropasos. Regresa a (0,0) y recorre SOLO Y+.`);
}
function tresMarcarY() {
  const m = maquina;
  if (!tres.origen || tres.x === null || !m.positionKnown || m.pending || m.posY <= 0 || m.posX !== 0) return tresEstado('Debes estar referenciado, con Y mayor que 0 y X igual a 0, sin movimiento pendiente.', 'error');
  tres.y = m.posY; tresEstado(`Y+ registrado: ${m.posY} micropasos. Escribe ambas distancias reales y calcula.`);
}
async function tresCalcular() {
  try {
    const m = maquina;
    if (tres.x === null || tres.y === null) throw new Error('Registra los dos extremos antes de calcular.');
    if (!m.positionKnown || m.pending || m.posX || m.posY) throw new Error('Regresa a (0,0) y espera a que termine antes de guardar.');
    const mx = parseFloat($('#tres-dx').value), my = parseFloat($('#tres-dy').value), margen = parseFloat($('#tres-reserva').value);
    if (![mx, my, margen].every(Number.isFinite) || Math.min(mx, my) <= 0 || margen < 0 || margen >= Math.min(mx, my)) throw new Error('Distancias y reserva inválidas.');
    const kx = tres.x / mx, ky = tres.y / my, ux = mx - margen, uy = my - margen;
    if (Math.max(ux * kx, uy * ky) > LIMITE_FPGA) throw new Error('El área calculada supera los 20 000 micropasos del VHDL.');
    const resumen = `X: ${tres.x} / ${mx.toFixed(3)} = ${kx.toFixed(6)} micropasos/mm\nY: ${tres.y} / ${my.toFixed(3)} = ${ky.toFixed(6)} micropasos/mm\nÁrea útil desde el origen: ${ux.toFixed(2)} × ${uy.toFixed(2)} mm\n¿Aplicar y guardar? El origen quedará NO REFERENCIADO.`;
    if (!(await confirmar('Calibración calculada', resumen))) return;
    const nuevo = { ...cfg, micropasos_x: +kx.toFixed(6), micropasos_y: +ky.toFixed(6), ancho: +ux.toFixed(3), alto: +uy.toFixed(3) };
    validar(nuevo); cfg = nuevo; guardar(cfg); mostrarConfig();
    maquina.positionKnown = false; tres.x = tres.y = null; tres.origen = false;
    maquina.log('Calibración de 3 puntos guardada: vuelve físicamente al origen y fija cero.');
    tresEstado('Calibración guardada. Vuelve físicamente al origen y fija el cero.', 'exito');
    refrescar(); redibujarDibujo(); redibujarSim();
  } catch (e) { error(e, 'Calibración'); }
}

// Hoja de papel: formato y orientación
function aplicarFormato() {
  const f = FORMATOS_PAPEL[$('#sel-formato').value];
  if (!f) return;
  let [w, h] = f;
  if ($('#sel-orientacion').value === 'Horizontal') [w, h] = [h, w];
  const nuevo = { ...cfg, hoja_ancho: w, hoja_alto: h };
  try {
    validar(nuevo); cfg = nuevo; guardar(cfg); mostrarConfig(); relieveCache = null;
    if (plan && !planDeGcode) prepararBraille({ silencioso: true });
    redibujarDibujo(); redibujarSim();
    const t = `Hoja ${$('#sel-formato').value} ${$('#sel-orientacion').value.toLowerCase()}: ${w} × ${h} mm.`;
    estado('txt-config', t, 'exito'); anunciar(t);
  } catch (e) { $('#sel-formato').value = ''; error(e, 'Hoja de papel'); }
}

// ======================= Simulación =======================
let simTipo = 'braille', animSim = null, simPedido = false;
function simPuntos() {
  if (simTipo === 'braille') return (plan?.puntos || []).map((p) => [p.x, p.y]);
  if (simTipo === 'dibujo') return cfg.dib_herramienta === 'relieve' ? relieveFisico() : dibTrazos.flat();
  return puntosDeMovimientos(simGcodeMovs, cfg.micropasos_x, cfg.micropasos_y);
}
function redibujarSim(indice = -1) {
  if (seccion !== 'simulacion') return;
  const cv = $('#cv-sim');
  let T;
  if (simTipo === 'braille') {
    T = vistaBraille(cv, cfg.ancho, cfg.alto, plan, indice, papel());
    estado('txt-sim', `Braille: ${plan?.puntos.length || 0} puntos sobre la hoja. Confirma el espejo si punzonas por el reverso.`);
  } else if (simTipo === 'dibujo') {
    T = vistaDibujo(cv, cfg.ancho, cfg.alto, dibTrazos, { marco: false, papel: papel(), relieve: cfg.dib_herramienta === 'relieve' ? relieveFisico() : null });
    estado('txt-sim', `Dibujo: ${dibTrazos.length} trazos.`);
  } else {
    T = hoja(cv, cfg.ancho, cfg.alto);
    const pts = simPuntos();
    if (pts.length > 1) { T.g.strokeStyle = T.c.trazo; T.g.lineWidth = 2; T.g.beginPath(); T.g.moveTo(...T.px(...pts[0])); for (const p of pts.slice(1)) T.g.lineTo(...T.px(...p)); T.g.stroke(); }
    estado('txt-sim', `G-code: ${simGcodeMovs.length} segmentos; recorrido ilustrativo en milímetros.`);
  }
  const pts = simPuntos();
  if (indice >= 0 && pts[indice]) dibujarCabezal(T, { x: pts[indice][0], y: pts[indice][1], abajo: true });
  if (cabezalSim && maquina.conectado) dibujarCabezal(T, cabezalSim);
}
function pedirSim() {
  if (simPedido) return;
  simPedido = true;
  requestAnimationFrame(() => { simPedido = false; if (!animSim) redibujarSim(); if (maquina.dibujoActivo && seccion === 'dibujo') redibujarDibujo(cabezalSim); });
}
function animarSim() {
  detenerAnimaciones();
  const pts = simPuntos();
  if (!pts.length) return estado('txt-sim', 'No hay puntos o trayectoria cargados para simular.', 'error');
  let i = 0;
  const salto = Math.max(1, Math.ceil(pts.length / 1500));
  anunciar('Simulación del recorrido sin mover la FPGA.');
  animSim = setInterval(() => {
    if (i >= pts.length) { clearInterval(animSim); animSim = null; redibujarSim(); estado('txt-sim', 'Simulación completada. La FPGA no se movió.'); return anunciar('Simulación completada.'); }
    redibujarSim(i); i += salto;
  }, simTipo === 'braille' ? 65 : 20);
}

function detenerAnimaciones() {
  if (animBraille) { clearInterval(animBraille); animBraille = null; dibujarBraille(); }
  if (animDibujo) { cancelAnimationFrame(animDibujo); animDibujo = null; redibujarDibujo(); }
  if (animSim) { clearInterval(animSim); animSim = null; redibujarSim(); }
}

// ======================= Miku · asistente IA (V39–V48) =======================
const chat = $('#chat');
function bajarChat() { chat.scrollTop = chat.scrollHeight; }
function mikuMensaje(quien, texto) {
  const d = document.createElement('div');
  d.className = 'msg ' + quien;
  if (quien !== 'sis') { const q = document.createElement('span'); q.className = 'quien'; q.textContent = quien === 'tu' ? 'Tú' : 'Miku ♪'; d.append(q); }
  d.append(document.createTextNode(texto));
  chat.append(d);
  while (chat.childNodes.length > 200) chat.firstChild.remove();
  bajarChat();
  if (quien !== 'sis') { mikuHist.push({ role: quien === 'tu' ? 'usuario' : 'miku', text: texto }); if (mikuHist.length > 20) mikuHist.shift(); }
}
const mikuSistema = (t) => mikuMensaje('sis', t);
const mikuEstado = (t, nivel) => estado('txt-miku', t, nivel);
function mikuDice(texto) {
  mikuMensaje('miku', texto);
  if (seccion === 'miku') anunciar(texto);
  mikuHablar(texto);
}
function vozMiku() {
  const voces = typeof speechSynthesis !== 'undefined' ? speechSynthesis.getVoices() : [];
  const elegida = voces.find((v) => v.name === prefs.mikuVoz);
  return elegida || voces.find((v) => /es[-_]MX/i.test(v.lang)) || voces.find((v) => /^es/i.test(v.lang)) || null;
}
function mikuHablar(texto) {
  if (!$('#miku-voz').checked || typeof speechSynthesis === 'undefined') return;
  const limpio = texto.replace(/[♪✓★☆•]/g, ' ').replace(/\s+/g, ' ').trim();
  if (!limpio) return;
  const u = new SpeechSynthesisUtterance(limpio);
  const v = vozMiku(); if (v) { u.voice = v; u.lang = v.lang; } else u.lang = 'es-MX';
  u.pitch = parseFloat($('#miku-tono').value) || 1.5; u.rate = 1.05;
  speechSynthesis.cancel(); speechSynthesis.speak(u);
}
function llenarVocesMiku() {
  const sel = $('#miku-sel-voz'); if (!sel) return;
  const voces = (typeof speechSynthesis !== 'undefined' ? speechSynthesis.getVoices() : []).filter((v) => /^es/i.test(v.lang));
  sel.innerHTML = '<option value="">Automática (español de México)</option>' + voces.map((v) => `<option value="${v.name}">${v.name} (${v.lang})</option>`).join('');
  sel.value = prefs.mikuVoz || '';
}
function actualizarChips() {
  const clave = !!$('#gemini-clave')?.value.trim();
  const g = $('#chip-gemini'), v = $('#chip-voz'), a = $('#chip-auto');
  if (!g) return;
  const usar = $('#miku-usar-gemini').checked;
  g.textContent = usar ? (clave ? `✦ Gemini: ${$('#gemini-modelo').value}` : 'Gemini sin clave') : 'Reglas locales';
  g.className = usar && clave ? '' : 'apagado';
  v.textContent = $('#miku-voz').checked ? '♪ Voz' : 'Sin voz'; v.className = $('#miku-voz').checked ? 'verde' : 'apagado';
  a.textContent = $('#miku-auto').checked ? '⚡ Automático' : 'Pide autorización'; a.className = $('#miku-auto').checked ? 'naranja' : 'apagado';
}

let pensandoId = null;
function pensando(si) {
  clearInterval(pensandoId); pensandoId = null;
  if (si) { let n = 0; pensandoId = setInterval(() => mikuEstado('Miku está pensando' + '.'.repeat(1 + (n++ % 3))), 350); mikuEstado('Miku está pensando…'); }
  else mikuEstado('Miku está lista.');
}

async function mikuEnviar(texto) {
  texto = String(texto || '').trim();
  if (!texto) return;
  if (mikuOcupada) return anunciar('Miku todavía está con el mensaje anterior.');
  mikuMensaje('tu', texto);
  mikuOcupada = true; refrescar();
  const turno = ++mikuTurno;
  const clave = $('#gemini-clave').value.trim();
  let acciones = [], reply = '', avisos = [];
  try {
    if ($('#miku-usar-gemini').checked && clave) {
      pensando(true);
      const actual = Object.fromEntries(['hoja_ancho', 'hoja_alto', 'margen_x', 'margen_y', 'dib_margen_x', 'dib_margen_y', 'separacion_puntos', 'avance_celda', 'avance_linea', 'dib_paso_relieve', 'jog_mm', 'velocidad_jog', 'velocidad_braille', 'dib_velocidad'].map((k) => [k, cfg[k]]));
      try {
        const r = await geminiPlan(texto, clave, $('#gemini-modelo').value, actual, mikuHist.slice(0, -1).slice(-6), { timeoutMs: 24000 });
        if (turno !== mikuTurno) return;
        reply = r.reply;
        [acciones, avisos] = validarTolerante(r.actions);
        acciones = corregirMovimiento(texto, acciones);
      } catch (e) {
        if (turno !== mikuTurno) return;
        mikuSistema(`Gemini falló: ${e.message.slice(0, 200)}. Usé las reglas locales.`);
        ({ acciones, reply } = planLocal(texto, true));
      }
    } else ({ acciones, reply } = planLocal(texto, false));
    for (const av of avisos) mikuSistema('Ignoré una acción de Gemini (' + av.slice(0, 150) + ')');
  } catch (e) { mikuSistema('No pude preparar la orden: ' + e.message); acciones = []; reply = reply || ''; }
  finally { pensando(false); mikuOcupada = false; refrescar(); }
  if (!acciones.length) return mikuDice(reply || respuestaLocal(texto));
  mikuPendientes = acciones;
  if ($('#miku-auto').checked) {
    if (!reply && acciones.some((a) => a.type === 'braille')) reply = '¡Listo! Ya puse el texto en la sección Braille con su vista previa.';
    if (reply) mikuDice(reply);
    return aplicarMiku(!!reply);
  }
  $('#miku-acciones').textContent = acciones.map((a) => '• ' + describirAccion(a)).join('\n');
  $('#miku-aplicar').disabled = false;
  mikuDice((reply ? reply + ' ' : '') + `Te propongo ${acciones.length} acción(es). Revísalas y pulsa Aplicar.`);
}

function planLocal(texto, trasFallo) {
  let acciones = [];
  const lp = localPlan(texto);
  // Sin Gemini no se puede «investigar»: sin comillas no se copia la frase completa al editor.
  if (trasFallo && !/["“”«»]/.test(texto) && lp.some((a) => a.type === 'braille')) {
    acciones = lp.filter((a) => a.type !== 'braille');
    if (!acciones.length) return { acciones: [], reply: 'Ahorita no me responde Gemini. Si quieres un texto exacto, dímelo entre comillas, por ejemplo: escribe en Braille "Puebla".' };
  } else acciones = lp;
  try { return { acciones: acciones.length ? validarTolerante(acciones)[0] : [], reply: '' }; }
  catch (e) { return { acciones: [], reply: e.message }; }
}

/** Espera a que la FPGA conteste la orden en curso (máx. `ms`). */
function esperarLibre(ms = 15000) {
  return new Promise((ok, mal) => {
    const t0 = performance.now();
    const mirar = () => {
      if (!maquina.pending && !maquina.jobRunning) return ok();
      if (performance.now() - t0 > ms) return mal(new Error('La FPGA no terminó a tiempo.'));
      setTimeout(mirar, 60);
    };
    mirar();
  });
}

function armar(modo) {
  armado = modo;
  refrescar();
}

async function aplicarMiku(silencioso = false) {
  const acciones = mikuPendientes; mikuPendientes = [];
  $('#miku-aplicar').disabled = true; $('#miku-acciones').textContent = 'Sin acciones pendientes.';
  const hecho = [];
  let armar_ = null;
  try {
    for (const a of acciones) {
      if (a.type === 'set_config') {
        const nuevo = { ...cfg, [a.key]: a.value }; validar(nuevo); cfg = nuevo; guardar(cfg); mostrarConfig(); relieveCache = null;
        if (plan && !planDeGcode) prepararBraille({ silencioso: true });
        hecho.push(describirAccion(a));
      } else if (a.type === 'braille') {
        $('#editor').value = a.text; planDeGcode = false;
        if (!prepararBraille({ silencioso: true })) throw new Error($('#txt-braille').textContent);
        hecho.push('Vista previa Braille preparada');
        if (a.print) armar_ = 'braille';
      } else if (a.type === 'preview_braille') {
        if (!prepararBraille({ silencioso: true })) throw new Error($('#txt-braille').textContent);
        hecho.push('Vista previa Braille actualizada');
      } else if (a.type === 'star' || a.type === 'shape') {
        hecho.push(crearFiguraUI(a.type === 'star' ? 'estrella' : a.figura, a.size_mm));
        if (a.print) armar_ = 'relieve';
      } else if (a.type === 'preview_relief') {
        if (!dibTrazos.length) throw new Error('No hay dibujo en relieve. Pídeme una figura o carga una imagen en Dibujo.');
        relieveCache = null; redibujarDibujo(); hecho.push(`Vista previa del relieve: ${relieveFisico().length} puntos`);
      } else if (a.type === 'jog') {
        await esperarLibre();
        const [px, py] = maquina.moverMm(a.dx, a.dy);
        hecho.push(`Moviendo X ${a.dx} mm y Y ${a.dy} mm a la vez (${px}, ${py} micropasos)`);
      } else if (a.type === 'go_home') {
        await esperarLibre();
        if (!$('#miku-auto').checked && !(await confirmar('Regresar al origen', 'Mover X e Y a la vez hacia (0,0). ¿El camino está libre?'))) continue;
        if (maquina.volverOrigen() !== false) hecho.push('Regresando al origen (0,0) en diagonal');
        else hecho.push('Ya estaba en el origen');
      } else if (a.type === 'set_origin') {
        await esperarLibre();
        if ($('#miku-auto').checked) { sinRefConfirmado.valor = false; if (!maquina.fijarOrigen()) throw new Error('No se pudo fijar el origen: conecta la FPGA.'); }
        else await origen();
        hecho.push('Orden de fijar origen enviada (se confirma cuando responde la FPGA)');
      } else if (a.type === 'confirm_tool') {
        if ($('#miku-auto').checked) maquina.confirmarHerramienta('braille'); else await confirmarHerramientaBraille();
        hecho.push(maquina.herramienta === 'braille' ? 'Herramienta Braille confirmada (no se disparó el solenoide)' : 'No se confirmó la herramienta');
      } else if (a.type === 'punch_test') {
        hecho.push(await pruebaPunzonMiku(a.times));
      } else if (a.type === 'print_braille') {
        if (!planDeGcode && !prepararBraille({ silencioso: true })) throw new Error('No hay texto en la sección Braille.');
        armar_ = 'braille';
      } else if (a.type === 'print_relief') {
        if (!dibTrazos.length) throw new Error('No hay dibujo cargado en la sección de relieve.');
        armar_ = 'relieve';
      }
    }
  } catch (e) { mikuSistema('No pude terminar: ' + e.message); anunciar(e.message, { urgente: true }); }
  for (const h of hecho) mikuSistema('✓ ' + h);
  if (armar_) {
    armar(armar_);
    mikuDice('¡Listo! Ya está preparado. Cuando quieras, presiona el botón de imprimir ♪');
  } else if (!silencioso && hecho.length) mikuDice('¡Hecho! ' + hecho[0] + '.');
  refrescar();
}

async function pruebaPunzonMiku(veces) {
  if (!maquina.conectado) { for (let i = 0; i < veces; i++) setTimeout(simularPunzon, i * 2500); return `Sin FPGA conectada: simulé ${veces} disparo(s) del punzón.`; }
  if (maquina.herramienta !== 'braille') return 'Prueba no realizada: confirma primero la herramienta.';
  if (!(await confirmar('Prueba del punzón', `Miku va a DISPARAR el punzón ${veces} vez/veces.\n\nRetira la mano y verifica papel y retracción. ¿Continuar?`))) return 'Prueba del punzón cancelada.';
  for (let i = 0; i < veces; i++) {
    await esperarLibre();
    maquina.probarPunzon();
    await esperarLibre();
    if (i + 1 < veces) await new Promise((ok) => setTimeout(ok, Math.max(800, cfg.recuperacion_punzon + 300)));
  }
  return `Prueba del punzón: ${veces} disparo(s), uno por uno, con espera de retracción.`;
}

/** B3 o «Imprimir (B3)»: imprime lo que dejó listo Miku. */
async function imprimirArmado() {
  const modo = armado;
  if (!modo) {
    if (maquina.esperandoHoja) return imprimirBraille();
    return anunciar('Todavía no hay nada listo. Pídeselo a Miku.');
  }
  armado = null; refrescar();
  if (modo === 'braille') await imprimirBraille();
  else {
    if (cfg.dib_herramienta !== 'relieve') { cfg = { ...cfg, dib_herramienta: 'relieve' }; guardar(cfg); mostrarConfig(); mostrarModoDibujo(); relieveCache = null; }
    await iniciarDibujo();
  }
  if (!maquina.impresionBraille) { armado = modo; refrescar(); }
}

// ======================= preferencias de accesibilidad =======================
function aplicarPrefs() {
  const raiz = document.documentElement;
  raiz.dataset.contraste = prefs.contraste ? 'alto' : '';
  raiz.dataset.texto = prefs.texto || '';
  locutor.activo = !!prefs.voz; locutor.velocidad = prefs.velocidadVoz || 1.1; locutor.vozNombre = prefs.vozNombre || null;
  avisos.activo = prefs.teto !== false;
  $('#tg-voz').setAttribute('aria-pressed', String(!!prefs.voz));
  $('#tg-teto').setAttribute('aria-pressed', String(prefs.teto !== false));
  $('#tg-contraste').setAttribute('aria-pressed', String(!!prefs.contraste));
  $('#tg-texto').setAttribute('aria-pressed', String(!!prefs.texto));
  $('#tg-texto').textContent = prefs.texto === 'enorme' ? 'Texto enorme' : 'Texto grande';
  $('#tg-nieve').setAttribute('aria-pressed', String(!!prefs.nieve));
  for (const n of nieves) { n.activa = !!prefs.nieve; if (!prefs.nieve) n.detener(); else n.iniciar(); }
  requestAnimationFrame(() => { dibujarBraille(); redibujarDibujo(); redibujarSim(); });
}
function llenarVoces() {
  const sel = $('#sel-voz'), voces = locutor.voces();
  sel.innerHTML = voces.length ? voces.map((v) => `<option value="${v.name}">${v.name} (${v.lang})</option>`).join('') : '<option value="">Voz predeterminada del sistema</option>';
  if (prefs.vozNombre) sel.value = prefs.vozNombre;
}

// ======================= enlaces de la interfaz =======================
const clic = (id, fn) => $(id).addEventListener('click', fn);
const archivo = (id, fn) => $(id).addEventListener('change', (e) => { const f = e.target.files[0]; e.target.value = ''; if (f) fn(f); });

const nieves = [];
function iniciar() {
  poblarSelects(); mostrarConfig();
  if (!webSerialDisponible()) { $('#sin-webserial').classList.remove('oculto'); $('#sel-enlace').value = 'sim'; }
  if (!reconocimientoDisponible()) $('#sel-motor-voz').value = 'gemini';
  if (prefs.nieve === undefined) prefs.nieve = !matchMedia('(prefers-reduced-motion: reduce)').matches;
  const clave = localStorage.getItem('plotter_braille_gemini');
  if (clave) { $('#gemini-clave').value = clave; $('#gemini-recordar').checked = true; }
  if (prefs.motorVoz) $('#sel-motor-voz').value = prefs.motorVoz;
  if (prefs.modelo) $('#gemini-modelo').value = prefs.modelo;
  mostrarCamposGemini();

  nieves.push(new Nieve($('#nieve-barra'), 26, ['#ffffff', '#e3f4fe', '#c6e8fa', '#a6d8f4']));
  nieves.push(new Nieve($('#nieve-menu'), 16, ['#d7ecfb', '#a9d5f2', '#86bfe6']));
  aplicarPrefs(); llenarVoces(); llenarVocesMiku();
  if (typeof speechSynthesis !== 'undefined') speechSynthesis.onvoiceschanged = () => { llenarVoces(); llenarVocesMiku(); };
  $('#sel-figura').innerHTML = NOMBRES_FIGURAS.map((f) => `<option value="${f}">${f[0].toUpperCase() + f.slice(1)}</option>`).join('');
  $('#sel-formato').innerHTML = '<option value="">Personalizada</option>' + Object.keys(FORMATOS_PAPEL).map((f) => `<option>${f}</option>`).join('');
  mostrarModoDibujo();

  for (const el of $$('[data-cfg]')) el.addEventListener('change', () => alCambiarConfig(el));
  for (const a of $$('.menu a')) a.addEventListener('click', (e) => { e.preventDefault(); irA(a.dataset.sec); });
  window.addEventListener('hashchange', () => irA(location.hash.slice(1), { enfocar: false }));

  // Barra superior
  clic('#btn-stop-global', stopGlobal);
  clic('#tg-voz', () => { prefs.voz = !prefs.voz; guardarPrefs(); aplicarPrefs(); locutor.decir(prefs.voz ? 'Guía por voz activada.' : '', { forzar: true }); anunciar(prefs.voz ? 'Guía por voz activada.' : 'Guía por voz desactivada.'); });
  clic('#tg-teto', () => { prefs.teto = prefs.teto === false; guardarPrefs(); aplicarPrefs(); anunciar(prefs.teto ? 'Avisos de Teto activados.' : 'Avisos de Teto desactivados.'); });
  clic('#tg-contraste', () => { prefs.contraste = !prefs.contraste; guardarPrefs(); aplicarPrefs(); anunciar(prefs.contraste ? 'Alto contraste activado.' : 'Alto contraste desactivado.'); });
  clic('#tg-texto', () => { prefs.texto = !prefs.texto ? 'grande' : prefs.texto === 'grande' ? 'enorme' : ''; guardarPrefs(); aplicarPrefs(); anunciar(`Tamaño de texto: ${prefs.texto || 'normal'}.`); });
  clic('#tg-nieve', () => { prefs.nieve = !prefs.nieve; guardarPrefs(); aplicarPrefs(); refrescar(); });
  clic('#btn-resumen', decirEstado);
  clic('#btn-atajos', () => irA('ayuda'));

  // Control
  clic('#btn-conectar', conectar);
  clic('#btn-habilitar', () => maquina.habilitar());
  clic('#btn-deshabilitar', () => { maquina.deshabilitar(); anunciar('Deshabilitar enviado.', { urgente: true }); });
  clic('#btn-stop', stopGlobal);
  clic('#btn-origen', origen);
  clic('#btn-consultar', () => maquina.consultar());
  archivo('#arch-gcode', abrirGcodeControl);
  clic('#btn-iniciar-cola', () => { try { maquina.iniciarCola(colaGcode); } catch (e) { error(e, 'G-code'); } });
  clic('#btn-cancelar-cola', stopGlobal);
  for (const b of $$('[data-boton]')) b.addEventListener('click', () => fpgaSim?.pulsarBoton(Number(b.dataset.boton)));
  clic('#btn-leer-registro', () => { const l = [...registro.childNodes].slice(-5).map((n) => n.textContent.trim()).join('. '); anunciar(l || 'El registro está vacío.', { urgente: true }); });
  clic('#btn-limpiar-registro', () => { registro.textContent = ''; anunciar('Registro limpio.'); });

  // Manual
  for (const b of $$('[data-jog]')) b.addEventListener('click', () => { const [x, y] = b.dataset.jog.split(',').map(Number); jog(x, y); });
  $('#cruceta').addEventListener('keydown', (e) => {
    const d = { ArrowLeft: [1, 0], ArrowRight: [-1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (d) { e.preventDefault(); jog(...d); }
  });
  clic('#btn-volver-origen', volverOrigen);
  clic('#btn-stop-manual', stopGlobal);

  // Braille
  clic('#btn-grabar', () => botonB1());
  clic('#btn-detener-voz', () => botonB2());
  archivo('#arch-audio', (f) => {
    if ($('#sel-motor-voz').value !== 'gemini') return error(new Error('Para transcribir un archivo de audio elige Gemini como reconocimiento de voz y escribe tu clave.'), 'Audio');
    transcribir(f, f.name);
  });
  archivo('#arch-doc', async (f) => {
    estado('txt-voz', 'Extrayendo texto; espera a que aparezca en el editor...'); anunciar('Extrayendo texto del documento.');
    try {
      const { extraerTexto } = await import('./ocr.mjs');
      const { texto, aviso } = await extraerTexto(f, (m) => estado('txt-voz', m));
      recibirTexto(texto, 'Texto importado. Revisa caracteres, acentos y puntuación antes de generar Braille.');
      if (aviso) avisar('Revisión de la extracción', aviso);
    } catch (e) { estado('txt-voz', e.message, 'error'); error(e, 'OCR / PDF'); }
  });
  archivo('#arch-txt', async (f) => recibirTexto(await leerArchivoTexto(f), 'Texto importado. Revisa caracteres, acentos y puntuación antes de generar Braille.'));
  $('#sel-motor-voz').addEventListener('change', () => { prefs.motorVoz = $('#sel-motor-voz').value; guardarPrefs(); mostrarCamposGemini(); });
  $('#gemini-modelo').addEventListener('change', () => { prefs.modelo = $('#gemini-modelo').value; guardarPrefs(); });
  $('#gemini-clave').addEventListener('change', guardarClave);
  $('#gemini-recordar').addEventListener('change', guardarClave);
  clic('#btn-modelos', async () => {
    estado('txt-voz', 'Consultando los modelos disponibles en tu proyecto...');
    try {
      const lista = await modelosGemini($('#gemini-clave').value);
      $('#gemini-modelos').innerHTML = lista.map((n) => `<option value="${n}">`).join('');
      const msg = `${lista.length} modelos disponibles para generateContent. Elige uno que admita audio.`;
      estado('txt-voz', msg, 'exito'); anunciar(msg);
    } catch (e) { estado('txt-voz', e.message, 'error'); error(e, 'Gemini'); }
  });
  clic('#btn-leer-texto', () => { const t = $('#editor').value.trim(); if (!t) return anunciar('El texto está vacío.'); locutor.decir(t, { interrumpir: true, forzar: true }); });
  let tEditor = null;
  $('#editor').addEventListener('input', () => { planDeGcode = false; clearTimeout(tEditor); tEditor = setTimeout(() => { if ($('#editor').value.trim()) prepararBraille({ silencioso: true }); }, 700); });
  $('#perkins').addEventListener('change', () => anunciar($('#perkins').checked ? 'Escritura Perkins activada.' : 'Escritura Perkins desactivada.'));
  clic('#btn-vista-braille', () => prepararBraille());
  clic('#btn-imprimir-braille', imprimirBraille);
  clic('#btn-cancelar-braille', stopGlobal);
  clic('#btn-herr-braille', confirmarHerramientaBraille);
  clic('#btn-exportar-braille', () => {
    if (!planDeGcode && !prepararBraille({ silencioso: true })) return error(new Error($('#txt-braille').textContent), 'Exportar');
    try { descargar('braille.gcode', exportarGcode(plan, cfg.duracion_punzon)); anunciar('G-code Braille exportado. M300 es propio de esta aplicación.'); } catch (e) { error(e, 'Exportar'); }
  });
  archivo('#arch-gcode-braille', abrirGcodeBraille);
  clic('#btn-animar-braille', animarBrailleLocal);
  clic('#btn-detener-anim-braille', detenerAnimaciones);
  const celdas = $('#celdas');
  celdas.addEventListener('focus', () => { if ($$('#celdas [role="option"]').length) moverCelda(0); });
  celdas.addEventListener('keydown', (e) => {
    const n = $$('#celdas [role="option"]').length;
    const acc = { ArrowRight: () => moverCelda(1), ArrowDown: () => moverCelda(1), ArrowLeft: () => moverCelda(-1), ArrowUp: () => moverCelda(-1), Home: () => moverCelda(0, 0), End: () => moverCelda(0, n - 1) }[e.key];
    if (acc) { e.preventDefault(); acc(); }
  });
  celdas.addEventListener('click', (e) => { const op = e.target.closest('[role="option"]'); if (op) moverCelda(0, $$('#celdas [role="option"]').indexOf(op)); });

  // Dibujo
  archivo('#arch-imagen', abrirImagen);
  archivo('#arch-gcode-dibujo', async (f) => { try { await cargarGcodeDibujo(await leerArchivoTexto(f), f.name); } catch (e) { error(e, 'G-code de dibujo'); } });
  clic('#btn-procesar', procesarImagen);
  clic('#btn-exportar-dibujo', () => { if (!dibTrazos.length) return avisar('G-code', 'No hay un dibujo listo.'); descargar('dibujo.gcode', exportarDibujo(dibTrazos)); anunciar('G-code de dibujo exportado.'); });
  clic('#btn-aplicar-dibujo', () => aplicarEditor());
  clic('#btn-restaurar-dibujo', () => { if (!dibBaseBbox) return; const [x, y, x2, y2] = dibBaseBbox; escribirEditor(x, y, x2 - x, y2 - y); dibAplicadoWH = null; aplicarEditor(); });
  for (const b of $$('[data-servo]')) b.addEventListener('click', () => probarServo(b.dataset.servo));
  clic('#btn-herr-dibujo', confirmarHerramientaDibujo);
  clic('#btn-iniciar-dibujo', iniciarDibujo);
  clic('#btn-cancelar-dibujo', stopGlobal);
  clic('#btn-animar-dibujo', animarDibujoLocal);
  clic('#btn-detener-anim-dibujo', detenerAnimaciones);
  const vistaDib = (modo) => {
    if (modo === 'original' && !dibOriginal.length) return avisar('Comparación', 'Procesa una imagen para obtener las rutas originales.');
    detenerAnimaciones(); dibVista = modo; redibujarDibujo();
    $('#btn-ver-original').setAttribute('aria-pressed', String(modo === 'original'));
    $('#btn-ver-resultado').setAttribute('aria-pressed', String(modo !== 'original'));
    estado('txt-dibujo', modo === 'original' ? 'Vista ORIGINAL, solo informativa. La impresión y el G-code usan el resultado optimizado.' : 'Vista RESULTADO: es la trayectoria que usan el G-code y la FPGA.');
  };
  clic('#btn-ver-original', () => vistaDib('original'));
  clic('#btn-ver-resultado', () => vistaDib('resultado'));

  // Calibración
  clic('#btn-punzon-real', punzonReal);
  clic('#btn-punzon-sim', simularPunzon);
  clic('#btn-asistente', asistenteCalibracion);
  clic('#btn-tres-puntos', () => { const d = $('#det-tres'); d.open = true; d.querySelector('summary').focus(); });
  clic('#tres-origen', tresRegistrarOrigen); clic('#tres-x', tresMarcarX); clic('#tres-y', tresMarcarY);
  clic('#tres-volver', volverOrigen); clic('#tres-calcular', tresCalcular);
  clic('#btn-guardar-config', () => {
    try { validar(cfg); guardar(cfg); estado('txt-config', 'Configuración guardada en este navegador. Límite FPGA: 20 000 micropasos por eje.', 'exito'); anunciar('Configuración guardada.'); if (plan && !planDeGcode) prepararBraille({ silencioso: true }); }
    catch (e) { error(e, 'Configuración'); }
  });
  clic('#btn-exportar-config', () => { descargar('configuracion_plotter_braille.json', JSON.stringify(cfg, null, 2), 'application/json'); anunciar('Configuración exportada.'); });
  archivo('#arch-config', async (f) => {
    try {
      const datos = JSON.parse(await leerArchivoTexto(f));
      const nuevo = { ...cfg };
      for (const [k, v] of Object.entries(datos)) if (k in DEFAULTS) nuevo[k] = typeof DEFAULTS[k] === 'number' ? Number(String(v).replace(',', '.')) : typeof DEFAULTS[k] === 'boolean' ? !!v : v;
      for (const k of ['velocidad', 'velocidad_braille', 'velocidad_jog', 'dib_velocidad']) nuevo[k] = Math.round(nuevo[k]);
      validar(nuevo);
      if (nuevo.micropasos_x !== cfg.micropasos_x || nuevo.micropasos_y !== cfg.micropasos_y) maquina.positionKnown = false;
      cfg = nuevo; guardar(cfg); mostrarConfig(); refrescar();
      estado('txt-config', 'Configuración importada.', 'exito'); anunciar('Configuración importada. Si cambiaron los micropasos, vuelve a fijar el origen.');
    } catch (e) { error(e, 'Importar configuración'); }
  });
  clic('#btn-restablecer-config', async () => {
    if (!(await confirmar('Valores predeterminados', '¿Restablecer toda la calibración a los valores de fábrica? La posición quedará no referenciada.'))) return;
    cfg = { ...DEFAULTS }; guardar(cfg); mostrarConfig(); maquina.positionKnown = false; refrescar();
    estado('txt-config', 'Valores predeterminados restablecidos.', 'exito');
  });

  // Hoja de papel y relieve
  $('#sel-formato').addEventListener('change', aplicarFormato);
  $('#sel-orientacion').addEventListener('change', aplicarFormato);
  clic('#btn-ajustar-hoja', () => ubicarRelieve(true));
  clic('#btn-centrar-hoja', () => ubicarRelieve(false));
  clic('#btn-crear-figura', () => { try { const m = crearFiguraUI($('#sel-figura').value, parseFloat($('#fig-lado').value) || 50); anunciar(m); } catch (e) { error(e, 'Figura'); } });
  clic('#btn-hoja-ant', () => verHoja(-1)); clic('#btn-hoja-sig', () => verHoja(1));
  clic('#btn-cancelar-documento', () => { maquina.cancelarDocumento(); hojaVista = 0; if (paginas[0]) plan = paginas[0]; construirCeldas(); dibujarBraille(); anunciar('Documento pendiente cancelado. La próxima impresión empieza en la hoja 1.'); });

  // Miku
  $('#miku-form').addEventListener('submit', (e) => { e.preventDefault(); const t = $('#miku-texto').value; $('#miku-texto').value = ''; mikuEnviar(t); });
  clic('#miku-grabar', () => { if (seccion !== 'miku') irA('miku', { enfocar: false }); botonB1(); });
  clic('#miku-detener', () => botonB2());
  clic('#miku-imprimir', imprimirArmado);
  clic('#miku-aplicar', () => aplicarMiku());
  clic('#miku-cancelar', () => { mikuPendientes = []; armado = null; $('#miku-aplicar').disabled = true; $('#miku-acciones').textContent = 'Sin acciones pendientes.'; refrescar(); anunciar('Acciones de Miku canceladas.'); });
  for (const id of ['#miku-auto', '#miku-usar-gemini', '#miku-voz']) {
    const k = id.slice(1);
    if (prefs[k] !== undefined) $(id).checked = prefs[k];
    $(id).addEventListener('change', () => { prefs[k] = $(id).checked; guardarPrefs(); refrescar(); });
  }
  // La clave y el modelo son los mismos de la sección Braille (como en Python V48).
  const espejo = (a, b, alCambiar) => { $(a).value = $(b).value; $(a).addEventListener('change', () => { $(b).value = $(a).value; alCambiar(); }); };
  espejo('#miku-clave', '#gemini-clave', () => { guardarClave(); refrescar(); });
  espejo('#miku-modelo', '#gemini-modelo', () => { prefs.modelo = $('#gemini-modelo').value; guardarPrefs(); refrescar(); });
  $('#gemini-clave').addEventListener('change', () => { $('#miku-clave').value = $('#gemini-clave').value; refrescar(); });
  $('#gemini-modelo').addEventListener('change', () => { $('#miku-modelo').value = $('#gemini-modelo').value; refrescar(); });
  $('#miku-recordar').checked = $('#gemini-recordar').checked;
  $('#miku-recordar').addEventListener('change', () => { $('#gemini-recordar').checked = $('#miku-recordar').checked; guardarClave(); });
  $('#gemini-recordar').addEventListener('change', () => { $('#miku-recordar').checked = $('#gemini-recordar').checked; });
  $('#miku-sel-voz').addEventListener('change', () => { prefs.mikuVoz = $('#miku-sel-voz').value; guardarPrefs(); });
  if (prefs.mikuTono) $('#miku-tono').value = prefs.mikuTono;
  $('#miku-tono').addEventListener('change', () => { prefs.mikuTono = $('#miku-tono').value; guardarPrefs(); });
  clic('#miku-probar-voz', () => { const v = $('#miku-voz').checked; $('#miku-voz').checked = true; mikuHablar('¡Hola! Soy Miku. ¿Qué imprimimos hoy?'); $('#miku-voz').checked = v; });
  mikuMensaje('miku', '¡Hola! Soy Miku ♪ Dime qué quieres preparar. Cuando quieras imprimir, te avisaré para que pulses el botón.');
  mikuHist.length = 0;

  // Simulación
  const tipoSim = (t) => { simTipo = t; detenerAnimaciones(); for (const [id, v] of [['#sim-braille', 'braille'], ['#sim-dibujo', 'dibujo'], ['#sim-gcode', 'gcode']]) $(id).setAttribute('aria-pressed', String(v === t)); redibujarSim(); };
  clic('#sim-braille', () => tipoSim('braille')); clic('#sim-dibujo', () => tipoSim('dibujo')); clic('#sim-gcode', () => tipoSim('gcode'));
  clic('#sim-animar', animarSim); clic('#sim-detener', detenerAnimaciones);

  // Ayuda
  $('#sel-voz').addEventListener('change', () => { prefs.vozNombre = $('#sel-voz').value; guardarPrefs(); aplicarPrefs(); });
  $('#rng-velocidad-voz').value = prefs.velocidadVoz || 1.1;
  $('#rng-velocidad-voz').addEventListener('change', () => { prefs.velocidadVoz = parseFloat($('#rng-velocidad-voz').value); guardarPrefs(); aplicarPrefs(); });
  clic('#btn-probar-voz', () => locutor.decir('Hola. Soy la guía por voz del Plotter Braille del Equipo 3.', { interrumpir: true, forzar: true }));
  clic('#btn-probar-teto', async () => { const a = avisos.activo; avisos.activo = true; await avisos.reproducir('iniciando_impresion'); avisos.activo = a; });

  new ResizeObserver(() => { dibujarBraille(); redibujarDibujo(); redibujarSim(); }).observe($('#principal'));
  window.addEventListener('beforeunload', (e) => { if (maquina.ocupado) { e.preventDefault(); e.returnValue = ''; } });

  irA(location.hash.slice(1) || 'control', { enfocar: false });
  prepararBraille({ silencioso: true });
  refrescar();
}

function mostrarCamposGemini() {
  const g = $('#sel-motor-voz').value === 'gemini';
  for (const el of $$('[data-gemini]')) el.classList.toggle('oculto', !g);
}
function guardarClave() {
  if ($('#gemini-recordar').checked && $('#gemini-clave').value.trim()) localStorage.setItem('plotter_braille_gemini', $('#gemini-clave').value.trim());
  else localStorage.removeItem('plotter_braille_gemini');
}

iniciar();
// Exponer para pruebas automatizadas y depuración desde la consola.
window.plotter = { maquina, get cfg() { return cfg; }, irA, get plan() { return plan; }, get paginas() { return paginas; }, get dibTrazos() { return dibTrazos; }, get armado() { return armado; }, mikuEnviar, relieveFisico };
