// Configuración persistente en el navegador (equivale a ~/.plotter_braille_v7.json de la app Python).
import { MODOS, ORDENES } from './vectorizar.mjs';

const CLAVE = 'plotter_braille_web_v30';

export const DEFAULTS = Object.freeze({
  ancho: 160, alto: 230, margen_x: 10, margen_y: 10, separacion_puntos: 2.5, avance_celda: 6.0, avance_linea: 10.0,
  invertir_x: false, duracion_punzon: 12, recuperacion_punzon: 800, micropasos_x: 40, micropasos_y: 40,
  dib_servo_arriba: 45, dib_servo_contacto: 90, dib_servo_abajo: 94, dib_velocidad: 3, dib_detalle: 'medio',
  dib_modo: 'contorno limpio', dib_simplificacion: 0.12, dib_margen: 2, dib_hatch: 1.6, dib_umbral: 140,
  dib_pasos_relleno: 0.7, dib_orden: ORDENES[0], velocidad: 2, velocidad_braille: 3, velocidad_jog: 2, jog_mm: 1,
});

export const OPCIONES = { dib_modo: MODOS, dib_orden: ORDENES };

export function cargar() {
  try {
    const datos = JSON.parse(localStorage.getItem(CLAVE) || '{}');
    return { ...DEFAULTS, ...Object.fromEntries(Object.entries(datos).filter(([k]) => k in DEFAULTS)) };
  } catch { return { ...DEFAULTS }; }
}

export function guardar(cfg) { localStorage.setItem(CLAVE, JSON.stringify(cfg)); }

/** Valida como guardar_config() de Python; lanza Error con el motivo. */
export function validar(c) {
  const num = (k) => { if (!Number.isFinite(c[k])) throw new Error(`Valor no numérico: ${k}`); return c[k]; };
  if (!(num('separacion_puntos') >= 2.3 && c.separacion_puntos <= 2.7)) throw new Error('Separación entre puntos: usa 2.3–2.7 mm.');
  if (!(num('avance_celda') >= 6.0 && c.avance_celda <= 6.6)) throw new Error('Avance entre celdas: usa 6.0–6.6 mm.');
  if (!(num('avance_linea') >= 10.0 && c.avance_linea <= 11.0)) throw new Error('Avance entre líneas: usa 10.0–11.0 mm.');
  if (!(num('ancho') > 0 && num('alto') > 0)) throw new Error('El área de trabajo debe ser positiva.');
  if (num('margen_x') < 0 || num('margen_y') < 0) throw new Error('Los márgenes no pueden ser negativos.');
  if (!(num('micropasos_x') > 0 && num('micropasos_y') > 0)) throw new Error('Los micropasos/mm deben ser positivos.');
  for (const k of ['dib_servo_arriba', 'dib_servo_contacto', 'dib_servo_abajo']) if (!(num(k) >= 0 && c[k] <= 180)) throw new Error('Servo de dibujo fuera de 0–180°.');
  if (!(num('duracion_punzon') >= 1 && c.duracion_punzon <= 1500)) throw new Error('Punzón fuera de 1–1500 ms.');
  if (!(num('recuperacion_punzon') >= 100 && c.recuperacion_punzon <= 5000)) throw new Error('Espera tras el pulso: usa 100–5000 ms.');
  for (const k of ['velocidad', 'velocidad_braille', 'velocidad_jog', 'dib_velocidad']) if (!(Number.isInteger(c[k]) && c[k] >= 0 && c[k] <= 7)) throw new Error('Las velocidades deben ser de 0 a 7.');
  if (!(num('jog_mm') > 0)) throw new Error('El avance JOG debe ser positivo.');
}

/** Geometría para braille.mjs (V30: origen derecho siempre activo). */
export const geometria = (c) => ({
  separacion_puntos: c.separacion_puntos, avance_celda: c.avance_celda, avance_linea: c.avance_linea,
  margen_x: c.margen_x, margen_y: c.margen_y, ancho: c.ancho, alto: c.alto, invertir_x: !!c.invertir_x, origen_derecho: true,
});

/** Valores que usa la clase Maquina. */
export const paraMaquina = (c) => ({
  spm_x: c.micropasos_x, spm_y: c.micropasos_y, ancho: c.ancho, alto: c.alto, velocidad: c.velocidad,
  velocidad_braille: c.velocidad_braille, velocidad_jog: c.velocidad_jog, duracion_punzon: c.duracion_punzon,
  recuperacion_punzon: c.recuperacion_punzon, dib_servo_arriba: c.dib_servo_arriba, dib_servo_contacto: c.dib_servo_contacto,
  dib_servo_abajo: c.dib_servo_abajo, dib_velocidad: c.dib_velocidad,
});
