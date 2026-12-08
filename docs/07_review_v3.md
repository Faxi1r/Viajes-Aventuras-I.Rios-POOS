# 07 - Revisión v3 (validaciones, arquitectura, credenciales, tipado y terminal)

Cada corrección tiene prueba en `tests/test_review_v3.py` (o una prueba adaptada). Total: 76 pruebas.

## Errores encontrados y corregidos

| # | Área | Problema (reproducido antes de corregir) | Corrección |
|---|---|---|---|
| 1 | Lógica | Un paquete que **ya comenzó** seguía en la lista de reservables y `check_availability` decía `True`; solo fallaba al reservar. | `list_bookable` filtra `start_date > hoy`; `check_availability` considera la fecha. |
| 2 | Terminal | Pegar más de 2000 caracteres en el prompt del **menú** cerraba el programa (código 2). | `_pick` captura el error y vuelve a preguntar. |
| 3 | Terminal | En formularios, una entrada demasiado larga cancelaba todo el formulario. | `_loop` repregunta solo ese campo. |
| 4 | Terminal | `table([], [])` lanzaba `TypeError`. | Retorno temprano. |
| 5 | Seguridad | Un texto con secuencias ESC guardado en la BD llegaba tal cual a la terminal. | `safe()` en toda salida que viene de la BD. |
| 6 | Arquitectura | La presentación calculaba el precio (`Booking.calculate_total`): regla de negocio en el menú. | `BookingService.quote()`; las reglas de reserva están en un solo método (`_bookable`). |
| 7 | Credenciales | `MYSQL_PASSWORD=change_me` (valor del `.env.example`) se aceptaba. | `ConfigError` con contraseñas de ejemplo. |
| 8 | Credenciales | `DB_AUTO_CREATE=flase` (error de tipeo) significaba `true` en silencio. | Booleano estricto; si no se entiende, `ConfigError`. |
| 9 | Credenciales | Usuario `root` solo avisaba en el log; `.env` legible por otros no se detectaba. | `startup_warnings()`: `main.py` los muestra en pantalla (stderr). |
| 10 | Límites | La BD aceptaba descripciones de 50 000 caracteres y fechas como `'garbage'`. | `CHECK` de largo (1-1000) y de fecha real (SQLite y MySQL). |
| 11 | Arranque | bcrypt corría al importar (`DUMMY_HASH`, ~0,25 s en cada import). | `dummy_hash()` perezoso con `lru_cache`. |
| 12 | Arranque | Ctrl+C durante el inicio mostraba traceback. | Salida limpia, código 130. |
| 13 | Errores | El mensaje de esquema decía "antiguo" aunque faltaran tablas. | Mensaje correcto para ambos casos. |
| 14 | Tipado | `convert.py` y `_to_user` sin anotaciones. | Anotados (`object`, `Optional[Dict[str, Any]]`). |

## Terminal (nuevo diseño)

Un solo color de acento, sin cajas ni emojis. Títulos con regla fina que se ajusta al ancho; mensajes con barra
de color (verde = hecho, rojo = problema); paquetes como "tickets" de 3 líneas (precio, fechas + medidor de cupos,
ruta en orden de visita); menú en dos columnas con el usuario a la derecha; prompt `etiqueta ›` con edición de línea
(flechas e historial). Sin color si se redirige la salida, `NO_COLOR` o `TERM=dumb`; sin UTF-8 usa ASCII.
Anchos calculados por ancho real en pantalla (acentos y CJK) y recorte con `…`.

## Sigue abierto (ordenado por riesgo)

1. **Sprint 3: salidas programadas, pasajeros por reserva y avance del viaje.** El código y los 4 diagramas
   siguen el diseño del Sprint 1 (5 tablas). Las láminas de las semanas 2 y 3 piden además: misma oferta en varias
   fechas con cupos independientes, pasajeros por reserva, etapas del viaje con fecha y responsable, y consultas
   por paquete/período/estado. Es el mayor riesgo para la entrega final.
2. El administrador no puede ver reservas ni paquetes agotados o ya iniciados; no hay cancelación de reservas
   (el estado `CANCELLED` no se usa).
3. Bloqueo permanente por correo: cualquiera puede bloquear una cuenta (incluida la del único admin). Mejor
   `locked_until` (15 min) y un solo mensaje genérico.
4. SQLite guarda dinero como `REAL`; lo correcto son centavos enteros.
5. `IF NOT EXISTS` no migra: para aplicar los nuevos `CHECK` en una BD existente, borra `data/*.db`.
6. MySQL sin TLS; sin expiración de sesión; `list_bookable` hace una consulta de ruta por paquete (N+1).

## Cómo se verificó (y sus límites)

Pruebas con `unittest` (76 OK) y sesiones reales en un pseudo-terminal (cliente y admin, con color).
**No se pudieron ejecutar** `mypy`, `ruff`, `bandit` ni MySQL real (sin red en el entorno de revisión): corre
`mypy src scripts --check-untyped-defs` y las pruebas con `DB_ENGINE=mysql` antes de entregar.
