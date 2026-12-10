// Avisos de Teto, grabación de micrófono, dictado del navegador y transcripción con Gemini.

// ---------------- avisos de voz (Kasane Teto) ----------------
const SONIDOS = ['iniciando_grabacion', 'finalizando_grabacion', 'iniciando_impresion', 'impresion_terminada', 'cambio_de_hoja', 'reanudando_impresion'];
const cache = {};
export const avisos = {
  activo: true,
  /** Reproduce un aviso y resuelve cuando termina (o enseguida si está apagado o falla). */
  reproducir(nombre) {
    if (!this.activo || !SONIDOS.includes(nombre)) return Promise.resolve();
    const audio = cache[nombre] || (cache[nombre] = new Audio(`assets/voz/${nombre}.mp3`));
    audio.currentTime = 0;
    return new Promise((ok) => {
      const fin = () => { audio.removeEventListener('ended', fin); audio.removeEventListener('error', fin); ok(); };
      audio.addEventListener('ended', fin); audio.addEventListener('error', fin);
      audio.play().catch(fin);
      setTimeout(fin, 6000); // nunca bloquear la grabación por un audio
    });
  },
};

// ---------------- grabación WAV mono 16 kHz ----------------
export class GrabadorWav {
  constructor() { this.activo = false; }
  async iniciar() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    this.fuente = this.ctx.createMediaStreamSource(this.stream);
    this.proc = this.ctx.createScriptProcessor(4096, 1, 1);
    this.trozos = [];
    this.proc.onaudioprocess = (e) => this.trozos.push(new Float32Array(e.inputBuffer.getChannelData(0)));
    this.fuente.connect(this.proc); this.proc.connect(this.ctx.destination);
    this.activo = true;
  }
  /** Detiene y devuelve un Blob WAV PCM 16 bits mono 16 kHz. */
  async detener() {
    this.activo = false;
    try { this.proc.disconnect(); this.fuente.disconnect(); } catch { /* nada */ }
    this.stream.getTracks().forEach((t) => t.stop());
    const tasa = this.ctx.sampleRate;
    await this.ctx.close();
    const total = this.trozos.reduce((s, t) => s + t.length, 0);
    if (!total) throw new Error('No se recibieron muestras del micrófono.');
    const todo = new Float32Array(total);
    let o = 0; for (const t of this.trozos) { todo.set(t, o); o += t.length; }
    const factor = tasa / 16000, n = Math.floor(total / factor), pcm = new Int16Array(n);
    for (let i = 0; i < n; i++) {
      const a = Math.floor(i * factor), b = Math.min(total, Math.floor((i + 1) * factor));
      let s = 0; for (let k = a; k < b; k++) s += todo[k];
      const v = Math.max(-1, Math.min(1, s / Math.max(1, b - a)));
      pcm[i] = v < 0 ? v * 0x8000 : v * 0x7FFF;
    }
    return wav(pcm, 16000);
  }
}

function wav(pcm, tasa) {
  const b = new ArrayBuffer(44 + pcm.length * 2), v = new DataView(b);
  const txt = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  txt(0, 'RIFF'); v.setUint32(4, 36 + pcm.length * 2, true); txt(8, 'WAVE'); txt(12, 'fmt ');
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, tasa, true);
  v.setUint32(28, tasa * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); txt(36, 'data');
  v.setUint32(40, pcm.length * 2, true);
  new Int16Array(b, 44).set(pcm);
  return new Blob([b], { type: 'audio/wav' });
}

// ---------------- dictado del navegador (Web Speech API) ----------------
export const reconocimientoDisponible = () => typeof window !== 'undefined' && ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window);

export class DictadoNavegador {
  constructor() { this.activo = false; this.texto = ''; }
  iniciar(alParcial = () => {}) {
    const R = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!R) throw new Error('Este navegador no tiene dictado integrado. Usa Chrome o Edge, o elige Gemini.');
    this.rec = new R();
    this.rec.lang = 'es-MX'; this.rec.continuous = true; this.rec.interimResults = true;
    this.texto = ''; this.activo = true; this.error = null;
    this.rec.onresult = (e) => {
      let finales = '', parciales = '';
      for (let i = 0; i < e.results.length; i++) {
        const r = e.results[i];
        if (r.isFinal) finales += r[0].transcript; else parciales += r[0].transcript;
      }
      this.texto = finales;
      alParcial((finales + ' ' + parciales).trim());
    };
    this.rec.onerror = (e) => { this.error = e.error; };
    // Chrome corta tras silencios largos: reanudar mientras siga activo.
    this.rec.onend = () => { if (this.activo) { try { this.rec.start(); } catch { /* nada */ } } };
    this.rec.start();
  }
  detener() {
    this.activo = false;
    return new Promise((ok) => {
      if (!this.rec) return ok(this.texto);
      this.rec.onend = () => ok(this.texto.trim());
      try { this.rec.stop(); } catch { ok(this.texto.trim()); }
      setTimeout(() => ok(this.texto.trim()), 2500);
    });
  }
}

