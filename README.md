# MDZ Home

Buscador privado de propiedades en venta del Gran Mendoza. FastAPI, PostgreSQL, React, TypeScript y Tailwind. Dos conectores independientes: REM Real Estate Mendoza y Calle Propiedades. Preparado para Vercel con PostgreSQL administrado y worker independiente; todavía no desplegado en una cuenta online.

## Despliegue recomendado: Vercel

Seguí la [guía paso a paso de Vercel](docs/deploy-vercel.md). Incluye web/API, PostgreSQL con TLS, worker Docker como Daemon, cron autenticado, migraciones y prueba de funcionamiento. El cron sólo encola trabajo; la recolección no queda sujeta al tiempo máximo de una petición web. El botón manual usa la misma cola.

Configuración: `vercel.json`, `asgi.py`, `pyproject.toml`, `.python-version` y `Dockerfile.worker`. Plantilla de secretos: [.env.production.example](.env.production.example). No hay credenciales reales ni recursos contratados.

Repositorio de destino: [ajperalta-dev/mdzhome](https://github.com/ajperalta-dev/mdzhome), rama `main`, listo para importar en Vercel.

## Incluido en el MVP

- Login de un usuario por variables de entorno, contraseña Argon2id, sesiones revocables, cookies HttpOnly/SameSite, CSRF y límite de intentos persistido. HTTPS obligatorio en producción.
- Modelo normalizado con precio/moneda, expensas, superficies, características, ubicación, fotos, fechas de observación y advertencias de calidad. Datos ausentes como null.
- Lista responsive y detalle con enlaces originales. Filtros por tipo, operación, fuente, municipio múltiple, moneda/precio, dormitorios y superficie cubierta; orden por detección, precio o superficie y paginación.
- Actualización manual desde la UI, cola persistente y worker separado. Progreso y errores por fuente en las últimas diez corridas.
- Comando independiente para cron y lock PostgreSQL contra corridas concurrentes. Recolección con robots, pausas, backoff y proxy opcional.
- Alembic, registro interno de precios e identidad única por fuente/id externo para que reejecutar no duplique avisos.

**Alcance:** venta de casas, departamentos, PH y terrenos en Capital, Godoy Cruz, Guaymallén, Las Heras, Luján de Cuyo y Maipú. Dúplex se normaliza como departamento. El filtro alquiler está preparado, pero los conectores todavía no recolectan alquileres. No hay conversión automática de moneda. Avisos sin precio son consultables por API sin filtro monetario, pero no coinciden con un rango de precios.

Pendientes de etapas posteriores: deduplicación entre fuentes, visualización del historial, bajas automáticas, favoritos/notas, mapa, búsquedas guardadas y alertas. El MVP **no da de baja avisos** aunque desaparezcan: evita inferir retiros desde cobertura incompleta.

## Arranque con Docker

Requiere Docker Desktop iniciado, contenedores Linux y Compose v2. No necesita Python ni Node en el host. Desde PowerShell, en la raíz:

```powershell
docker build -t mdz-home:dev .
docker run --rm -it --mount "type=bind,source=$($PWD.Path),target=/workspace" -w /workspace mdz-home:dev python scripts/init_env.py
docker compose up --build -d
```

El inicializador pide usuario y contraseña (mínimo 12 caracteres), genera secretos y crea `.env`. No sobrescribe configuración existente ni guarda la contraseña en texto plano. En Linux/macOS usá `--mount "type=bind,source=$(pwd),target=/workspace"`; si el usuario del contenedor no puede escribir en el directorio, agregá `--user "$(id -u):$(id -g)"` al comando de inicialización.

Completá el contacto de `SCRAPER_USER_AGENT` en `.env`. Abrí [http://localhost:8000](http://localhost:8000), ingresá y pulsá **Actualizar publicaciones**. Usá ese mismo origen: entrar por `127.0.0.1` con `PUBLIC_URL=http://localhost:8000` bloquea escrituras por protección de origen.

La primera carga demora varios minutos porque consulta las fichas con pausas. Podés cerrar el navegador; el worker sigue trabajando. La base se conserva en el volumen de Compose. No se cargan datos de demostración automáticamente.

```powershell
docker compose ps
docker compose logs -f worker
docker compose run --rm worker python -m app.cli sync
docker compose down
```

`down` conserva los datos; no agregues `-v` si querés mantenerlos. `sync` devuelve 0 si la corrida está completa, 2 si es parcial o hay otra corrida ejecutándose, y 1 si falló. Consultá errores en **Ver estado** y logs.

Podés cambiar puertos con `MDZ_WEB_PORT` y `MDZ_DB_PORT`, ajustando también `PUBLIC_URL`. Compose es para desarrollo: expone web y PostgreSQL sólo en loopback y usa HTTP local. No es el despliegue de producción.

## Desarrollo sin contenedor web

Requiere Python **3.12+**, Node 22+ y PostgreSQL. No usar SQLite como sustituto.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python scripts/init_env.py
docker compose up -d db
.venv/Scripts/alembic upgrade head
npm --prefix frontend ci
npm --prefix frontend run build
.venv/Scripts/python -m app.cli web
```

En otra terminal: `.venv/Scripts/python -m app.cli worker`. Para recarga del frontend, `npm --prefix frontend run dev` y `PUBLIC_URL=http://localhost:5173`; Vite redirige `/api` a la API local. Reiniciá el backend al cambiar `.env`.

## Variables de entorno

También podés copiar `.env.example` y completar los placeholders. El hash Argon2 debe ir entre comillas simples en `.env` para preservar sus `$`; en Railway pegá el valor **sin** comillas externas.

| Variable | Uso |
| --- | --- |
| `DATABASE_URL` | PostgreSQL: admite `postgres://`, `postgresql://` y `postgresql+psycopg://`. |
| `ENVIRONMENT` | `development`, `test` o `production` (predeterminada). |
| `PUBLIC_URL` | Origen exacto sin rutas. HTTPS obligatorio en producción. |
| `ADMIN_USERNAME` | Único usuario. |
| `ADMIN_PASSWORD_HASH` | Argon2id; generar con `python -m app.cli hash-password` o inicializador. |
| `SESSION_SECRET` | Secreto aleatorio de al menos 32 caracteres. Cambiarlo invalida sesiones. |
| `SESSION_HOURS` | 24 por defecto, máximo 168. |
| `POSTGRES_PASSWORD` | Sólo para PostgreSQL de Compose. |
| `ENABLED_SOURCES` | `rem,calle` por defecto; permite elegir una. |
| `SCRAPER_USER_AGENT` | Identificación y contacto del crawler. |
| `SCRAPER_DELAY_SECONDS` | 2 segundos por defecto, mínimo 1. Respeta un Crawl-delay mayor. |
| `SCRAPER_MAX_PAGES`, `SCRAPER_MAX_LISTINGS` | Límites por fuente: 20 y 300. Alcanzarlos marca cobertura parcial. |
| `SCRAPER_PROXY_URL` | Proxy HTTP opcional para robots, listados y fichas. |
| `REM_PROXY_URL`, `CALLE_PROXY_URL` | Overrides por fuente del proxy global. |
| `WORKER_POLL_SECONDS` | Espera de la cola manual: 5 segundos. |
| `PORT` | Puerto web: 8000 por defecto; Railway puede inyectarlo. |
| `FORWARDED_ALLOW_IPS` | Proxies que pueden declarar HTTPS; loopback por defecto. Ver despliegue. |
| `WORKER_DATABASE_URL` | URL directa para el lock de sesión del scraper; obligatoria en Vercel Production. |
| `MIGRATION_DATABASE_URL` | URL directa opcional con permiso DDL; usa la del worker si se omite. |
| `CRON_SECRET` | Secreto distinto de la sesión, de al menos 32 caracteres ASCII sin espacios; obligatorio en Vercel Production. |
| `DB_POOL_MODE` | `null` por defecto, apropiado para funciones; `queue` opcional para un servidor persistente. |
| `DB_POOL_SIZE` | Tamaño del pool cuando se usa `queue`; 2 por defecto. |
| `VERCEL_ENV` | Lo establece Vercel. Cron, scraping manual y worker se bloquean en previews/development de esa plataforma. Compose local sigue funcionando. |

Las credenciales de proxy sólo van en secretos del servidor. El cliente no hereda proxies del sistema ni rota IPs o resuelve CAPTCHA. Un 403 detiene ese recorrido y queda registrado; las otras fuentes continúan. Fallas de robots detienen la fuente; 404 significa ausencia de reglas. Listados vacíos o HTML inesperado no se presentan como cobertura completa.

## Pruebas

```powershell
.venv/Scripts/python -m unittest discover -s tests -v
npm --prefix frontend run build
```

Sin `TEST_DATABASE_URL` se omiten explícitamente las pruebas PostgreSQL. Asigná esa variable a una base de **prueba** y repetí el comando para ejecutarlas. El rol necesita crear/eliminar esquemas. Cada suite crea uno aleatorio, ejecuta la migración real y lo elimina al terminar; no trunca tablas existentes.

Se prueban parsers con HTML sintético, normalización, robots, cobertura parcial, filtros, login, CSRF, revocación, rate limit, idempotencia, cambios de precio, fallas aisladas y equivalencia entre migración y modelos. [Verificación del MVP](docs/mvp-verification.md).

El validador puntual sigue disponible: `python scripts/validate_sources.py`. Guarda el informe en `.local/source-validation.json` y no sustituye una corrida completa.

## Railway: despliegue online paso a paso

1. Subí el repo a tu GitHub sin `.env`, `.local`, `data` ni credenciales. Creá un proyecto Railway y agregá PostgreSQL con almacenamiento persistente. Conservá la base en red privada. Railway construye desde el `Dockerfile` raíz; no se usa Compose online. [Dockerfiles](https://docs.railway.com/builds/dockerfiles), [PostgreSQL](https://docs.railway.com/databases/postgresql).
2. Creá **web** desde el repositorio y generá un dominio Railway. Configurá las variables de producción indicadas abajo, con el dominio HTTPS como `PUBLIC_URL`. Si el primer build arranca antes, completá las variables y redeployá; no metas credenciales al build. [Dominios y HTTPS automático](https://docs.railway.com/networking/public-networking).
3. Configurá **Pre-deploy Command** `alembic upgrade head`, timeout 120 segundos; **Start Command** `python -m app.cli web`; healthcheck `/healthz`; una réplica inicial. La migración corre antes del servicio, con acceso privado a PostgreSQL. [Pre-deploy](https://docs.railway.com/deployments/pre-deploy-command).
4. Creá **worker** desde el mismo repo, con Start Command `python -m app.cli worker`, variables compartidas y sin dominio ni healthcheck HTTP. Esperá que termine la migración de web antes de iniciarlo por primera vez. Mantené ambos servicios en el mismo commit.
5. Abrí HTTPS, iniciá sesión y pedí una actualización. Comprobá que sale de «en espera» y aparecen resultados de ambas fuentes. Cerrá el navegador para comprobar independencia del worker. Una fuente puede bloquear IPs de datacenter aunque funcione en casa; el panel informa sus fallas y la otra continúa. El acceso desde Railway se confirma ejecutando esta prueba allí.
6. Para actualización diaria creá **scrape-daily** desde el mismo repo, con Start Command `python -m app.cli sync`, variables compartidas, sin dominio y **Cron Schedule** `0 11 * * *` para las **08:00 de Argentina**. Railway usa UTC. Política de reinicio **Never**: una corrida parcial no debe provocar un bucle de recolección. El proceso termina; no uses `worker` para cron. [Cron de Railway](https://docs.railway.com/cron-jobs).
7. Confirmá la corrida diaria en la UI y el botón manual mediante el worker. El lock evita que se ejecuten simultáneamente. Ajustá la expresión cron para cambiar el horario; el MVP todavía no permite hacerlo desde la UI.
8. Configurá backups de PostgreSQL y comprobá una restauración en entorno separado. Para actualizar, desplegá web/migración y luego worker/cron. Revisá migraciones antes de revertir código con datos existentes. Controlá consumo de servicios y base; no se presupone un plan gratuito que garantice 24/7. Desactivá la suspensión de web si necesitás disponibilidad continua.

Variables compartidas de producción:

```text
ENVIRONMENT=production
PUBLIC_URL=https://TU-DOMINIO.up.railway.app
DATABASE_URL=${{Postgres.DATABASE_URL}}
ADMIN_USERNAME=TU_USUARIO
ADMIN_PASSWORD_HASH=HASH_ARGON2ID_SIN_COMILLAS_EXTERNAS
SESSION_SECRET=SECRETO_ALEATORIO_GENERADO_LOCALMENTE
ENABLED_SOURCES=rem,calle
SCRAPER_USER_AGENT=MDZHome/0.1 (personal property search; contact: TU_CONTACTO)
SCRAPER_DELAY_SECONDS=2
```

El nombre `Postgres` debe coincidir con tu servicio; usá referencias de Railway y su URL privada. Railway termina TLS en el edge. Para reconocer HTTPS configurá `FORWARDED_ALLOW_IPS=*` **sólo** con el contenedor accesible exclusivamente por ese proxy, sin puerto público directo. En otros hostings, restringí a IPs reales del proxy. El backend rechaza HTTP de producción salvo el healthcheck interno, y emite cookies Secure y HSTS. [Red y HTTPS](https://docs.railway.com/networking/public-networking/specs-and-limits).

Verificación de despliegue: HTTP redirige a HTTPS, login correcto, rechazo sin sesión en `/api/listings`, cookie Secure/HttpOnly y resultados por fuente desde el servidor. Sin worker, el botón queda en espera y el panel lo indica. No se crearon recursos ni se enviaron credenciales a Railway durante esta implementación.

## Agregar una fuente

1. Validar acceso, robots, cobertura y restricciones. Preferir API oficial.
2. Crear módulo en `app/connectors/` que herede `Connector` o implemente `fetch_listings() -> list[ListingData]`, con `name`, `base` y `FetchReport`. Separar parser, dejar desconocidos null y conservar enlaces originales.
3. Usar `SourceHTTP`, limitarse al dominio y seguir sólo paginación del alcance. Informar fallas y cobertura parcial; nunca disfrazarlas como cero resultados exitosos.
4. Registrar en `registry.py`, habilitar el nombre en `Settings`, agregar proxy opcional si corresponde, metadatos en UI y tests sintéticos. No guardar credenciales ni catálogos completos en fixtures.
5. Probar en PostgreSQL y en la IP online. `(source, external_id)` evita duplicados dentro de una fuente; la agrupación entre fuentes es posterior.

## Alertas y próximas etapas

Email y Telegram aún no están implementados. No hay variables SMTP que activen una función inexistente. Se incorporarán con búsquedas guardadas, outbox persistente y registro de propiedades notificadas. [Arquitectura completa](docs/architecture.md), [validación inicial](docs/source-validation.md).
