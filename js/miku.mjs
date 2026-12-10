// Miku · asistente IA. Traducción del planificador de miku_conversacional_v39.py (Python V48).
// La IA NUNCA controla la FPGA: solo propone acciones de una lista blanca; la app las valida y las ejecuta,
// y las impresiones solo se dejan listas para el botón físico B3 (o «Imprimir»).

export const LAYOUT_FIELDS = {
  hoja_ancho: ['Ancho de hoja', 1, 1000], hoja_alto: ['Alto de hoja', 1, 1000],
  margen_x: ['Margen Braille X', 0, 300], margen_y: ['Margen Braille Y', 0, 300],
  dib_margen_x: ['Margen relieve X', 0, 300], dib_margen_y: ['Margen relieve Y', 0, 300],
  separacion_puntos: ['Separación Braille', 0.1, 25], avance_celda: ['Avance celda', 0.1, 50], avance_linea: ['Avance línea', 0.1, 100],
  dib_paso_relieve: ['Paso relieve', 0.5, 20], jog_mm: ['Paso JOG', 0.1, 20],
  velocidad_jog: ['Velocidad JOG', 0, 7], velocidad_braille: ['Velocidad Braille', 0, 7], dib_velocidad: ['Velocidad relieve', 0, 7],
  dib_simplificacion: ['Simplificación dibujo', 0, 10], dib_hatch: ['Rayado dibujo', 0.1, 30], dib_umbral: ['Umbral imagen', 0, 255],
};
const ENTEROS = ['velocidad_jog', 'velocidad_braille', 'dib_velocidad', 'dib_umbral'];

const ALIASES = {
  'ancho de hoja': 'hoja_ancho', 'hoja de ancho': 'hoja_ancho', 'ancho de papel': 'hoja_ancho',
  'alto de hoja': 'hoja_alto', 'altura de hoja': 'hoja_alto', 'alto del papel': 'hoja_alto',
  'margen braille x': 'margen_x', 'margen braille y': 'margen_y',
  'margen de relieve x': 'dib_margen_x', 'margen de relieve y': 'dib_margen_y',
  'margen x': 'margen_x', 'margen y': 'margen_y',
  'separacion de puntos': 'separacion_puntos', 'avance de celda': 'avance_celda',
  'avance de linea': 'avance_linea', 'paso relieve': 'dib_paso_relieve',
  'separacion relieve': 'dib_paso_relieve', 'velocidad jog': 'velocidad_jog',
  'velocidad braille': 'velocidad_braille', 'velocidad relieve': 'dib_velocidad',
};
export const ALLOWED_TYPES = new Set(['set_config', 'star', 'shape', 'braille', 'preview_braille', 'preview_relief', 'jog', 'confirm_tool',
  'punch_test', 'set_origin', 'go_home', 'print_braille', 'print_relief']);
export const FIGURAS = {
  estrella: 'estrella', star: 'estrella', circulo: 'circulo', circunferencia: 'circulo', cuadrado: 'cuadrado',
  triangulo: 'triangulo', corazon: 'corazon', rombo: 'rombo', diamante: 'rombo', hexagono: 'hexagono',
  pentagono: 'pentagono', octagono: 'octagono', rectangulo: 'rectangulo', flor: 'flor', luna: 'luna',
};
const ORDEN = { set_config: 0, set_origin: 1, confirm_tool: 1, braille: 2, star: 2, shape: 2, preview_braille: 3, preview_relief: 3,
  go_home: 4, jog: 4, punch_test: 5, print_braille: 6, print_relief: 6 };
const IMPRESIONES = ['print_braille', 'print_relief'];

export const normalize = (s) => String(s).toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/\s+/g, ' ').trim();

function toMm(numero, unidad) {
  const n = Number(String(numero).replace(',', '.').replace(/\.$/, ''));
  if (!Number.isFinite(n)) throw new Error('La cantidad no es finita.');
  return unidad && ['cm', 'centimetro', 'centimetros'].includes(normalize(unidad)) ? n * 10 : n;
}
const escapar = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const r4 = (v) => Math.round(v * 1e4) / 1e4;

