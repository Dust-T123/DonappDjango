/* Alerta antes de pasar algo a un estado final (después no se puede modificar). */
(function () {
    'use strict';
    var FINALES = ['rechazada', 'completada', 'cancelada', 'realizada', 'finalizado', 'cancelado'];

    function aceptar(valor) {
        return FINALES.indexOf(valor) === -1 || window.confirm('Vas a marcar este registro como «' + valor +
            '». Es un estado final: después NO podrás modificarlo. ¿Deseas continuar?');
    }
    // Fase de captura: se pregunta antes que cualquier otro manejador del envío.
    document.addEventListener('submit', function (e) {
        var sel = e.target.querySelector('select[name="estado"], select[name="estado_evento"]');
        if (sel && !aceptar(sel.value)) { e.preventDefault(); e.stopImmediatePropagation(); }
    }, true);
    window.confirmarEstadoEvento = function (sel) {
        if (aceptar(sel.value)) sel.form.submit(); else sel.value = sel.dataset.actual;
    };
})();
