"""Base de datos SQLite de clientes, pólizas y pagos.

Uso desde la terminal:
    python base_datos.py              -> recordatorios (pagos vencidos y por vencer)
    python base_datos.py pagos        -> lista todos los pagos
    python base_datos.py pagado 12    -> marca el pago número 12 como pagado
    python base_datos.py resumen      -> muestra todo: clientes, pólizas, pagos y recordatorios
    python base_datos.py importar     -> carga a la base los JSON que ya están en resultados_json
"""
import os
import sys
import json
import sqlite3
import unicodedata
from contextlib import closing
from datetime import date, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.environ.get('POLIZAS_DB', os.path.join(BASE_DIR, 'polizas.db'))
DIAS_AVISO = 5  # se avisa de un pago cuando faltan 5 días o menos

# Días entre un pago y el siguiente. Regla de las aseguradoras: cada mes cuenta
# como 30 días (sin meses de 28/31 días, bisiestos ni festivos).
# None = un solo pago. El orden importa: "semianual" va antes que "anual".
FRECUENCIAS = {
    'semanal': 7,
    'mensual': 30,
    'bimestral': 60,
    'trimestral': 90,
    'semestral': 180,
    'semianual': 180,
    'anual': None,
    'contado': None,
    'exhibicion': None,
    'unica': None,
}


