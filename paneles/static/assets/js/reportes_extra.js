/* Reportes tabulares con filtros combinables, estadísticas y exportación (PDF / CSV). */
(function () {
    'use strict';
    var fuente = document.getElementById('reportesExtra');
    if (!fuente) return;
    var datos = JSON.parse(fuente.textContent);

    // Evita que Excel interprete como fórmula un texto escrito por un usuario.
    function celda(v) {
        var t = String(v);
        if (/^[=+\-@]/.test(t)) t = "'" + t;
        return '"' + t.replace(/"/g, '""') + '"';
    }
    function iso(t) {            // dd/mm/aaaa -> aaaa-mm-dd ('' si no es fecha)
        var m = /^(\d\d)\/(\d\d)\/(\d{4})$/.exec(t);
        return m ? m[3] + '-' + m[2] + '-' + m[1] : '';
    }
    function el(tag, texto, css) {
        var e = document.createElement(tag);
        if (texto) e.textContent = texto;
        if (css) e.style.cssText = css;
        return e;
    }
    function conteo(filas, col) {
        var c = {};
        filas.forEach(function (f) { c[f[col]] = (c[f[col]] || 0) + 1; });
        return Object.keys(c).map(function (k) { return [k, c[k]]; }).sort(function (a, b) { return b[1] - a[1]; });
    }

    document.querySelectorAll('[data-reporte]').forEach(function (tarjeta) {
        var clave = tarjeta.dataset.reporte, r = datos[clave];
        var caja = tarjeta.querySelector('.reporte-filtros'), resumen = tarjeta.querySelector('.reporte-resumen');
        var desglose = tarjeta.querySelector('.reporte-desglose'), canvas = tarjeta.querySelector('canvas'), grafico = null;
        caja.style.cssText = 'display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;margin:8px 0';
        var controles = [];

        var buscar = el('input'); buscar.type = 'search'; buscar.className = 'form-input'; buscar.placeholder = 'Buscar texto…';
        buscar.setAttribute('aria-label', 'Buscar en ' + r.titulo);
        caja.appendChild(buscar);

        r.filtros.forEach(function (col) {
            var g = el('label', r.columnas[col] + ' ', 'font-size:.8rem;font-weight:600'), s = el('select');
            s.className = 'form-input';
            s.add(new Option('Todos', ''));
            conteo(r.filas, col).map(function (p) { return p[0]; }).sort().forEach(function (v) { s.add(new Option(v, v)); });
            g.appendChild(el('br')); g.appendChild(s); caja.appendChild(g);
            controles.push({ col: col, sel: s });
        });
        var desde, hasta;
        if (r.fecha !== null) {
            [['Desde', 'd'], ['Hasta', 'h']].forEach(function (p) {
                var g = el('label', p[0] + ' ' + r.columnas[r.fecha].toLowerCase() + ' ', 'font-size:.8rem;font-weight:600'), i = el('input');
                i.type = 'date'; i.className = 'form-input';
                g.appendChild(el('br')); g.appendChild(i); caja.appendChild(g);
                if (p[1] === 'd') desde = i; else hasta = i;
            });
        }
        var limpiar = el('button', 'Limpiar'); limpiar.type = 'button'; limpiar.className = 'btn btn-sm btn-secondary';
        caja.appendChild(limpiar);

        function filtradas() {
            var q = buscar.value.trim().toLowerCase();
            return r.filas.filter(function (f) {
                if (q && f.join(' ').toLowerCase().indexOf(q) === -1) return false;
                if (!controles.every(function (c) { return !c.sel.value || String(f[c.col]) === c.sel.value; })) return false;
                if (r.fecha !== null && (desde.value || hasta.value)) {
                    var d = iso(f[r.fecha]);
                    if (!d || (desde.value && d < desde.value) || (hasta.value && d > hasta.value)) return false;
                }
                return true;
            });
        }

        function actualizar() {
            var filas = filtradas();
            resumen.textContent = filas.length + ' de ' + r.filas.length + ' registro(s)';
            desglose.textContent = '';
            r.filtros.forEach(function (col) {
                var top = conteo(filas, col).slice(0, 6).map(function (p) { return p[0] + ': ' + p[1]; }).join('  ·  ');
                if (top) desglose.appendChild(el('div', r.columnas[col] + ' → ' + top, 'font-size:.85rem'));
            });
            if (grafico) { grafico.destroy(); grafico = null; }
            if (window.Chart && filas.length && r.filtros.length) {
                var datosGraf = conteo(filas, r.filtros[0]).slice(0, 8);
                grafico = new window.Chart(canvas, {
                    type: 'bar',
                    data: { labels: datosGraf.map(function (p) { return p[0]; }),
                            datasets: [{ label: r.columnas[r.filtros[0]], data: datosGraf.map(function (p) { return p[1]; }), backgroundColor: '#0B5AA6' }] },
                    options: { maintainAspectRatio: false, plugins: { legend: { display: false } },
                               scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }
                });
            }
        }

        caja.addEventListener('input', actualizar);
        limpiar.addEventListener('click', function () {
            buscar.value = ''; if (desde) desde.value = hasta.value = '';
            controles.forEach(function (c) { c.sel.value = ''; });
            actualizar();
        });

        tarjeta.querySelectorAll('[data-formato]').forEach(function (boton) {
            boton.addEventListener('click', function () {
                var filas = filtradas();
                if (!filas.length) { window.alert('No hay registros con esos filtros.'); return; }
                var nombre = clave + '_' + new Date().toISOString().slice(0, 10);
                if (boton.dataset.formato === 'csv') {
                    var csv = [r.columnas].concat(filas).map(function (f) { return f.map(celda).join(';'); }).join('\r\n');
                    var a = document.createElement('a');
                    a.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }));
                    a.download = nombre + '.csv';
                    a.click();
                    URL.revokeObjectURL(a.href);
                    return;
                }
                var doc = new window.jspdf.jsPDF({ orientation: 'landscape' });
                doc.setFontSize(16);
                doc.text('Reporte de ' + r.titulo + ' — Donapp', 14, 15);
                doc.setFontSize(10);
                var aplicados = controles.filter(function (c) { return c.sel.value; })
                    .map(function (c) { return r.columnas[c.col] + ' = ' + c.sel.value; });
                if (desde && desde.value) aplicados.push('desde ' + desde.value);
                if (hasta && hasta.value) aplicados.push('hasta ' + hasta.value);
                doc.text('Generado: ' + new Date().toLocaleString('es-CO') + '  |  Registros: ' + filas.length + ' de ' + r.filas.length, 14, 22);
                doc.text('Filtros: ' + (aplicados.join('; ') || 'ninguno'), 14, 28);
                doc.autoTable({ startY: 33, head: [r.columnas], body: filas, styles: { fontSize: 8, cellPadding: 2 },
                                headStyles: { fillColor: [11, 90, 166] } });
                doc.save(nombre + '.pdf');
            });
        });
        actualizar();
    });
})();
