# Push 2 - catálogo, estados y navegación

## Objetivo

Mejorar la experiencia de uso y separar el estado administrativo de un paquete de su disponibilidad operativa.

## Cambios incorporados

- Menús principales diferenciados para visitante, cliente y administrador.
- Una sola consulta pública de paquetes; cada paquete presenta sus destinos como itinerario.
- El administrador mantiene la gestión del catálogo de destinos y paquetes en submenús.
- Los paquetes guardan `status = ACTIVE | INACTIVE`.
- El estado operativo se calcula desde estado administrativo, fechas y cupos: disponible, agotado, en curso, finalizado o inactivo.
- La venta de los últimos cupos ya no cambia el estado administrativo.
- El administrador puede publicar o retirar paquetes y consultar todas las reservas.
- `0` cancela cualquier formulario, incluidos los campos de contraseña; en los menús `0` vuelve o cierra sesión/sale según el nivel.
- El registro inicia sesión automáticamente después de crear la cuenta.
- Un visitante que elige un paquete puede iniciar sesión o crear una cuenta desde el detalle y continuar con la reserva sin volver a buscar el paquete.
- Los destinos se muestran siempre por ID ascendente para que el orden no cambie al editar sus nombres.
- Desactivar un destino conserva siempre el registro, lo oculta para nuevos paquetes y permite reactivarlo. La opción de reactivación lista solo destinos inactivos; no existe borrado físico desde el menú.
- Las cuentas nuevas quedan autenticadas al finalizar el registro; el flujo de reserva también permite iniciar sesión/registrarse desde el detalle y continuar con el paquete elegido.
- El registro comprueba el correo antes de solicitar la contraseña; la restricción UNIQUE se mantiene como protección final.
- `scripts/seed_demo.py` agrega destinos y paquetes de demostración sin duplicar los registros de ejemplo que ya existen.
- La inicialización migra bases existentes y agrega `tour_packages.status` sin eliminar reservas ni paquetes.

## Flujo de datos

`presentation/menus.py` coordina la interacción; `services/` comprueba permisos y reglas; `repositories.py` ejecuta consultas parametrizadas; `data/database.py` gestiona conexión, transacción y migración. Los modelos calculan el estado operativo sin guardarlo en una segunda columna.

## Pruebas

La suite se ejecuta con:

```bash
python -m unittest discover -s tests -v
```

Las pruebas incluyen la migración de una tabla antigua con `is_available`, el ciclo de estados, la protección de roles, las cancelaciones de formularios y la ejecución repetida del cargador de datos.

## Pendiente para la fase documental

Los archivos Draw.io todavía reflejan el modelo previo. Se actualizarán después de estabilizar el código, junto con el informe técnico, los requerimientos y la planificación Jira.
