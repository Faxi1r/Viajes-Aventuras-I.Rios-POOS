# Push 3 - Validaciones, reglas de negocio y CRUD

## Objetivo

Consolidar las reglas de entrada y completar la modificación administrativa de destinos y paquetes sin cambiar la arquitectura ni rehacer la interfaz del Push 2.

## Cambios principales

### 1. Nombres coherentes

- Los nombres de destinos y paquetes se normalizan a Unicode NFC.
- Se eliminan espacios al inicio y al final y se reducen grupos de espacios internos a uno.
- La detección de duplicados ignora mayúsculas/minúsculas y se aplica también a registros inactivos.
- Al modificar el nombre, el registro actual se excluye de la búsqueda de duplicados.

### 2. Validación de destinos

- El estado debe ser un `DestinationStatus` válido.
- El costo diario se mantiene dentro del rango de negocio configurado.
- La desactivación continúa siendo reversible; no se elimina físicamente un destino referenciado por itinerarios.
- Modificar el costo diario de un destino no recalcula los paquetes existentes: cada parada conserva su `associated_cost` como fotografía del costo aplicado al crear o reemplazar el itinerario.

### 3. Validación de paquetes

- El itinerario acepta entre 2 y 20 destinos, sin IDs repetidos.
- Cada parada tiene entre 1 y 60 días de estadía.
- El orden del itinerario debe ser secuencial desde 1.
- La suma de estadías no puede superar la duración del viaje.
- La salida debe ser futura, no superar el horizonte configurado y el viaje no puede exceder la duración máxima.
- La capacidad se limita al rango configurado y el precio por persona debe ser positivo y no exceder el máximo.
- No se permiten nombres de paquete duplicados.

### 4. Modificación de paquetes

La operación se realiza dentro de una sola transacción. Si el cambio de itinerario falla, se revierte la actualización y se conservan el itinerario y el precio anteriores.

- Sin historial de reservas: se pueden modificar nombre, descripción, fechas, capacidad e itinerario.
- Con cualquier registro de reserva (confirmado o cancelado): se bloquean nombre, fechas e itinerario para no reescribir la referencia histórica. Se permite cambiar descripción y capacidad.
- La capacidad nunca puede quedar por debajo de la cantidad de personas con reservas confirmadas.
- Cuando cambia la capacidad, los cupos disponibles se recalculan como `capacidad total - personas confirmadas`.
- La edición y el cambio de estado bloquean la fila del paquete en MySQL; la reserva también bloquea esa fila antes de leer precio y cupos. Así las operaciones administrativas y las reservas no trabajan sobre una misma versión desactualizada del paquete. En SQLite, el descuento de cupos sigue protegido por una actualización condicional dentro de la transacción.
- Un viaje que ya comenzó o finalizó no se puede modificar.
- La retirada de un paquete es lógica (`INACTIVE`); no existe borrado físico desde la interfaz.
- Un paquete finalizado no puede volver a publicarse.

### 5. Persistencia

Los esquemas SQLite y MySQL ahora declaran límites de capacidad, costo diario, costo por parada, estadía, orden de parada, precio y cantidad de personas. Las validaciones de servicios siguen siendo obligatorias y se aplican también a bases de datos existentes.

**Nota de compatibilidad:** `CREATE TABLE IF NOT EXISTS` no agrega restricciones `CHECK` nuevas a tablas que ya existían. Por eso, en una base creada antes de Push 3, los límites siguen protegidos por la capa de servicios; para tener también las restricciones nuevas a nivel de base, se debe crear una base nueva con el esquema actualizado o preparar una migración específica del motor. Este Push no agrega columnas ni requiere migrar datos.

## Reglas para conservar el historial

- Los precios de las reservas son snapshots y no se recalculan al modificar destinos o paquetes.
- Si un paquete tiene registros de reserva, su nombre, fechas e itinerario quedan bloqueados.
- Los cupos se mantienen coherentes con las reservas confirmadas.
- Los paquetes y destinos se retiran mediante estado, no con `DELETE` físico desde las opciones normales.

## Pruebas añadidas

`tests/test_push3.py` cubre nombres duplicados, normalización de nombres, estado inválido, validación de itinerarios, modificación de paquetes sin reservas, restricciones ante historial, capacidad mínima según reservas, paquetes iniciados/finalizados y restricciones SQLite.

Ejecutar con dependencias instaladas:

```bash
python -m unittest discover -s tests -v
```

## Alcance no incluido

- Cancelación de reservas y devolución de cupos: siguiente avance.
- Prueba contra un servidor MySQL real: requiere un servidor disponible.
- Diagrama de clases y modelo físico: actualizar una vez estabilizadas las operaciones del código.
