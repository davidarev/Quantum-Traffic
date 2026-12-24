// Preferencia de idioma y selector, igual que en el portfolio. Script clásico en <head> (no módulo) para que
// la redirección ocurra antes del primer pintado; aparte del HTML porque la CSP no admite scripts en línea.
(() => {
  const PREF = 'lang'; // solo se escribe al usar el selector; entrar por un enlace a en/ no la cambia
  const FLAG = 'lang-flag';
  const FLAG_MS = 1100;
  const store = (area, f) => { try { return f(window[area]); } catch { return null; } };

  // Una URL en español con la preferencia «en» guardada lleva a la inglesa. Al volver atrás no, para no
  // atrapar al visitante.
  const back = performance.getEntriesByType('navigation')[0]?.type === 'back_forward';
  if (document.documentElement.lang === 'es' && !back && store('localStorage', (s) => s.getItem(PREF)) === 'en') {
    location.replace(`en/${location.search}${location.hash}`);
    return;
  }

  addEventListener('DOMContentLoaded', () => {
    const link = document.getElementById('lang-switch');
    const base = link.getAttribute('href');
    // Lleva a la sección que se está viendo, para no volver al principio al cambiar de idioma.
    const aim = () => {
      const seen = [...document.querySelectorAll('main section[id]')].filter((x) => x.getBoundingClientRect().top <= innerHeight / 3).at(-1);
      link.href = `${base}${location.search}${seen ? `#${seen.id}` : ''}`;
    };
    for (const name of ['pointerdown', 'focus', 'contextmenu', 'click']) link.addEventListener(name, aim);
    link.addEventListener('click', () => {
      store('localStorage', (s) => s.setItem(PREF, link.hreflang));
      store('sessionStorage', (s) => s.setItem(FLAG, '1'));
    });

    // Recién cambiado: primero la bandera del idioma nuevo y después su código.
    if (store('sessionStorage', (s) => s.getItem(FLAG))) {
      store('sessionStorage', (s) => s.removeItem(FLAG));
      link.classList.add('flag');
      // La cuenta empieza cuando la página ya se ha pintado: dibujar los mapas puede tardar.
      requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(() => link.classList.remove('flag'), FLAG_MS)));
    }
  });
})();