# ---------- Base de datos ----------
def conectar():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def crear_tablas(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS clientes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL UNIQUE
    );
    CREATE TABLE IF NOT EXISTS polizas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cliente_id INTEGER NOT NULL REFERENCES clientes(id),
        archivo_id TEXT NOT NULL UNIQUE,   -- id del PDF en Google Drive
        numero_poliza TEXT,
        aseguradora TEXT,
        tipo_seguro TEXT,
        vigencia_inicio TEXT,
        vigencia_fin TEXT,
        prima_total REAL,
        moneda TEXT,
        forma_pago TEXT,        -- método de pago: efectivo, tarjeta, transferencia...
        frecuencia_pago TEXT    -- cada cuánto se paga: mensual, trimestral...
    );
    CREATE TABLE IF NOT EXISTS pagos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        poliza_id INTEGER NOT NULL REFERENCES polizas(id),
        numero_pago INTEGER NOT NULL,
        fecha_vencimiento TEXT NOT NULL,
        monto REAL NOT NULL,
        pagado INTEGER NOT NULL DEFAULT 0
    );
    """)
    # Bases creadas antes de existir la columna frecuencia_pago: se le agrega
    columnas = [c['name'] for c in con.execute("PRAGMA table_info(polizas)")]
    if 'frecuencia_pago' not in columnas:
        con.execute("ALTER TABLE polizas ADD COLUMN frecuencia_pago TEXT")


# ---------- Cálculo de pagos ----------
def a_numero(valor):
    """Convierte '$12,500.00' o 12500 a número. Devuelve None si no se puede."""
    try:
        return float(str(valor).replace('$', '').replace(',', '').strip())
    except ValueError:
        return None


def _txt(valor):
    # Si la IA devuelve un diccionario o lista en vez de texto, se ignora
    return None if valor is None or isinstance(valor, (dict, list)) else str(valor)


def dias_entre_pagos(forma_pago):
    """Devuelve (reconocida, dias). dias=None significa un solo pago."""
    texto = unicodedata.normalize('NFD', str(forma_pago or '').lower())
    texto = ''.join(c for c in texto if unicodedata.category(c) != 'Mn')  # quita acentos
    for palabra, dias in FRECUENCIAS.items():
        if palabra in texto:
            return True, dias
    return False, None


def calcular_pagos(vigencia_inicio, vigencia_fin, prima_total, dias):
    """Devuelve una lista de [numero_pago, fecha 'AAAA-MM-DD', monto].
    El primer pago vence al inicio de la vigencia."""
    inicio = date.fromisoformat(vigencia_inicio)
    fin = date.fromisoformat(vigencia_fin)
    n = 1 if dias is None else max(1, round((fin - inicio).days / dias))
    monto = round(prima_total / n, 2)
    pagos = [[i + 1, (inicio + timedelta(days=(dias or 0) * i)).isoformat(), monto]
             for i in range(n)]
    pagos[-1][2] = round(prima_total - monto * (n - 1), 2)  # el último absorbe los centavos
    return pagos


# ---------- Guardar ----------
def guardar_poliza(archivo_id, datos):
    """Guarda cliente y póliza, y genera su calendario de pagos. Devuelve el id de la póliza."""
    prima = a_numero(datos.get('prima_total'))
    nombre = _txt(datos.get('contratante')) or _txt(datos.get('asegurado')) or 'SIN NOMBRE'
    poliza = {
        'archivo_id': archivo_id,
        'numero_poliza': _txt(datos.get('numero_poliza')),
        'aseguradora': _txt(datos.get('aseguradora')),
        'tipo_seguro': _txt(datos.get('tipo_seguro')),
        'vigencia_inicio': _txt(datos.get('vigencia_inicio')),
        'vigencia_fin': _txt(datos.get('vigencia_fin')),
        'prima_total': prima,
        'moneda': _txt(datos.get('moneda')),
        'forma_pago': _txt(datos.get('forma_pago')),
        'frecuencia_pago': _txt(datos.get('frecuencia_pago')),
    }

    with closing(conectar()) as con, con:
        crear_tablas(con)
        con.execute("INSERT OR IGNORE INTO clientes (nombre) VALUES (?)", (nombre,))
        poliza['cliente_id'] = con.execute(
            "SELECT id FROM clientes WHERE nombre = ?", (nombre,)).fetchone()['id']

        existente = con.execute(
            "SELECT id FROM polizas WHERE archivo_id = ?", (archivo_id,)).fetchone()
        if existente:  # el PDF ya estaba: se actualizan sus datos
            poliza_id = poliza['id'] = existente['id']
            con.execute("""UPDATE polizas SET cliente_id=:cliente_id, numero_poliza=:numero_poliza,
                           aseguradora=:aseguradora, tipo_seguro=:tipo_seguro,
                           vigencia_inicio=:vigencia_inicio, vigencia_fin=:vigencia_fin,
                           prima_total=:prima_total, moneda=:moneda, forma_pago=:forma_pago,
                           frecuencia_pago=:frecuencia_pago
                           WHERE id=:id""", poliza)
        else:
            poliza_id = con.execute("""INSERT INTO polizas
                (cliente_id, archivo_id, numero_poliza, aseguradora, tipo_seguro,
                 vigencia_inicio, vigencia_fin, prima_total, moneda, forma_pago, frecuencia_pago)
                VALUES (:cliente_id, :archivo_id, :numero_poliza, :aseguradora, :tipo_seguro,
                        :vigencia_inicio, :vigencia_fin, :prima_total, :moneda, :forma_pago, :frecuencia_pago)""",
                poliza).lastrowid

        if con.execute("SELECT 1 FROM pagos WHERE poliza_id=? AND pagado=1",
                       (poliza_id,)).fetchone():
            print("  $ Ya hay pagos marcados como pagados: no se recalcula el calendario")
            return poliza_id

        con.execute("DELETE FROM pagos WHERE poliza_id = ?", (poliza_id,))
        # La frecuencia sale de frecuencia_pago; si no vino, se intenta con forma_pago
        frecuencia = poliza['frecuencia_pago'] or poliza['forma_pago']
        reconocida, dias = dias_entre_pagos(frecuencia)
        if not reconocida:
            print(f"  $ No se encontró la frecuencia de pago (dice: {frecuencia}): no se generaron pagos")
            return poliza_id
        try:
            pagos = calcular_pagos(poliza['vigencia_inicio'], poliza['vigencia_fin'], prima, dias)
        except (TypeError, ValueError):
            print("  $ Faltan la vigencia o la prima total: no se generaron pagos")
            return poliza_id

        con.executemany(
            "INSERT INTO pagos (poliza_id, numero_pago, fecha_vencimiento, monto) VALUES (?, ?, ?, ?)",
            [(poliza_id, *p) for p in pagos])
        print(f"  $ Guardada en la base de datos con {len(pagos)} pago(s)")
        return poliza_id


# ---------- Consultas ----------
def consultar_pagos(condicion="1=1", params=()):
    with closing(conectar()) as con:
        crear_tablas(con)
        return con.execute(f"""
            SELECT pa.id, c.nombre, po.numero_poliza, pa.numero_pago,
                   pa.fecha_vencimiento, pa.monto, pa.pagado
            FROM pagos pa
            JOIN polizas po ON po.id = pa.poliza_id
            JOIN clientes c ON c.id = po.cliente_id
            WHERE {condicion}
            ORDER BY pa.fecha_vencimiento""", params).fetchall()


def pagos_por_vencer(dias=DIAS_AVISO):
    hoy = date.today()
    limite = hoy + timedelta(days=dias)
    return consultar_pagos("pa.pagado = 0 AND pa.fecha_vencimiento BETWEEN ? AND ?",
                           (hoy.isoformat(), limite.isoformat()))


def pagos_vencidos():
    return consultar_pagos("pa.pagado = 0 AND pa.fecha_vencimiento < ?",
                           (date.today().isoformat(),))


def marcar_pagado(pago_id):
    with closing(conectar()) as con, con:
        crear_tablas(con)
        return con.execute("UPDATE pagos SET pagado = 1 WHERE id = ?", (pago_id,)).rowcount


def importar_json():
    """Carga a SQLite los resultados que ya estaban en resultados_json (sin usar la IA)."""
    carpeta = os.path.join(BASE_DIR, 'resultados_json')
    nombres = sorted(n for n in os.listdir(carpeta) if n.endswith('.json')) \
        if os.path.isdir(carpeta) else []
    for nombre in nombres:
        print(f"  {nombre}")
        try:
            with open(os.path.join(carpeta, nombre), encoding='utf-8') as f:
                guardar_poliza(nombre[:-5], json.load(f)['datos'])  # el nombre es el id de Drive
        except Exception as e:
            print(f"  ! No se pudo importar: {e}")
    print(f"Archivos revisados: {len(nombres)}")


def mostrar(filas, vacio):
    if not filas:
        print(f"  {vacio}")
    for f in filas:
        pagado = " | PAGADO" if f['pagado'] else ""
        print(f"  [{f['id']}] {f['nombre']} | póliza {f['numero_poliza']} | pago {f['numero_pago']}"
              f" | vence {f['fecha_vencimiento']} | ${f['monto']:,.2f}{pagado}")


def resumen():
    with closing(conectar()) as con:
        crear_tablas(con)
        clientes = con.execute("SELECT id, nombre FROM clientes").fetchall()
        polizas = con.execute("""SELECT po.id, c.nombre, po.numero_poliza, po.aseguradora,
            po.vigencia_inicio, po.vigencia_fin, po.prima_total, po.frecuencia_pago
            FROM polizas po JOIN clientes c ON c.id = po.cliente_id""").fetchall()
    print("=" * 60 + "\n1. CLIENTES\n" + "=" * 60)
    for c in clientes:
        print(f"  [{c['id']}] {c['nombre']}")
    print("\n" + "=" * 60 + "\n2. PÓLIZAS\n" + "=" * 60)
    for p in polizas:
        prima = f"${p['prima_total']:,.2f}" if p['prima_total'] is not None else "sin prima"
        print(f"  [{p['id']}] {p['nombre']} | {p['aseguradora']} | póliza {p['numero_poliza']}"
              f" | {p['vigencia_inicio']} a {p['vigencia_fin']} | {prima} | pago {p['frecuencia_pago']}")
    print("\n" + "=" * 60 + "\n3. CALENDARIO DE PAGOS\n" + "=" * 60)
    mostrar(consultar_pagos(), "Todavía no hay pagos guardados.")
    print("\n" + "=" * 60 + "\n4. RECORDATORIOS\n" + "=" * 60)
    print("Pagos vencidos:")
    mostrar(pagos_vencidos(), "Ninguno.")
    print(f"Pagos que vencen en los próximos {DIAS_AVISO} días:")
    mostrar(pagos_por_vencer(), "Ninguno.")


if __name__ == '__main__':
    comando = sys.argv[1] if len(sys.argv) > 1 else 'recordatorios'
    if comando == 'recordatorios':
        print("=== PAGOS VENCIDOS ===")
        mostrar(pagos_vencidos(), "Ninguno.")
        print(f"\n=== PAGOS QUE VENCEN EN LOS PRÓXIMOS {DIAS_AVISO} DÍAS ===")
        mostrar(pagos_por_vencer(), "Ninguno.")
    elif comando == 'pagos':
        mostrar(consultar_pagos(), "Todavía no hay pagos guardados.")
    elif comando == 'resumen':
        resumen()
    elif comando == 'importar':
        importar_json()
    elif comando == 'pagado' and len(sys.argv) > 2:
        ok = marcar_pagado(int(sys.argv[2]))
        print("Pago marcado como pagado." if ok else "No existe un pago con ese número.")
    else:
        print(__doc__)
