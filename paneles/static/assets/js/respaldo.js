/* Copia de seguridad: elegir secciones, incluir las que otras necesitan y habilitar la descarga. */
(function () {
  'use strict';
  var modal = document.getElementById('modalRespaldo');
  if (!modal) return;
  var form = document.getElementById('formRespaldo');
  var ops = [].slice.call(modal.querySelectorAll('.resp-op'));
  var enviar = document.getElementById('resp-enviar');
  var conf = document.getElementById('resp-conf');
  var conteo = document.getElementById('resp-conteo');
  var sinClaves = document.getElementById('resp-sinclaves');
  var porClave = {}, lanzador = null;
  ops.forEach(function (o) { porClave[o.querySelector('input').value] = o; });
  var caja = function (o) { return o.querySelector('input'); };
  var requeridas = function (o) { return (o.getAttribute('data-requiere') || '').split(' ').filter(Boolean); };

  // Una sección marcada necesita las que ya trae su descripción («Incluye también…»): se marcan solas.
  function resolver(origen) {
    ops.forEach(function (o) { if (caja(o).checked) requeridas(o).forEach(function (k) { if (porClave[k]) caja(porClave[k]).checked = true; }); });
    if (origen && !caja(origen).checked) {          // no se puede quitar lo que otra sección marcada necesita
      var k = caja(origen).value;
      var depende = ops.some(function (o) { return caja(o).checked && requeridas(o).indexOf(k) !== -1; });
      if (depende) caja(origen).checked = true;
    }
    actualizar();
  }

  function actualizar() {
    var marcadas = ops.filter(function (o) { return caja(o).checked; });
    var total = marcadas.reduce(function (n, o) { return n + (parseInt(o.getAttribute('data-registros'), 10) || 0); }, 0);
    ops.forEach(function (o) { o.classList.toggle('is-on', caja(o).checked); });
    conteo.textContent = marcadas.length
      ? marcadas.length + ' de ' + ops.length + ' secciones · ' + total.toLocaleString('es-CO') + ' registros'
      : 'Nada seleccionado';
    var hayUsuarios = caja(porClave.usuarios).checked;
    sinClaves.disabled = !hayUsuarios;
    if (!hayUsuarios) sinClaves.checked = false;
    enviar.disabled = !(marcadas.length && conf.checked);
  }

  ops.forEach(function (o) { caja(o).addEventListener('change', function () { resolver(o); }); });
  conf.addEventListener('change', actualizar);
  document.getElementById('resp-todo').addEventListener('click', function () { ops.forEach(function (o) { caja(o).checked = true; }); actualizar(); });
  document.getElementById('resp-nada').addEventListener('click', function () { ops.forEach(function (o) { caja(o).checked = false; }); actualizar(); });

  form.addEventListener('submit', function (e) {
    if (enviar.disabled) { e.preventDefault(); return; }
    enviar.disabled = true;                        // evita doble clic: solo se permite una copia por minuto
    enviar.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Generando…';
    setTimeout(function () { cerrarRespaldo(); }, 1500);
  });

  window.abrirRespaldo = function (origen) {
    lanzador = origen || document.activeElement;
    form.reset(); actualizar();
    enviar.innerHTML = '<i class="fa-solid fa-download"></i> Descargar copia';
    modal.style.display = 'flex';
    caja(ops[0]).focus();
  };
  window.cerrarRespaldo = function () {
    modal.style.display = 'none';
    if (lanzador && lanzador.focus) lanzador.focus();
  };
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && modal.style.display === 'flex') cerrarRespaldo(); });
  actualizar();
})();
