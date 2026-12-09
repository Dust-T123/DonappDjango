/* Gestión de lotes dentro de la pestaña Stock (asistente y administrador). */
(function () {
    'use strict';
    var fuente = document.getElementById('camposStock');
    if (!fuente) return;
    var CATEGORIAS = JSON.parse(fuente.textContent);
    var form = document.getElementById('formLote');

    // Muestra solo lo que aplica a la categoría: vencimiento, talla, estado, tiempo de uso.
    function pintarCampos(idCategoria, valores) {
        var cat = CATEGORIAS[idCategoria] || { vence: false, campos: [] };
        var grupo = document.getElementById('lote_grp_venc'), fecha = form.elements.fecha_vencimiento;
        var verFecha = cat.vence || !!fecha.value;
        grupo.style.display = verFecha ? '' : 'none';
        fecha.required = cat.vence;
        var caja = document.getElementById('lote_atributos');
        caja.textContent = '';
        cat.campos.forEach(function (c) {
            var div = document.createElement('div'), label = document.createElement('label'), s = document.createElement('select');
            div.className = 'form-group';
            label.textContent = c.etiqueta + (c.obligatorio ? ' *' : ' (opcional)');
            s.name = 'attr_' + c.nombre; s.className = 'form-input'; s.required = c.obligatorio;
            s.add(new Option('Selecciona…', ''));
            c.opciones.forEach(function (o) { s.add(new Option(o, o)); });
            s.value = (valores || {})[c.nombre] || '';
            label.appendChild(s); div.appendChild(label); caja.appendChild(div);
        });
    }

    window.nuevoLote = function () {
        form.reset();
        form.action = form.dataset.agregar;
        document.getElementById('lote_titulo').textContent = 'Agregar producto al inventario';
        document.getElementById('lote_grp_categoria').style.display = '';
        form.elements.categoria.required = true;
        form.elements.cantidad.min = 1;
        pintarCampos('', {});
        abrirModal('modalLote');
    };

    window.editarLote = function (l) {
        form.reset();
        form.action = form.dataset.accion.replace('/0/accion/', '/' + l.id + '/editar/');
        document.getElementById('lote_titulo').textContent = 'Editar lote #' + l.id;
        document.getElementById('lote_grp_categoria').style.display = 'none';
        form.elements.categoria.required = false;
        form.elements.categoria.value = l.categoria || '';
        form.elements.descripcion.value = l.descripcion;
        form.elements.cantidad.min = 0;
        form.elements.cantidad.value = l.stock;
        form.elements.fecha_vencimiento.value = l.vence;
        pintarCampos(l.categoria, l.atributos);
        abrirModal('modalLote');
    };

    var TEXTOS = {
        no_apto: ['Marcar como no apto', 'Las unidades indicadas dejan de estar disponibles para entregar.'],
        reactivar: ['Volver a disponible', 'El lote podrá entregarse otra vez si no está vencido.'],
        baja: ['Dar de baja', 'Es definitivo: el lote sale del inventario y no se puede reabrir.']
    };

    window.accionLote = function (l, accion) {
        var f = document.getElementById('formAccionLote');
        f.reset();
        document.getElementById('accion_ids').textContent = '';
        f.action = form.dataset.accion.replace('/0/accion/', '/' + l.id + '/' + accion + '/');
        f.dataset.confirmar = accion === 'baja' ? '1' : '';
        document.getElementById('accion_titulo').textContent = TEXTOS[accion][0] + ' · lote #' + l.id;
        document.getElementById('accion_ayuda').textContent = l.descripcion + '. ' + TEXTOS[accion][1];
        var parcial = accion === 'no_apto';
        document.getElementById('accion_grp_cantidad').style.display = parcial ? '' : 'none';
        f.elements.cantidad.disabled = !parcial;
        f.elements.cantidad.max = l.stock;
        f.elements.cantidad.value = l.stock;
        abrirModal('modalAccionLote');
    };

    window.vistaStock = function (nombre) {
        document.querySelectorAll('.stock-panel').forEach(function (p) { p.style.display = p.id === 'stock-' + nombre ? '' : 'none'; });
        document.querySelectorAll('[data-vista]').forEach(function (b) {
            var activa = b.dataset.vista === nombre;
            b.classList.toggle('btn-primary', activa);
            b.classList.toggle('btn-secondary', !activa);
            b.setAttribute('aria-pressed', activa);
        });
    };

    form.elements.categoria.addEventListener('change', function () {
        form.elements.fecha_vencimiento.value = '';
        pintarCampos(this.value, {});
    });
    document.getElementById('formAccionLote').addEventListener('submit', function (e) {
        if (this.dataset.confirmar && !window.confirm('¿Confirmas la baja? No se puede deshacer.')) e.preventDefault();
    });
    // ── filtros y selección múltiple ──
    var filas = Array.from(document.querySelectorAll('#stock-lotes tbody tr[data-cat]'));
    var buscar = document.getElementById('buscarLote'), cat = document.getElementById('filtroCategoria'),
        cond = document.getElementById('filtroCondicion'), todos = document.getElementById('marcarTodos');

    function casilla(tr) { return tr.querySelector('.check-lote'); }
    function visibles() { return filas.filter(function (tr) { return tr.style.display !== 'none'; }); }
    function marcados() { return filas.filter(function (tr) { return casilla(tr).checked; }); }

    function contar() {
        var n = marcados().length, v = visibles();
        document.getElementById('conteoLotes').textContent = v.length + ' lote(s) · ' + n + ' seleccionado(s)';
        document.querySelectorAll('[data-bloque]').forEach(function (b) { b.disabled = !n; });
        var m = v.filter(function (tr) { return casilla(tr).checked; }).length;
        todos.checked = !!v.length && m === v.length;
        todos.indeterminate = m > 0 && m < v.length;
    }
    function filtrar() {
        var q = buscar.value.trim().toLowerCase();
        filas.forEach(function (tr) {
            var ver = (!q || tr.textContent.toLowerCase().indexOf(q) !== -1) &&
                (!cat.value || tr.dataset.cat === cat.value) &&
                (!cond.value || tr.dataset.estado.split(' ').indexOf(cond.value) !== -1);
            tr.style.display = ver ? '' : 'none';
            if (!ver) casilla(tr).checked = false;   // nunca se actúa sobre lo que no se ve
        });
        contar();
    }
    [buscar, cat, cond].forEach(function (c) { c.addEventListener('input', filtrar); });
    document.getElementById('limpiarFiltros').addEventListener('click', function () {
        buscar.value = cat.value = cond.value = '';
        filtrar();
    });
    todos.addEventListener('change', function () {
        visibles().forEach(function (tr) { casilla(tr).checked = todos.checked; });
        contar();
    });
    filas.forEach(function (tr) { casilla(tr).addEventListener('change', contar); });

    document.querySelectorAll('[data-bloque]').forEach(function (boton) {
        boton.addEventListener('click', function () {
            var accion = boton.dataset.bloque, f = document.getElementById('formAccionLote'), sel = marcados();
            f.reset();
            f.action = f.dataset.masivo.replace('/accion/', '/' + accion + '/');
            f.dataset.confirmar = accion === 'baja' ? '1' : '';
            var ids = document.getElementById('accion_ids');
            ids.textContent = '';
            sel.forEach(function (tr) {
                var h = document.createElement('input');
                h.type = 'hidden'; h.name = 'ids'; h.value = casilla(tr).value;
                ids.appendChild(h);
            });
            document.getElementById('accion_titulo').textContent = TEXTOS[accion][0] + ' · ' + sel.length + ' lote(s)';
            document.getElementById('accion_ayuda').textContent = TEXTOS[accion][1] + ' Se aplica a todas las unidades de cada lote.';
            document.getElementById('accion_grp_cantidad').style.display = 'none';
            f.elements.cantidad.disabled = true;
            abrirModal('modalAccionLote');
        });
    });
    contar();
    window.vistaStock(new URLSearchParams(window.location.search).get('vista') || 'inventario');
})();
