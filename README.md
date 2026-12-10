# Viajes Aventura

Sistema de consola desarrollado en Python para la agencia turística **Viajes Aventura**. Permite administrar destinos y paquetes turísticos; los clientes pueden registrarse, iniciar sesión, reservar paquetes y consultar su historial. La información se almacena en SQLite o MySQL y las contraseñas se protegen con bcrypt.

## 1. Requisitos

- Python 3.10 o superior.
- Dependencias de `requirements.txt`.
- MySQL solamente si se configura `DB_ENGINE=mysql`. SQLite funciona sin instalar un servidor adicional.

## 2. Instalación y primer inicio

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python scripts/seed_demo.py           # opcional: destinos y paquetes de ejemplo
python scripts/create_admin.py        # administrador inicial
python main.py
```

`seed_demo.py` es opcional, se ejecuta manualmente y puede repetirse sin duplicar los registros de demostración que ya existen. El administrador se crea mediante el script porque el registro público solo permite crear clientes. La primera ejecución crea el esquema SQLite automáticamente. Si ya existe una base de datos de la versión anterior, se agrega la columna `tour_packages.status` sin eliminar paquetes ni reservas, siempre que `DB_AUTO_CREATE=true`.

## 3. Estructura del proyecto

```text
travel_adventure/
├── main.py                         # Punto de entrada
├── .env.example                    # Plantilla de configuración
├── requirements.txt
├── sql/                            # Esquemas SQLite y MySQL
├── scripts/                        # Datos demo, administrador y desbloqueo
├── data/                           # Base de datos local (no se sube a Git)
├── logs/                           # Registros locales (no se suben a Git)
├── src/travel_adventure/
│   ├── app.py                      # Conecta los componentes
│   ├── config.py                   # Configuración y límites
│   ├── models.py                   # Entidades, enums y reglas pequeñas
│   ├── validators.py               # Validación de entradas y entidades
│   ├── security.py                 # Hash y verificación de contraseñas
│   ├── repositories.py             # Consultas SQL por entidad
│   ├── exceptions.py               # Excepciones de la aplicación
│   ├── messages.py                 # Mensajes mostrados al usuario
│   ├── logging_setup.py            # Configuración de registros
│   ├── data/
│   │   └── database.py             # Conexión y transacciones SQLite/MySQL
│   ├── services/
│   │   ├── auth.py                 # Registro, login, sesión y roles
│   │   ├── catalog.py              # Destinos y paquetes
│   │   └── bookings.py             # Reservas e historial
│   └── presentation/
│       ├── console.py              # Funciones de terminal
│       └── menus.py                # Menús y navegación
├── tests/                          # Pruebas automáticas
└── docs/                            # Diagramas y documentación
```

## 4. Responsabilidad de cada capa

- **Presentation:** muestra menús por rol, solicita datos y presenta resultados. No contiene consultas SQL. `0` cancela cualquier formulario y regresa al menú anterior; en los menús, `0` vuelve, cierra sesión o sale según el nivel. El registro inicia sesión automáticamente.
- **Services:** ejecuta los casos de uso, aplica reglas de negocio y verifica permisos.
- **Repositories:** concentra las consultas SQL y transforma los resultados en entidades.
- **Data:** administra las conexiones, transacciones y creación/verificación del esquema.
- **Models:** representa usuarios, destinos, paquetes y reservas.
- **Security y validators:** protegen contraseñas y validan datos de entrada.

Flujo habitual: `presentation → services → repositories → data/database`.

## 5. Comandos útiles

Crear el primer administrador:

```bash
python scripts/create_admin.py
```

Ejecutar el programa:

```bash
python main.py
```

Desbloquear una cuenta tras los intentos fallidos:

```bash
python scripts/unlock_user.py
```

Ejecutar las pruebas:

```bash
python -m unittest discover -s tests -v
```

## 6. Configuración y seguridad

Copia `.env.example` a `.env` y ajusta los valores. No subas `.env`, contraseñas, bases de datos locales ni archivos de log a GitHub. Para MySQL, configura `DB_ENGINE=mysql` y los valores `MYSQL_*`; instala el controlador indicado en `requirements.txt`.

## 7. Experiencia y estados de paquetes

- Visitantes: exploran el catálogo de paquetes, consultan el itinerario y pueden registrarse o iniciar sesión.
- Clientes: exploran el mismo catálogo, reservan desde el detalle del paquete y consultan su historial.
- Administradores: gestionan destinos, gestionan paquetes y consultan las reservas registradas.
- La gestión administrativa permite crear, consultar y modificar paquetes, además de retirarlos o volver a publicarlos sin borrar sus registros.
- Un visitante puede iniciar sesión o crear una cuenta desde el detalle del paquete y continuar con esa misma reserva; si ya tiene sesión de cliente, pasa directamente a la confirmación.
- Los destinos se listan por ID ascendente. Desactivar un destino lo conserva en la base de datos; la opción de reactivación muestra solo los destinos inactivos.
- Los nombres de destinos y paquetes se normalizan antes de guardarse; no se aceptan nombres duplicados ignorando mayúsculas y espacios repetidos.
- Un paquete con historial de reservas conserva su nombre, fechas e itinerario para no alterar la información histórica. Se puede ajustar su descripción y capacidad, siempre que esta no quede por debajo de las personas con reservas confirmadas.
- Los paquetes cuyo viaje ya comenzó o finalizó no se pueden modificar. Los paquetes finalizados tampoco se pueden volver a publicar.
- El estado guardado del paquete es administrativo: `ACTIVE` o `INACTIVE`.
- El estado operativo se calcula: `DISPONIBLE`, `AGOTADO`, `EN CURSO`, `FINALIZADO` o `INACTIVO`.
- Los destinos se presentan dentro del itinerario del paquete para evitar dos catálogos públicos redundantes.

## 8. Documentación

- `docs/01_diagrams_in_english.md`: explicación de los diagramas.
- `docs/02_architecture_and_modules.md`: arquitectura y responsabilidades de los módulos.
- `docs/03_database.md`: tablas y relaciones.
- `docs/04_code_review.md`: revisión técnica de validaciones, seguridad y persistencia.
- `docs/05_run_and_test.md`: instrucciones ampliadas de ejecución y pruebas.
- `docs/08_push2_implementation.md`: cambios de estados, navegación y reservas del segundo avance.
- `docs/09_push3_implementation.md`: validaciones, reglas de negocio y modificación de destinos y paquetes.
- `docs/diagrams_en/`: diagramas editables `.drawio` (pendientes de sincronización con el código final).

> El tercer avance amplía las validaciones y completa la modificación administrativa de paquetes. La retirada de paquetes continúa siendo lógica (estado `INACTIVE`), no una eliminación física, para conservar reservas e historial. Los diagramas editables se actualizarán después de estabilizar el código.
