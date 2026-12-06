// Motor de Braille español básico (6 puntos). Traducción fiel de braille_motor.py (V30).
// No sustituye a un transcriptor profesional de matemáticas, música u otros idiomas.

export const ALFABETO = {
  a: '1', b: '12', c: '14', d: '145', e: '15', f: '124', g: '1245', h: '125', i: '24', j: '245',
  k: '13', l: '123', m: '134', n: '1345', o: '135', p: '1234', q: '12345', r: '1235', s: '234', t: '2345',
  u: '136', v: '1236', w: '2456', x: '1346', y: '13456', z: '1356',
  'ñ': '12456', 'á': '12356', 'é': '2346', 'í': '34', 'ó': '346', 'ú': '23456', 'ü': '1256',
  ',': '2', ';': '23', ':': '25', '.': '3', '?': '26', '¿': '26', '!': '235', '¡': '235',
  '-': '36', '(': '126', ')': '345', '"': '236', "'": '3',
};
export const MAYUS = '46';
export const NUM = '3456';
const DIGITOS = Object.fromEntries([...'1234567890'].map((d, i) => [d, 'abcdefghij'[i]]));
export const DOT_POSITION = { 1: [0, 0], 2: [0, 1], 3: [0, 2], 4: [1, 0], 5: [1, 1], 6: [1, 2] };

export function unicodeBraille(puntos) {
  let v = 0;
  for (const c of puntos) v += 1 << (Number(c) - 1);
  return String.fromCodePoint(0x2800 + v);
}

const esMayuscula = (c) => c !== c.toLowerCase() && c.toLowerCase() !== c.toUpperCase();

/** Devuelve líneas de celdas ('' = espacio). Rechaza símbolos desconocidos. */
export function convertir(texto) {
  const resultado = [];
  for (const linea of texto.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')) {
    const cel = [];
    let enNum = false;
    for (const c of linea) {
      if (c === ' ' || c === '\t') { cel.push(''); enNum = false; continue; }
      if (c in DIGITOS) {
        if (!enNum) cel.push(NUM);
        cel.push(ALFABETO[DIGITOS[c]]);
        enNum = true;
        continue;
      }
      enNum = false;
      if (esMayuscula(c)) cel.push(MAYUS);
      const letra = c.toLowerCase();
      if (!(letra in ALFABETO)) {
        const cp = c.codePointAt(0).toString(16).toUpperCase().padStart(4, '0');
        throw new Error(`Carácter no compatible con braille español básico: «${c}» (U+${cp}). Edita el texto antes de imprimir.`);
      }
      cel.push(ALFABETO[letra]);
    }
    resultado.push(cel);
  }
  return resultado;
}

export const GEOMETRIA_PREDETERMINADA = Object.freeze({
  separacion_puntos: 2.5, avance_celda: 6.0, avance_linea: 10.0,
  margen_x: 10.0, margen_y: 10.0, ancho: 160.0, alto: 230.0,
  invertir_x: false, origen_derecho: true,
});

export function validarGeometria(g) {
  if (!(g.separacion_puntos >= 2.3 && g.separacion_puntos <= 2.7)) throw new Error('Separación entre puntos: ajusta al intervalo 2.3–2.7 mm antes de imprimir.');
  if (!(g.avance_celda >= 6.0 && g.avance_celda <= 6.6)) throw new Error('Avance entre celdas: usa 6.0–6.6 mm según la norma y calibración.');
  if (!(g.avance_linea >= 10.0 && g.avance_linea <= 11.0)) throw new Error('Avance entre líneas: usa 10.0–11.0 mm.');
  if (Math.min(g.margen_x, g.margen_y) < 0 || Math.min(g.ancho, g.alto) <= 0) throw new Error('Dimensiones y márgenes inválidos.');
  if (g.margen_x + g.separacion_puntos > g.ancho || g.margen_y + 2 * g.separacion_puntos > g.alto) throw new Error('No cabe siquiera una celda en la zona de trabajo.');
}

