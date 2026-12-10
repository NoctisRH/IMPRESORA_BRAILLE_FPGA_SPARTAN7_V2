// Motor de Braille español básico (6 puntos). Traducción fiel de braille_motor.py (V48).
// Sistema de coordenadas V31+: (0,0) en la esquina SUPERIOR DERECHA de la hoja, X+ izquierda, Y+ abajo.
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
  invertir_x: false, origen_derecho: false, origen_superior: true,
  hoja_ancho: 160.0, hoja_alto: 230.0,
});

/** Igual que Geometria.validar() de Python V48. */
export function validarGeometria(g) {
  if (Math.min(g.separacion_puntos, g.avance_celda, g.avance_linea) <= 0) throw new Error('La geometría Braille debe usar distancias positivas mayores que cero.');
  if (Math.min(g.margen_x, g.margen_y) < 0 || Math.min(g.ancho, g.alto) <= 0) throw new Error('Dimensiones y márgenes inválidos.');
  if (![g.separacion_puntos, g.avance_celda, g.avance_linea].every(Number.isFinite)) throw new Error('Las dimensiones deben ser números finitos.');
  if (Math.min(g.hoja_ancho, g.hoja_alto) <= 0 || !Number.isFinite(g.hoja_ancho) || !Number.isFinite(g.hoja_alto)) throw new Error('El tamaño de hoja debe ser positivo y finito.');
  if (g.hoja_ancho > g.ancho || g.hoja_alto > g.alto) throw new Error(`La hoja (${+g.hoja_ancho.toFixed(3)} x ${+g.hoja_alto.toFixed(3)} mm) supera el recorrido calibrado (${+g.ancho.toFixed(3)} x ${+g.alto.toFixed(3)} mm). Calibra el área antes de imprimir.`);
  if (g.avance_celda < g.separacion_puntos) throw new Error('El paso entre celdas debe ser mayor o igual a la distancia entre puntos.');
  if (g.avance_linea < 2 * g.separacion_puntos) throw new Error('El paso entre renglones debe ser al menos dos veces la separación de puntos.');
  if (g.margen_x + g.separacion_puntos > g.hoja_ancho || g.margen_y + 2 * g.separacion_puntos > g.hoja_alto) throw new Error('No cabe siquiera una celda dentro de la hoja con esos márgenes.');
}

/** Completa una geometría parcial (como el constructor de la dataclass de Python). */
export const geo = (g) => ({ ...GEOMETRIA_PREDETERMINADA, ...g });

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

export const maxCeldas = (g) => 1 + Math.floor((g.hoja_ancho - g.margen_x - g.separacion_puntos + 1e-8) / g.avance_celda);
/** Renglones Braille que caben en una hoja con la geometría actual. */
export const maxRenglones = (g) => 1 + Math.floor((g.hoja_alto - g.margen_y - 2 * g.separacion_puntos + 1e-8) / g.avance_linea);

function claveSerpentina(d) { const [c, f] = DOT_POSITION[d]; return [c, c === 0 ? f : -f]; }

function planDesdeLineas(lineas, g, ordenarCelda = true) {
  const puntos = [];
  lineas.forEach((linea, li) => {
    linea.forEach((celda, col) => {
      const lista = [...celda].map(Number);
      // Recorrido corto serpenteando verticalmente (misma clave que Python).
      if (ordenarCelda) lista.sort((a, b) => { const ka = claveSerpentina(a), kb = claveSerpentina(b); return ka[0] - kb[0] || ka[1] - kb[1]; });
      for (const d of lista) {
        const [xc, yc] = DOT_POSITION[d];
        let x = g.margen_x + col * g.avance_celda + xc * g.separacion_puntos;
        // La primera fila lógica (1/4) siempre queda ARRIBA de la hoja.
        const yDesdeArriba = g.margen_y + li * g.avance_linea + yc * g.separacion_puntos;
        const y = g.origen_superior ? yDesdeArriba : g.hoja_alto - yDesdeArriba;
        if (Boolean(g.invertir_x) !== Boolean(g.origen_derecho)) x = g.hoja_ancho - x;
        if (!(x >= 0 && x <= g.hoja_ancho && y >= 0 && y <= g.hoja_alto)) throw new Error('Punto fuera de los límites de la hoja.');
        puntos.push({ x: redondear5(x), y: redondear5(y), linea: li, columna: col, numero: d });
      }
    });
  });
  const vista = lineas.map((l) => l.map(unicodeBraille).join('')).join('\n');
  return { celdas: lineas, puntos, vista_unicode: vista, filas: lineas.length, columnas: Math.max(0, ...lineas.map((l) => l.length)) };
}

