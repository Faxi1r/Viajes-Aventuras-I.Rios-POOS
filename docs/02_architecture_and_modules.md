# 02 - Arquitectura y módulos

El proyecto está organizado por responsabilidades para que sea sencillo localizar dónde se muestra información, dónde se aplican reglas y dónde se consulta la base de datos.

## Flujo general

```text
Presentation  →  Services  →  Repositories  →  Data / Database
     ↑                ↑             ↑
     └──── Models, Validators, Security and Exceptions ────┘
```

| Componente | Ubicación | Responsabilidad | No debe hacer |
|---|---|---|---|
| Inicio | `main.py`, `app.py` | Cargar configuración y conectar componentes | Implementar casos de uso |
| Presentación | `presentation/` | Menús, preguntas y resultados | Ejecutar SQL o definir reglas de negocio |
| Servicios | `services/` | Casos de uso, permisos y reglas del negocio | Mostrar menús o construir consultas SQL |
| Repositorios | `repositories.py` | Consultas parametrizadas y conversión de filas | Pedir datos al usuario |
| Base de datos | `data/database.py` | Conexión, transacciones y esquema | Decidir permisos de negocio |
| Modelos | `models.py` | Entidades, enums y reglas propias | Acceder a la base de datos |
| Seguridad | `security.py`, `validators.py` | Hash de contraseñas y validación | Ejecutar consultas SQL |
| Soporte | `config.py`, `messages.py`, `exceptions.py`, `logging_setup.py` | Configuración, mensajes, errores y logs | Concentrar casos de uso |

## Estructura

```text
src/travel_adventure/
├── app.py
├── config.py
├── models.py
├── validators.py
├── security.py
├── repositories.py
├── exceptions.py
├── messages.py
├── logging_setup.py
├── data/
│   └── database.py
├── services/
│   ├── auth.py
│   ├── catalog.py
│   └── bookings.py
└── presentation/
    ├── console.py
    └── menus.py
```

## Contenido de los módulos principales

| Módulo | Contenido |
|---|---|
| `models.py` | `User`, `Client`, `Admin`, `Destination`, `TourPackage`, `PackageDestination`, `Booking`, enums y funciones de dinero. |
| `validators.py` | Funciones `clean_*` y validaciones de usuarios, destinos, paquetes y reservas. |
| `security.py` | `hash_password()`, `verify_password()` y `dummy_hash()` con bcrypt. |
| `repositories.py` | `UserRepository`, `DestinationRepository`, `PackageRepository`, `BookingRepository` y conversión de datos. |
| `data/database.py` | `Database`, `Connection`, `Result`, `transaction()` e inicialización del esquema. |
| `services/auth.py` | `Session` y `AuthService`: registro, inicio/cierre de sesión, bloqueo y roles. |
| `services/catalog.py` | `DestinationService` y `PackageService`: administración del catálogo. |
| `services/bookings.py` | `BookingService`: cotización, reserva e historial. |
| `presentation/menus.py` | Menús público, administrativo y de cliente. |
| `presentation/console.py` | Entrada, salida, tablas y formato de terminal. |

## Flujos principales

### Explorar y reservar

1. `presentation/menus.py` muestra el catálogo y solicita el ID de un paquete.
2. `services/catalog.py` entrega paquetes activos cuyo viaje no ha finalizado.
3. `repositories.py` recupera el paquete junto con sus destinos en orden de visita.
4. `presentation/console.py` presenta fechas, cupos, precio, estado e itinerario.
5. Si no hay sesión, el menú permite iniciar sesión o crear una cuenta desde el detalle; después de autenticar, continúa con la reserva seleccionada. Si la sesión ya pertenece a un cliente, pasa directamente a la confirmación.
6. `services/bookings.py` cotiza y confirma la operación.
7. `repositories.py` descuenta cupos con una actualización atómica y registra la reserva dentro de una transacción.

### Cambiar el estado administrativo de un paquete

1. El menú administrativo solicita el ID del paquete.
2. `PackageService` comprueba el rol y recupera el paquete.
3. `PackageRepository` actualiza `status` a `ACTIVE` o `INACTIVE`.
4. El estado operativo se calcula desde `TourPackage.display_status()`; no se almacena otra copia en la base de datos.

### Cancelar un formulario

`console.ask()` y `console.ask_secret()` reconocen `0` y lanzan `FormCancelled`. La lectura de opciones de menú permite seleccionar `0` como regreso sin cancelar la entrada. El menú captura la señal y regresa al menú anterior sin guardar los datos parciales. En los menús, la opción `0` conserva su función de volver sin tratarse como cancelación del formulario.

## Criterios de organización

- Mantener nombres técnicos en inglés para que coincidan con clases, tablas y métodos.
- Mantener los mensajes visibles al usuario en `messages.py` y la presentación.
- Centralizar los límites en `config.py`.
- No guardar secretos ni datos locales en el repositorio Git.
- Evitar duplicar reglas de negocio en los menús y repositorios.

La arquitectura mantiene la separación `presentation → services → repositories → data/database`. El módulo `models.py` calcula el estado operativo del paquete; la capa de servicios controla qué estados administrativos se pueden cambiar y qué operaciones permite cada rol.


### Gestión reversible de destinos

- El listado administrativo usa `ORDER BY destination_id ASC`, por lo que el identificador permanece en orden ascendente aunque cambie el nombre.
- La acción `Desactivar destino` conserva la fila y cambia su estado a `INACTIVE`. Los paquetes existentes mantienen su itinerario histórico.
- `Reactivar destino` muestra únicamente destinos inactivos y permite devolverlos a `AVAILABLE`. No se ofrece borrado físico desde el menú para evitar perder un destino que luego se quiera recuperar.