// ---------------- Gemini (API REST, igual que transcripcion_gemini.py) ----------------
const BASE = 'https://generativelanguage.googleapis.com/v1beta';
const INSTRUCCIONES = 'Transcribe fielmente este audio en español. Conserva palabras, nombres propios, números, tildes, letra ñ y puntuación natural. No traduzcas, no inventes, no resumas, no agregues explicaciones. Devuelve únicamente el texto transcrito.';

async function peticion(url, opciones, progreso, etapa) {
  for (let intento = 0; intento < 3; intento++) {
    const r = await fetch(url, opciones);
    if (r.ok) return r.json();
    const cuerpo = await r.text();
    const temporal = [429, 500, 502, 503, 504].includes(r.status);
    if (!temporal || intento === 2) {
      let msg = cuerpo;
      try { msg = JSON.parse(cuerpo).error?.message || cuerpo; } catch { /* texto */ }
      throw new Error(`Gemini ${r.status}: ${msg}`);
    }
    const espera = [2, 5][intento];
    progreso?.(`${etapa}: error temporal; reintento ${intento + 1}/2 en ${espera} s...`);
    await new Promise((ok) => setTimeout(ok, espera * 1000));
  }
  return null;
}

export async function modelosGemini(clave) {
  if (!clave?.trim()) throw new Error('Introduce tu clave API de Gemini para consultar los modelos.');
  const datos = await peticion(`${BASE}/models?pageSize=1000`, { headers: { 'x-goog-api-key': clave.trim() } }, null, 'Modelos');
  const nombres = (datos.models || [])
    .filter((m) => (m.supportedGenerationMethods || []).includes('generateContent'))
    .map((m) => m.name.replace(/^models\//, ''));
  const candidatos = nombres.filter((x) => x.startsWith('gemini-') && !['-image', 'embedding', '-tts', 'live'].some((t) => x.includes(t)));
  return [...candidatos, ...nombres.filter((x) => !candidatos.includes(x))];
}

const aBase64 = (blob) => new Promise((ok, mal) => {
  const r = new FileReader();
  r.onload = () => ok(String(r.result).split(',')[1]);
  r.onerror = () => mal(r.error);
  r.readAsDataURL(blob);
});

const TIPOS = { wav: 'audio/wav', mp3: 'audio/mpeg', m4a: 'audio/mp4', webm: 'audio/webm', flac: 'audio/flac', ogg: 'audio/ogg', aac: 'audio/aac' };

export async function transcribirGemini(blob, clave, modelo, progreso = () => {}, nombre = 'audio.wav') {
  if (!clave?.trim()) throw new Error('Introduce tu clave de Gemini.');
  modelo = (modelo || '').trim().replace(/^models\//, '');
  if (!modelo || modelo.toLowerCase().includes('live')) throw new Error('Selecciona un modelo Flash compatible con generateContent.');
  if (!blob.size) throw new Error('El archivo de audio está vacío.');
  if (blob.size > 14 * 1024 * 1024) throw new Error('El audio es demasiado grande para enviarlo desde el navegador (máximo 14 MB). Recórtalo o graba un fragmento más corto.');
  const ext = (nombre.split('.').pop() || '').toLowerCase();
  const mime = blob.type || TIPOS[ext] || 'audio/wav';
  progreso(`Enviando audio a ${modelo}...`);
  const cuerpo = { contents: [{ parts: [{ text: INSTRUCCIONES }, { inline_data: { mime_type: mime, data: await aBase64(blob) } }] }] };
  const datos = await peticion(`${BASE}/models/${encodeURIComponent(modelo)}:generateContent`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'x-goog-api-key': clave.trim() }, body: JSON.stringify(cuerpo),
  }, progreso, 'Transcripción');
  const texto = (datos?.candidates?.[0]?.content?.parts || []).map((p) => p.text || '').join('').trim();
  if (!texto) throw new Error('Gemini no devolvió texto. Comprueba el audio y el modelo.');
  return texto;
}
