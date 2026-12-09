/* Campos propios de cada categoría (talla, estado, tiempo de uso) en los formularios del donante. */
(function () {
    'use strict';
    var CAMPOS = JSON.parse(document.getElementById('camposCategoria').textContent);

    function pintar(form, valores) {
        var caja = form.querySelector('.grp-atributos'), sel = form.querySelector('[name="idCategoria"]');
        if (!caja || !sel) return;
        var lista = (CAMPOS[sel.value] || {})[caja.dataset.para] || [];
        caja.textContent = '';
        lista.forEach(function (c) {
            var grupo = document.createElement('div'), label = document.createElement('label'), s = document.createElement('select');
            grupo.className = 'form-group';
            label.textContent = c.etiqueta + (c.obligatorio ? ' *' : ' (opcional)');
            s.name = 'attr_' + c.nombre; s.className = 'form-input'; s.required = c.obligatorio;
            s.add(new Option('Selecciona…', ''));
            c.opciones.forEach(function (o) { s.add(new Option(o, o)); });
            s.value = (valores || {})[c.nombre] || '';
            label.appendChild(s); grupo.appendChild(label); caja.appendChild(grupo);
        });
    }

    document.addEventListener('change', function (e) {
        if (e.target.name === 'idCategoria') pintar(e.target.form);
    });
    window.DonappCampos = { pintar: pintar };
})();
