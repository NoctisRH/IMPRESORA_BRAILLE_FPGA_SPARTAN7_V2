// Configuración persistente en el navegador (equivale a ~/.plotter_braille_v7.json de la app Python).
import { MODOS, ORDENES } from './vectorizar.mjs';
import { validarGeometria } from './braille.mjs';

const CLAVE = 'plotter_braille_web_v48';

export const DEFAULTS = Object.freeze({
  ancho: 160, alto: 230, hoja_ancho: 160, hoja_alto: 230, margen_x: 10, margen_y: 10, separacion_puntos: 2.5, avance_celda: 6.0, avance_linea: 14.0,
  invertir_x: false, duracion_punzon: 12, recuperacion_punzon: 800, micropasos_x: 40, micropasos_y: 40,
  dib_servo_arriba: 45, dib_servo_contacto: 90, dib_servo_abajo: 94, dib_velocidad: 3, dib_detalle: 'medio',
  dib_modo: 'contorno limpio', dib_simplificacion: 0.12, dib_margen: 2, dib_hatch: 1.6, dib_umbral: 140,
  dib_pasos_relleno: 0.7, dib_orden: ORDENES[0], velocidad: 2, velocidad_braille: 3, velocidad_jog: 2, jog_mm: 1,
  dib_herramienta: 'relieve', dib_paso_relieve: 2.5, dib_margen_x: 15, dib_margen_y: 15,
});

export const OPCIONES = { dib_modo: MODOS, dib_orden: ORDENES };

/** Formatos de papel reales en mm (ancho × alto, vertical), como FORMATOS_PAPEL de Python. */
export const FORMATOS_PAPEL = {
  'Carta (US Letter)': [215.9, 279.4], 'Media carta (US Half Letter)': [139.7, 215.9], 'Oficio (México, 216 x 340 mm)': [216.0, 340.0],
  'Legal (US, 8.5 x 14 in)': [215.9, 355.6], A4: [210.0, 297.0], A5: [148.0, 210.0], A3: [297.0, 420.0],
  'Ejecutivo (US Executive)': [184.15, 266.7], 'Tabloide (US Tabloid)': [279.4, 431.8],
};

// La configuración anterior (V30) se conserva al actualizar la página.
function migrar() {
  try {
    const viejo = localStorage.getItem('plotter_braille_web_v30');
    if (viejo && !localStorage.getItem(CLAVE)) {
      const d = JSON.parse(viejo);
      if (!('hoja_ancho' in d)) { d.hoja_ancho = d.ancho; d.hoja_alto = d.alto; }
      localStorage.setItem(CLAVE, JSON.stringify(d));
    }
  } catch { /* sin almacenamiento */ }
}

export function cargar() {
  migrar();
  try {
    const datos = JSON.parse(localStorage.getItem(CLAVE) || '{}');
    return { ...DEFAULTS, ...Object.fromEntries(Object.entries(datos).filter(([k]) => k in DEFAULTS)) };
  } catch { return { ...DEFAULTS }; }
}

export function guardar(cfg) { localStorage.setItem(CLAVE, JSON.stringify(cfg)); }

/** Valida como guardar_config() de Python V48; lanza Error con el motivo. */
export function validar(c) {
  const num = (k) => { if (!Number.isFinite(c[k])) throw new Error(`Valor no numérico: ${k}`); return c[k]; };
  for (const k of ['separacion_puntos', 'avance_celda', 'avance_linea', 'margen_x', 'margen_y', 'ancho', 'alto', 'hoja_ancho', 'hoja_alto']) num(k);
  validarGeometria(geometria(c));
  if (!(num('micropasos_x') > 0 && num('micropasos_y') > 0)) throw new Error('Los micropasos/mm deben ser positivos.');
  for (const k of ['dib_servo_arriba', 'dib_servo_contacto', 'dib_servo_abajo']) if (!(num(k) >= 0 && c[k] <= 180)) throw new Error('Servo de dibujo fuera de 0–180°.');
  if (!(num('duracion_punzon') >= 1 && c.duracion_punzon <= 1500)) throw new Error('Punzón fuera de 1–1500 ms.');
  if (!(num('recuperacion_punzon') >= 100 && c.recuperacion_punzon <= 5000)) throw new Error('Espera tras el pulso: usa 100–5000 ms.');
  for (const k of ['velocidad', 'velocidad_braille', 'velocidad_jog', 'dib_velocidad']) if (!(Number.isInteger(c[k]) && c[k] >= 0 && c[k] <= 7)) throw new Error('Las velocidades deben ser de 0 a 7.');
  if (!(num('jog_mm') > 0)) throw new Error('El avance JOG debe ser positivo.');
  if (!(num('dib_paso_relieve') >= 0.5 && c.dib_paso_relieve <= 20)) throw new Error('Paso del relieve: usa 0.5–20 mm.');
  if (num('dib_margen_x') < 0 || num('dib_margen_y') < 0 || c.hoja_ancho - 2 * c.dib_margen_x <= 1 || c.hoja_alto - 2 * c.dib_margen_y <= 1) throw new Error('Los márgenes del relieve no dejan espacio en la hoja.');
}

/** Geometría para braille.mjs (V31+: origen arriba a la derecha de la hoja). */
export const geometria = (c) => ({
  separacion_puntos: c.separacion_puntos, avance_celda: c.avance_celda, avance_linea: c.avance_linea,
  margen_x: c.margen_x, margen_y: c.margen_y, ancho: c.ancho, alto: c.alto, hoja_ancho: c.hoja_ancho, hoja_alto: c.hoja_alto,
  invertir_x: !!c.invertir_x, origen_derecho: true, origen_superior: true,
});

/** Valores que usa la clase Maquina. */
export const paraMaquina = (c) => ({
  spm_x: c.micropasos_x, spm_y: c.micropasos_y, ancho: c.ancho, alto: c.alto, velocidad: c.velocidad,
  velocidad_braille: c.velocidad_braille, velocidad_jog: c.velocidad_jog, duracion_punzon: c.duracion_punzon,
  recuperacion_punzon: c.recuperacion_punzon, dib_servo_arriba: c.dib_servo_arriba, dib_servo_contacto: c.dib_servo_contacto,
  dib_servo_abajo: c.dib_servo_abajo, dib_velocidad: c.dib_velocidad,
});
