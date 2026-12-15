# Base de datos

El modelo usa nueve tablas. El diagrama editable está en `diagrams_en/Diagramas_Viajes_Aventura_FINAL.drawio` y los esquemas están en `sql/schema_sqlite.sql` y `sql/schema_mysql.sql`.

## Cómo se relacionan las tablas

```text
users 1 ──< bookings >── 1 tour_packages 1 ──< package_destinations >── 1 destinations
```

- Un cliente puede tener varias reservas.
- Un paquete puede recibir varias reservas.
- `package_destinations` une paquetes con destinos y guarda el orden de visita.
- Un destino puede aparecer en varios paquetes.

## Qué guarda cada tabla

- **users:** nombre, correo, hash de contraseña, rol e intentos fallidos de acceso.
- **destinations:** nombre, descripción, ubicación, costo diario y estado.
- **tour_packages:** fechas, capacidad total, cupos disponibles, precio por persona y estado administrativo.
- **package_destinations:** destinos del paquete, orden, días de estadía y costo guardado para esa parada.
- **bookings:** cliente, paquete, fecha, pasajeros, total y estado de la reserva.

- **departures:** vínculo entre paquete original y oferta fechada, con oferta única.
- **passengers:** nombre por pasajero y reserva.
- **booking_stages:** copia de etapas contratadas, clave (booking_id, stop_order).
- **travel_progress:** eventos con pasajero, reserva, etapa, fecha y administrador; claves foráneas compuestas.

## Estados de paquetes

En la base se guarda solamente el estado administrativo (`ACTIVE` o `INACTIVE`). El programa calcula el estado que muestra en pantalla:

| Estado | Cuándo aparece |
|---|---|
| DISPONIBLE | Está activo, aún no sale y tiene cupos. |
| AGOTADO | Está activo, todavía no sale y no quedan cupos. |
| EN CURSO | La fecha de hoy está entre la salida y el regreso. |
| FINALIZADO | La fecha de regreso ya pasó. |
| INACTIVO | El administrador retiró el paquete. |

## Reglas que cuidan los datos

- Las reservas apuntan a un usuario y a un paquete mediante claves foráneas.
- Las paradas pertenecen al paquete (`ON DELETE CASCADE`). Los destinos usados por itinerarios están protegidos (`ON DELETE RESTRICT`).
- Desde los menús no se borran destinos ni paquetes: se desactivan o retiran para conservar su historial.
- `associated_cost` guarda el costo de cada parada cuando se arma el paquete. Si después cambia el costo diario del destino, el precio del paquete existente no cambia.
- Al reservar se descuenta la cantidad de pasajeros. Al cancelar se devuelve esa misma cantidad. Cada operación se ejecuta en una transacción.
- Una reserva conserva el total con el que se creó, aunque más adelante cambien los datos del catálogo.

## SQLite y MySQL

SQLite se usa por defecto y no necesita un servidor. Guarda importes como `REAL`; el programa los convierte a `Decimal` para hacer los cálculos. MySQL usa `DECIMAL` para los importes y requiere un servidor configurado. Las restricciones `CHECK` requieren MySQL 8.0.16 o superior.

El código contempla ambos motores, pero la conexión completa con un servidor MySQL todavía debe probarse en ese entorno. Las pruebas automáticas usan bases SQLite temporales.

## Bases creadas con una versión anterior

La aplicación puede agregar la columna `tour_packages.status` cuando `DB_AUTO_CREATE=true`. Si la creación automática está desactivada, aplica una sola vez el script correspondiente:

- SQLite: `sql/migrate_package_status_sqlite.sql`
- MySQL: `sql/migrate_package_status_mysql.sql`

La migración conserva las reservas y los paquetes existentes. A las filas antiguas les asigna `ACTIVE`; los cupos disponibles determinan si el paquete aparece como agotado.

## Seguimiento de reservas

El administrador puede elegir un paquete y consultar las reservas relacionadas. La consulta une `bookings` con `users` y `tour_packages` para mostrar cliente, pasajeros, fecha, importe y estado. También muestra la capacidad y los cupos actuales del paquete. Es un seguimiento administrativo de reservas, no geolocalización GPS.

## Cancelación

Solo se puede cancelar una reserva confirmada antes del día de salida. El sistema cambia el estado a `CANCELLED` y devuelve los cupos dentro de la misma transacción. Si falla una de las operaciones, se revierte todo. No hay devolución de dinero porque el sistema no incluye pagos.
