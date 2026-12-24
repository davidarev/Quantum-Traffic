// Idioma de la página: lo declara <html lang>, que es distinto en index.html (es) y en en/index.html.
import en from './ui.en.js';
import es from './ui.es.js';

const lang = document.documentElement.lang === 'en' ? 'en' : 'es';
export const t = { es, en }[lang];
export const locale = { es: 'es-ES', en: 'en-GB' }[lang];
