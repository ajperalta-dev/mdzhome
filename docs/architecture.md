# Arquitectura de MDZ Home

Estado: arquitectura objetivo aprobada; actualizada el 12 de diciembre de 2026. El MVP implementa PostgreSQL, login privado, conectores REM/Calle, filtros, lista responsive y worker para solicitudes manuales. El comando `python -m app.cli sync` permite cron externo. Las entidades de favoritos, agrupación entre portales y notificaciones son diseño para etapas posteriores, no funciones entregadas. Consultar README para el estado y los comandos ejecutables.

## Ejecución online

React + TypeScript + Tailwind se compilarán como archivos estáticos servidos por FastAPI. La web y la API compartirán origen, lo que simplifica cookies, HTTPS y despliegue. Desarrollo permitirá Vite con proxy a la API.

PostgreSQL será la única base admitida desde el inicio. SQLAlchemy 2 y Alembic gestionarán el esquema. Importes con Numeric/Decimal, fechas con zona horaria en UTC y presentación en hora argentina. Índices para fuente/id externo, estado, operación, tipo, municipio, precio y primera detección.

La imagen tendrá entradas independientes:

- Web: sirve frontend y API. Nunca inicia el scheduler al arrancar.
- Worker: atiende solicitudes manuales persistidas en PostgreSQL. En el MVP el horario diario lo gestiona el cron externo; APScheduler queda como alternativa futura, sin ejecutar dos schedulers.
- Comando `sync`: ejecuta una sola corrida y termina. Permitirá cron de plataforma o GitHub Actions sin abrir el navegador.

Comandos entregados: `python -m app.cli web`, `python -m app.cli worker` y `python -m app.cli sync`. Un advisory lock de PostgreSQL impide que el worker y un cron ejecuten sincronizaciones concurrentes. El proceso conserva una conexión dedicada durante el bloqueo. Cada fuente tiene transacciones y resultados independientes.

Se elegirá un único responsable del horario diario: APScheduler en un worker persistente o cron externo. El worker podrá seguir atendiendo actualizaciones manuales con el scheduler desactivado. Al usar GitHub Actions, se necesitarán conectividad y secretos de PostgreSQL; no se expondrá la base por defecto sólo para habilitarlo.

## Autenticación y HTTPS

Un usuario, sin registro público. Nombre de usuario, hash de contraseña y secreto de sesión por variables de entorno; sin contraseñas por defecto ni credenciales en el repositorio. Sesiones revocables con vencimiento, cookie HttpOnly, Secure en producción y SameSite. Protección CSRF para escrituras y límite de intentos de login persistido para funcionar entre procesos.

Toda consulta de propiedades, favoritos, notas, búsquedas y corridas requerirá autenticación. La salud del servicio tendrá una respuesta pública mínima sin información sensible.

Producción exigirá URL pública HTTPS y configuración segura de cookies. El proxy de la plataforma terminará TLS; se confiará sólo en los encabezados reenviados por la infraestructura configurada. HTTP local se admitirá exclusivamente en modo desarrollo. No se publicará PostgreSQL ni el worker por HTTP.

## Conectores

Interfaz común `fetch_listings() -> list[Listing]`, con informe asociado de alcance, páginas visitadas, registros descartados, errores y cobertura completa/parcial. Módulo independiente por fuente. Registro de conectores habilitados mediante configuración.

Cliente HTTP compartido: user-agent identificable, timeout, límite por dominio, robots con soporte de comodines y regla más específica, reintentos acotados con backoff para fallas transitorias, y respeto de Retry-After. Un 401/403 no desencadenará intentos para eludir el bloqueo. Un robots inaccesible por fallas de red/servidor detendrá esa fuente; un 404 se distinguirá de un fallo de conectividad.

Proxy opcional global `SCRAPER_PROXY_URL` y overrides por fuente, aplicado también a robots. No habrá rotación automática ni resolución de CAPTCHA. Los logs nunca incluirán usuario, contraseña, token ni URL de proxy con credenciales. TLS saliente conservará la verificación de certificados. No se heredarán proxies del entorno inadvertidamente.

REM y Calle serán las fuentes iniciales; MercadoLibre se incorporará cuando una prueba autenticada confirme acceso al catálogo necesario. El hecho de obtener un 200 o de no tener robots no equivale a autorización expresa para reutilizar contenidos. Se conservarán atribución y enlace al aviso, y no se copiarán contactos personales al modelo de datos.

## Modelo de datos

