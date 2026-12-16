# Ventanilla Única de Correspondencia — Alcaldía Municipal de Mutatá (MVP)

Sistema web institucional para la radicación, trazabilidad documental y control de términos legales de la correspondencia de la **Alcaldía Municipal de Mutatá (Antioquia, Colombia)**.

Diseñado bajo principios de **arquitectura limpia en Django**, integridad en base de datos y **arranque cero fricción con Docker Compose**.

---

## 1. Cumplimiento Normativo

El MVP implementa controles técnicos directos para las normas colombianas de gestión documental y derecho de petición:

| Norma | Alcance implementado en el sistema |
| :--- | :--- |
| **Ley 594 de 2000** (Ley General de Archivos) | Prohibición de borrado físico de radicados (trigger SQL `BEFORE DELETE` con error `1644`), conservación íntegra de expedientes y anulación únicamente mediante acto justificado auditable. |
| **Acuerdo AGN 060 de 2001** | Consecutivo oficial único e inmutable con formato `PREFIJO + AAAAMMDD + 0001` (ej. `CEX202612130001`), bloqueo de edición del número de radicado a nivel de motor de base de datos (`BEFORE UPDATE`, error `1644`), constancia/tirilla imprimible e historial cronológico de traslados. |
| **Ley 1755 de 2015** (Derecho de Petición) | Cálculo estricto de fechas límite en **días hábiles de Colombia** (descontando sábados, domingos y festivos oficiales en `DiaFestivo`) y tablero con **semáforo de vencimientos** (`Verde` > 3 días, `Naranja` 0–3 días, `Rojo` en mora). |

---

## 2. Stack Tecnológico y Decisiones de Arquitectura

### Stack principal
- **Backend:** Python 3.12 · Django 5.2
- **Base de datos:** MariaDB 11.8 (`utf8mb4`, InnoDB, `mysqlclient`)
- **Frontend:** Django Templates · Tailwind CSS (CDN) · FontAwesome 6 (CDN)
- **Infraestructura:** Docker · Docker Compose (arranque con migraciones, triggers y datos semilla automáticos)

### Decisiones de arquitectura clave
- **8 entidades del dominio (`ventanilla/models.py`):**
  1. `Dependencia` — secretarías y oficinas institucionales.
  2. `Usuario` — modelo de usuario personalizado (`AUTH_USER_MODEL = 'ventanilla.Usuario'`) con cargo y dependencia.
  3. `TipoDocumento` — catálogo documental (`CEX`, `CIN`, `DEC`, `RES`, `CIR`) con plazo en días hábiles.
  4. `SecuenciaConsecutivo` — contador diario por prefijo con restricción `UNIQUE(prefijo, fecha_aaaammdd)`.
  5. `Radicado` — registro maestro inmutable de correspondencia.
  6. `HistorialMovimiento` — bitácora cronológica inmutable de cambios de estado y traslados.
  7. `AnulacionJustificada` — acto motivado 1:1 que cierra el radicado sin eliminarlo físicamente.
  8. `DiaFestivo` — calendario oficial de festivos de Colombia (2026 y 2027 precargados).
- **Triggers SQL de inmutabilidad (`0002_triggers_inmutabilidad.py`):** `trg_radicado_no_update_numero` y `trg_radicado_no_delete` protegen la tabla `ventanilla_radicado` directamente en MariaDB lanzando `SQLSTATE '45000'` / `MYSQL_ERRNO = 1644`.
- **Concurrencia atómica sin saltos ni colisiones (`ventanilla/services.py`):** `crear_radicado_atomico` utiliza `transaction.atomic()`, savepoint ante `IntegrityError`, bloqueo pesimista de fila con `SecuenciaConsecutivo.objects.select_for_update().get(...)` y reintento automático (hasta 3 intentos ante `OperationalError`).
- **Capa de servicios desacoplada:** toda la lógica de negocio vive en `ventanilla/services.py`; las vistas (`ventanilla/views.py`) solo coordinan formularios, llamadas a servicios, mensajes flash y renderizado.
- **Permisos automáticos de pruebas:** `docker/mariadb/init/01-test-privileges.sql` otorga privilegios sobre `test_ventanilla_mutata.*` al inicializar el volumen de MariaDB, permitiendo correr `manage.py test` de inmediato sin pasos manuales.

