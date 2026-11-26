# Monitor de Pólizas en Google Drive

Sistema en Python que vigila una carpeta de Google Drive con pólizas de seguro en PDF. Usa inteligencia artificial para saber cuáles archivos son pólizas, guarda sus datos en una base de datos, calcula el calendario de pagos y avisa 5 días antes de cada vencimiento. Incluye una página web para verlo todo y envío de avisos por correo.

> Proyecto del equipo **Python** · Licenciatura en Inteligencia de Negocios, UABC
> Integrantes: Brisa Isabel García Carbajal, Laura Daniela Sánchez Quezada, Daniel David Garcia Montiel

---

## ¿Qué hace?

1. **Detecta** los PDF nuevos, modificados o eliminados en una carpeta de Google Drive.
2. **Valida** con inteligencia artificial si cada PDF es una póliza de seguro. Si no lo es, lo deja en Drive sin analizarlo más.
3. **Extrae** los datos principales (número, aseguradora, cliente, vigencia, precio total y frecuencia de pago) y los entrega en formato JSON.
4. **Corrige** los datos más importantes con reglas fijas, porque el modelo de IA es pequeño y a veces se equivoca.
5. **Guarda** clientes, pólizas y pagos en una base de datos SQLite y **calcula** cada fecha de pago.
6. **Avisa** 5 días antes de cada vencimiento, en pantalla y por correo con Resend.
7. **Muestra** todo en una página web con resumen, pólizas, pagos y un botón para revisar Drive.

## Diagrama de flujo

```mermaid
flowchart TD
    A[Inicio: conectar a Google Drive<br/>permiso de solo lectura] --> B[Listar PDF de la carpeta]
    B --> C{¿Cambió respecto a<br/>estado_polizas.json?}
    C -- No --> Z[Se salta el archivo]
    C -- "Nuevo, modificado<br/>o con error previo" --> D[Descargar PDF y extraer texto con pypdf]
    D --> E{¿Tiene texto?}
    E -- No --> S[Estado: sin_texto]
    E -- Sí --> F[IA: ¿es una póliza?]
    F -- No --> N[Estado: no_poliza<br/>se deja en Drive]
    F -- Sí --> G[IA: extraer datos en JSON]
    G --> H[reglas.py corrige vigencia,<br/>precio y frecuencia]
    H --> I[(SQLite: cliente, póliza<br/>y calendario de pagos)]
    I --> J[Estado: procesada]
    J --> K[Revisar archivos eliminados de Drive]
    K --> L[Recordatorios y avisos por correo]
```

## Tecnologías

| Parte                   | Herramienta                                              |
| ----------------------- | -------------------------------------------------------- |
| Lenguaje                | Python 3.10 o superior (probado en 3.13)                 |
| Carpeta de PDF          | Google Drive API v3 con cuenta de servicio               |
| Lectura de PDF          | pypdf                                                    |
| Inteligencia artificial | Ollama con el modelo `llama3.2`, en un servidor propio |
| Base de datos           | SQLite                                                   |
| Página web             | Flask                                                    |
| Correos                 | Resend                                                   |
| Configuración          | python-dotenv (archivo `.env`)                         |

## Estructura del proyecto

```
monitoreo-polizas-drive/
├── monitor_polizasss.py   # Detector: revisa Drive, lee PDF y consulta a la IA
├── reglas.py            # Reglas fijas que corrigen vigencia, precio y frecuencia
├── base_datos.py        # SQLite, cálculo de pagos y recordatorios
├── correo.py            # Avisos por correo con Resend
├── app.py               # Página web (Flask)
├── templates/           # Pantallas HTML de la página web
├── demo.py              # Demostración sin Drive ni IA, con su propia base de datos
├── requirements.txt     # Dependencias
├── .env.example         # Ejemplo de configuración (copiar a .env)
└── .gitignore           # Archivos que no deben subirse
```

Archivos que se **generan** al usar el sistema (no se suben a GitHub):

| Archivo                 | Qué es                                           |
| ----------------------- | ------------------------------------------------- |
| `credentials.json`    | Llave de la cuenta de servicio de Google          |
| `.env`                | Dirección del servidor de IA y llaves            |
| `estado_polizas.json` | Libreta con los archivos que ya se revisaron      |
| `polizas.db`          | Base de datos SQLite                              |
| `resultados_json/`    | Un JSON por cada póliza con los datos extraídos |

---

## Instalación paso a paso

### 1. Clonar el repositorio y crear el entorno