/** Una sola hoja (comportamiento V31): error si no cabe. */
export function planificar(texto, g, ordenarCelda = true) {
  g = geo(g); validarGeometria(g);
  const lineas = envolver(convertir(texto), maxCeldas(g));
  if (lineas.length > maxRenglones(g)) throw new Error('El texto no cabe en la altura de la zona configurada. Reduce el contenido o divide en páginas.');
  return planDesdeLineas(lineas, g, ordenarCelda);
}

/** V32: reparte el texto en tantas hojas como haga falta (renglones vacíos al inicio de hoja se omiten). */
export function planificarPaginas(texto, g, ordenarCelda = true) {
  g = geo(g); validarGeometria(g);
  const lineas = envolver(convertir(texto), maxCeldas(g));
  const porHoja = maxRenglones(g);
  if (porHoja < 1) throw new Error('No cabe ningún renglón en la hoja con esa geometría.');
  const hojas = []; let actual = [];
  for (const lin of lineas) {
    if (!actual.length && !lin.length && hojas.length) continue;
    actual.push(lin);
    if (actual.length === porHoja) { hojas.push(actual); actual = []; }
  }
  if (actual.length || !hojas.length) hojas.push(actual);
  return hojas.map((h) => planDesdeLineas(h, g, ordenarCelda));
}

/** V32: trazos (mm) → impactos de punzón cada `paso` mm, sin repetir puntos a menos de 0.75·paso. */
export function puntosRelieve(trazos, paso = 2.5, separacionMinima = null) {
  if (!(paso > 0 && Number.isFinite(paso))) throw new Error('El paso entre puntos de relieve debe ser positivo.');
  const minimo = separacionMinima === null ? paso * 0.75 : separacionMinima;
  const celda = Math.max(minimo, 1e-6);
  const rejilla = new Map(), salida = [];
  const r4 = (v) => Math.round(v * 1e4) / 1e4;
  const libre = (x, y) => {
    const cx = Math.floor(x / celda), cy = Math.floor(y / celda);
    for (let i = cx - 1; i <= cx + 1; i++) for (let j = cy - 1; j <= cy + 1; j++) {
      for (const [qx, qy] of rejilla.get(i + ',' + j) || []) if ((qx - x) ** 2 + (qy - y) ** 2 < minimo * minimo) return false;
    }
    return true;
  };
  const poner = (x, y) => {
    if (!libre(x, y)) return;
    const k = Math.floor(x / celda) + ',' + Math.floor(y / celda);
    if (!rejilla.has(k)) rejilla.set(k, []);
    rejilla.get(k).push([x, y]); salida.push([r4(x), r4(y)]);
  };
  for (const trazo of trazos) {
    const pts = trazo.puntos || trazo;
    if (!pts.length) continue;
    poner(...pts[0]);
    let resto = 0;
    for (let i = 0; i + 1 < pts.length; i++) {
      const [ax, ay] = pts[i], [bx, by] = pts[i + 1], d = Math.hypot(bx - ax, by - ay);
      if (d <= 0) continue;
      let t = paso - resto;
      while (t <= d + 1e-9) { poner(ax + ((bx - ax) * t) / d, ay + ((by - ay) * t) / d); t += paso; }
      resto = (resto + d) % paso;
    }
    if (pts.length > 1) poner(...pts.at(-1));
  }
  return salida;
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
export function importarGcodeBraille(texto, g) {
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
  if (puntos.some((p) => !(p.x >= 0 && p.x <= g.ancho && p.y >= 0 && p.y <= g.alto))) throw new Error('El G-code tiene puntos fuera del área de trabajo.');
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