---

## 3. Requisitos Previos

Solo necesitas tener instalados en tu equipo:
- **Git**
- **Docker Desktop** (con Docker Compose v2 activo)

> No es necesario instalar Python, Django ni MariaDB de forma local.

---

## 4. Guía de Inicio Rápido (3 pasos)

### Opción A — Windows (PowerShell)

```powershell
# 1. Clonar el repositorio e ingresar al proyecto
git clone <URL_DEL_REPOSITORIO>
cd ventanilla-mutata-mvp

# 2. Crear el archivo de variables de entorno a partir de la plantilla
Copy-Item .env.example .env

# 3. Construir y levantar los contenedores (migra, crea triggers y carga datos semilla automáticamente)
docker compose up --build -d
```

### Opción B — Linux / macOS (Bash / Zsh)

```bash
# 1. Clonar el repositorio e ingresar al proyecto
git clone <URL_DEL_REPOSITORIO>
cd ventanilla-mutata-mvp

# 2. Crear el archivo de variables de entorno a partir de la plantilla
cp .env.example .env

# 3. Construir y levantar los contenedores (migra, crea triggers y carga datos semilla automáticamente)
docker compose up --build -d
```

Una vez el contenedor `web` termine de aplicar migraciones y cargar los datos iniciales (toma ~10–15 segundos la primera vez), verifica el estado con:

```bash
docker compose ps
```

Y abre en tu navegador: **http://localhost:8000**

---

## 5. Accesos, Credenciales de Prueba y URLs Clave

El arranque automático (`entrypoint.sh`) ejecuta `cargar_datos_iniciales` de forma idempotente, precargando **10 dependencias**, **5 tipos documentales**, **festivos de Colombia 2026–2027**, **2 usuarios** y **4 radicados de prueba** (Verde, Naranja, Rojo y Respondido).

### Credenciales de prueba

| Rol | Usuario | Contraseña | Uso recomendado |
| :--- | :--- | :--- | :--- |
| **Funcionario Ventanilla** | `ventanilla` | `Mutata2026*` | Radicación diaria, tablero, semáforo, movimientos y anulaciones |
| **Administrador Sistema** | `admin` | `AdminMutata2026*` | Panel Django Admin (`/admin/`) y administración general |

### URLs principales

| Ruta | Descripción | Acceso |
| :--- | :--- | :--- |
| `/` | Redirige a `/tablero/` (o `/login/` si no hay sesión) | Público / Protegido |
| `/login/` | Inicio de sesión institucional | Público |
| `/tablero/` | Tablero de control, 4 KPIs, filtros y semáforo Ley 1755 | Autenticado |
| `/radicar/` | Formulario único de radicación con plazo normativo dinámico | Autenticado |
| `/constancia/<numero>/` | Tirilla oficial de confirmación imprimible (`window.print()`) | Autenticado |
| `/expediente/<numero>/` | Ficha del expediente, historial inmutable, traslados y anulación | Autenticado |
| `/admin/` | Panel administrativo de Django (borrado deshabilitado en auditoría) | Staff / Admin |
| `/health/` | Endpoint JSON de verificación rápida de salud del servicio | Público |

---

## 6. Suite de Pruebas Automatizadas (QA)

Con los contenedores arriba, ejecuta la suite completa de pruebas con un solo comando:

```bash
docker compose exec web python manage.py test ventanilla -v 2
```

*(En entornos CI o scripts no interactivos, agrega `-T`: `docker compose exec -T web python manage.py test ventanilla -v 2`.)*

