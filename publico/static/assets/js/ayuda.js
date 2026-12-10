/* Centro de ayuda: buscador y saltos entre secciones (página pública y pestaña de los paneles). */
(function () {
  'use strict';
  var raiz = document.querySelector('[data-ay]');
  if (!raiz) return;
  var q = raiz.querySelector('#ay-q'), estado = raiz.querySelector('#ay-estado');
  var items = [].slice.call(raiz.querySelectorAll('.ay-item'));
  var secciones = [].slice.call(raiz.querySelectorAll('.ay-seccion'));
  var norm = function (t) { return (t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); };

  q.addEventListener('input', function () {
    var t = norm(q.value.trim()), n = 0;
    items.forEach(function (d) {
      var ok = !t || norm(d.textContent).indexOf(t) !== -1;
      d.hidden = !ok; if (ok) n++;
      d.open = !!t && ok;
    });
    secciones.forEach(function (s) { s.hidden = !!t && !s.querySelector('.ay-item:not([hidden])'); });
    estado.textContent = t
      ? (n ? n + ' resultado(s).' : 'No encontramos ese mensaje. Prueba con otra palabra o escribe a la Fundación.')
      : '';
  });

  // Los saltos no usan «#ancla»: en los paneles el # cambia de pestaña.
  raiz.addEventListener('click', function (e) {
    var b = e.target.closest('[data-ay-ir]');
    if (!b) return;
    var s = document.getElementById(b.getAttribute('data-ay-ir'));
    if (s) { s.scrollIntoView({ behavior: 'smooth', block: 'start' }); s.setAttribute('tabindex', '-1'); s.focus({ preventScroll: true }); }
  });
})();