function envolver(celdas, maxCeldas) {
  const lineas = [];
  for (const lin of celdas) {
    if (!lin.length) { lineas.push([]); continue; }
    const tokens = [];
    let token = [];
    for (const item of lin) {
      if (item === '') { if (token.length) { tokens.push(token); token = []; } tokens.push(['']); }
      else token.push(item);
    }
    if (token.length) tokens.push(token);
    let actual = [];
    for (const tok of tokens) {
      const esEspacio = tok.length === 1 && tok[0] === '';
      if (esEspacio && !actual.length) continue;
      if (tok.length > maxCeldas) throw new Error(`Una palabra de ${tok.length} celdas excede el ancho disponible (${maxCeldas}); reduce el texto o cambia la orientación.`);
      if (actual.length + tok.length > maxCeldas) {
        if (actual.length) lineas.push(actual);
        actual = esEspacio ? [] : [...tok];
      } else actual.push(...tok);
    }
    lineas.push(actual);
  }
  return lineas;
}

const redondear5 = (v) => Math.round(v * 1e5) / 1e5;

/** Plan de impresión: puntos en mm con X medido desde el origen inferior DERECHO. */
export function planificar(texto, geo, ordenarCelda = true) {
  validarGeometria(geo);
  const bruto = convertir(texto);
  const maxCells = 1 + Math.floor((geo.ancho - geo.margen_x - geo.separacion_puntos + 1e-8) / geo.avance_celda);
  const lineas = envolver(bruto, maxCells);
  if (lineas.length > 1 + Math.floor((geo.alto - geo.margen_y - 2 * geo.separacion_puntos + 1e-8) / geo.avance_linea)) {
    throw new Error('El texto no cabe en la altura de la zona configurada. Reduce el contenido o divide en páginas.');
  }
  const puntos = [];
  lineas.forEach((linea, li) => {
    linea.forEach((celda, col) => {
      const lista = [...celda].map(Number);
      if (ordenarCelda) {
        // Recorrido corto serpenteando verticalmente (misma clave que Python).
        lista.sort((a, b) => {
          const ka = [DOT_POSITION[a][0], DOT_POSITION[a][0] === 0 ? DOT_POSITION[a][1] : -DOT_POSITION[a][1]];
          const kb = [DOT_POSITION[b][0], DOT_POSITION[b][0] === 0 ? DOT_POSITION[b][1] : -DOT_POSITION[b][1]];
          return ka[0] - kb[0] || ka[1] - kb[1];
        });
      }
      for (const d of lista) {
        const [xc, yc] = DOT_POSITION[d];
        let x = geo.margen_x + col * geo.avance_celda + xc * geo.separacion_puntos;
        const y = geo.margen_y + li * geo.avance_linea + yc * geo.separacion_puntos;
        if (Boolean(geo.invertir_x) !== Boolean(geo.origen_derecho)) x = geo.ancho - x;
        if (!(x >= 0 && x <= geo.ancho && y >= 0 && y <= geo.alto)) throw new Error('Punto fuera del área de impresión.');
        puntos.push({ x: redondear5(x), y: redondear5(y), linea: li, columna: col, numero: d });
      }
    });
  });
  const vista = lineas.map((l) => l.map(unicodeBraille).join('')).join('\n');
  return { celdas: lineas, puntos, vista_unicode: vista, filas: lineas.length, columnas: Math.max(0, ...lineas.map((l) => l.length)) };
}

export function exportarGcode(plan, ms = 12) {
  if (!(ms >= 1 && ms <= 1500)) throw new Error('Duración del punzón fuera de 1..1500 ms');
  const lines = ['; BRAILLE GENERADO - M300 P<ms> es extensión PROPIA de esta aplicación',
    '; No enviar M300 directamente a la FPGA: la app traduce a comando 0x09.', 'G21', 'G90'];
  for (const p of plan.puntos) {
    lines.push(`G0 X${p.x.toFixed(4)} Y${p.y.toFixed(4)}`, `M300 P${ms} ; punto ${p.numero} fila ${p.linea + 1}`);
  }
  return lines.join('\n') + '\n';
}