| Entidad | Responsabilidad |
| --- | --- |
| Source | Identidad, habilitación y último resultado de la fuente. |
| Listing | Aviso por fuente, id externo y URL; título, descripción, tipo, operación, precio/moneda, expensas/moneda, superficies, ambientes, dormitorios, baños, cocheras, antigüedad, dirección, barrio, localidad/municipio, coordenadas y fechas. Unique(source_id, external_id). |
| ListingPhoto | URL y posición; huella opcional para deduplicación posterior. |
| Property | Agrupación de avisos que representan la misma propiedad. |
| PropertyListing | Asociación, evidencia y confianza de agrupación; posibilidad de deshacerla. |
| PriceHistory | Precio y moneda originales por aviso y momento observado. |
| PropertyPreference | Favorita, descartada o para visitar, más notas privadas. |
| SavedSearch | Nombre, filtros versionados y canales de alerta. |
| SyncRequest | Cola persistente de actualizaciones manuales, estado y solicitante. |
| SyncRun / SourceRun | Fechas, fuente, alcance, cobertura, contadores y errores sanitizados. |
| Notification | Evento, búsqueda, propiedad, canal, intentos y estado; restricción de unicidad. |
| Session / LoginAttempt | Sesiones revocables y control de intentos de acceso. |
| AppSettings | Horario y cotización configurables; sin credenciales de servicios. |

Los datos desconocidos serán null. Nunca se inferirá un municipio sólo por una coordenada o nombre ambiguo de barrio. Se conservará la localidad original además del municipio normalizado. La conversión monetaria será explícita y mostrará la cotización; no se compararán monedas distintas como si fueran equivalentes.

Estado activa/inactiva separado de los eventos de cambio de precio. Una superficie total menor a la cubierta se conservará como dato original con advertencia de calidad; no se corregirá inventando valores. Fecha de modificación del portal no se interpretará como fecha de publicación.

## Cobertura, bajas y deduplicación

Una corrida fallida o parcial no dará de baja avisos. Las ausencias se contabilizarán sólo en recorridos completos del mismo alcance y luego de un umbral configurable. Un límite de páginas alcanzado, un selector roto, una página de bloqueo con HTTP 200 o una caída anormal del número de avisos impedirán declarar cobertura completa. Las pruebas puntuales de fuentes no acreditan cobertura provincial.

La agrupación usará municipio, dirección, unidad/piso cuando existan, tipo, superficies, precio y similitud de título/fotos. Coincidir en edificio y precio no será suficiente. Sólo se agruparán automáticamente coincidencias de alta confianza; cada ficha conservará sus enlaces y precios por fuente. Las fotos requerirán una etapa específica de descarga acotada y comparación, pendiente de implementación.

## Frontend y API

Diseño primero para celular: lista con fotos de carga diferida, filtros en panel accesible, controles táctiles, paginación y estados de carga/vacío/error. Ninguna clave o credencial en el bundle. Orden y filtros se validarán en el backend; el cliente no descargará toda la base para filtrar.

MVP: operación, tipo, municipio múltiple, moneda/precio, dormitorios, superficie y orden fecha/precio. Luego se completarán palabras clave, demás características, conversión y precio por m². Mapa Leaflet con clusters sólo para coordenadas disponibles; sin coordenadas inventadas ni geocodificación masiva por defecto.

## Alertas

Email SMTP obligatorio y Telegram opcional, configurados por entorno. Outbox persistente, reintentos y registro de eventos únicos por búsqueda/propiedad/canal. No se volverá a avisar una propiedad sólo por aparecer en otra fuente. La carga inicial no enviará todo el catálogo por defecto. Los mensajes incluirán foto, precio, ubicación, características y enlace original.

No es posible garantizar exactamente un envío ante un timeout de SMTP después de que el servidor haya aceptado el mensaje. Se usará Message-ID estable y se conservará el estado de entrega para reducir duplicados y hacer visibles los casos ambiguos.

## Etapas y verificación

1. Validación: informe reproducible de acceso, campos y restricciones; selección de dos fuentes reales.
2. MVP: conectores, modelo PostgreSQL, migraciones, API con login, filtros/lista responsive, actualización manual en worker, Compose de desarrollo y guía de Railway. Pruebas de parsers, normalización, filtros, autenticación, migración e idempotencia.
3. Seguimiento: deduplicación, historial, bajas seguras, favoritos/descartadas/para visitar y notas; pruebas de falsos positivos y fallas parciales.
4. Exploración: grilla, mapa y filtros/órdenes avanzados; verificación móvil.
5. Automatización: horario diario, búsquedas guardadas, email y Telegram opcional; pruebas de matching, reintentos y prevención de avisos repetidos.

Cada entrega tendrá comandos ejecutables, datos de prueba identificados, resultados de checks y límites conocidos. Nunca se presentarán fixtures como publicaciones vigentes.

## Plataforma de referencia

Railway será la referencia inicial: servicio web, PostgreSQL y worker privado. Alternativa: servicio cron que ejecute `sync` y termine. Se documentarán la migración previa al despliegue, variables compartidas, backups y prueba de conectividad desde la IP del servidor.

Documentación consultada: [PostgreSQL](https://docs.railway.com/databases/postgresql), [red pública y HTTPS](https://docs.railway.com/networking/public-networking), [cron y workers](https://railway.com/guides/run-cron-jobs-background-workers-railway). No se promete un costo fijo ni se contrataron recursos: el costo depende de uso y plan al desplegar.
