// Extracción de texto (extraccion.py): PDF digital primero, OCR en español solo si hace falta.
// Tesseract.js y pdf.js se descargan de un CDN la primera vez que se usan.
const TESSERACT = 'https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js';
const PDFJS = 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/pdf.min.mjs';
const PDFJS_WORKER = 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/pdf.worker.min.mjs';

function cargarScript(src) {
  return new Promise((ok, mal) => {
    if (document.querySelector(`script[src="${src}"]`)) return ok();
    const s = Object.assign(document.createElement('script'), { src, async: true, crossOrigin: 'anonymous' });
    s.onload = ok; s.onerror = () => mal(new Error('No se pudo descargar el motor de OCR. Revisa tu conexión a internet.'));
    document.head.append(s);
  });
}

let trabajador = null;
async function ocr(imagen, progreso) {
  await cargarScript(TESSERACT);
  if (!trabajador) {
    progreso('Descargando el OCR en español (solo la primera vez)...');
    trabajador = await window.Tesseract.createWorker('spa', 1, {
      logger: (m) => { if (m.status === 'recognizing text') progreso(`Reconociendo texto: ${Math.round(m.progress * 100)} %`); },
    });
    await trabajador.setParameters({ tessedit_pageseg_mode: '6' });
  }
  const { data } = await trabajador.recognize(imagen);
  return (data.text || '').trim();
}

async function imagenReducida(archivo, maximo = 2800) {
  const bmp = await createImageBitmap(archivo, { imageOrientation: 'from-image' });
  const f = Math.min(1, maximo / Math.max(bmp.width, bmp.height));
  const c = document.createElement('canvas');
  c.width = Math.round(bmp.width * f); c.height = Math.round(bmp.height * f);
  const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
  g.drawImage(bmp, 0, 0, c.width, c.height);
  return c;
}

/** Devuelve {texto, aviso}. */
export async function extraerTexto(archivo, progreso = () => {}, maxPaginas = 12) {
  const esPdf = archivo.type === 'application/pdf' || /\.pdf$/i.test(archivo.name);
  if (!esPdf) {
    progreso('Preparando la imagen...');
    const texto = await ocr(await imagenReducida(archivo), progreso);
    if (!texto) throw new Error('No se encontró texto legible en la imagen.');
    return { texto, aviso: 'El OCR puede confundir ñ, números y signos. Verifica el texto antes de imprimir.' };
  }
  progreso('Abriendo el PDF...');
  const pdfjs = await import(PDFJS);
  pdfjs.GlobalWorkerOptions.workerSrc = PDFJS_WORKER;
  const doc = await pdfjs.getDocument({ data: await archivo.arrayBuffer() }).promise;
  const partes = []; let escaneadas = 0;
  const total = doc.numPages;
  for (let i = 1; i <= Math.min(total, maxPaginas); i++) {
    progreso(`Leyendo página ${i} de ${Math.min(total, maxPaginas)}...`);
    const pagina = await doc.getPage(i);
    const contenido = await pagina.getTextContent();
    let texto = contenido.items.map((it) => it.str + (it.hasEOL ? '\n' : '')).join('').trim();
    if (texto.length < 5) {
      const vp = pagina.getViewport({ scale: 2 });
      const c = document.createElement('canvas'); c.width = vp.width; c.height = vp.height;
      await pagina.render({ canvasContext: c.getContext('2d'), viewport: vp }).promise;
      texto = await ocr(c, progreso);
      escaneadas++;
    }
    if (texto) partes.push(texto);
  }
  if (!partes.length) throw new Error('No se pudo extraer texto de este PDF.');
  const avisos = [];
  if (total > maxPaginas) avisos.push(`Solo se leyeron las primeras ${maxPaginas} de ${total} páginas.`);
  if (escaneadas) avisos.push(`${escaneadas} página(s) escaneada(s) se leyeron con OCR: revisa el texto.`);
  return { texto: partes.join('\n\n'), aviso: avisos.join(' ') };
}
