/* Centro Donapp — guía de decisiones, avisos, gestión masiva, análisis y cargas.
 * Lo usan los tres roles. Las reglas viven en el servidor (core/decisiones.py): este archivo solo las muestra
 * y ayuda a cumplirlas. Funciona sobre los paneles existentes sin reemplazar sus scripts. */
(function () {
    'use strict';
    var C = window.DONAPP_CENTRO;
    if (!C) return;
    var STAFF = C.rol !== 'donante';
    var estado = { tab: 'guia', resumen: null, pend: null, cargaFile: null, credenciales: [] };

    // ── utilidades ───────────────────────────────────────────────────────────
    function $(s, r) { return (r || document).querySelector(s); }
    function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
    function esc(v) {
        return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    function csrf() { var m = $('meta[name="csrf-token"]'); return m ? m.content : ''; }
    function api(path, opts) {
        opts = opts || {};
        opts.credentials = 'same-origin';
        opts.headers = Object.assign({ 'X-CSRFToken': csrf(), 'X-Requested-With': 'XMLHttpRequest' }, opts.headers || {});
        return fetch(C.base + path, opts).catch(function () {
            throw { error: 'No se pudo conectar con el servidor: se cortó la conexión o el servidor se reinició mientras procesaba. Espera unos segundos, recarga la página (Ctrl+F5) y vuelve a intentarlo. Si se repite, el archivo puede ser demasiado grande (máximo 500 filas y 5 MB).' };
        }).then(function (r) {
            return r.json().then(function (j) { if (!r.ok) throw j; return j; },
                function () { throw { error: 'El servidor no respondió como se esperaba.' }; });
        });
    }
    function post(path, datos) {
        var f = datos instanceof FormData ? datos : (function () {
            var fd = new FormData();
            Object.keys(datos || {}).forEach(function (k) {
                [].concat(datos[k]).forEach(function (v) { fd.append(k, v); });
            });
            return fd;
        })();
        return api(path, { method: 'POST', body: f });
    }
    var ICONO = { critico: 'fa-circle-exclamation', aviso: 'fa-triangle-exclamation', info: 'fa-circle-info', ok: 'fa-circle-check',
                  exito: 'fa-circle-check', alerta: 'fa-circle-exclamation' };
    function icono(n) { return '<i class="fa-solid ' + (ICONO[n] || 'fa-circle-info') + '" aria-hidden="true"></i>'; }

    function toast(msg, nivel) {
        var t = document.createElement('div');
        t.className = 'centro-toast centro-' + (nivel || 'info');
        t.setAttribute('role', 'status');
        t.innerHTML = icono(nivel || 'info') + '<span>' + esc(msg) + '</span>';
        document.body.appendChild(t);
        setTimeout(function () { t.classList.add('out'); setTimeout(function () { t.remove(); }, 400); }, 6500);
    }

    function irATab(tab) {
        if (!tab) return;
        cerrar();
        if (typeof window.activarTab === 'function') { window.activarTab('#' + tab); return; }
        var base = location.pathname;
        location.href = base + '?tab=' + encodeURIComponent(tab);
    }

    // ── panel flotante ───────────────────────────────────────────────────────
    var TABS = [['guia', 'Qué hacer', 'fa-compass'], ['avisos', 'Avisos', 'fa-bell']];
    if (STAFF) TABS.push(['pendientes', 'Gestión masiva', 'fa-list-check'], ['analisis', 'Análisis', 'fa-chart-line'], ['cargas', 'Cargas', 'fa-file-arrow-up']);

    function montar() {
        var fab = document.createElement('button');
        fab.id = 'centro-fab'; fab.type = 'button';
        fab.setAttribute('aria-label', 'Abrir el Centro Donapp: qué hacer, avisos y gestión');
        fab.innerHTML = '<i class="fa-solid fa-compass" aria-hidden="true"></i><span class="centro-fab-txt">Centro</span><b id="centro-badge" hidden>0</b>';
        fab.addEventListener('click', abrir);
        document.body.appendChild(fab);

        var p = document.createElement('aside');
        p.id = 'centro-panel'; p.setAttribute('role', 'dialog'); p.setAttribute('aria-label', 'Centro Donapp'); p.hidden = true;
        p.innerHTML = '<header class="centro-head"><div><strong>Centro Donapp</strong><small id="centro-sub"></small></div>' +
            '<button type="button" class="centro-x" aria-label="Cerrar el Centro Donapp"><i class="fa-solid fa-xmark"></i></button></header>' +
            '<nav class="centro-tabs" role="tablist">' + TABS.map(function (t) {
                return '<button type="button" role="tab" data-tab="' + t[0] + '"><i class="fa-solid ' + t[2] + '" aria-hidden="true"></i> ' + t[1] + '<b data-badge="' + t[0] + '" hidden></b></button>';
            }).join('') + '</nav><div id="centro-body" class="centro-body" aria-live="polite"></div>';
        document.body.appendChild(p);
        $('.centro-x', p).addEventListener('click', cerrar);
        $$('.centro-tabs button', p).forEach(function (b) { b.addEventListener('click', function () { cambiarTab(b.dataset.tab); }); });
        document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { if (!$('#centro-modal').hidden) cerrarModal(); else cerrar(); } });

        var m = document.createElement('div');
        m.id = 'centro-modal'; m.hidden = true; m.setAttribute('role', 'dialog');
        m.innerHTML = '<div class="centro-modal-box"><button type="button" class="centro-x" aria-label="Cerrar"><i class="fa-solid fa-xmark"></i></button><div id="centro-modal-body"></div></div>';
        m.addEventListener('click', function (e) { if (e.target === m) cerrarModal(); });
        $('.centro-x', m).addEventListener('click', cerrarModal);
        document.body.appendChild(m);
    }
    function abrir() { $('#centro-panel').hidden = false; $('#centro-fab').classList.add('abierto'); cambiarTab(estado.tab); cargarResumen(); }
    function cerrar() { $('#centro-panel').hidden = true; $('#centro-fab').classList.remove('abierto'); }
    function cerrarModal() { $('#centro-modal').hidden = true; }
    function modal(html) { $('#centro-modal-body').innerHTML = html; $('#centro-modal').hidden = false; }
    function cambiarTab(t) {
        estado.tab = t;
        $$('#centro-panel .centro-tabs button').forEach(function (b) { b.classList.toggle('activa', b.dataset.tab === t); b.setAttribute('aria-selected', b.dataset.tab === t); });
        ({ guia: pintarGuia, avisos: pintarAvisos, pendientes: pintarPendientes, analisis: pintarAnalisis, cargas: pintarCargas })[t]();
    }
    function cuerpo(html) { $('#centro-body').innerHTML = html; }
    function error(e) { return '<div class="centro-vacio centro-critico">' + icono('critico') + ' ' + esc(typeof e === 'string' ? e : (e && (e.error || e.message)) || 'Ocurrió un error sin detalle del servidor. Revisa tu conexión e inténtalo de nuevo.') + '</div>'; }

    // ── resumen: guía + avisos ───────────────────────────────────────────────
    function cargarResumen() {
        return api('resumen/').then(function (r) {
            estado.resumen = r;
            var total = r.criticos + r.avisos.no_leidas;
            var b = $('#centro-badge'); b.hidden = !total; b.textContent = total > 99 ? '99+' : total;
            $('#centro-fab').classList.toggle('urgente', r.criticos > 0);
            var ba = $('[data-badge="avisos"]'); if (ba) { ba.hidden = !r.avisos.no_leidas; ba.textContent = r.avisos.no_leidas; }
            var bg = $('[data-badge="guia"]'); if (bg) { bg.hidden = !r.criticos; bg.textContent = r.criticos; }
            $('#centro-sub').textContent = r.prioridad ? 'Tu prioridad: ' + r.prioridad : (r.rol === 'administrador' ? 'Administrador' : 'Asistente');
            if (!$('#centro-panel').hidden) { if (estado.tab === 'guia') pintarGuia(); if (estado.tab === 'avisos') pintarAvisos(); }
            if (r.criticos && !sessionStorage.getItem('centro_avisado')) {
                sessionStorage.setItem('centro_avisado', '1');
                toast('Tienes ' + r.criticos + ' asunto(s) importante(s). Abre el Centro para ver qué hacer.', 'critico');
            }
            return r;
        }).catch(function () {});
    }

    function pintarGuia() {
        var r = estado.resumen;
        if (!r) { cuerpo('<div class="centro-vacio">Cargando…</div>'); return; }
        cuerpo('<p class="centro-intro">Esto es lo que el sistema recomienda hacer ahora, en orden de importancia.</p>' + r.guia.map(function (g, i) {
            return '<article class="centro-card centro-' + g.nivel + '">' + icono(g.nivel) + '<div><h4>' + esc(g.titulo) + '</h4>' +
                (g.detalle ? '<p>' + esc(g.detalle) + '</p>' : '') +
                (g.como ? '<p class="centro-como"><b>Cómo:</b> ' + esc(g.como) + '</p>' : '') +
                '<div class="centro-acciones">' + (g.tab && g.tab !== 'inicio' ? '<button type="button" class="btn btn-sm btn-primary" data-ir="' + esc(g.tab) + '">Ir ahí</button>' : '') +
                (g.accion === 'masivo' ? '<button type="button" class="btn btn-sm btn-secondary" data-masivo="1">Aprobar lo seguro</button>' : '') +
                '</div></div></article>';
        }).join(''));
        $$('#centro-body [data-ir]').forEach(function (b) { b.onclick = function () { irATab(b.dataset.ir); }; });
        $$('#centro-body [data-masivo]').forEach(function (b) { b.onclick = function () { cambiarTab('pendientes'); }; });
    }

    function pintarAvisos() {
        var r = estado.resumen;
        if (!r) { cuerpo('<div class="centro-vacio">Cargando…</div>'); return; }
        var items = r.avisos.items;
        cuerpo((items.length ? '<div class="centro-barra"><button type="button" class="btn btn-sm btn-secondary" id="centro-leer-todo">Marcar todo como leído</button></div>' : '') +
            (items.length ? items.map(function (n) {
                return '<article class="centro-card centro-' + n.nivel + (n.leida ? ' leida' : '') + '" data-aviso="' + n.id + '" data-enlace="' + esc(n.enlace) + '" tabindex="0">' + icono(n.nivel) +
                    '<div><h4>' + esc(n.titulo) + '</h4><p>' + esc(n.mensaje) + '</p><small>hace ' + esc(n.hace) + '</small></div></article>';
            }).join('') : '<div class="centro-vacio">' + icono('ok') + ' No tienes avisos. Aquí llegarán las novedades de tus donaciones, solicitudes y visitas.</div>'));
        var t = $('#centro-leer-todo');
        if (t) t.onclick = function () { post('leer/', { todas: 1 }).then(cargarResumen); };
        $$('#centro-body [data-aviso]').forEach(function (a) {
            var ir = function () { post('leer/', { ids: [a.dataset.aviso] }).then(cargarResumen); if (a.dataset.enlace) irATab(a.dataset.enlace); };
            a.onclick = ir; a.onkeydown = function (e) { if (e.key === 'Enter') ir(); };
        });
    }

    // ── bitácora del donante ─────────────────────────────────────────────────
    function bitacora(id) {
        modal('<div class="centro-vacio">Cargando bitácora…</div>');
        api('bitacora/' + id + '/').then(function (r) {
            var d = r.donante;
            modal('<h3><i class="fa-solid fa-clipboard-list"></i> Bitácora de ' + esc(d.nombre) + '</h3>' + fichaDonante(d) +
                '<div class="centro-linea">' + (r.linea_de_tiempo.length ? r.linea_de_tiempo.map(function (e) {
                    return '<div class="centro-ev centro-ev-' + esc(e.tipo) + '"><b>' + esc(e.fecha) + '</b> · ' + esc(e.tipo) +
                        (e.autor ? ' · ' + esc(e.autor) : '') + '<p>' + esc(e.texto) + '</p></div>';
                }).join('') : '<p class="centro-vacio">Sin movimientos todavía.</p>') + '</div>');
        }).catch(function (e) { modal(error(e)); });
    }
    function fichaDonante(d) {
        if (!d) return '';
        return '<div class="centro-ficha"><span class="centro-chip ' + (d.prioridad_verificada ? 'ok' : 'warn') + '">Prioridad: ' + esc(d.prioridad_texto) + '</span>' +
            '<span>Donaciones: <b>' + d.donaciones + '</b> (' + d.donaciones_aprobadas + ' aprobadas, ' + d.donaciones_rechazadas + ' rechazadas)</span>' +
            '<span>Solicitudes: <b>' + d.solicitudes + '</b> (' + d.solicitudes_pendientes + ' pend., ' + d.solicitudes_aprobadas + ' aprob., ' + d.solicitudes_completadas + ' entregadas, ' + d.solicitudes_rechazadas + ' rechaz.)</span>' +
            '<span>Visitas realizadas: <b>' + d.visitas_realizadas + '</b>' + (d.visita_activa ? ' · hay una en trámite' : '') + '</span>' +
            (d.excepciones ? '<span class="centro-chip warn">' + d.excepciones + ' excepción(es) autorizadas</span>' : '') + '</div>';
    }

    // ── asistente de decisión dentro de los modales de aprobación ────────────
    function evalBox(cfg) {
        var form = document.getElementById(cfg.form), sel = document.getElementById(cfg.select);
        if (!form || !sel || !cfg.id) return;
        var box = $('.centro-eval', form);
        if (!box) {
            box = document.createElement('div'); box.className = 'centro-eval'; box.setAttribute('aria-live', 'polite');
            var pie = $('.modal-footer', form);
            (pie || form).insertAdjacentElement(pie ? 'beforebegin' : 'beforeend', box);
        }
        box._cfg = cfg;
        if (!sel._centroBound) { sel._centroBound = true; sel.addEventListener('change', function () { refrescarEval(box); }); }
        if (cfg.extra) cfg.extra(form, box);
        refrescarEval(box);
    }
    function refrescarEval(box) {
        var cfg = box._cfg, sel = document.getElementById(cfg.select);
        var q = 'estado=' + encodeURIComponent(sel.value);
        var pr = $('[name="prioridad"]', box.closest('form')), ob = $('[name="observacion"]', box.closest('form')), fv = $('[name="fecha_vencimiento"]', box);
        if (pr) q += '&prioridad=' + encodeURIComponent(pr.value);
        if (ob) q += '&observacion=' + encodeURIComponent(ob.value);
        if (fv && fv.value) q += '&fecha_vencimiento=' + encodeURIComponent(fv.value);
        var guardado = { c: $('[name="confirmar"]', box), j: $('[name="justificacion_excepcion"]', box) };
        box.innerHTML = '<div class="centro-eval-carga">Analizando la decisión…</div>';
        api('evaluar/' + cfg.tipo + '/' + cfg.id + '/?' + q).then(function (ev) {
            var h = '<div class="centro-eval-titulo">' + icono('info') + ' Asistente de decisión</div>';
            if (ev.datos && ev.datos.donante) h += fichaDonante(ev.datos.donante) +
                '<button type="button" class="btn btn-sm btn-secondary" data-bit="' + ev.datos.donante.nombre + '" data-bid="' + (cfg.donanteId || '') + '"' + (cfg.donanteId ? '' : ' hidden') + '>Ver bitácora completa</button>';
            if (ev.datos && ev.datos.stock && ev.tipo === 'solicitud') {
                var s = ev.datos.stock;
                h += '<div class="centro-stock"><span>Pide <b>' + s.pedido + '</b></span><span>Stock apto <b class="' + (s.disponible >= s.pedido ? 'ok' : 'mal') + '">' + s.disponible + '</b></span>' +
                    (s.reservado ? '<span>Reservado <b>' + s.reservado + '</b></span>' : '') + (s.no_aptas ? '<span>No aptas <b class="mal">' + s.no_aptas + '</b></span>' : '') + '</div>';
            }
            [['bloqueos', 'No se puede continuar', 'critico'], ['excepciones', 'Requiere autorización de un administrador', 'aviso'],
             ['avisos', 'Revisa antes de confirmar', 'aviso'], ['infos', 'Para tener en cuenta', 'info']].forEach(function (g) {
                if (!ev[g[0]].length) return;
                h += '<div class="centro-bloque centro-' + g[2] + '"><b>' + g[1] + '</b><ul>' + ev[g[0]].map(function (x) {
                    return '<li>' + esc(x.mensaje) + (x.como ? '<br><small><b>Qué hacer:</b> ' + esc(x.como) + '</small>' : '') + '</li>';
                }).join('') + '</ul></div>';
            });
            if (ev.campos && ev.campos.pide_vencimiento)
                h += '<label class="centro-campo">Fecha de vencimiento del producto *<input type="date" name="fecha_vencimiento" class="form-input" required></label>';
            if (ev.requiere_confirmacion && !ev.bloqueos.length)
                h += '<label class="centro-check"><input type="checkbox" name="confirmar" value="1"> He leído las advertencias y confirmo que quiero continuar</label>';
            if (ev.requiere_excepcion && !ev.bloqueos.length)
                h += ev.es_admin ? '<label class="centro-campo">Justificación de la excepción (mín. 20 caracteres, queda en la bitácora) *<textarea name="justificacion_excepcion" class="form-input" rows="2" minlength="20" maxlength="300"></textarea></label>'
                    : '<p class="centro-nota">Pide a un administrador que autorice esta excepción, o realiza primero la visita domiciliaria.</p>';
            box.innerHTML = h;
            var nueva = { c: $('[name="confirmar"]', box), j: $('[name="justificacion_excepcion"]', box) };
            if (guardado.c && nueva.c) nueva.c.checked = guardado.c.checked;
            if (guardado.j && nueva.j) nueva.j.value = guardado.j.value;
            var fv2 = $('[name="fecha_vencimiento"]', box); if (fv2) fv2.addEventListener('change', function () { refrescarEval(box); });
            var bb = $('[data-bit]', box); if (bb && cfg.donanteId) bb.onclick = function () { bitacora(cfg.donanteId); };
            var enviar = $('button[type="submit"]', box.closest('form'));
            if (enviar) { enviar.disabled = !!ev.bloqueos.length && !ev.sin_cambio; enviar.title = enviar.disabled ? 'El sistema no permite esta acción: lee los motivos arriba.' : ''; }
        }).catch(function (e) { box.innerHTML = error(e); });
    }

    function envolver(nombre, hacer) {
        var original = window[nombre];
        if (typeof original !== 'function') return;
        window[nombre] = function (obj) { var r = original.apply(this, arguments); try { hacer(obj); } catch (e) { /* la ayuda nunca debe romper el modal */ } return r; };
    }
    function enganchar() {
        if (STAFF) {
            envolver('abrirModalDonacion', function (d) { evalBox({ tipo: 'donacion', id: d.idDonacion, form: 'formDonacion', select: 'don_estado', donanteId: d.idDonante }); });
            envolver('abrirModalSolicitud', function (s) { evalBox({ tipo: 'solicitud', id: s.idSolicitud, form: 'formSolicitud', select: 'sol_estado', donanteId: s.idSolicitante }); });
            envolver('abrirModalVisita', function (v) {
                if (!v.editable) { var b = $('#formVisita .centro-eval'); if (b) b.remove(); return; }
                evalBox({ tipo: 'visita', id: v.idVisita, form: 'formVisita', select: 'vis_estado', donanteId: null, extra: extraVisita });
            });
        } else {
            envolver('abrirModalEditarDonacion', function () { $$('#modalEditarDonacion select[name="idCategoria"]').forEach(aplicarCategoria); });
            envolver('abrirModalEditarSolicitud', function () { $$('#modalEditarSolicitud select[name="idCategoria"]').forEach(aplicarCategoria); });
        }
    }
    function extraVisita(form, box) {
        var sel = document.getElementById('vis_estado');
        var g = $('.centro-prio', form);
        if (!g) {
            g = document.createElement('div'); g.className = 'form-group centro-prio';
            g.innerHTML = '<label>Prioridad observada en la visita *</label><select name="prioridad" class="form-input"><option value="">Selecciona…</option>' +
                '<option value="urgente">Urgente</option><option value="alta">Alta</option><option value="media">Media</option><option value="baja">Baja</option></select>' +
                '<small class="form-hint">La prioridad solo vale cuando una visita realizada la verifica. Describe en la observación lo que viste.</small>';
            box.insertAdjacentElement('beforebegin', g);
            $('select', g).addEventListener('change', function () { refrescarEval(box); });
            var ob = $('[name="observacion"]', form); if (ob) { var t; ob.addEventListener('input', function () { clearTimeout(t); t = setTimeout(function () { refrescarEval(box); }, 500); }); }
        }
        var alternar = function () { g.style.display = sel.value === 'realizada' ? '' : 'none'; };
        if (!sel._centroPrio) { sel._centroPrio = true; sel.addEventListener('change', alternar); }
        alternar();
    }

    // ── donante: categoría → vencimiento y stock disponible ──────────────────
    function aplicarCategoria(sel) {
        var form = sel.closest('form'); if (!form) return;
        var opt = sel.options[sel.selectedIndex];
        var exige = !!opt && opt.dataset.venc === '1';
        var g = $('.grp-vencimiento', form);
        if (g) { g.style.display = exige ? '' : 'none'; var i = $('input', g); if (i) i.required = exige; }
        var hint = $('[data-stock-hint]', form);
        if (!hint) return;
        if (!sel.value) { hint.innerHTML = ''; return; }
        api('stock/?categoria=' + encodeURIComponent(sel.value)).then(function (r) {
            var lista = form.querySelector('datalist');
            if (lista) lista.innerHTML = r.articulos.map(function (a) { return '<option value="' + esc(a.articulo) + '">'; }).join('');
            hint.className = 'stock-hint ' + (r.articulos.length ? 'ok' : 'sin');
            hint.innerHTML = r.articulos.length
                ? icono('ok') + ' <b>Disponible ahora:</b> ' + r.articulos.slice(0, 6).map(function (a) { return esc(a.articulo) + ' (' + a.cantidad + ')'; }).join(', ') +
                  '. Elige uno en «Artículo del stock» para que tu solicitud se cruce con el inventario.'
                : icono('aviso') + ' Hoy no hay stock apto en <b>' + esc(r.categoria) + '</b>. Puedes registrar la solicitud: quedará en espera y te avisaremos cuando entre.';
        }).catch(function () {});
    }
    document.addEventListener('change', function (e) {
        if (e.target.matches && e.target.matches('select[name="idCategoria"]')) aplicarCategoria(e.target);
    });

    // ── gestión masiva ───────────────────────────────────────────────────────
    function pintarPendientes() {
        cuerpo('<div class="centro-vacio">Analizando todo lo pendiente…</div>');
        api('pendientes/').then(function (p) {
            estado.pend = p;
            var seccion = function (tipo, titulo, lista) {
                var seguras = lista.filter(function (x) { return x.estado === 'lista'; }).length;
                return '<section class="centro-sec" data-tipo="' + tipo + '"><h4>' + titulo + ' <small>(' + lista.length + ')</small></h4>' +
                    (lista.length ? '<div class="centro-barra">' +
                        '<button type="button" class="btn btn-sm btn-primary" data-modo="seguras"' + (seguras ? '' : ' disabled') + '><i class="fa-solid fa-wand-magic-sparkles"></i> Aprobar lo seguro (' + seguras + ')</button>' +
                        '<button type="button" class="btn btn-sm btn-secondary" data-accion="aprobada">Aprobar selección</button>' +
                        '<button type="button" class="btn btn-sm btn-secondary" data-accion="rechazada">Rechazar selección</button></div>' +
                        lista.map(function (x) {
                            return '<label class="centro-fila centro-est-' + x.estado + '"><input type="checkbox" value="' + x.id + '">' +
                                '<span class="centro-chip ' + (x.estado === 'lista' ? 'ok' : x.estado === 'bloqueada' ? 'mal' : 'warn') + '">' + ({ lista: 'Lista', aviso: 'Con avisos', excepcion: 'Requiere admin', bloqueada: 'Bloqueada' })[x.estado] + '</span>' +
                                '<span class="centro-fila-txt"><b>#' + x.id + '</b> ' + esc(x.titulo) + '<small>' + esc(x.persona) + ' · ' + esc(x.prioridad) +
                                (x.stock != null ? ' · stock ' + x.stock : '') + (x.vence ? ' · vence ' + esc(x.vence) : '') + '</small>' +
                                (x.razones.length ? '<em>' + x.razones.map(esc).join(' · ') + '</em>' : '') + '</span></label>';
                        }).join('') : '<p class="centro-vacio">Nada pendiente.</p>') + '</section>';
            };
            cuerpo('<p class="centro-intro">Todo lo pendiente, ordenado por prioridad <b>verificada</b>. «Aprobar lo seguro» solo aprueba lo que no tiene bloqueos ni advertencias, y re-evalúa el stock después de cada una.</p>' +
                '<div id="centro-resultado"></div>' +
                seccion('solicitud', 'Solicitudes', p.solicitudes) + seccion('donacion', 'Donaciones', p.donaciones) + seccion('visita', 'Visitas domiciliarias', p.visitas));
            $$('#centro-body .centro-sec').forEach(function (sec) {
                var tipo = sec.dataset.tipo;
                $$('[data-modo]', sec).forEach(function (b) { b.onclick = function () { ejecutarMasivo(tipo, 'aprobada', [], 'seguras'); }; });
                $$('[data-accion]', sec).forEach(function (b) {
                    b.onclick = function () {
                        var ids = $$('input:checked', sec).map(function (i) { return i.value; });
                        if (!ids.length) { toast('Marca al menos un elemento.', 'aviso'); return; }
                        ejecutarMasivo(tipo, b.dataset.accion, ids, 'seleccion');
                    };
                });
            });
        }).catch(function (e) { cuerpo(error(e)); });
    }
    function ejecutarMasivo(tipo, accion, ids, modo) {
        var datos = { tipo: tipo, accion: accion, modo: modo, ids: ids };
        if (modo === 'seleccion') {
            var avisos = $$('#centro-body .centro-sec[data-tipo="' + tipo + '"] .centro-est-aviso input:checked').length;
            if (accion === 'rechazada') {
                var m = prompt('Motivo del rechazo en lote (se envía a cada persona):');
                if (!m || m.trim().length < 5) { toast('El motivo es obligatorio (mínimo 5 caracteres).', 'aviso'); return; }
                datos.observacion = m.trim();
            }
            if (avisos && !confirm('Hay ' + avisos + ' elemento(s) con advertencias. ¿Confirmas que las revisaste y quieres continuar?')) return;
            if (avisos) datos.confirmar = 1;
        } else if (!confirm('El sistema aprobará todo lo que no tenga bloqueos ni advertencias, en orden de prioridad. ¿Continuar?')) return;
        post('masivo/', datos).then(function (r) {
            var h = '<div class="centro-card centro-' + (r.aplicadas.length ? 'ok' : 'aviso') + '">' + icono(r.aplicadas.length ? 'ok' : 'aviso') + '<div><h4>' + r.aplicadas.length + ' procesada(s), ' + r.omitidas.length + ' omitida(s)</h4>' +
                (r.omitidas.length ? '<ul>' + r.omitidas.slice(0, 12).map(function (o) { return '<li><b>#' + o.id + '</b>: ' + esc(o.motivo) + '</li>'; }).join('') + '</ul>' : '') + '</div></div>';
            pintarPendientes();
            setTimeout(function () { var z = $('#centro-resultado'); if (z) z.innerHTML = h; }, 700);
            cargarResumen();
        }).catch(function (e) { toast((e && e.error) || 'No se pudo procesar.', 'critico'); });
    }

    // ── análisis ─────────────────────────────────────────────────────────────
    function pintarAnalisis() {
        var cats = (estado.resumen && estado.resumen.categorias) || [];
        cuerpo('<p class="centro-intro">Consulta con filtros combinados para decidir con datos: demanda frente al stock, tasa de aprobación, prioridades.</p>' +
            '<form id="centro-filtros" class="centro-filtros">' +
            '<label>Qué ver<select name="tipo"><option value="solicitudes">Solicitudes</option><option value="donaciones">Donaciones</option><option value="visitas">Visitas</option><option value="stock">Stock</option></select></label>' +
            '<label>Estado<select name="estado"><option value="">Todos</option><option>pendiente</option><option>aprobada</option><option>rechazada</option><option>completada</option><option>cancelada</option><option value="apto">apto (stock)</option><option value="no_apto">no apto (stock)</option></select></label>' +
            '<label>Categoría<select name="categoria"><option value="">Todas</option>' + cats.map(function (c) { return '<option value="' + c.id + '">' + esc(c.nombre) + '</option>'; }).join('') + '</select></label>' +
            '<label>Prioridad<select name="prioridad"><option value="">Todas</option><option>urgente</option><option>alta</option><option>media</option><option>baja</option><option value="sin_verificar">sin verificar</option></select></label>' +
            '<label>Desde<input type="date" name="desde"></label><label>Hasta<input type="date" name="hasta"></label>' +
            '<label class="ancho">Buscar<input type="search" name="q" maxlength="80" placeholder="texto o persona"></label>' +
            '<div class="centro-barra"><button class="btn btn-primary btn-sm" type="submit">Consultar</button><a class="btn btn-secondary btn-sm" id="centro-csv" href="#">Exportar CSV</a></div></form><div id="centro-analisis"></div>');
        var f = $('#centro-filtros');
        var qs = function () { return new URLSearchParams(new FormData(f)).toString(); };
        f.onsubmit = function (e) { e.preventDefault(); consultar(qs()); };
        $('#centro-csv').onclick = function (e) { e.preventDefault(); location.href = C.base + 'analisis/?formato=csv&' + qs(); };
        consultar(qs());
    }
    function tabla(filas) {
        if (!filas.length) return '<p class="centro-vacio">Sin resultados con esos filtros.</p>';
        var cols = Object.keys(filas[0]);
        return '<div class="centro-tabla"><table><thead><tr>' + cols.map(function (c) { return '<th>' + esc(c.replace('_', ' ')) + '</th>'; }).join('') + '</tr></thead><tbody>' +
            filas.map(function (f) { return '<tr>' + cols.map(function (c) { return '<td>' + esc(f[c]) + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div>';
    }
    function consultar(qs) {
        var z = $('#centro-analisis'); z.innerHTML = '<div class="centro-vacio">Consultando…</div>';
        api('analisis/?' + qs).then(function (r) {
            var s = r.resumen;
            z.innerHTML = '<div class="centro-ficha"><span><b>' + s.total + '</b> registros</span>' + (s.unidades ? '<span><b>' + s.unidades + '</b> unidades</span>' : '') +
                (s.tasa_aprobacion != null ? '<span>Tasa de aprobación <b>' + s.tasa_aprobacion + '%</b></span>' : '') +
                Object.keys(s.por_estado).map(function (k) { return '<span class="centro-chip">' + esc(k) + ': ' + s.por_estado[k] + '</span>'; }).join('') + '</div>' +
                '<div class="centro-bloque centro-info"><b>Decisiones sugeridas</b><ul>' + r.recomendaciones.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul></div>' +
                (r.demanda_vs_stock.length ? '<h4>Demanda frente al stock</h4>' + tabla(r.demanda_vs_stock) : '') +
                '<h4>Detalle' + (r.truncado ? ' (primeras 300 filas; exporta el CSV para ver todo)' : '') + '</h4>' + tabla(r.filas);
        }).catch(function (e) { z.innerHTML = error(e); });
    }

    // ── cargas masivas ───────────────────────────────────────────────────────
    function pintarCargas() {
        var exp = ['usuarios', 'stock', 'no_aptos', 'donaciones', 'solicitudes'].map(function (t) {
            return '<a class="btn btn-sm btn-secondary" href="' + C.base + 'exportar/' + t + '/">' + t.replace('_', ' ') + ' (Excel)</a>';
        }).join(' ');
        cuerpo('<p class="centro-intro">Carga masiva e inicial de datos desde <b>Excel (.xlsx), CSV o PDF</b> con tablas: categorías, usuarios, stock, donaciones y solicitudes. Cada fila pasa por las mismas validaciones que los formularios.</p>' +
            '<div class="centro-barra"><a class="btn btn-sm btn-primary" href="' + C.base + 'plantilla/"><i class="fa-solid fa-download"></i> Descargar plantilla</a></div>' +
            '<form id="centro-carga" class="centro-filtros"><label class="ancho">Archivo<input type="file" name="archivo" accept=".xlsx,.csv,.pdf" required></label>' +
            '<label>Tipo<select name="tipo"><option value="">Detectar automáticamente</option><option value="categorias">Categorías</option><option value="usuarios">Usuarios</option><option value="stock">Stock inicial</option><option value="donaciones">Donaciones</option><option value="solicitudes">Solicitudes</option></select></label>' +
            '<div class="centro-barra"><button class="btn btn-secondary btn-sm" type="button" data-simular="1"><i class="fa-solid fa-flask"></i> Simular (no guarda)</button><button class="btn btn-primary btn-sm" type="button" data-simular="0">Cargar de verdad</button></div></form>' +
            '<div id="centro-carga-res"></div><h4>Exportar datos actuales</h4><div class="centro-barra">' + exp + '</div>');
        $$('#centro-carga [data-simular]').forEach(function (b) {
            b.onclick = function () {
                var f = $('#centro-carga'); if (!f.reportValidity()) return;
                var simular = b.dataset.simular === '1';
                if (!simular && !confirm('Se guardarán los datos válidos del archivo. ¿Ya lo simulaste y revisaste los errores?')) return;
                var fd = new FormData(f); fd.append('simular', simular ? '1' : '0');
                $('#centro-carga-res').innerHTML = '<div class="centro-vacio">Procesando el archivo…</div>';
                post('carga/', fd).then(function (r) { seguirCarga(r.trabajo, simular); }).catch(function (e) { $('#centro-carga-res').innerHTML = error(e); });
            };
        });
    }
    function seguirCarga(id, simular) {
        var caja = $('#centro-carga-res');
        (function ciclo() {
            api('carga/estado/' + id + '/').then(function (t) {
                if (t.estado === 'error') { caja.innerHTML = error(t.error || 'La carga falló sin detalle.'); return; }
                if (t.estado === 'terminado') { mostrarCarga(t.informe); if (!simular) cargarResumen(); return; }
                var pct = t.total ? Math.round(100 * t.hecho / t.total) : 0;
                caja.innerHTML = '<div class="centro-vacio">Procesando en segundo plano… ' + t.hecho + ' de ' + t.total + ' filas (' + pct + '%)' +
                    '<div style="background:#e5e7eb;border-radius:8px;height:10px;margin-top:8px"><div style="background:#2563eb;height:10px;border-radius:8px;width:' + pct + '%"></div></div>' +
                    '<small>Puedes esperar aquí; no cierres esta ventana hasta que termine.</small></div>';
                setTimeout(ciclo, 1000);
            }).catch(function (e) { caja.innerHTML = error(e); });
        })();
    }
    function mostrarCarga(r) {
        estado.credenciales = r.credenciales || [];
        $('#centro-carga-res').innerHTML = '<div class="centro-card centro-' + (r.total_errores ? 'aviso' : 'ok') + '">' + icono(r.total_errores ? 'aviso' : 'ok') + '<div><h4>' +
            (r.simulado ? 'Simulación: no se guardó nada. ' : 'Carga terminada. ') + r.total_creadas + ' fila(s) válidas, ' + r.total_errores + ' con error.</h4>' +
            (r.avisos || []).map(function (a) { return '<p>' + esc(a) + '</p>'; }).join('') +
            (r.correos_enviados ? '<p>✉ Se enviaron ' + r.correos_enviados + ' correo(s) con la contraseña temporal.</p>' : '') + (r.correos_fallidos ? '<p>⚠ ' + r.correos_fallidos + ' correo(s) no se pudieron enviar: descarga sus credenciales abajo.</p>' : '') +
            (r.automatizacion ? '<p>El sistema creó ' + r.automatizacion.visitas_creadas + ' visita(s) de verificación de prioridad automáticamente.</p>' : '') + '</div></div>' +
            r.hojas.map(function (h) {
                return '<section class="centro-sec"><h4>' + esc(h.tipo) + ' <small>' + h.creadas + ' ok · ' + h.errores + ' error(es) de ' + h.filas + '</small></h4>' +
                    '<div class="centro-tabla"><table><thead><tr><th>Fila</th><th>Resultado</th></tr></thead><tbody>' + h.detalle.map(function (d) {
                        return '<tr class="' + (d.ok ? 'ok' : 'mal') + '"><td>' + d.fila + '</td><td>' + (d.ok ? '✔ ' : '✖ ') + esc(d.mensaje) + '</td></tr>';
                    }).join('') + '</tbody></table></div></section>';
            }).join('') +
            (estado.credenciales.length && !r.simulado ? '<div class="centro-bloque centro-aviso"><b>Contraseñas sin enviar por correo</b><p>Se muestran solo ahora. Entrégalas a cada persona y pídele que la cambie en «Mi perfil».</p>' +
                '<button type="button" class="btn btn-sm btn-primary" id="centro-cred">Descargar credenciales (CSV)</button></div>' : '');
        var b = $('#centro-cred');
        if (b) b.onclick = function () {
            var csv = '\ufeffnombre,email,password_temporal\n' + estado.credenciales.map(function (c) { return [c.nombre, c.email, c.password].map(function (v) { return '"' + String(v).replace(/"/g, '""') + '"'; }).join(','); }).join('\n');
            var a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' })); a.download = 'credenciales_temporales.csv'; a.click();
        };
    }

    // ── arranque ─────────────────────────────────────────────────────────────
    window.DonappCentro = { abrir: abrir, cerrar: cerrar, bitacora: bitacora, refrescar: cargarResumen };
    function iniciar() {
        montar(); enganchar();
        cargarResumen();
        setInterval(function () { if (!document.hidden) cargarResumen(); }, 90000);
        $$('select[name="idCategoria"]').forEach(function (s) { if (s.value) aplicarCategoria(s); });
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
