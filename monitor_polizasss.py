import os
import io
import re
import json

import requests
from pypdf import PdfReader
from google.oauth2 import service_account
from googleapiclient.discovery import build

from base_datos import guardar_poliza
from reglas import completar

# Lee las variables del archivo .env (si existe), así no hay que escribirlas en cada terminal
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))
except ImportError:
    pass

# ---------- Configuración ----------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICE_ACCOUNT_FILE = os.path.join(BASE_DIR, 'credentials.json')
ESTADO_FILE = os.path.join(BASE_DIR, 'estado_polizas.json')
RESULTADOS_DIR = os.path.join(BASE_DIR, 'resultados_json')
FOLDER_ID = '1ji5xsGV6cojdazW8HvgI12BS5RYsQcHT'
SCOPES = ['https://www.googleapis.com/auth/drive.readonly']

# La URL del servidor va en la variable de entorno OLLAMA_URL (no en el código)
OLLAMA_URL = os.environ.get('OLLAMA_URL', 'http://localhost:11434/api/generate')
MODELO = 'llama3.2'

PROMPT_VALIDACION = """Eres un clasificador de documentos. Te doy el texto de un PDF.
¿Es una póliza de seguro (o su carátula, endoso o renovación)?
Si es otro documento (factura, INE, recibo, contrato, cotización, tarea, examen, etc.), NO es póliza.
Responde SOLO con JSON: {"es_poliza": true o false, "tipo_documento": "texto corto"}"""

PROMPT_EXTRACCION = """Extrae los datos básicos de esta póliza de seguro a partir del texto.
Si un dato no aparece usa null, no inventes. Responde SOLO con JSON:
{"numero_poliza": null, "aseguradora": null, "tipo_seguro": null, "asegurado": null,
 "contratante": null, "vigencia_inicio": null, "vigencia_fin": null,
 "prima_total": null, "moneda": null, "forma_pago": null, "frecuencia_pago": null}
Reglas:
- contratante y asegurado: nombre completo de la persona o empresa (NUNCA el RFC, el código de cliente ni el nombre del agente).
- vigencia_inicio y vigencia_fin: fechas "Desde" y "Hasta" de la vigencia de la póliza, en formato AAAA-MM-DD
  (NO uses la fecha de emisión ni de expedición).
- prima_total: el importe que paga el cliente en el año, con recargos e IVA. Busca "Importe total a pagar",
  "Precio total", "Importe por pagar" o "Prima anual total", NO la "Prima neta". Pon solo el número, sin $ ni comas.
- forma_pago: método de pago (efectivo, tarjeta de crédito, transferencia, etc.).
- frecuencia_pago: cada cuánto se paga. Usa UNA de estas palabras: semanal, mensual, bimestral, trimestral,
  semestral, anual, contado. Si dice "pago único", "contado" o "anual", usa contado.
  "Alta", "renovación" o "producción nueva" NO son frecuencias."""


# ---------- Google Drive ----------
def get_drive_service():
    creds = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES
    )
    return build('drive', 'v3', credentials=creds)


def obtener_archivos_actuales(service):
    query = f"'{FOLDER_ID}' in parents and trashed = false and mimeType = 'application/pdf'"
    results = service.files().list(
        q=query, fields="files(id, name, modifiedTime, md5Checksum)"
    ).execute()
    return {
        item['id']: {
            'name': item['name'],
            'modifiedTime': item['modifiedTime'],
            'md5Checksum': item.get('md5Checksum', ''),
        }
        for item in results.get('files', [])
    }


def leer_texto_pdf(service, file_id):
    """Descarga el PDF de Drive y devuelve su texto."""
    pdf = service.files().get_media(fileId=file_id).execute()
    lector = PdfReader(io.BytesIO(pdf))
    try:
        # modo "layout": cada etiqueta queda en la misma línea que su valor
        paginas = [p.extract_text(extraction_mode="layout") or '' for p in lector.pages]
    except TypeError:  # pypdf viejo sin ese modo
        paginas = [p.extract_text() or '' for p in lector.pages]
    paginas = [re.sub(r'[ \t]{3,}', '   ', p) for p in paginas]  # quita espacios de sobra
    return '\n'.join(paginas).strip()