```powershell
git clone https://github.com/Dani0713/monitoreo-polizas-drive.git
cd monitoreo-polizas-drive
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 2. Configurar Google Drive

1. En Google Cloud, activa la **Google Drive API**.
2. Crea una **cuenta de servicio** y descarga su llave en formato JSON.
3. Guarda esa llave en la carpeta del proyecto con el nombre `credentials.json`.
4. Comparte la carpeta de Drive con el correo de la cuenta de servicio (permiso de lector).
5. En `monitor_polizas.py`, cambia `FOLDER_ID` por el identificador de tu carpeta. Es la parte final de su dirección en Drive.

### 3. Configurar el archivo `.env`

Copia el ejemplo y llena tus datos:

```powershell
copy .env.example .env
```

| Variable            | Para qué sirve                                                                      |
| ------------------- | ------------------------------------------------------------------------------------ |
| `OLLAMA_URL`      | Dirección del servidor de IA, por ejemplo `http://TU_SERVIDOR:11434/api/generate` |
| `RESEND_API_KEY`  | Llave de Resend para enviar correos                                                  |
| `EMAIL_PRUEBA`    | Correo al que llegan los avisos de prueba                                            |
| `EMAIL_REMITENTE` | (Opcional) Remitente de los correos. Por defecto, `onboarding@resend.dev`          |

> **Importante:** el archivo `.env` y `credentials.json` nunca deben subirse a GitHub. Ya están incluidos en `.gitignore`.

---

## Cómo se usa

### Desde la terminal

| Comando                            | Qué hace                                                         |
| ---------------------------------- | ----------------------------------------------------------------- |
| `python monitor_polizas.py`      | Revisa la carpeta de Drive y procesa los PDF nuevos o modificados |
| `python base_datos.py`           | Muestra los pagos vencidos y los que vencen en 5 días            |
| `python base_datos.py pagos`     | Muestra todos los pagos guardados                                 |
| `python base_datos.py pagado 12` | Marca el pago número 12 como pagado                              |
| `python correo.py`               | Envía por correo los avisos de pagos que vencen en 5 días       |
| `python correo.py prueba`        | Envía un correo de prueba                                        |
| `python demo.py`                 | Demostración con datos de ejemplo, sin Drive ni servidor de IA   |

Mensajes que muestra el detector:

| Mensaje         | Significa                                                          |
| --------------- | ------------------------------------------------------------------ |
| `NUEVO`       | Es un archivo que no se había visto                               |
| `ACTUALIZADO` | El archivo cambió (fecha de modificación o huella MD5 distintas) |
| `REINTENTO`   | La vez anterior terminó en error y se intenta de nuevo            |
| `ELIMINADO`   | El archivo ya no está en la carpeta (papelera o borrado)          |

### Desde la página web

```powershell
python app.py
```

Abre `http://127.0.0.1:5000` en el navegador.

| Sección                    | Qué muestra                                                                     |
| --------------------------- | -------------------------------------------------------------------------------- |
| **Resumen**           | Pólizas detectadas, total por cobrar, pagos próximos y vencidos                |
| **Pólizas**          | Todas las pólizas; al abrir una se ve su calendario de pagos                    |
| **Pagos**             | Calendario con filtros; permite marcar pagos y enviar avisos por correo          |
| **Detector de Drive** | Botón "Revisar Drive ahora" con la actividad en vivo y los documentos revisados |

---

## Cómo funciona por dentro

### Detección de cambios

El programa guarda en `estado_polizas.json` el identificador, la fecha de modificación y la huella MD5 de cada PDF, junto con su estado: `procesada`, `no_poliza`, `sin_texto` o `error`. Así solo procesa lo que cambió y no repite trabajo. El estado se guarda después de cada archivo, así que si el programa se detiene no se pierde lo ya hecho.

### Inteligencia artificial y reglas

La IA hace dos llamadas por póliza: una para validar que es póliza y otra para extraer los datos en JSON. Si la respuesta llega mal escrita, la llamada se repite hasta tres veces. Después, `reglas.py` vuelve a buscar en el texto la **vigencia**, el **precio total** y la **frecuencia de pago**, y corrige lo que la IA haya dicho mal. El PDF se lee conservando su distribución, para que cada etiqueta quede en la misma línea que su valor.

### Cálculo de pagos

El cálculo lo hace el código y no la IA, así el resultado siempre es el mismo. Se usa la regla de que **cada mes tiene 30 días**. El primer pago vence el día en que empieza la vigencia. Cada pago vale el precio total entre el número de pagos y, si sobran centavos, se suman al último.

