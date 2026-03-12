# RPA Email Extractor

Sistema de automatización de procesos robotizados (RPA) para la extracción periódica y almacenamiento estructurado de correos electronicos. Desarrollado integramente en Python utilizando bibliotecas de codigo abierto.

---

## Descripcion general

El sistema se conecta a una cuenta de correo electronico mediante el protocolo IMAP, extrae los mensajes segun los filtros configurados y persiste los datos (metadatos, cuerpo y adjuntos) en el directorio de salida indicado. La ejecucion se programa a una hora fija diaria. Cada archivo generado lleva una marca de fecha y hora en su nombre para garantizar un almacenamiento cronologico limpio y sin colisiones.

El proceso es completamente autonomo: una vez iniciado, el planificador interno mantiene el ciclo activo sin intervencion manual.

---

## Arquitectura del proyecto

```
rpa-email-extractor/
├── main.py                 # Punto de entrada: CLI, planificador y orquestacion
├── config.yaml             # Archivo de configuracion (credenciales, filtros, salida)
├── requirements.txt        # Dependencias del proyecto
├── README.md
└── src/
    ├── __init__.py
    ├── email_reader.py     # Conexion IMAP, filtrado y extraccion de mensajes
    └── data_writer.py      # Almacenamiento en CSV/JSON, adjuntos y estado de ejecucion
```

---

## Requisitos del sistema

- Python 3.11 o superior
- Acceso a un servidor de correo con protocolo IMAP habilitado
- En Gmail: activar acceso IMAP en la configuracion de la cuenta y generar una **App Password** (contrasena de aplicacion) si la cuenta tiene verificacion en dos pasos activada

---

## Instalacion

**1. Clonar o descargar el repositorio:**

```bash
git clone <url-del-repositorio>
cd rpa-email-extractor
```

**2. Crear un entorno virtual (recomendado):**

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux / macOS
source venv/bin/activate
```

**3. Instalar dependencias:**

```bash
pip install -r requirements.txt
```

---

## Configuracion

Toda la parametrizacion del sistema se realiza en el archivo `config.yaml`. No se requiere modificar ningun archivo de codigo fuente.

### Referencia completa de parametros

```yaml
email:
  server: "imap.gmail.com"           # Servidor IMAP del proveedor
  port: 993                           # Puerto IMAP con SSL (993) o STARTTLS (143)
  address: "cuenta@dominio.com"       # Direccion de correo electronico
  password: "xxxx xxxx xxxx xxxx"    # Contrasena o App Password
  folder: "INBOX"                     # Carpeta del buzon a monitorear

filters:
  sender: ""                          # Filtrar por remitente exacto (vaciar para todos)
  subject_contains: ""                # Filtrar por palabra clave en asunto
  only_unread: false                  # true: solo correos no leidos
  since_last_run: true                # true: solo correos nuevos desde la ultima ejecucion

schedule:
  time: "08:00"                       # Hora de ejecucion diaria (formato HH:MM, 24 horas)
  run_on_start: false                 # true: ejecutar al iniciar el proceso

output:
  directory: "./output"               # Directorio de salida (relativo o absoluto)
  file_prefix: "emails"               # Prefijo del nombre de los archivos generados
  format: "csv"                       # Formato de datos: csv | json
  save_attachments: true              # Guardar adjuntos en disco
  attachments_subdir: "adjuntos"      # Subdirectorio dentro de output para los adjuntos

logging:
  level: "INFO"                       # Nivel de log: DEBUG | INFO | WARNING | ERROR
  log_file: "./logs/rpa.log"          # Ruta del archivo de log persistente