/** Lee un G-code Braille (G0 X Y + M300 P<ms>). Devuelve {plan, ms}. */
export function importarGcodeBraille(texto, geo) {
  const puntos = [];
  let x = null, y = null, ms = null;
  texto.split(/\r\n|\r|\n/).forEach((raw, i) => {
    const num = i + 1;
    const line = raw.split(';', 1)[0].trim().toUpperCase();
    if (!line || line === 'G21' || line === 'G90') return;
    let m = line.match(/^G0\s+X([-+]?\d+(?:\.\d+)?)\s+Y([-+]?\d+(?:\.\d+)?)$/);
    if (m) { x = parseFloat(m[1]); y = parseFloat(m[2]); return; }
    m = line.match(/^M300\s+P(\d+)$/);
    if (m && x !== null && y !== null) {
      const nuevo = parseInt(m[1], 10);
      if (!(nuevo >= 1 && nuevo <= 1500)) throw new Error(`Línea ${num}: duración fuera de 1–1500 ms`);
      if (ms !== null && ms !== nuevo) throw new Error('El G-code contiene distintas duraciones M300; se usa una duración única por trabajo.');
      ms = nuevo;
      puntos.push({ x, y, linea: 0, columna: puntos.length, numero: 0 });
      return;
    }
    throw new Error(`Línea ${num}: comando no admitido en G-code Braille: ${line}`);
  });
  if (!puntos.length) throw new Error('El archivo no contiene puntos M300');
  if (puntos.some((p) => !(p.x >= 0 && p.x <= geo.ancho && p.y >= 0 && p.y <= geo.alto))) throw new Error('El G-code tiene puntos fuera del área de trabajo.');
  return { plan: { celdas: [], puntos, vista_unicode: 'G-code Braille importado (sin texto original)', filas: 1, columnas: puntos.length }, ms };
}

// ---------- Entrada Perkins (6 teclas) y lectura de celdas ----------
const INVERSO = {};
for (const [letra, pts] of Object.entries(ALFABETO)) {
  if (!(pts in INVERSO)) INVERSO[pts] = letra; // la primera coincidencia gana (? sobre ¿, ! sobre ¡)
}
const DIGITO_DE_LETRA = Object.fromEntries(Object.entries(DIGITOS).map(([d, l]) => [ALFABETO[l], d]));

/** Convierte una celda (conjunto de puntos 1..6) a texto, con estado de mayúscula/número. */
export function celdaATexto(puntos, estado) {
  const clave = [...new Set(puntos)].sort().join('');
  if (!clave) { estado.numero = false; estado.mayus = false; return { texto: ' ', descripcion: 'espacio' }; }
  if (clave === NUM) { estado.numero = true; return { texto: '', descripcion: 'signo de número' }; }
  if (clave === MAYUS) { estado.mayus = true; return { texto: '', descripcion: 'signo de mayúscula' }; }
  if (estado.numero && clave in DIGITO_DE_LETRA) {
    const d = DIGITO_DE_LETRA[clave];
    return { texto: d, descripcion: d };
  }
  estado.numero = false;
  let letra = INVERSO[clave];
  if (letra === undefined) return { texto: null, descripcion: `celda desconocida, puntos ${clave.split('').join(' ')}` };
  if (estado.mayus) { letra = letra.toUpperCase(); estado.mayus = false; }
  return { texto: letra, descripcion: letra };
}

/** Describe una celda en palabras: "puntos 1 2 5". */
export const describirPuntos = (pts) => (pts.length ? 'puntos ' + [...pts].join(' ') : 'celda vacía');
