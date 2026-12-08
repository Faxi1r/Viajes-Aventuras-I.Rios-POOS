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

## Ejemplo de flujo: reservar un paquete

1. `presentation/menus.py` solicita el identificador del paquete y la cantidad de personas.
2. `services/bookings.py` comprueba que exista una sesión de cliente y valida los datos.
3. `repositories.py` consulta el paquete y actualiza los cupos mediante una operación atómica.
4. `data/database.py` mantiene la transacción; si ocurre un error, revierte los cambios.
5. El servicio devuelve el resultado y el menú muestra un mensaje en español.

## Criterios de organización

- Mantener nombres técnicos en inglés para que coincidan con clases, tablas y métodos.
- Mantener los mensajes visibles al usuario en `messages.py` y la presentación.
- Centralizar los límites en `config.py`.
- No guardar secretos ni datos locales en el repositorio Git.
- Evitar duplicar reglas de negocio en los menús y repositorios.

Esta estructura es una compactación de los módulos originales; busca facilitar la lectura sin cambiar intencionalmente los casos de uso existentes.