```

### Servidores IMAP por proveedor

| Proveedor         | Servidor IMAP                  | Puerto |
|-------------------|-------------------------------|--------|
| Gmail             | imap.gmail.com                | 993    |
| Outlook / Hotmail | outlook.office365.com         | 993    |
| Yahoo             | imap.mail.yahoo.com           | 993    |
| Servidor propio   | imap.tudominio.com            | 993    |

---

## Uso

**Ejecucion normal (planificador activo a la hora configurada):**

```bash
python main.py
```

**Ejecucion con extraccion inmediata al arrancar:**

```bash
python main.py --run-now
```

**Uso de un archivo de configuracion alternativo:**

```bash
python main.py --config configs/cliente_A.yaml
```

Para detener el proceso en cualquier momento: `Ctrl + C`

---

## Convencion de nombres de archivos generados

El sistema aplica automaticamente una nomenclatura basada en fecha y hora para garantizar la trazabilidad y el orden cronologico de los archivos.

### Archivos de datos

```
{prefijo}_{YYYY-MM-DD}_{HH-MM-SS}.{formato}
```

Ejemplos:
```
emails_2026-03-12_08-00-00.csv
emails_2026-03-13_08-00-01.json
```

### Estructura de carpetas por correo

Cada correo procesado genera su propia carpeta con el nombre en formato `YYYY-MM-DD_HH-MM_Asunto`. Dentro de esa carpeta se almacenan todos los archivos relacionados con ese mensaje:

```
output/
├── emails_2026-03-12_08-00-00.csv          <- indice de todos los correos del ciclo
└── correos/
    ├── 2026-03-12_08-30_Factura-de-servicios-marzo/
    │   ├── captura_gmail.png               <- screenshot del correo en Gmail
    │   ├── correo.pdf                      <- correo exportado como documento PDF
    │   ├── factura_marzo.pdf               <- adjunto original
    │   ├── factura_marzo_pagina_001.png    <- pagina 1 del PDF adjunto
    │   └── factura_marzo_pagina_002.png    <- pagina 2 del PDF adjunto
    └── 2026-03-12_09-15_Reporte-ventas-Q1/
        ├── captura_gmail.png
        ├── correo.pdf
        └── reporte_ventas_Q1.xlsx
```

---

## Capturas de pantalla de Gmail

Cuando `gmail_screenshots: true` esta habilitado en la configuracion, el sistema abre un navegador Chromium (via Playwright), navega a Gmail, busca cada correo procesado y toma una captura de pantalla de la vista completa tal como aparece en la interfaz web.

### Primera ejecucion

La primera vez, el navegador se abre en modo visible (con ventana). El usuario debe iniciar sesion manualmente en Gmail. Una vez dentro del buzon, el script detecta la sesion activa, la guarda en disco y continua automaticamente.

### Ejecuciones siguientes

El navegador corre en modo headless (sin ventana, en segundo plano) utilizando la sesion guardada. No se requiere ninguna intervencion manual.

### Instalacion del navegador

Playwright requiere descargar el binario de Chromium una unica vez:

```bash
playwright install chromium
```

### Renovar la sesion

Si la sesion expira (Google cierra sesion automaticamente tras periodos prolongados de inactividad), eliminar el archivo `.gmail_session.json` del directorio de salida y ejecutar el script de nuevo para repetir el proceso de login manual.

---

## Estructura del archivo de datos generado

Cada ejecucion genera un archivo con las siguientes columnas:

| Campo              | Descripcion                                              |
|--------------------|----------------------------------------------------------|
| `message_id`       | Identificador unico del mensaje (cabecera Message-ID)    |
| `date`             | Fecha y hora de envio del correo (YYYY-MM-DD HH:MM:SS)   |
| `sender`           | Remitente del mensaje                                    |
| `recipients`       | Destinatarios                                            |
| `subject`          | Asunto del correo                                        |
| `body_plain`       | Cuerpo del mensaje en texto plano                        |
| `body_html`        | Cuerpo del mensaje en formato HTML                       |
| `has_attachments`  | Indicador booleano de presencia de adjuntos              |
| `attachment_names` | Nombres de los adjuntos separados por punto y coma       |

---

## Control de duplicados

El sistema mantiene un archivo de estado (`.last_run`) en el directorio de salida que registra la fecha de la ultima ejecucion exitosa. En cada ciclo, si el parametro `since_last_run` esta habilitado, la consulta IMAP se limita a los mensajes recibidos a partir de esa fecha, evitando la duplicacion de registros entre ejecuciones consecutivas.

En la primera ejecucion, al no existir archivo de estado, se extraen todos los mensajes disponibles que cumplan con los filtros configurados.

---

## Logging

El sistema registra todas las operaciones en consola y en el archivo de log definido en la configuracion. El formato de cada entrada es:

```
2026-03-12 08:00:01  [INFO    ]  rpa.job — === Inicio del ciclo de extraccion ===
2026-03-12 08:00:03  [INFO    ]  rpa.job — Mensajes encontrados: 14
2026-03-12 08:00:05  [INFO    ]  rpa.job — CSV generado: output/emails_2026-03-12_08-00-05.csv (14 registros)
2026-03-12 08:00:05  [INFO    ]  rpa.job — Adjuntos guardados: 3
2026-03-12 08:00:05  [INFO    ]  rpa.job — === Ciclo de extraccion completado. Registros: 14 ===
```

---

## Ejecucion como servicio en segundo plano

Para que el proceso se mantenga activo de forma permanente sin necesidad de tener una terminal abierta, se recomienda registrarlo como servicio del sistema operativo.

### Windows (Task Scheduler)

1. Abrir el Programador de tareas de Windows.
2. Crear una tarea basica que ejecute:
   ```
   pythonw.exe C:\ruta\al\proyecto\main.py
   ```
3. Configurar el disparador como "Al iniciar el sistema".

Alternativa con NSSM (Non-Sucking Service Manager, herramienta de codigo abierto):
```bash
nssm install RPAEmailExtractor "C:\ruta\venv\Scripts\python.exe" "C:\ruta\main.py"
nssm start RPAEmailExtractor
```

### Linux / macOS (systemd)

Crear el archivo `/etc/systemd/system/rpa-email.service`:

```ini
[Unit]
Description=RPA Email Extractor
After=network.target

