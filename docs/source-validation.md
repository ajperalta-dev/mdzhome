# Validación inicial de fuentes

Fecha de referencia: 12 de diciembre de 2026. Pruebas puntuales desde esta computadora, mediante Python/urllib con user-agent identificable `MDZHome/0.1`. Se solicitaron páginas públicas sin cookies, login, proxy, Playwright ni intentos de eludir bloqueos. Las respuestas brutas de inspección están en `data/validation/`, excluido de Git.

## MercadoLibre

- Prueba: `GET https://api.mercadolibre.com/sites/MLA/search?category=MLA1459&q=Mendoza` sin credenciales.
- Resultado observado: HTTP 403. No permite confirmar búsqueda general, filtros ni cobertura con esta configuración.
- La documentación oficial muestra solicitudes autenticadas y búsquedas por vendedor; un token no garantiza por sí solo acceso al catálogo completo.
- Decisión: pendiente de validación autenticada, fuera de las dos fuentes operativas iniciales. No se pedirán tokens en el chat ni se incluirán en logs.
- Referencias: [ítems y búsquedas](https://developers.mercadolibre.com.ar/es_ar/usuarios-y-aplicaciones/items-y-busquedas), [cambios de recursos](https://developers.mercadolibre.com.ar/es_ar/api-docs-es/items-y-busquedas).

## Argenprop

- `https://www.argenprop.com/robots.txt`: HTTP 200. Bloquea `/api/`, múltiples parámetros y paginación general, con excepciones explícitas para páginas 1 a 3.
- `https://www.argenprop.com/casas/venta/mendoza`: HTTP 403 en la solicitud directa. El buscador web pudo mostrar contenido indexado; eso no acredita acceso del scraper ni vigencia de esos avisos.
- La URL probada corresponde a Mendoza Capital, no a toda la provincia.
- Decisión: bloqueada en la prueba directa, pendiente; no forma parte de las dos fuentes del MVP.

## REM Real Estate Mendoza — seleccionada

- [Listado de venta](https://realestatemendoza.com/propiedades.php?con_desc=Venta): HTTP 200, 12 enlaces únicos `a.property-card` en la primera página.
- Páginas 2 y 3 usando el parámetro `page` del formulario: HTTP 200, 12 y 8 enlaces respectivamente. Las tres páginas contienen 32 avisos distintos. Este conteo incluye tipos y ubicaciones que deberán filtrarse para el Gran Mendoza.
- [Ficha inspeccionada](https://realestatemendoza.com/ficha.php?prp_id=507&usr_id=115744): HTTP 200; identificador compuesto `115744-507`, precio y moneda, título/dirección, localidad, descripción, superficie total/cubierta, dormitorios, baños, cochera, antigüedad, expensas e imágenes accesibles en HTML.
- `robots.txt`: HTTP 404; no hay reglas de robots disponibles en esa URL. No equivale a autorización expresa de reutilización. Revalidar antes de cada corrida y detenerse si aparecen restricciones o bloqueos.
- Sin necesidad de JavaScript en los listados/ficha probados. Paginación mediante formulario GET: `con_desc=Venta&page=N`.
- Calidad observada: total 9 m² y cubierta 35 m² en la ficha de ejemplo. Su descripción explica un patio de 9 m²; no se reinterpretará automáticamente el campo total.
- No se verificó fecha original de publicación ni coordenadas fiables: quedarán null cuando no existan.
- Alcance validado: enumeración de las tres páginas de venta y una ficha. No se descargaron todas las fichas ni se certificó completitud del catálogo.

## Calle Propiedades — seleccionada

- [Listado de venta](https://www.callepropiedades.com.ar/estado/en-venta/): HTTP 200, 9 URLs únicas de propiedad en la primera página; enlaces públicos a páginas 2, 3 y última 8.
- [Ficha inspeccionada](https://www.callepropiedades.com.ar/propiedad/234368_casa-en-venta-c-cochera-en-lujan-de-cuyo/): HTTP 200, id `CP-234368`, USD 284.700, descripción, fotos, expensas, superficies, ambientes, dormitorios, baños, cocheras, antigüedad, ciudad y barrio en HTML.
- `robots.txt`: HTTP 404. Misma interpretación operativa que REM; no se atribuye un permiso expreso al titular.
- Sin necesidad de JavaScript para las páginas inspeccionadas. El conector seguirá únicamente enlaces de paginación del mismo dominio y alcance, con límite de seguridad.
- Calidad: la ficha distingue sup. total de 193 m² y terreno de 500 m². Se almacenarán por separado; no se mezclará superficie edificada con superficie del lote.
- La fecha visible es de actualización, no de publicación. No se inventará una fecha de publicación ni coordenadas.
- Alcance validado: primera página y una ficha, no las ocho páginas ni todo el catálogo. La completitud será una condición de aceptación del conector en el MVP.

## Otras alternativas inspeccionadas

| Fuente | Resultado | Decisión |
| --- | --- | --- |
| Zonaprop | Robots 200; listado de casas 200. Robots limita paginación a páginas 2–5. Sus términos, sección 1.5, restringen mecanismos de búsqueda ajenos a los provistos por el portal. | No seleccionada para automatización inicial; evaluar acceso acordado. |
| ORIGO | Robots 200 Allow /; listado y ficha 200, JSON-LD con precio, fotos, ubicación y fecha. Términos restringen la copia masiva. | No seleccionada para recolección diaria de catálogo sin aclarar el alcance permitido. |
| Inmobiliaria Mendoza | Inicio 200; robots 404. | No se profundizó: no cuenta como fuente validada. |
| Properati y RE/MAX | No probadas directamente en esta etapa. | Pendientes, sin afirmar disponibilidad ni bloqueo. |

Referencias: [robots de Zonaprop](https://www.zonaprop.com.ar/robots.txt), [términos de Zonaprop](https://www.zonaprop.com.ar/terminos.bum), [términos de ORIGO](https://www.origonegociosinmobiliarios.com.ar/terminos).

## Criterios de aceptación del MVP

- REM y Calle producen modelos normalizados a partir de datos reales y preservan el enlace y atribución.
- Se verifican todas las páginas permitidas del alcance, se deduplican IDs dentro de una fuente y se informa cobertura parcial cuando corresponde.
- Cambios de selector, HTTP 200 con página de bloqueo y registros inválidos quedan visibles como errores, nunca como un catálogo vacío exitoso.
- Ninguna baja automática a partir de esta validación puntual ni de un recorrido parcial.
- Prueba repetida desde el servicio online: un HTTP 200 doméstico no garantiza acceso desde Railway u otra IP de datacenter.
- Proxy opcional por entorno, credenciales redactadas, sin rotación automática ni evasión de CAPTCHA. Un bloqueo de una fuente no corta las demás.
