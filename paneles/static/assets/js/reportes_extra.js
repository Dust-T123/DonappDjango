/* Reportes tabulares (usuarios, inventario, visitas, eventos, demanda) en PDF o CSV. */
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

    document.querySelectorAll('[data-reporte]').forEach(function (tarjeta) {
        var clave = tarjeta.dataset.reporte, r = datos[clave], sel = tarjeta.querySelector('select');
        sel.add(new Option('Todos', ''));
        Array.from(new Set(r.filas.map(function (f) { return f[r.filtro]; }))).sort()
            .forEach(function (v) { sel.add(new Option(v, v)); });

        tarjeta.querySelectorAll('[data-formato]').forEach(function (boton) {
            boton.addEventListener('click', function () {
                var filas = r.filas.filter(function (f) { return !sel.value || f[r.filtro] === sel.value; });
                if (!filas.length) { window.alert('No hay registros para este reporte.'); return; }
                var nombre = clave + '_' + new Date().toISOString().slice(0, 10);
                if (boton.dataset.formato === 'csv') {
                    var csv = [r.columnas].concat(filas).map(function (f) { return f.map(celda).join(';'); }).join('\r\n');
                    var a = document.createElement('a');
                    a.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }));
                    a.download = nombre + '.csv';
                    a.click();
                    URL.revokeObjectURL(a.href);
                    return;
                }
                var doc = new window.jspdf.jsPDF({ orientation: 'landscape' });
                doc.setFontSize(16);
                doc.text('Reporte de ' + r.titulo + ' — Donapp', 14, 15);
                doc.setFontSize(10);
                doc.text('Generado: ' + new Date().toLocaleString('es-CO') + '  |  Total: ' + filas.length, 14, 22);
                doc.autoTable({ startY: 27, head: [r.columnas], body: filas, styles: { fontSize: 8, cellPadding: 2 },
                                headStyles: { fillColor: [11, 90, 166] } });
                doc.save(nombre + '.pdf');
            });
        });
    });
})();
