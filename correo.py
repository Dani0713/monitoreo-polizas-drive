"""Envío de avisos por correo con Resend.

Variables de entorno (se definen en la terminal, NO en el código):
    $env:RESEND_API_KEY = "re_..."            llave de Resend
    $env:EMAIL_PRUEBA   = "tucorreo@..."      correo que recibe los avisos de prueba
    $env:EMAIL_REMITENTE = "..."              (opcional) por defecto usa onboarding@resend.dev

Uso desde la terminal:
    python correo.py            -> envía aviso de los pagos que vencen en 5 días
    python correo.py prueba     -> envía un aviso de prueba con el primer pago pendiente
"""
import os
import sys
from datetime import date
from html import escape

import requests

API_URL = 'https://api.resend.com/emails'
REMITENTE = os.environ.get('EMAIL_REMITENTE', 'Monitor de Pólizas <onboarding@resend.dev>')
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
         'septiembre', 'octubre', 'noviembre', 'diciembre']


def _fecha(texto):
    d = date.fromisoformat(texto)
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def _dinero(valor):
    return f"${valor:,.2f}"


def _cuando(dias):
    if dias < 0:
        return f"venció hace {-dias} día(s)"
    if dias == 0:
        return "vence hoy"
    return f"vence en {dias} día(s)"


def enviar(asunto, html):
    """Envía un correo a EMAIL_PRUEBA. Devuelve (ok, mensaje)."""
    llave = os.environ.get('RESEND_API_KEY')
    destino = os.environ.get('EMAIL_PRUEBA')
    if not llave or not destino:
        return False, "Falta definir RESEND_API_KEY y EMAIL_PRUEBA en la terminal."
    try:
        r = requests.post(API_URL, timeout=30,
                          headers={'Authorization': f'Bearer {llave}'},
                          json={'from': REMITENTE, 'to': [destino], 'subject': asunto, 'html': html})
    except requests.RequestException as e:
        return False, f"No se pudo conectar con Resend: {e}"
    if r.status_code >= 300:
        try:
            detalle = r.json().get('message', r.text)
        except ValueError:
            detalle = r.text
        return False, f"Resend rechazó el envío ({r.status_code}): {detalle}"
    return True, f"Correo enviado a {destino}"


def _plantilla(titulo, intro, filas, color):
    tabla = ''.join(
        f'<tr><td style="padding:8px 0;color:#6b7280;width:140px">{escape(k)}</td>'
        f'<td style="padding:8px 0;color:#111827;font-weight:600">{escape(str(v))}</td></tr>'
        for k, v in filas)
    return f"""
<div style="background:#f7f8fa;padding:32px 12px;font-family:Arial,Helvetica,sans-serif">
  <div style="max-width:520px;margin:auto;background:#ffffff;border:1px solid #e6e8ec;border-radius:10px;overflow:hidden">
    <div style="height:5px;background:{color}"></div>
    <div style="padding:28px">
      <div style="font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#6b7280">Monitor de Pólizas</div>
      <h2 style="margin:8px 0 12px;color:#111827;font-size:20px">{escape(titulo)}</h2>
      <p style="margin:0 0 18px;color:#374151;line-height:1.5">{intro}</p>
      <table style="width:100%;border-collapse:collapse;border-top:1px solid #e6e8ec;font-size:14px">{tabla}</table>
      <p style="margin:22px 0 0;color:#9ca3af;font-size:12px">Mensaje automático de prueba generado por el sistema de monitoreo de pólizas.</p>
    </div>
  </div>
</div>"""


def aviso_pago(p):
    """p: dict con nombre, numero_poliza, numero_pago, fecha_vencimiento, monto, dias."""
    dias = p['dias']
    vencido = dias < 0
    asunto = (f"Pago vencido de la póliza {p['numero_poliza']}" if vencido
              else f"Recordatorio: pago de la póliza {p['numero_poliza']} {_cuando(dias)}")
    intro = (f"Hola {escape(str(p['nombre']))}, el pago {p['numero_pago']} de tu póliza "
             f"<b>{escape(str(p['numero_poliza']))}</b> {_cuando(dias)}.")
    filas = [('Póliza', p['numero_poliza']), ('Aseguradora', p.get('aseguradora') or '—'),
             ('Pago número', p['numero_pago']), ('Fecha límite', _fecha(p['fecha_vencimiento'])),
             ('Monto', _dinero(p['monto']))]
    color = '#b91c1c' if vencido else '#b45309'
    return enviar(asunto, _plantilla('Aviso de pago' if not vencido else 'Pago vencido', intro, filas, color))


def aviso_vigencia(pol, dias):
    """pol: dict con nombre, numero_poliza, aseguradora, vigencia_fin."""
    asunto = f"Tu póliza {pol['numero_poliza']} {_cuando(dias)}"
    intro = (f"Hola {escape(str(pol['nombre']))}, tu póliza <b>{escape(str(pol['numero_poliza']))}</b> "
             f"{_cuando(dias)}. Contacta a tu agente para renovarla.")
    filas = [('Póliza', pol['numero_poliza']), ('Aseguradora', pol.get('aseguradora') or '—'),
             ('Fin de vigencia', _fecha(pol['vigencia_fin']))]
    return enviar(asunto, _plantilla('Vencimiento de póliza', intro, filas, '#1e40af'))


if __name__ == '__main__':
    import base_datos as bd
    hoy = date.today()
    modo = sys.argv[1] if len(sys.argv) > 1 else 'avisos'
    if modo == 'prueba':
        filas = [f for f in bd.consultar_pagos("pa.pagado = 0") if f['fecha_vencimiento']]
        filas = filas[:1]
    else:
        filas = bd.pagos_por_vencer()
    if not filas:
        print("No hay pagos para avisar.")
    for f in filas:
        pago = dict(f)
        pago['dias'] = (date.fromisoformat(pago['fecha_vencimiento']) - hoy).days
        ok, msg = aviso_pago(pago)
        print(("OK: " if ok else "ERROR: ") + msg)
