import contextlib
import io
import json
import os
import secrets
import threading
from contextlib import closing
from datetime import date, datetime

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for

import base_datos as bd
import correo

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ESTADO_FILE = os.environ.get('ESTADO_POLIZAS', os.path.join(BASE_DIR, 'estado_polizas.json'))
MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)


# ---------- Formatos para las plantillas ----------
@app.template_filter('dinero')
def dinero(valor):
    return '—' if valor is None else f"${valor:,.2f}"


@app.template_filter('fecha')
def fecha(texto):
    try:
        d = date.fromisoformat(str(texto)[:10])
        return f"{d.day} {MESES[d.month - 1]} {d.year}"
    except ValueError:
        return texto or '—'


@app.template_filter('cuando')
def cuando(dias):
    if dias < 0:
        return f"Vencido hace {-dias} d"
    if dias == 0:
        return "Vence hoy"
    return f"Vence en {dias} d"


# ---------- Consultas ----------
def consultar(sql, params=()):
    with closing(bd.conectar()) as con:
        bd.crear_tablas(con)
        return [dict(r) for r in con.execute(sql, params).fetchall()]


def ejecutar(sql, params=()):
    with closing(bd.conectar()) as con, con:
        bd.crear_tablas(con)
        con.execute(sql, params)


def clasificar(pago):
    """Agrega los días que faltan y el estado del pago."""
    dias = (date.fromisoformat(pago['fecha_vencimiento']) - date.today()).days
    pago['dias'] = dias
    if pago['pagado']:
        pago['estado'] = 'pagado'
    elif dias < 0:
        pago['estado'] = 'vencido'
    elif dias <= bd.DIAS_AVISO:
        pago['estado'] = 'proximo'
    else:
        pago['estado'] = 'pendiente'
    return pago


def pagos(condicion="1=1", params=()):
    filas = consultar(f"""
        SELECT pa.id, pa.poliza_id, pa.numero_pago, pa.fecha_vencimiento, pa.monto, pa.pagado,
               c.nombre, po.numero_poliza, po.aseguradora
        FROM pagos pa
        JOIN polizas po ON po.id = pa.poliza_id
        JOIN clientes c ON c.id = po.cliente_id
        WHERE {condicion}
        ORDER BY pa.fecha_vencimiento, pa.numero_pago""", params)
    return [clasificar(f) for f in filas]


def polizas():
    filas = consultar("""
        SELECT po.*, c.nombre,
               (SELECT COUNT(*) FROM pagos WHERE poliza_id = po.id) AS total_pagos,
               (SELECT COUNT(*) FROM pagos WHERE poliza_id = po.id AND pagado = 1) AS pagados
        FROM polizas po JOIN clientes c ON c.id = po.cliente_id
        ORDER BY po.vigencia_fin DESC""")
    for p in filas:
        p['dias_vigencia'] = _dias(p['vigencia_fin'])
        p['vigente'] = p['dias_vigencia'] is not None and p['dias_vigencia'] >= 0
        p['avance'] = round(100 * p['pagados'] / p['total_pagos']) if p['total_pagos'] else 0
    return filas


def _dias(texto):
    try:
        return (date.fromisoformat(texto) - date.today()).days
    except (TypeError, ValueError):
        return None


def documentos():
    """Archivos de Drive que ya revisó el detector (viene de estado_polizas.json)."""
    if not os.path.exists(ESTADO_FILE):
        return []
    with open(ESTADO_FILE, encoding='utf-8') as f:
        estado = json.load(f)
    docs = [{'nombre': v.get('name', '?'), 'estado': v.get('estado', 'error'),
             'modificado': v.get('modifiedTime', '')[:10]} for v in estado.values()]
    return sorted(docs, key=lambda d: (d['estado'] != 'procesada', d['nombre'].lower()))


def volver():
    return redirect(request.form.get('next') or url_for('resumen'))


# ---------- Páginas ----------
@app.route('/')
def resumen():
    todos = pagos()
    pendientes = [p for p in todos if not p['pagado']]
    vencidos = [p for p in pendientes if p['estado'] == 'vencido']
    proximos = [p for p in pendientes if p['estado'] == 'proximo']
    atencion = proximos + sorted(vencidos, key=lambda p: p['dias'], reverse=True)[:6]
    docs = documentos()
    conteo = {'procesada': 0, 'no_poliza': 0, 'otros': 0}
    for d in docs:
        conteo[d['estado'] if d['estado'] in conteo else 'otros'] += 1
    return render_template(
        'resumen.html', pagina='resumen', hoy=date.today(),
        n_polizas=len(polizas()), n_clientes=len({p['nombre'] for p in polizas()}),
        por_cobrar=sum(p['monto'] for p in pendientes),
        n_vencidos=len(vencidos), n_proximos=len(proximos), atencion=atencion,
        docs=docs, conteo=conteo, aviso_dias=bd.DIAS_AVISO)


