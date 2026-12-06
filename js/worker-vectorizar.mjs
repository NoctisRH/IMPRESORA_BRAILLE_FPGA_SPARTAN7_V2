// Web Worker: la vectorización corre fuera del hilo de la página para que nunca se congele.
import { vectorizar } from './vectorizar.mjs';

self.onmessage = ({ data }) => {
  const { id, imagen, parametros } = data;
  try {
    const t0 = performance.now();
    const r = vectorizar(imagen, parametros, (texto) => self.postMessage({ id, tipo: 'progreso', texto }));
    self.postMessage({ id, tipo: 'listo', ...r, ms: Math.round(performance.now() - t0) });
  } catch (e) {
    self.postMessage({ id, tipo: 'error', mensaje: e.message || String(e) });
  }
};