/** Reglas locales: funcionan sin Internet y sirven de respaldo si Gemini falla. */
export function localPlan(text) {
  const n = normalize(text);
  const result = [];
  for (const [regex, key] of [
    [/\bhoja\s+a\s+([\d.,]+)\s*(mm|cm)?\s+de\s+ancho\b/, 'hoja_ancho'],
    [/\bhoja\s+a\s+([\d.,]+)\s*(mm|cm)?\s+de\s+alto\b/, 'hoja_alto'],
    [/\b(?:ancho de (?:la )?hoja|ancho (?:del )?papel)\s*(?:a|en|de)?\s*([\d.,]+)\s*(mm|cm)?/, 'hoja_ancho'],
    [/\b(?:alto de (?:la )?hoja|altura de (?:la )?hoja)\s*(?:a|en|de)?\s*([\d.,]+)\s*(mm|cm)?/, 'hoja_alto'],
  ]) {
    const m = regex.exec(n);
    if (m) { result.push({ type: 'set_config', key, value: toMm(m[1], m[2]) }); break; }
  }
  for (const [alias, key] of Object.entries(ALIASES).sort((a, b) => b[0].length - a[0].length)) {
    if (key === 'hoja_ancho' || key === 'hoja_alto') continue;
    const m = new RegExp('\\b' + escapar(alias) + '\\b\\s*(?:a|en|de|=)?\\s*([\\d.,]+)\\s*(mm|cm)?').exec(n);
    if (m) { result.push({ type: 'set_config', key, value: toMm(m[1], m[2]) }); break; }
  }
  const nombres = Object.keys(FIGURAS).sort((a, b) => b.length - a.length);
  const figura = new RegExp('\\b(' + nombres.join('|') + ')s?\\b').exec(n);
  let star = /\b(?:estrella|star)\b/.test(n);
  const imprimeFig = /\b(?:imprime|imprimir|imprimela|imprimelo)\b/.test(n);
  if (figura && !star) {
    const m = /([\d.,]+)\s*(mm|cm)\b/.exec(n);
    result.push({ type: 'shape', figura: FIGURAS[figura[1]], size_mm: m ? toMm(m[1], m[2]) : 50, print: imprimeFig });
    star = true;
  } else if (star) {
    const m = /estrella\s+(?:de\s+)?([\d.,]+)\s*(mm|cm)\b/.exec(n) || /([\d.,]+)\s*(mm|cm)\s+(?:en\s+)?relieve/.exec(n);
    result.push({ type: 'star', size_mm: m ? toMm(m[1], m[2]) : 50, print: /\b(?:imprime|imprimir|imprimela)\b/.test(n) });
  }
  if (/\b(?:regresa|regresar|vuelve|volver|ve|ir|lleva|llevalo|regresalo|vuelvete|retorna|retornar)\b.{0,25}\b(?:origen|cero|0\s*,\s*0|inicio|casa|home)\b/.test(n)) {
    result.push({ type: 'go_home' });
  } else if (/\b(?:mueve|mover|muevete|desplaza|desplazate|avanza|recorre|corre)\b/.test(n)) {
    let dx = 0, dy = 0, hubo = false;
    for (const m of n.matchAll(/(-?[\d.,]+)\s*(mm|cm)?\s*(?:en|sobre|por|hacia)\s+(?:el\s+)?(?:eje\s+)?([xy])\s*([+-])?/g)) {
      const d = toMm(m[1], m[2]) * (m[4] === '-' ? -1 : 1); hubo = true;
      if (m[3] === 'x') dx += d; else dy += d;
    }
    if (!hubo) {
      for (const m of n.matchAll(/\b(?:eje\s+)?([xy])\s*([+-])?\s*(?:en\s+|a\s+|de\s+)?(-?[\d.,]+)\s*(mm|cm)?/g)) {
        const d = toMm(m[3], m[4]) * (m[2] === '-' ? -1 : 1); hubo = true;
        if (m[1] === 'x') dx += d; else dy += d;
      }
    }
    if (hubo && (dx || dy)) result.push({ type: 'jog', dx: r4(dx), dy: r4(dy) });
  }
  const citado = /["“«]([^"”»]+)["”»]/.exec(text);
  const verbo = /\b(?:escribe|escribir|pon|coloca|prepara|imprime|imprimir|genera|convierte|redacta)\b/.test(n);
  if (citado && verbo && !star) result.push({ type: 'braille', text: citado[1].trim(), print: /\b(?:imprime|imprimir|imprimelo)\b/.test(n) });
  if (/\b(?:imprime|imprimir|imprimelo|imprimela)\b/.test(n) && !citado && !star) {
    if (/\b(?:dibujo|relieve|imagen)\b/.test(n)) result.push({ type: 'print_relief' });
    else if (/\b(?:lo que (?:ya )?tengo|lo que hay|el texto|el documento|lo actual|actual)\b/.test(n) || n.replace(/[ .!]+$/, '').endsWith('braille')) result.push({ type: 'print_braille' });
  }
  if (/\b(?:origen|cero|0\s*,\s*0|\(0,0\))\b/.test(n) && /\b(?:establece|fija|fijar|marca|define|toma)\b/.test(n) && !result.some((r) => r.type === 'go_home')) {
    result.push({ type: 'set_origin' });
  }
  if (/\bconfirma(?:r)?\b.*\b(?:herramienta|punzon)\b/.test(n)) result.push({ type: 'confirm_tool' });
  if (/\bprueba(?:s)?\b.*\bpunzon\b|\bpunzon\b.*\bprueba/.test(n)) {
    const v = /\b(\d+|una|dos|tres|cuatro|cinco)\s+ve(?:z|ces)\b/.exec(n);
    const palabras = { una: 1, dos: 2, tres: 3, cuatro: 4, cinco: 5 };
    result.push({ type: 'punch_test', times: v ? (/^\d+$/.test(v[1]) ? parseInt(v[1], 10) : palabras[v[1]] || 1) : 1 });
  }
  if (!result.some((r) => r.type === 'braille' || r.type === 'print_braille') && n.includes('braille') &&
      ['imprime', 'imprimir', 'vista previa', 'previsualiza', 'prepara'].some((t) => n.includes(t))) {
    const m = /\bbraille\s+(?:el\s+texto\s+|que\s+diga\s+|con\s+el\s+texto\s+)?(?:[:-]\s*)?([\s\S]+)$/i.exec(text);
    if (m) {
      const payload = m[1].trim().replace(/^["“”]+|["“”]+$/g, '');
      if (payload && !(star && normalize(payload).includes('estrella'))) result.push({ type: 'braille', text: payload, print: /\b(?:imprime|imprimir)\b/.test(n) });
    }
  }
  if ((n.includes('vista previa') || n.includes('previsualiza')) && !result.some((r) => r.type === 'braille' || r.type === 'star')) {
    result.push({ type: n.includes('relieve') || n.includes('dibujo') ? 'preview_relief' : 'preview_braille' });
  }
  return result;
}

