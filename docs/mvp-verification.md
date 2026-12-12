# Verificación del MVP

Fecha: 12 de diciembre de 2026. Se usaron bases y credenciales temporales de QA, sin desplegar ni contratar recursos online. Los resultados de recolección son observaciones de esta fecha, no promesas de cobertura futura.

## Conectores reales

Corrida completa del pipeline contra PostgreSQL real, sin proxy, con pausas de dos segundos y verificando robots antes de las páginas.

| Fuente | Páginas recorridas | Avisos guardados | Fuera de tipo/zona | Errores |
| --- | ---: | ---: | ---: | ---: |
| REM | 4 solicitudes de listado (incluye página 1 enlazada) | 24 | 8 | 0 |
| Calle Propiedades | 8 | 63 | 5 | 0 |

Resultado: 87 avisos, corrida `complete`. Calle ofreció dos URLs para al menos un mismo ID; sólo se guardó una identidad por fuente/id externo. No se agruparon propiedades entre fuentes. No se dieron de baja avisos.

Ambos robots devolvieron 404, como en la validación inicial. La ausencia de reglas no se presenta como permiso expreso de reutilización. No se solicitó información de contactos ni se hicieron consultas comerciales a las inmobiliarias.

## Pruebas automáticas

La suite final de **22 tests pasó** en la imagen Docker con Python 3.12 y PostgreSQL 17 real; ninguna prueba de integración fue omitida. Se crearon esquemas temporales aislados, se aplicó Alembic y se comparó el esquema con los modelos.

Cobertura: normalización, parsers con HTML sintético, protección contra mezclar tarjetas relacionadas, campos desconocidos, superficie inconsistente, moneda, municipios, reglas robots con comodines, paginación parcial, filtros combinados, login/rate limit, CSRF/origen, revocación, HTTPS/cookie Secure, idempotencia, historial de cambios y continuación ante falla de una fuente.

El test client de Starlette emite un aviso de deprecación sobre httpx; no es un fallo ni afecta al cliente de scraping. Se mantiene httpx compatible con el stack probado.

## Frontend

TypeScript y compilación Vite/Tailwind completados dentro del Dockerfile. Bundle JavaScript aproximado: 67 kB gzip. La revisión en navegador confirmó ingreso privado, lista con avisos reales, filtros a 390 px y apertura del detalle. El ejemplo «departamento, Godoy Cruz, hasta USD 60.000» encontró la ficha de REM con USD 50.000 y 35 m² cubiertos, mostrando la advertencia de superficie total inconsistente. Las imágenes se cargan por URL y tienen fallback.

## Dependencias y empaquetado

Compose se levantó completo en un proyecto de QA separado: base sana, migración terminada, web y worker operativos. Una solicitud HTTP real devolvió 202 y el worker guardó cuatro avisos (dos por fuente). Se impuso un límite de dos fichas por fuente exclusivamente para esta prueba: ambas se informaron correctamente como parciales al alcanzar el límite. El acceso sin sesión devolvió 401 y el login válido 200.

Se corrigieron alertas de Vite y dependencias Python transitivas antes de entregar. npm audit y la auditoría del inventario completo de paquetes Python de la imagen no reportaron vulnerabilidades conocidas en las versiones verificadas. Esto no sustituye futuras actualizaciones.

Dockerfile multi-stage: React compilado en Node 22; API/worker en Python 3.12, con usuario no root. Los secretos y datos de QA están excluidos del contexto de build y de Git.

## Límites

No se probó Railway con una cuenta del usuario: falta desplegar y confirmar acceso a las fuentes desde su IP. HTTPS se probó en la aplicación mediante requests HTTPS del test client, no mediante un dominio público con TLS real. La guía configura el edge HTTPS de Railway y un cron diario independiente.

MVP enfocado en venta y lista. Favoritos, notas, deduplicación entre portales, mapa y alertas siguen pendientes de las siguientes etapas. Las credenciales de QA no son credenciales del usuario ni se convierten en configuración de producción.

## Adaptación posterior a Vercel

- **31 tests pasaron**, incluyendo PostgreSQL real y nuevas pruebas de cron, prevención de escritura desde previews, URL directa para worker/migraciones y apagado cooperativo. El manifiesto se contrastó con el esquema oficial de Vercel sin errores de configuración.
- `npm run build` desde la raíz compiló React y TypeScript. `Dockerfile.worker` construyó el worker separado; el Dockerfile web construyó el entrypoint ASGI y sus assets.
- Prueba HTTP entre procesos independientes en contenedores: HTML y JavaScript respondieron 200; acceso sin sesión, 401. El cron autenticado devolvió 202 en aproximadamente 0,02 s, sin iniciar ninguna corrida en la web. Cron y botón manual reutilizaron el mismo pedido.
- El worker de esa prueba guardó cuatro avisos reales, dos por fuente, con estado parcial por el límite de QA intencional. SIGTERM produjo `worker_stopped` y código de salida 0. Los datos y secretos de QA no se exportan al repositorio.
- La CLI Vercel 69.1.0 pudo ejecutarse. `vercel build --prod` pidió configuración de proyecto vinculado (`project_settings_required`): **no se verificó el build nativo de la cuenta ni se desplegó online**. Se requiere vincular la cuenta, cargar PostgreSQL/secretos y ejecutar la guía de despliegue.

La prueba completa de scraping de 87 avisos corresponde a la carga inicial del MVP documentada arriba; no se repitió el catálogo completo para cada cambio de empaquetado.
