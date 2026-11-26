"""Reglas fijas (sin IA) para leer vigencia, prima y frecuencia de pago.

La IA pequeña (llama3.2) a veces se equivoca en estos datos, que son justo los que
se usan para calcular los pagos. Aquí se buscan con reglas exactas y, si se
encuentran, mandan sobre lo que dijo la IA.
"""
import re

MESES = {'ene': 1, 'feb': 2, 'mar': 3, 'abr': 4, 'may': 5, 'jun': 6,
         'jul': 7, 'ago': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dic': 12}

FECHA = r'(\d{1,2})\s*[/ ]\s*(\d{1,2}|[A-Za-z]{3})\s*[/ ]\s*(20\d\d)'
FRECUENCIAS = ['semanal', 'mensual', 'bimestral', 'trimestral', 'semestral', 'anual', 'contado', 'unico']
ETIQUETAS_PRIMA = ['Prima anual total', 'Precio Total', 'Importe por Pagar',
                   'Importe Total a\\s+Pagar', 'IMPORTE TOTAL']


def _fecha(dia, mes, anio):
    mes = int(mes) if mes.isdigit() else MESES.get(mes.lower())
    return f"{int(anio):04d}-{mes:02d}-{int(dia):02d}" if mes else None


def _buscar_fecha(texto, etiquetas):
    m = re.search(rf'(?:{etiquetas})[^\d\n]{{0,45}}{FECHA}', texto, re.I)
    return _fecha(*m.groups()) if m else None


def vigencia(texto):
    inicio = _buscar_fecha(texto, r'inicio de vigencia|Desde las[^\n]{0,15}?del:?|Desde:|Desde las')
    fin = _buscar_fecha(texto, r'fin de vigencia|Hasta las[^\n]{0,15}?del:?|Hasta:|Hasta las')
    return inicio, fin


def prima_total(texto):
    for etiqueta in ETIQUETAS_PRIMA:
        m = re.search(rf'{etiqueta}[^\d\n]{{0,40}}?\$?\s*(\d[\d,]*\.\d{{2}})', texto, re.I | re.S)
        if m:
            return float(m.group(1).replace(',', ''))
    return None


def frecuencia(texto):
    for m in re.finditer(r'Frecuencia de pago|Forma de pago|Forma de:', texto, re.I):
        trozo = texto[m.end():m.end() + 350].lower().replace('í', 'i').replace('ú', 'u')
        encontrados = [(trozo.find(p), p) for p in FRECUENCIAS if p in trozo]
        if encontrados:
            palabra = min(encontrados)[1]
            return 'contado' if palabra in ('unico', 'anual') else palabra
    return None


def nombre(texto):
    for patron in (r'INFORMACI[ÓO]N DEL ASEGURADO\s*\n\s*([^\n]+)',
                   r'Nombre\s*:\s*([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ,.]{4,}?)(?:\s{3}|\n)'):
        m = re.search(patron, texto)
        if m:
            return re.sub(r'\s{2,}', ' ', m.group(1)).strip()
    return None


def completar(datos, texto):
    """Corrige los datos de la IA con lo que las reglas sí encuentran."""
    inicio, fin = vigencia(texto)
    reglas = {
        'vigencia_inicio': inicio,
        'vigencia_fin': fin,
        'prima_total': prima_total(texto),
        'frecuencia_pago': frecuencia(texto),
    }
    for campo, valor in reglas.items():
        if valor is not None:
            datos[campo] = valor
    # El nombre solo se toma de las reglas si la IA no dio un texto válido
    for campo in ('contratante', 'asegurado'):
        if not isinstance(datos.get(campo), str) or not datos[campo].strip():
            datos[campo] = nombre(texto) or datos.get(campo)
    return datos