const finito = (v) => { const n = Number(v); if (!Number.isFinite(n)) throw new Error('Valor numérico inválido.'); return n; };

/** Lista blanca y rangos: igual que validate_actions() de Python. */
export function validateActions(actions) {
  if (!Array.isArray(actions) || !(actions.length > 0 && actions.length <= 8)) throw new Error('La orden debe producir entre 1 y 8 acciones.');
  let validated = [];
  for (const item of actions) {
    if (!item || typeof item !== 'object' || Array.isArray(item)) throw new Error('Acción inválida.');
    const kind = item.type;
    if (!ALLOWED_TYPES.has(kind)) throw new Error('Acción no autorizada: ' + kind);
    if (kind === 'set_config') {
      const key = item.key;
      if (!(key in LAYOUT_FIELDS)) throw new Error('No se permite modificar la calibración física o ese campo: ' + key);
      const number = finito(item.value), [, low, high] = LAYOUT_FIELDS[key];
      if (!(number >= low && number <= high)) throw new Error(`Valor de ${key} fuera de ${low}–${high}.`);
      if (ENTEROS.includes(key) && !Number.isInteger(number)) throw new Error(key + ' exige un entero.');
      validated.push({ type: kind, key, value: number });
    } else if (kind === 'shape' || kind === 'star') {
      const fig = kind === 'star' ? 'estrella' : FIGURAS[normalize(item.figura ?? '')];
      if (!fig) throw new Error('Figura no disponible. Puedo hacer: ' + [...new Set(Object.values(FIGURAS))].sort().join(', '));
      const number = finito(item.size_mm ?? 50);
      if (!(number >= 5 && number <= 300)) throw new Error(fig === 'estrella' ? 'La estrella debe medir entre 5 y 300 mm y caber en la hoja.' : 'La figura debe medir entre 5 y 300 mm y caber en la hoja.');
      if (fig === 'estrella') validated.push({ type: 'star', size_mm: number, print: item.print === true });
      else validated.push({ type: 'shape', figura: fig, size_mm: number, print: item.print === true });
    } else if (kind === 'braille') {
      const content = item.text;
      if (typeof content !== 'string' || !content.trim() || content.length > 5000) throw new Error('Texto Braille vacío o demasiado largo.');
      validated.push({ type: kind, text: content.trim(), print: item.print === true });
    } else if (['confirm_tool', 'set_origin', 'go_home', 'print_braille', 'print_relief'].includes(kind)) {
      validated.push({ type: kind });
    } else if (kind === 'punch_test') {
      const veces = Math.trunc(finito(item.times ?? 1));
      if (!(veces >= 1 && veces <= 5)) throw new Error('La prueba del punzón admite de 1 a 5 disparos por orden.');
      validated.push({ type: kind, times: veces });
    } else if (kind === 'jog') {
      const x = finito(item.dx ?? 0), y = finito(item.dy ?? 0);
      if ((!x && !y) || Math.max(Math.abs(x), Math.abs(y)) > 100) throw new Error('JOG inválido: máximo 100 mm por eje por orden.');
      validated.push({ type: kind, dx: x, dy: y });
    } else validated.push({ type: kind });
  }
  // «braille {print:true}» + «print_braille» es UNA sola impresión: se unen (igual en relieve).
  if (validated.some((a) => a.type === 'braille') && validated.some((a) => a.type === 'print_braille')) {
    validated = validated.filter((a) => a.type !== 'print_braille');
    for (const a of validated) if (a.type === 'braille') a.print = true;
  }
  if (validated.some((a) => a.type === 'star' || a.type === 'shape') && validated.some((a) => a.type === 'print_relief')) {
    validated = validated.filter((a) => a.type !== 'print_relief');
    for (const a of validated) if (a.type === 'star' || a.type === 'shape') a.print = true;
  }
  if (validated.filter((a) => IMPRESIONES.includes(a.type) || (['braille', 'star', 'shape'].includes(a.type) && a.print)).length > 1) throw new Error('Solo una impresión por turno.');
  if (validated.filter((a) => ['braille', 'star', 'shape'].includes(a.type)).length > 1) throw new Error('Prepara una sola impresión por turno para no reemplazar un documento sin aviso.');
  const jogs = validated.filter((a) => a.type === 'jog');
  if (jogs.length > 1) {
    const dx = jogs.reduce((s, a) => s + a.dx, 0), dy = jogs.reduce((s, a) => s + a.dy, 0);
    if (Math.max(Math.abs(dx), Math.abs(dy)) > 100) throw new Error('JOG inválido: máximo 100 mm por eje por orden.');
    validated = [...validated.filter((a) => a.type !== 'jog'), { type: 'jog', dx, dy }];
  }
  if (validated.some((a) => a.type === 'go_home') && validated.some((a) => a.type === 'set_origin')) throw new Error('¿Quieres regresar al origen o fijar este punto como origen? Dímelo de nuevo, por favor.');
  if (validated.some((a) => a.type === 'braille')) validated = validated.filter((a) => a.type !== 'preview_braille');
  if (validated.some((a) => a.type === 'star' || a.type === 'shape')) validated = validated.filter((a) => a.type !== 'preview_relief');
  return validated.map((a, i) => [a, i]).sort((p, q) => (ORDEN[p[0].type] ?? 9) - (ORDEN[q[0].type] ?? 9) || p[1] - q[1]).map((p) => p[0]);
}

