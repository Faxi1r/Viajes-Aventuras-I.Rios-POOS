# Validaciones y seguridad

## Cómo se valida un formulario

1. `presentation/menus.py` solicita el dato.
2. `presentation/console.py` lo recibe mediante `ask_valid()`.
3. `_loop()` llama a la función indicada, por ejemplo `clean_person_name()` o `clean_email()`.
4. Si el dato no sirve, el validador lanza `ValidationError`; la consola muestra el mensaje y vuelve a pedir ese campo.
5. El servicio valida otra vez antes de guardar. Así las reglas no dependen solo del menú.

`clean_person_name()` es para nombres de personas. `clean_name()` se usa para destinos y paquetes, porque un nombre como `Ruta 5` sí es válido.

## Límites principales

Los valores se definen en `src/travel_adventure/config.py`.

| Dato | Límite |
|---|---:|
| Nombre | 120 caracteres |
| Correo | 150 caracteres |
| Ubicación | 150 caracteres |
| Descripción | 1.000 caracteres |
| Contraseña de cliente | mínimo 8 caracteres |
| Contraseña de administrador | mínimo 12 caracteres |
| Contraseña para bcrypt | máximo 72 bytes |
| Intentos fallidos | 3 antes del bloqueo |
| Destinos por paquete | 2 a 20 |
| Estadía por destino | 1 a 60 días |
| Duración del viaje | máximo 365 días |
| Salida del paquete | futura y hasta 3 años por delante |
| Cupos del paquete | 1 a 500 |
| Pasajeros por reserva | 1 a 10 |
| Costo diario | 0,01 a 1.000.000 |
| Sesión inactiva | 30 minutos |

También se comprueban fechas reales, correos, importes, estados, destinos repetidos, orden del itinerario y capacidad disponible.

## Controles de seguridad

- Las contraseñas se guardan como hash bcrypt. No se guardan ni se registran en logs en texto plano.
- Después de tres intentos fallidos, la cuenta queda bloqueada. Un inicio de sesión correcto reinicia el contador.
- Los servicios comprueban el rol antes de ejecutar operaciones. Ocultar una opción del menú no reemplaza ese control.
- El cliente consulta y cancela solo sus propias reservas. El administrador puede consultar todas las reservas y cancelar las confirmadas antes de la salida.
- Las consultas SQL usan parámetros, no concatenan el texto ingresado por el usuario.
- Las reservas y la devolución de cupos se ejecutan en transacciones. Si una parte falla, se revierte la operación.
- La base SQLite y los archivos de configuración local se mantienen fuera del repositorio.

## Detalles que conviene recordar

- Desactivar un destino o retirar un paquete cambia su estado; no borra físicamente el registro.
- El precio guardado en cada parada conserva el costo usado al crear el paquete. Cambiar después el costo diario de un destino no modifica paquetes existentes.
- El seguimiento administrativo muestra reservas, clientes y cupos por paquete. No es seguimiento GPS.
- No hay pasarela de pago ni reembolso monetario.
