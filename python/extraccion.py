"""Extracción de texto: PDF digital primero, OCR solo si hace falta."""
from pathlib import Path

def _ocr_image(image):
    try:
        import pytesseract
        return pytesseract.image_to_string(image,lang='spa',config='--psm 6').strip()
    except Exception as exc:
        raise RuntimeError('No se pudo ejecutar OCR en español. Instala Tesseract OCR y el paquete de idioma spa (spa.traineddata), además de pytesseract. Detalle: '+str(exc)) from exc


def extraer_texto(ruta, max_paginas=12):
    p=Path(ruta)
    if p.suffix.lower()!='.pdf':
        try:
            from PIL import Image,ImageOps
            with Image.open(p) as im:
                im=ImageOps.exif_transpose(im).convert('RGB')
                if max(im.size)>2800:im.thumbnail((2800,2800))
                texto=_ocr_image(im)
            if not texto:raise RuntimeError('No se encontró texto legible en la imagen.')
            return texto,'OCR puede confundir ñ, números y signos. Verifica el texto antes de imprimir.'
        except ImportError as exc:raise RuntimeError('Instala pillow y pytesseract.') from exc
    try:
        import fitz
    except ImportError as exc:raise RuntimeError('Instala pymupdf para leer PDF.') from exc
    partes=[];scanned=0
    with fitz.open(str(p)) as doc:
        total=len(doc)
        for i in range(min(total,max_paginas)):
            page=doc[i]
            texto=page.get_text('text').strip()
            if len(texto)<5:
                pix=page.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
                from PIL import Image
                im=Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
                texto=_ocr_image(im)
                scanned+=1
            if texto:partes.append(texto)
    if not partes:raise RuntimeError('No se pudo extraer texto de este PDF.')
    avisos=[]
    if total>max_paginas:avisos.append(f'El documento tiene {total} páginas; se importaron solo las primeras {max_paginas}.')
    if scanned:avisos.append(f'Se aplicó OCR a {scanned} página(s) sin texto digital suficiente; corrige posibles errores antes de imprimir.')
    return '\n\n'.join(partes),' '.join(avisos)