# ---------- Servidor Ollama ----------
def preguntar_a_ia(instruccion, texto):
    payload = {
        "model": MODELO,
        "prompt": f"{instruccion}\n\nTEXTO DEL DOCUMENTO:\n{texto[:12000]}",
        "stream": False,
        "format": "json",  # obliga a responder con JSON válido
        "options": {"num_ctx": 8192},
    }
    for intento in range(3):  # el modelo pequeño a veces devuelve un JSON mal formado
        respuesta = requests.post(OLLAMA_URL, json=payload, timeout=300)
        respuesta.raise_for_status()
        try:
            return json.loads(respuesta.json()['response'])
        except json.JSONDecodeError:
            print(f"  ~ JSON inválido, reintentando ({intento + 1}/3)")
    raise ValueError("La IA no devolvió un JSON válido")


def procesar_pdf(service, file_id, nombre):
    """Valida si es póliza; si lo es, extrae los datos, los guarda en JSON y en SQLite."""
    texto = leer_texto_pdf(service, file_id)
    if len(texto) < 50:
        print(f"  ! {nombre}: no se pudo leer texto (¿PDF escaneado?), se omite")
        return 'sin_texto'

    validacion = preguntar_a_ia(PROMPT_VALIDACION, texto[:3000])
    if str(validacion.get('es_poliza')).lower() != 'true':
        print(f"  - {nombre}: no es póliza, se deja en Drive")
        return 'no_poliza'

    datos = preguntar_a_ia(PROMPT_EXTRACCION, texto)
    datos = completar(datos, texto)  # vigencia, prima y frecuencia se corrigen con reglas fijas
    os.makedirs(RESULTADOS_DIR, exist_ok=True)
    with open(os.path.join(RESULTADOS_DIR, f"{file_id}.json"), 'w', encoding='utf-8') as f:
        json.dump({'archivo': nombre, 'datos': datos}, f, indent=4, ensure_ascii=False)
    print(f"  + {nombre}: póliza procesada")

    guardar_poliza(file_id, datos)  # cliente, póliza y calendario de pagos en SQLite
    return 'procesada'


# ---------- Estado ----------
def cargar_estado():
    if os.path.exists(ESTADO_FILE):
        with open(ESTADO_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def guardar_estado(estado):
    with open(ESTADO_FILE, 'w', encoding='utf-8') as f:
        json.dump(estado, f, indent=4, ensure_ascii=False)


# ---------- Flujo principal ----------
def detectar_cambios():
    service = get_drive_service()
    estado = cargar_estado()
    archivos = obtener_archivos_actuales(service)

    print("=== REPORTE DE SINCRONIZACIÓN DE PÓLIZAS ===")

    for file_id, datos in archivos.items():
        previo = estado.get(file_id)
        if previo is None:
            motivo = 'NUEVO'
        elif (datos['modifiedTime'] != previo['modifiedTime']
              or datos['md5Checksum'] != previo.get('md5Checksum', '')):
            motivo = 'ACTUALIZADO'
        elif previo.get('estado') in (None, 'error'):
            motivo = 'REINTENTO'
        else:
            continue  # ya analizado y sin cambios: no gasta tiempo

        print(f"{motivo}: {datos['name']}")
        try:
            resultado = procesar_pdf(service, file_id, datos['name'])
        except Exception as e:
            print(f"  ! Error en {datos['name']}: {e}")
            resultado = 'error'  # se reintenta en la próxima corrida

        estado[file_id] = {**datos, 'estado': resultado}
        guardar_estado(estado)  # guarda tras cada archivo: si cortas, no se pierde nada

    for file_id in list(estado):
        if file_id not in archivos:
            print(f"ELIMINADO: {estado[file_id]['name']}")
            del estado[file_id]
    guardar_estado(estado)


if __name__ == '__main__':
    detectar_cambios()

    