@app.route('/polizas')
def lista_polizas():
    return render_template('polizas.html', pagina='polizas', polizas=polizas())


@app.route('/poliza/<int:poliza_id>')
def detalle_poliza(poliza_id):
    pol = next((p for p in polizas() if p['id'] == poliza_id), None)
    if pol is None:
        return redirect(url_for('lista_polizas'))
    return render_template('poliza.html', pagina='polizas', p=pol,
                           pagos=pagos("pa.poliza_id = ?", (poliza_id,)))


@app.route('/pagos')
def lista_pagos():
    filtro = request.args.get('filtro', 'pendientes')
    todos = pagos()
    filtros = {
        'pendientes': [p for p in todos if not p['pagado']],
        'proximos': [p for p in todos if p['estado'] == 'proximo'],
        'vencidos': [p for p in todos if p['estado'] == 'vencido'],
        'pagados': [p for p in todos if p['pagado']],
        'todos': todos,
    }
    conteos = {k: len(v) for k, v in filtros.items()}
    return render_template('pagos.html', pagina='pagos', pagos=filtros.get(filtro, todos),
                           filtro=filtro, conteos=conteos, aviso_dias=bd.DIAS_AVISO)


@app.route('/drive')
def drive():
    return render_template('drive.html', pagina='drive', docs=documentos(), det=DETECTOR)


# ---------- Acciones ----------
@app.post('/pagos/<int:pago_id>/pagado')
def marcar_pago(pago_id):
    nuevo = 1 if request.form.get('valor') == '1' else 0
    ejecutar("UPDATE pagos SET pagado = ? WHERE id = ?", (nuevo, pago_id))
    flash("Pago marcado como pagado." if nuevo else "Pago marcado como pendiente.", 'ok')
    return volver()


@app.post('/pagos/<int:pago_id>/aviso')
def aviso_pago(pago_id):
    pago = next((p for p in pagos("pa.id = ?", (pago_id,))), None)
    if pago:
        ok, msg = correo.aviso_pago(pago)
        flash(msg, 'ok' if ok else 'error')
    return volver()


@app.post('/poliza/<int:poliza_id>/aviso')
def aviso_vigencia(poliza_id):
    pol = next((p for p in polizas() if p['id'] == poliza_id), None)
    if pol and pol['dias_vigencia'] is not None:
        ok, msg = correo.aviso_vigencia(pol, pol['dias_vigencia'])
        flash(msg, 'ok' if ok else 'error')
    return volver()


@app.post('/avisos')
def avisos_del_dia():
    lista = [p for p in pagos() if p['estado'] == 'proximo']
    if not lista:
        flash(f"No hay pagos que venzan en los próximos {bd.DIAS_AVISO} días.", 'info')
        return volver()
    enviados, ultimo_error = 0, None
    for p in lista:
        ok, msg = correo.aviso_pago(p)
        enviados += ok
        ultimo_error = None if ok else msg
    if ultimo_error:
        flash(ultimo_error, 'error')
    else:
        flash(f"Se enviaron {enviados} aviso(s).", 'ok')
    return volver()


# ---------- Detector de Drive (corre en segundo plano) ----------
DETECTOR = {'corriendo': False, 'log': '', 'inicio': None}


class _Registro(io.TextIOBase):
    def write(self, texto):
        DETECTOR['log'] += texto
        return len(texto)


def _correr_detector():
    try:
        import monitor_polizasss  # se importa aquí para no exigir Google al abrir la página
        with contextlib.redirect_stdout(_Registro()):
            monitor_polizasss.detectar_cambios()
        DETECTOR['log'] += "\nListo.\n"
    except Exception as e:  # noqa: BLE001
        DETECTOR['log'] += f"\nError: {e}\n"
    finally:
        DETECTOR['corriendo'] = False


@app.post('/drive/revisar')
def revisar_drive():
    if not DETECTOR['corriendo']:
        DETECTOR.update(corriendo=True, log='', inicio=datetime.now().strftime('%H:%M:%S'))
        threading.Thread(target=_correr_detector, daemon=True).start()
    return redirect(url_for('drive'))


@app.get('/drive/estado')
def estado_drive():
    return jsonify(corriendo=DETECTOR['corriendo'], log=DETECTOR['log'])


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