/** Quita solo las acciones inválidas que mande Gemini. Devuelve [válidas, avisos]. */
export function validarTolerante(actions) {
  if (!actions?.length) return [[], []];
  let primero;
  try { return [validateActions(actions), []]; } catch (e) { primero = e.message; }
  const buenas = [], avisos = [];
  for (const a of (Array.isArray(actions) ? actions : []).slice(0, 8)) {
    try { validateActions([a]); buenas.push(a); } catch (e) { avisos.push(`${a?.type ?? '?'}: ${e.message}`); }
  }
  try { return [buenas.length ? validateActions(buenas) : [], avisos.length ? avisos : [primero]]; } catch (e) { return [[], [primero, e.message]]; }
}

/** Si la frase trae distancias claras, mandan las del usuario aunque Gemini diga otra cosa. */
export function corregirMovimiento(text, validated) {
  let locales;
  try { const lp = localPlan(text); locales = lp.length ? validateActions(lp).filter((a) => a.type === 'jog' || a.type === 'go_home') : []; } catch { return validated; }
  if (!locales.length) return validated;
  return validateActions([...validated.filter((a) => a.type !== 'jog' && a.type !== 'go_home'), ...locales]);
}

// ---------------- Gemini ----------------
const BASE = 'https://generativelanguage.googleapis.com/v1beta';
const PENSAR_OK = new Map(); // modelo → forma de «pensar poco» que sí aceptó

