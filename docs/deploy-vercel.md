# Desplegar MDZ Home en Vercel

Configuración preparada el 12 de diciembre de 2026. No se crearon proyectos, bases ni cargos online. El despliegue real requiere tu cuenta Vercel y PostgreSQL; el build nativo necesita vincular ese proyecto.

## Cómo corre online

```text
Celular → HTTPS → Vercel / FastAPI + React → PostgreSQL
Vercel Cron → GET /api/cron/sync → cola en PostgreSQL
Worker Docker / Daemon → cola → REM + Calle → PostgreSQL
```

`asgi.py` exporta la aplicación para el runtime Python. La web sólo consulta o encola: nunca inicia scrapers, threads, scheduler ni migraciones. El worker corre continuamente, sin dominio ni puerto público. Datos, sesiones y pedidos viven en PostgreSQL; no necesita disco persistente.

`vercel.json` configura Python/FastAPI, una función de hasta 60 segundos, cron diario y un Daemon de una instancia en `iad1`. React se compila con `npm run build`. Los assets quedan en `app/static` y se sirven por FastAPI, conservando los headers de seguridad; la promoción CDN está deshabilitada deliberadamente. El root del Daemon es el repositorio compartido y su imagen copia únicamente backend, dependencias y migraciones.

Fuentes oficiales: [FastAPI](https://vercel.com/docs/frameworks/backend/fastapi), [runtime Python](https://vercel.com/docs/functions/runtimes/python), [configuración de Daemons](https://vercel.com/docs/daemons/config-reference).

## 1. Elegir recursos y plan

Necesitás un repositorio Git, un proyecto Vercel y PostgreSQL administrado accesible por TLS desde Vercel. Elegí base y worker en una región próxima a la función. El proveedor de PostgreSQL debe entregar una conexión **directa**, además de una pooled si querés usarla para la web.

Daemons está en beta pública. Antes de desplegar revisá disponibilidad y consumo en tu cuenta. El manifiesto pide una instancia de 1 GiB; incluso mientras espera consume cuota de memoria. Con la cuota Hobby documentada de 420 GB-h mensuales, 1 GiB durante 30 días consume aproximadamente 720 GB-h: **no alcanza para un worker continuo todo el mes**. Para 24/7 elegí un plan/cuota suficiente o alojá el worker aparte. No se presupone gratuidad. [Límites y cuotas de Daemons](https://vercel.com/docs/daemons/limits).

Alternativa ya compatible: web en Vercel y la misma imagen `Dockerfile.worker` en un worker de Railway/otro host, compartiendo PostgreSQL. En ese caso eliminá `daemons` de `vercel.json` y ejecutá el worker externo; mantené el cron de Vercel que encola pedidos. No actives también otro cron diario para la misma carga.

## 2. Preparar secretos

Copiá `.env.production.example` a `.env.production` sólo en tu computadora y completalo. Ambos patrones están excluidos de Git excepto la plantilla sin credenciales. No pegues secretos en el chat ni en código.

Podés generar hash y secretos sin Python local:

```powershell
docker build -f Dockerfile.worker -t mdz-home:worker .
docker run --rm -it mdz-home:worker python -m app.cli hash-password
docker run --rm mdz-home:worker python -m app.cli secret
docker run --rm mdz-home:worker python -m app.cli secret
```

Usá un secreto para `SESSION_SECRET` y otro para `CRON_SECRET`. Guardalos en tu gestor de secretos. El hash Argon2id conserva sus `$`: en archivos dotenv va entre comillas; al cargarlo en Vercel pegá el valor sin comillas externas.

| Variable | Valor de Production |
| --- | --- |
| `ENVIRONMENT` | `production` |
| `PUBLIC_URL` | Origen HTTPS canónico, por ejemplo `https://mdz-home.vercel.app`, sin rutas. |
| `DATABASE_URL` | URL PostgreSQL web directa o pooled, con `sslmode=require` o verificación más estricta del proveedor. |
| `WORKER_DATABASE_URL` | URL **directa** o pool en modo **sesión**, con TLS, a la misma base/esquema. Obligatoria en Vercel Production. |
| `MIGRATION_DATABASE_URL` | Opcional: URL directa con permiso DDL; si falta usa la del worker. |
| `ADMIN_USERNAME` | Tu único usuario. |
| `ADMIN_PASSWORD_HASH` | Hash Argon2id generado localmente. |
| `SESSION_SECRET` | Secreto aleatorio, mínimo 32 caracteres. |
| `CRON_SECRET` | Otro secreto, mínimo 32 caracteres ASCII sin espacios. |
| `DB_POOL_MODE` | `null`, valor predeterminado. |
| `ENABLED_SOURCES` | `rem,calle` |
| `SCRAPER_USER_AGENT` | Identificación y contacto propios. |
| `SCRAPER_DELAY_SECONDS` | `2` o una pausa mayor. |
| `WORKER_POLL_SECONDS` | `5` por defecto. |
| `SCRAPER_PROXY_URL` | Opcional; también `REM_PROXY_URL` y `CALLE_PROXY_URL`. |

No uses un pool en modo transacción para el worker o las migraciones. Los advisory locks de sesión necesitan conservar el mismo backend PostgreSQL entre commits. La web usa locks de transacción y conexiones cortas con `NullPool`; admite una URL pooled y deshabilita prepared statements del cliente. El código no puede deducir el modo del pool mirando su URL: confirmalo con el proveedor.

Si la contraseña de la base tiene caracteres especiales, debe estar codificada en la URL según la conexión que entregue el proveedor. No desactives validación TLS para resolver errores de conexión.

## 3. Crear el proyecto Vercel

1. Importá la rama `main` de [ajperalta-dev/mdzhome](https://github.com/ajperalta-dev/mdzhome). No incluyas `.env*` con secretos, `.local`, datos ni `.vercel`. Las plantillas `.env.example` y `.env.production.example` sí pueden versionarse.
2. Importá el repositorio en Vercel. Root Directory: raíz del repo. Framework Preset: **FastAPI**, ya declarado en `vercel.json`. Node 22 y Python 3.12. Build Command: `npm run build`. No elijas el preset Docker ni apuntes Root Directory a `frontend`.
3. Elegí o reservá el dominio Production y cargá su origen HTTPS en `PUBLIC_URL`. Abrí la aplicación desde ese origen exacto, no desde la URL aleatoria de cada deployment. Después de cambiar dominio, actualizá la variable y redeployá.
4. Agregá las variables de la tabla con alcance **Production**, usando la misma base para web, worker y migraciones. Vercel entrega las variables del despliegue al Daemon automáticamente. No declares sus valores como `ARG`, `ENV` ni `RUN echo` en el Dockerfile.
5. Dejá que Vercel establezca `VERCEL_ENV`; no lo sobrescribas. Daemons y crons se ejecutan en Production. El código rechaza el cron y las solicitudes de scraping de previews de Vercel. Si necesitás previews de la web, configurá base, usuario, secreto de sesión y URL aislados; nunca compartas la base ni credenciales de producción.

El build no toca PostgreSQL. La importación ASGI valida configuración, pero no conecta ni modifica la base. Si falta una variable, corregila antes de redeployar; no se habilita acceso anónimo como fallback.

## 4. Aplicar migraciones antes del primer despliegue

Con las variables completas en `.env.production`, aplicá el esquema mediante la conexión directa:

```powershell
docker run --rm --mount "type=bind,source=$($PWD.Path)/.env.production,target=/app/.env,readonly" mdz-home:worker python -m app.cli migrate
```

Se monta como archivo dotenv para interpretar bien las comillas del hash; no confundas ese formato con los valores literales de `docker --env-file`. El rol de migración necesita permiso de crear/modificar tablas. El archivo permanece local y no forma parte de la imagen.

No ejecutes migraciones en el Build Command: los builds pueden corresponder a previews, fallar o repetirse. El worker también usa `worker --migrate` al arrancar, con un lock de migraciones para evitar ejecuciones concurrentes. La migración previa sigue siendo necesaria para que la primera petición web encuentre las tablas antes de que arranque el Daemon.

Para versiones futuras, aplicá primero migraciones compatibles con web y worker anteriores; luego desplegá. Cambios destructivos requieren un procedimiento específico y backup.

## 5. Desplegar web y worker

Desplegá a Production desde Vercel. Por CLI, después de instalar una CLI actual y vincular tu proyecto:

```powershell
vercel login
vercel link
vercel pull --yes --environment=production
vercel build --prod
vercel deploy --prod
```

El archivo `.vercel` puede contener configuración y secretos descargados: está ignorado por Git, Docker y Vercel. Para reproducir un build local se requiere proyecto vinculado, variables Production y herramientas Linux para construir el Daemon; `vercel dev` no inicia Daemons. Consultá [desarrollo local de Daemons](https://vercel.com/docs/daemons#local-development).

En el panel confirmá una instancia `scraper` activa. No agregues dominio ni healthcheck HTTP al Daemon: sólo hace conexiones salientes. Sus logs deben mostrar `worker_ready`. La política de Vercel lo reinicia si falla; los errores de fuente no matan el loop. Si falta la base o la migración falla al arrancar, corregí la configuración antes de reiniciar repetidamente.

El worker atiende SIGTERM/SIGINT, cancela pausas/reintentos y conserva pedidos interrumpidos en cola. Su ventana de terminación configurada es de 60 segundos; los HTTP tienen timeout de 25 segundos. Una detención forzada todavía puede ocurrir: los registros `running` abandonados se marcan `interrupted` al recuperar el lock. Revisá el panel y repetí la solicitud cuando haga falta.

## 6. Activar y probar el cron

El manifiesto define `GET /api/cron/sync` con `0 11 * * *`: aproximadamente **08:00 de Argentina**, con expresión UTC. El horario puede variar según la precisión del plan; no se promete ejecución al minuto. Cambiá la expresión y redeployá para ajustar la hora. [Uso de Cron Jobs](https://vercel.com/docs/cron-jobs/usage-and-pricing).

Vercel envía `Authorization: Bearer <CRON_SECRET>`. Sin secreto o en preview la ruta devuelve 503; con autorización incorrecta devuelve 401. Con autorización válida guarda o reutiliza un pedido y devuelve 202 inmediatamente. Ni una cookie de usuario ni el user-agent del cron sustituyen ese secreto. La respuesta no se cachea. [Protección del cron](https://vercel.com/docs/cron-jobs/manage-cron-jobs#securing-cron-jobs).

Ejecutá una vez el cron desde el panel y verificá que:

- Devuelve 202 y no permanece ejecutándose durante todo el scraping.
- El worker toma el pedido; la UI muestra la corrida y luego resultados por fuente.
- Repetir la invocación mientras hay un pedido pendiente/activo devuelve el mismo pedido.
- El botón manual, con sesión y CSRF válidos, usa la misma cola.

Si rotás `CRON_SECRET`, actualizalo en Production y redeployá: tanto el emisor como el receptor usan la copia del despliegue activo. No guardes el secreto en query strings, capturas, logs ni el bundle React.

## 7. Verificación online

1. Abrí HTTPS desde el celular. La pantalla de login debe cargar con estilos, y `/api/listings` sin sesión devolver 401.
2. Ingresá con tus credenciales. La cookie debe ser HttpOnly, Secure y SameSite; la aplicación no guarda tokens en localStorage.
3. Pedí una actualización y cerrá el navegador. Al volver debe haber una corrida registrada por el worker. La recolección tarda varios minutos por las pausas.
4. Confirmá ambas fuentes, fotos y filtro de una zona/precio. Una fuente bloqueada desde la IP del servidor debe figurar como fallida o parcial, sin cortar la otra. Configurá un proxy autorizado si corresponde; el código no elude CAPTCHA.
5. Probá el cron y verificá una corrida diaria posterior. 202 confirma encolado, no scraping exitoso.
6. Revisá consumo/cuotas del worker y conexiones de PostgreSQL. Configurá backups y probá una restauración en otra base.

No se agregó confianza general a `X-Forwarded-Proto` dentro de la app: el runtime ASGI de Vercel debe entregar el esquema HTTPS. `FORWARDED_ALLOW_IPS` sólo corresponde a Uvicorn detrás de un proxy en hosts como Railway, no a esta función nativa. Si un despliegue devuelve «Se requiere HTTPS», verificá el runtime y la URL antes de cambiar la seguridad.

## Fallas frecuentes

| Síntoma | Revisar |
| --- | --- |
| Build nativo pide project settings | Vincular cuenta/proyecto con `vercel link` y descargar configuración Production con `vercel pull`. |
| Configuración inválida | Variables Production, hash completo, secretos de 32+ caracteres y URLs PostgreSQL válidas. Los errores no imprimen sus valores. |
| Login devuelve 403 | Dominio visitado y `PUBLIC_URL` deben coincidir exactamente. |
| Solicitud queda en espera | Daemon activo, cuota disponible, acceso a la misma base y esquema. |
| Cron 401/503 | `CRON_SECRET`, redeploy después de editarlo y entorno Production. |
| Corridas simultáneas | Confirmar que worker usa URL directa y que todos apuntan a la misma base. |
| Falla una fuente | Panel de corridas, robots, HTTP 403/429, IP de salida y proxy por fuente. |
| Tabla inexistente | Aplicar `migrate` contra la base correcta antes de servir tráfico. |

## Alcance de lo verificado

El código, las imágenes Docker, el build React, los tests PostgreSQL y el manifiesto se verifican localmente. El build nativo de Vercel y las IPs de salida de la cuenta sólo pueden confirmarse después de vincular el proyecto. No se informa un despliegue exitoso ni un dominio online hasta que esa prueba exista.