### Criterios de aceptación validados (6/6)

| Criterio | Prueba automatizada (`ventanilla/tests.py`) | Qué valida |
| :--- | :--- | :--- |
| **CA-NOR-01** | `test_ca_nor_01_inmutabilidad_trigger_1644` | Bloqueo en MariaDB (error `1644`) ante `UPDATE numero_radicado` y `DELETE` físico vía SQL crudo. |
| **CA-NOR-02** | `test_ca_nor_02_campos_obligatorios` | Rechazo (`ValidationError` y errores de formulario `POST /radicar/`) cuando faltan campos obligatorios o contienen solo espacios. |
| **CA-NOR-03** | `test_ca_nor_03_dias_habiles_festivos` | Descuento exacto de sábados, domingos y festivos en `calcular_fecha_limite` para `CEX` (15 días) y `CIN` (10 días). |
| **CA-NOR-04** | `test_ca_nor_04_trazabilidad_auditoria` | Ciclo completo `radicar -> EN_TRAMITE -> anular`: 3 registros ordenados en `HistorialMovimiento`, creación de `AnulacionJustificada`, permanencia física y bloqueo posterior. |
| **CA-TEC-01** | `test_ca_tec_01_concurrencia_simultanea` | 5 hilos simultáneos (`ThreadPoolExecutor` + `TransactionTestCase`) generando consecutivos continuos `0001`–`0005` sin duplicados ni saltos. |
| **CA-TEC-02** | `test_ca_tec_02_semaforo_colores` | Clasificación exacta de `obtener_semaforo` en `verde` (>3), `naranja` (0–3), `rojo` (<0), `gris` (`RESPONDIDO`/`ANULADO`) y `azul` (sin plazo). |

---

## 7. Flujo de Trabajo Colaborativo con Git

Para trabajar en equipo sin pisar cambios ni romper la rama principal (`main`):

1. **Sincroniza `main` antes de iniciar una tarea:**
   ```bash
   git checkout main
   git pull origin main
   ```
2. **Crea una rama descriptiva (`feature/*` o `fix/*`):**
   ```bash
   git checkout -b feature/reporte-pdf
   ```
3. **Usa commits convencionales claros:**
   - `feat(ventanilla): agregar exportación de constancia en PDF`
   - `fix(services): ajustar cálculo de mora en fin de semana`
   - `test(ventanilla): añadir caso de prueba para festivos 2027`
   - `docs(readme): actualizar guía de despliegue`
4. **Antes de abrir Pull Request, verifica siempre:**
   ```bash
   docker compose exec web python manage.py check
   docker compose exec web python manage.py test ventanilla -v 2
   ```
5. **Sube tu rama y abre un Pull Request hacia `main`:**
   ```bash
   git push -u origin feature/reporte-pdf
   ```

> **Importante:** Nunca subas el archivo `.env` al repositorio (ya está ignorado en `.gitignore`). Si agregas nuevas variables de entorno, documéntalas en `.env.example`.

---

## 8. Solución Rápida a Problemas Comunes

### El puerto `8000` ya está ocupado
- Detén el proceso o contenedor que esté usando el puerto `8000`, o cambia el mapeo en `docker-compose.yml` (por ejemplo `"8080:8000"`) y vuelve a ejecutar `docker compose up -d`.

### Reinicio limpio completo desde cero (BD y volúmenes nuevos)
Si cambiaste variables de `.env` (como contraseñas de MariaDB) o quieres reconstruir todo desde un volumen totalmente vacío:

```bash
docker compose down -v
docker compose up --build -d
```

### Inspeccionar logs de arranque o errores
```bash
docker compose logs -f web
docker compose logs -f db
```

### Verificar salud rápida del backend
```bash
curl http://localhost:8000/health/
```
Respuesta esperada:
```json
{"sistema": "Ventanilla Única de Correspondencia", "entidad": "Alcaldía Municipal de Mutatá", "estado": "Operativo"}
```
