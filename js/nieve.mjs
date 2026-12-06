// Nieve animada ligera en la barra y el menú. Se pausa sola cuando la máquina trabaja,
// cuando la pestaña no está visible o si el sistema pide reducir el movimiento.
export class Nieve {
  constructor(canvas, cantidad, colores) {
    this.c = canvas; this.g = canvas.getContext('2d'); this.colores = colores;
    this.copos = Array.from({ length: cantidad }, () => this._nuevo(true));
    this.activa = true; this.pausada = false; this._ant = 0;
    this._cuadro = this._cuadro.bind(this);
    new ResizeObserver(() => this._medir()).observe(canvas);
    this._medir();
  }
  _nuevo(inicio) {
    return { x: Math.random(), y: inicio ? Math.random() : -0.05, r: 0.8 + Math.random() * 1.8, v: 10 + Math.random() * 22,
      f: Math.random() * 6.3, a: 3 + Math.random() * 8, k: Math.random() < 0.25, col: this.colores[Math.floor(Math.random() * this.colores.length)] };
  }
  _medir() {
    const dpr = window.devicePixelRatio || 1, r = this.c.getBoundingClientRect();
    this.w = r.width; this.h = r.height;
    this.c.width = Math.max(1, Math.round(r.width * dpr)); this.c.height = Math.max(1, Math.round(r.height * dpr));
    this.g.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  iniciar() { if (!this._id) this._id = requestAnimationFrame(this._cuadro); }
  detener() { cancelAnimationFrame(this._id); this._id = null; this.g.clearRect(0, 0, this.w, this.h); }
  _cuadro(t) {
    this._id = requestAnimationFrame(this._cuadro);
    const dt = Math.min(0.1, (t - (this._ant || t)) / 1000); this._ant = t;
    if (!this.activa || this.pausada || document.hidden) return;
    const { g, w, h } = this;
    g.clearRect(0, 0, w, h);
    for (const p of this.copos) {
      p.y += (p.v * dt) / Math.max(1, h);
      if (p.y > 1.05) Object.assign(p, this._nuevo(false));
      const x = p.x * w + Math.sin(t / 1250 + p.f) * p.a, y = p.y * h;
      g.strokeStyle = g.fillStyle = p.col;
      if (p.k) {
        const r = p.r * 2.2; g.lineWidth = 1; g.beginPath();
        for (let k = 0; k < 3; k++) { const a = (Math.PI * k) / 3, dx = Math.cos(a) * r, dy = Math.sin(a) * r; g.moveTo(x - dx, y - dy); g.lineTo(x + dx, y + dy); }
        g.stroke();
      } else { g.beginPath(); g.arc(x, y, p.r, 0, Math.PI * 2); g.fill(); }
    }
  }
}