[Service]
User=usuario
WorkingDirectory=/ruta/al/proyecto
ExecStart=/ruta/al/venv/bin/python main.py
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable rpa-email
sudo systemctl start rpa-email
```

---

## Dependencias

| Libreria     | Version  | Uso                                           | Licencia |
|--------------|----------|-----------------------------------------------|----------|
| APScheduler  | 3.10.4   | Planificacion de tareas por hora              | MIT      |
| PyYAML       | 6.0.2    | Lectura del archivo de configuracion YAML     | MIT      |
| pandas       | 2.2.2    | Manipulacion de datos tabulares               | BSD-3    |
| PyMuPDF      | 1.24.5   | Conversion de paginas PDF a imagen PNG        | AGPL-3   |
| Playwright   | 1.44.0   | Automatizacion de navegador para capturas     | Apache-2 |

Las bibliotecas `imaplib`, `email`, `csv`, `json`, `logging` y `pathlib` son parte de la biblioteca estandar de Python y no requieren instalacion adicional.

---

## Seguridad

- No almacenar credenciales en el codigo fuente ni en repositorios de control de versiones.
- Utilizar **App Passwords** en lugar de la contrasena principal de la cuenta cuando el proveedor lo soporte (Gmail, Outlook).
- Considerar el uso de variables de entorno para las credenciales en entornos de produccion, referenciandolas en `config.yaml` mediante la convencion `${VARIABLE}` y un modulo de expansion de variables.
- Restringir los permisos de lectura del archivo `config.yaml` al usuario que ejecuta el proceso.

---

## Limitaciones conocidas

- El sistema opera en modo de solo lectura sobre el buzon de correo: no marca mensajes como leidos ni los mueve o elimina.
- La extraccion de cuerpo de correos HTML no realiza limpieza de etiquetas; el contenido se almacena tal cual para preservar la informacion original.
- El planificador utiliza la zona horaria `America/Bogota`. Para otros husos horarios, modificar el parametro `timezone` en `main.py` (linea `BlockingScheduler(timezone=...)`).

---

## Licencia

Proyecto de uso interno. Todos los componentes de terceros utilizados son de codigo abierto con licencias MIT o BSD, compatibles con uso comercial y privado.