| Frecuencia de pago | Días entre pagos | Pagos en un año |
| ------------------ | ----------------- | ---------------- |
| Semanal            | 7                 | 52               |
| Mensual            | 30                | 12               |
| Bimestral          | 60                | 6                |
| Trimestral         | 90                | 4                |
| Semestral          | 180               | 2                |
| Anual o de contado | Un solo pago      | 1                |

**Ejemplo:** una póliza trimestral del 15 de enero de 2026 al 15 de enero de 2027, con precio total de $12,000.

| Pago | Vencimiento | Monto     |
| ---- | ----------- | --------- |
| 1    | 15 ene 2026 | $3,000.00 |
| 2    | 15 abr 2026 | $3,000.00 |
| 3    | 14 jul 2026 | $3,000.00 |
| 4    | 12 oct 2026 | $3,000.00 |

### Base de datos

SQLite guarda todo en un solo archivo (`polizas.db`) con tres tablas relacionadas:

| Tabla        | Qué guarda                                                                                      |
| ------------ | ------------------------------------------------------------------------------------------------ |
| `clientes` | Nombre de cada cliente                                                                           |
| `polizas`  | Número, aseguradora, tipo de seguro, vigencia, precio total, moneda, forma y frecuencia de pago |
| `pagos`    | Número de pago, fecha de vencimiento, monto y si ya se pagó                                    |

### Correos

`correo.py` envía los avisos con la API de Resend: un aviso por cada pago que vence en 5 días y otro cuando una póliza está por terminar su vigencia. Se pueden enviar desde la terminal o con los botones de la página web.

---

## Pólizas de prueba

Para probar el sistema sin datos reales se usan pólizas ficticias (con la leyenda "DOCUMENTO DE PRUEBA - SIN VALIDEZ LEGAL"):

| Póliza   | Tipo            | Frecuencia | Pagos                 |
| --------- | --------------- | ---------- | --------------------- |
| DEMO-0001 | Auto            | Trimestral | 4 pagos de $2,502.70  |
| DEMO-0002 | Gastos médicos | Mensual    | 12 pagos de $2,385.73 |
| DEMO-0003 | Hogar           | Contado    | 1 pago de $4,350.00   |
| DEMO-0004 | Auto            | Semestral  | 2 pagos de $7,545.80  |

Para probar cada tipo de evento, sube estos archivos a la carpeta de Drive y pulsa "Revisar Drive ahora":

- **Alta:** sube una póliza nueva y aparece `NUEVO`.
- **Actualización:** en Drive, usa "Administrar versiones" y sube una nueva versión del archivo. Aparece `ACTUALIZADO`.
- **Eliminación:** manda el archivo a la papelera. Aparece `ELIMINADO`.

## Seguridad

- El permiso a Drive es de **solo lectura**: el sistema nunca cambia ni borra tus archivos.
- `credentials.json`, `.env`, la base de datos y los resultados no se suben a GitHub.
- Los datos de pólizas y clientes reales no deben publicarse en el repositorio.
- Si una llave se expone por accidente, **revócala y crea una nueva**.

## Limitaciones conocidas

- No lee PDF escaneados (fotos), porque todavía no tiene reconocimiento de texto (OCR). Quedan como `sin_texto`.
- La revisión de Drive se ejecuta bajo demanda (por terminal o con el botón de la página). No corre sola.
- La consulta a Drive no divide los resultados en páginas, así que una carpeta con más de 100 PDF no se revisaría completa.
- El modelo `llama3.2` es pequeño: el nombre del cliente, el número de póliza y la aseguradora dependen solo de la IA. Conviene que una persona confirme los datos importantes.
- Si un archivo se elimina de Drive, el programa lo detecta, pero la póliza sigue guardada en la base de datos.
- Resend solo permite enviar correos de prueba a la cuenta propia mientras no se verifique un dominio. Para escribir a clientes reales hace falta verificar un dominio.
- Al texto que se envía a la IA se le limita su longitud (12,000 caracteres).

## Mejoras futuras

- Programar la revisión para que corra sola (Programador de tareas de Windows).
- Agregar OCR para leer PDF escaneados.
- Probar un modelo de IA más grande para mejorar la precisión.
- Verificar un dominio propio en Resend para avisar a clientes reales.
- Paginar la consulta a Drive y usar una base de datos como PostgreSQL si crece el volumen.
