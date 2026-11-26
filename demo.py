"""Demo para la exposición: usa una base APARTE (demo.db), no toca polizas.db.
Ejecutar:  python demo.py
"""
import os
from datetime import date, timedelta
import base_datos as bd

bd.DB_FILE = os.path.join(bd.BASE_DIR, 'demo.db')
if os.path.exists(bd.DB_FILE):
    os.remove(bd.DB_FILE)

hoy = date.today()

print("\n=== 1. Ejemplo del profe: póliza trimestral, 15-ene-2026 a 15-ene-2027, $12,000 ===")
bd.guardar_poliza('demo-1', {
    'numero_poliza': 'DEMO-001', 'aseguradora': 'Aseguradora Demo', 'tipo_seguro': 'Auto',
    'contratante': 'Cliente Ejemplo', 'vigencia_inicio': '2026-01-15',
    'vigencia_fin': '2027-01-15', 'prima_total': 12000, 'moneda': 'MXN',
    'forma_pago': 'Tarjeta de crédito', 'frecuencia_pago': 'trimestral'})
bd.mostrar(bd.consultar_pagos("po.numero_poliza = 'DEMO-001'"), "Sin pagos")

print("\n=== 2. Póliza mensual que empezó hace 25 días (el siguiente pago vence en 5 días) ===")
inicio = hoy - timedelta(days=25)
bd.guardar_poliza('demo-2', {
    'numero_poliza': 'DEMO-002', 'aseguradora': 'Aseguradora Demo', 'tipo_seguro': 'Gastos médicos',
    'contratante': 'Maria Prueba', 'vigencia_inicio': inicio.isoformat(),
    'vigencia_fin': (inicio + timedelta(days=360)).isoformat(), 'prima_total': 6000,
    'moneda': 'MXN', 'forma_pago': 'Transferencia', 'frecuencia_pago': 'mensual'})
bd.mostrar(bd.consultar_pagos("po.numero_poliza = 'DEMO-002' AND pa.numero_pago <= 3"), "Sin pagos")

print("\n=== 3. Recordatorios (hoy:", hoy, ") ===")
print("Pagos vencidos:")
bd.mostrar(bd.pagos_vencidos(), "Ninguno.")
print(f"Pagos que vencen en los próximos {bd.DIAS_AVISO} días:")
bd.mostrar(bd.pagos_por_vencer(), "Ninguno.")

print("\n=== 4. Marcar como pagado el pago 1 y volver a ver los vencidos ===")
bd.marcar_pagado(1)
bd.mostrar(bd.pagos_vencidos(), "Ninguno.")

