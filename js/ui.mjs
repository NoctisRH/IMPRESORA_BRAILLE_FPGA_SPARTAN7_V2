// Utilidades de interfaz accesible: anuncios (regiones vivas + voz), diálogos y registro.
export const $ = (sel, raiz = document) => raiz.querySelector(sel);
export const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];

/** Guía por voz con speechSynthesis (opcional; complementa al lector de pantalla). */
export class Locutor {
  constructor() {
    this.activo = false; this.velocidad = 1.1; this.vozNombre = null;
    this.disponible = typeof speechSynthesis !== 'undefined';
  }
  voces() {
    if (!this.disponible) return [];
    const todas = speechSynthesis.getVoices();
    const es = todas.filter((v) => v.lang?.toLowerCase().startsWith('es'));
    return es.length ? es : todas;
  }
  decir(texto, { interrumpir = false, forzar = false } = {}) {
    if (!this.disponible || (!this.activo && !forzar) || !texto) return;
    if (interrumpir) speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(texto);
    const voces = this.voces();
    const v = voces.find((x) => x.name === this.vozNombre) || voces.find((x) => /es[-_](MX|US|419)/i.test(x.lang)) || voces[0];
    if (v) { u.voice = v; u.lang = v.lang; } else u.lang = 'es-MX';
    u.rate = this.velocidad;
    speechSynthesis.speak(u);
  }
  callar() { if (this.disponible) speechSynthesis.cancel(); }
}
export const locutor = new Locutor();

let ultimo = '', ultimoT = 0;
/**
 * Anuncia un mensaje a lectores de pantalla y, si está activa, a la guía por voz.
 * urgente=true usa role=alert (interrumpe); se evita repetir el mismo texto en < 1.2 s.
 */
export function anunciar(texto, { urgente = false } = {}) {
  if (!texto) return;
  const t = performance.now();
  if (texto === ultimo && t - ultimoT < 1200) return;
  ultimo = texto; ultimoT = t;
  const region = document.getElementById(urgente ? 'anuncio-urgente' : 'anuncio-cortes');
  if (region) { region.textContent = ''; setTimeout(() => { region.textContent = texto; }, 40); }
  locutor.decir(texto, { interrumpir: urgente });
}

// ---------------- diálogos ----------------
const dlg = () => document.getElementById('dlg');

/**
 * Diálogo modal accesible. botones: [{texto, valor, clase}]. campos: [{id, etiqueta, valor, tipo}]
 * Devuelve {valor, campos:{id:valor}} o null si se cancela con Escape.
 */
export function dialogo({ titulo, texto = '', botones = [{ texto: 'Aceptar', valor: true, clase: 'primario' }], campos = [] }) {
  return new Promise((resolver) => {
    const d = dlg(), previo = document.activeElement;
    d.querySelector('#dlg-titulo').textContent = titulo;
    d.querySelector('#dlg-texto').textContent = texto;
    const zonaCampos = d.querySelector('#dlg-campos');
    zonaCampos.innerHTML = '';
    zonaCampos.classList.toggle('oculto', !campos.length);
    for (const c of campos) {
      const div = document.createElement('div'); div.className = 'campo';
      const lab = document.createElement('label'); lab.htmlFor = 'dlgc-' + c.id; lab.textContent = c.etiqueta;
      const inp = document.createElement('input'); inp.id = 'dlgc-' + c.id; inp.type = c.tipo || 'text'; inp.value = c.valor ?? '';
      if (c.paso) inp.step = c.paso;
      div.append(lab, inp); zonaCampos.append(div);
    }
    const pie = d.querySelector('#dlg-pie');
    pie.innerHTML = '';
    let enfocar = null;
    botones.forEach((b, i) => {
      const btn = document.createElement('button');
      btn.type = 'button'; btn.textContent = b.texto; if (b.clase) btn.className = b.clase;
      btn.addEventListener('click', () => cerrar(b.valor));
      pie.append(btn);
      if (b.enfoque || (!enfocar && i === botones.length - 1)) enfocar = btn;
    });
    const cerrar = (valor) => {
      const valores = Object.fromEntries(campos.map((c) => [c.id, d.querySelector('#dlgc-' + c.id).value]));
      d.close();
      d.removeEventListener('cancel', alCancelar);
      locutor.callar();
      previo?.focus?.();
      resolver(valor === null ? null : { valor, campos: valores });
    };
    const alCancelar = (e) => { e.preventDefault(); cerrar(null); };
    d.addEventListener('cancel', alCancelar);
    d.showModal();
    (campos.length ? d.querySelector('#dlgc-' + campos[0].id) : enfocar)?.focus();
    locutor.decir(`${titulo}. ${texto}`, { interrumpir: true });
  });
}

/** Confirmación Sí/No. El botón seguro (No) queda enfocado por defecto. */
export async function confirmar(titulo, texto, { si = 'Sí, continuar', no = 'No, cancelar' } = {}) {
  const r = await dialogo({ titulo, texto, botones: [{ texto: si, valor: true, clase: 'primario' }, { texto: no, valor: false, enfoque: true }] });
  return r?.valor === true;
}

export function avisar(titulo, texto) {
  anunciar(`${titulo}: ${texto}`, { urgente: true });
  return dialogo({ titulo, texto, botones: [{ texto: 'Entendido', valor: true, clase: 'primario' }] });
}

/** Pone texto en un elemento de estado con nivel visual (info, exito, error). */
export function estado(el, texto, nivel = 'info') {
  if (typeof el === 'string') el = document.getElementById(el);
  if (!el) return;
  el.textContent = texto;
  el.dataset.nivel = nivel;
}

export function descargar(nombre, contenido, tipo = 'text/plain') {
  const url = URL.createObjectURL(new Blob([contenido], { type: tipo + ';charset=utf-8' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: nombre });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export const leerArchivoTexto = (archivo) => archivo.text().then((t) => t.replace(/^﻿/, ''));