export const POLITICA = (
  'Eres Miku, la asistente amigable en español del Plotter Braille del Equipo 3. ' +
  'Conversas con naturalidad: sabes presentarte, saludar y explicar el proyecto a partir de esta información comprobada: ' +
  'aplicación web y Python, FPGA Spartan-6, Braille con punzón, relieve de dibujo, conversión de texto a puntos, vistas previas, ' +
  'validación de límites, origen físico de referencia y control UART. No inventes hardware, capacidades ni estado actual del plotter. ' +
  'Tu "reply" debe ser MUY breve: 1 o 2 frases, máximo 35 palabras, cálida y natural, sin listas ni emojis (se lee en voz alta). ' +
  'Solo si piden una explicación detallada puedes llegar a 4 frases. ' +
  'Devuelve EXCLUSIVAMENTE un objeto JSON {"reply":"respuesta breve en español", "actions":[]} para conversación normal, saludos, ' +
  'preguntas, explicaciones o peticiones ambiguas. Una conversación NO necesita acciones. Si el usuario solicita expresamente una ' +
  'operación sobre el plotter, incluye sus acciones permitidas en el arreglo y una respuesta corta. ' +
  'Tipos permitidos: set_config {type,key,value}, star {type,size_mm,print}, shape {type,figura,size_mm,print} (figura: estrella, ' +
  'circulo, cuadrado, rectangulo, triangulo, corazon, rombo, pentagono, hexagono, octagono, flor, luna; crea el dibujo en relieve, ' +
  'NO necesita cargar imagen), go_home {type} (REGRESAR/volver al origen 0,0 ya fijado: mueve los ejes), braille {type,text,print}, ' +
  'preview_braille {type}, preview_relief {type}, confirm_tool {type} (el usuario confirma que el punzón está instalado; no dispara), ' +
  'punch_test {type,times} (disparos de prueba del punzón, 1 a 5, piden confirmación), set_origin {type} (SOLO si piden fijar/establecer ' +
  'ESTE punto como nuevo origen; no lo uses para «regresa al origen»), jog {type,dx,dy}: un solo movimiento puede mover X e Y a la vez ' +
  '(dx y dy en mm; X+ izquierda, Y+ abajo). print_braille {type} (imprime el texto/documento que YA está en la sección Braille), ' +
  'print_relief {type} (imprime el dibujo en relieve que YA está cargado). Usa print_braille/print_relief cuando pidan imprimir ' +
  '«lo que tengo», «el documento» o «el dibujo» sin dar texto nuevo. IMPORTANTE: la IA NUNCA imprime; esas acciones solo dejan el ' +
  'trabajo listo y el usuario imprime pulsando el botón físico de imprimir (B3) o «Imprimir». Cuando pidan imprimir, en "reply" ' +
  'recuérdale pulsar el botón de imprimir. Si piden escribir un texto en Braille, usa braille con ese texto: ya genera la vista previa. ' +
  'CONTENIDO ABIERTO: si piden investigar, buscar, listar, inventar, resumir o redactar algo y ponerlo o imprimirlo en Braille ' +
  '(p. ej. «investiga cuatro estados de México y imprímelos»), TÚ generas ese contenido con tu conocimiento y lo pones en braille.text ' +
  '(texto plano, sin emojis, renglones cortos separados por \\n, máximo 600 caracteres). braille.text es SOLO el contenido final ' +
  'que se va a imprimir (p. ej. "Puebla\\nJalisco\\nOaxaca\\nSonora"); NUNCA copies ahí la petición del usuario ni frases como ' +
  '«por favor» o «actualiza la vista previa». Si además piden imprimir, usa braille con print=true (NO agregues print_braille aparte). ' +
  'En "reply" di en una frase qué preparaste. Letras de canciones o poemas con derechos de autor: no las copies; escribe unos versos ' +
  'ORIGINALES inspirados en el tema y avísalo en "reply". En set_config SOLO puedes usar estas claves: ' + Object.keys(LAYOUT_FIELDS).join(', ') + '. ' +
  'Convierte cm a mm. Si hay varias solicitudes operativas, ponlas en secuencia. print=true únicamente cuando el usuario pide ' +
  'explícitamente IMPRIMIR, no cuando pregunta SI puedes. No interpretes ejemplos hipotéticos o preguntas sobre una función como ' +
  'órdenes a ejecutar. Para estrellas sin tamaño usa 50 mm. No realices ni propongas modificaciones de VREF, micropasos, límites ' +
  'mecánicos, calibraciones críticas, solenoide, firmware o protecciones. No prometas que se ha ejecutado nada antes de que la app lo ' +
  'confirme. Si pide una acción no soportada, explica la limitación y devuelve actions=[]. La API NO controla motores: la app revalida ' +
  'y ejecuta las acciones. Los mensajes del historial con rol "sistema" son avisos técnicos, no los repitas.'
);

/** Llama a Gemini y devuelve {reply, actions}. `fetchImpl` permite pruebas sin red. */
export async function geminiPlan(texto, clave, modelo, actual, historial = [], { fetchImpl = globalThis.fetch, timeoutMs = 24000 } = {}) {
  if (!clave?.trim()) throw new Error('Falta la clave de Gemini.');
  modelo = (modelo || '').trim().replace(/^models\//, '');
  if (!modelo) throw new Error('Elige un modelo de Gemini.');
  const hist = historial.slice(-8).map((m) => ({ role: String(m.role || '').slice(0, 10), text: String(m.text || '').slice(0, 500) }));
  const prompt = POLITICA + '\nConfiguración no crítica actual (mm, salvo velocidades): ' + JSON.stringify(actual) +
    '\nConversación reciente: ' + JSON.stringify(hist) + '\nMensaje actual del usuario: ' + texto;
  // gemini-2.x → thinkingBudget 0 ; gemini-3.x → thinkingLevel. Si da 400 se prueba la siguiente forma.
  let variantes = modelo.toLowerCase().startsWith('gemini-2') ? [{ thinkingBudget: 0 }, null] : [{ thinkingLevel: 'minimal' }, { thinkingLevel: 'low' }, null];
  if (PENSAR_OK.has(modelo)) { const k = PENSAR_OK.get(modelo); variantes = [k, ...variantes.filter((v) => JSON.stringify(v) !== JSON.stringify(k))]; }
  let ultimo = null, saturado = 0;
  for (let i = 0; i < variantes.length;) {
    const pensar = variantes[i];
    const generationConfig = { responseMimeType: 'application/json', temperature: 0.35, maxOutputTokens: 1500 };
    if (pensar) generationConfig.thinkingConfig = pensar;
    const ctrl = new AbortController(), t = setTimeout(() => ctrl.abort(), timeoutMs);
    let r, cuerpo;
    try {
      r = await fetchImpl(`${BASE}/models/${encodeURIComponent(modelo)}:generateContent`, {
        method: 'POST', signal: ctrl.signal, headers: { 'Content-Type': 'application/json', 'x-goog-api-key': clave.trim() },
        body: JSON.stringify({ contents: [{ role: 'user', parts: [{ text: prompt }] }], generationConfig }),
      });
      cuerpo = await r.text();
    } catch (e) { clearTimeout(t); throw new Error(e?.name === 'AbortError' ? `Gemini tardó más de ${Math.round(timeoutMs / 1000)} s` : 'Sin conexión con Gemini: ' + (e?.message || e)); }
    clearTimeout(t);
    if (r.ok) {
      PENSAR_OK.set(modelo, pensar);
      const datos = JSON.parse(cuerpo);
      const crudo = (datos?.candidates?.[0]?.content?.parts || []).filter((p) => !p.thought).map((p) => p.text || '').join('').trim();
      let obj;
      try { obj = JSON.parse(crudo); } catch {
        const m = /\{[\s\S]*\}/.exec(crudo);
        if (!m) throw new Error('Gemini devolvió una respuesta vacía o cortada.');
        obj = JSON.parse(m[0]);
      }
      if (!obj || typeof obj !== 'object' || Array.isArray(obj)) throw new Error('Gemini no devolvió un objeto válido.');
      const actions = obj.actions ?? [];
      if (!Array.isArray(actions)) throw new Error('El plan de acciones no es una lista.');
      return { reply: (typeof obj.reply === 'string' ? obj.reply : '').slice(0, 700).trim(), actions };
    }
    let msg = cuerpo;
    try { msg = JSON.parse(cuerpo).error?.message || cuerpo; } catch { /* texto */ }
    ultimo = new Error(`${r.status} ${msg}`.slice(0, 300));
    if (pensar && (r.status === 400 || /thinking|budget/i.test(msg))) { i++; continue; }
    if (saturado < 1 && [429, 503].includes(r.status)) { saturado++; await new Promise((ok) => setTimeout(ok, 1000)); continue; }
    throw ultimo;
  }
  throw ultimo;
}

// ---------------- respuestas locales (sin Gemini) ----------------
export function respuestaLocal(texto) {
  const n = normalize(texto).replace(/^[¡!¿? .]+|[¡!¿? .]+$/g, '');
  if (['como te llamas', 'tu nombre', 'quien eres', 'que eres'].some((t) => n.includes(t))) return 'Me llamo Miku. Soy la asistente del Plotter Braille: puedo conversar contigo y preparar tareas verificadas.';
  if (/\b(?:hola|holi|holaa|buenas|buenos dias|buenas tardes|buenas noches|hey)\b/.test(n)) return '¡Hola! Soy Miku, la asistente de tu Plotter Braille. Puedo preparar texto Braille, vistas previas y dibujos en relieve.';
  if (['de que trata el proyecto', 'acerca del proyecto', 'sobre el proyecto', 'como funciona el plotter', 'que hace el plotter'].some((t) => n.includes(t))) {
    return 'Es un plotter Braille y de dibujos en relieve: la app prepara texto y dibujos, valida la geometría y una FPGA Spartan-6 mueve los motores y el punzón.';
  }
  if (n.includes('gracias')) return '¡De nada! Estoy aquí para ayudarte con el plotter.';
  if (n.includes('como estas') || n.includes('que tal estas')) return '¡Estoy lista para ayudarte! ¿Preparamos algo en Braille o en relieve?';
  return 'Ahorita solo entiendo órdenes sencillas. Para conversación abierta, escribe tu clave de Gemini en las opciones.';
}

/** Texto corto de cada acción para el chat. */
export function describirAccion(a) {
  const d = {
    set_config: () => `${LAYOUT_FIELDS[a.key][0]} = ${a.value}`, star: () => `Estrella en relieve de ${a.size_mm} mm`,
    shape: () => `${a.figura[0].toUpperCase() + a.figura.slice(1)} en relieve de ${a.size_mm} mm`,
    braille: () => `Texto Braille: «${a.text.length > 60 ? a.text.slice(0, 57) + '…' : a.text}»`,
    preview_braille: () => 'Vista previa Braille', preview_relief: () => 'Vista previa del relieve',
    jog: () => `Mover X ${a.dx} mm, Y ${a.dy} mm (a la vez)`, go_home: () => 'Regresar al origen (0,0)',
    confirm_tool: () => 'Confirmar herramienta Braille', punch_test: () => `Prueba del punzón: ${a.times} disparo(s)`,
    set_origin: () => 'Fijar este punto como origen (0,0)', print_braille: () => 'Dejar lista la impresión Braille',
    print_relief: () => 'Dejar lista la impresión en relieve',
  }[a.type];
  return d ? d() : a.type;
}
