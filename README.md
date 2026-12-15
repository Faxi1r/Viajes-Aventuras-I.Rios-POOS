# Viajes Aventura

Proyecto académico de INACAP desarrollado en Python. Consiste en un sistema de consola para administrar destinos turísticos, paquetes, reservas y el seguimiento de los viajes.

## Funcionalidades

- Hito 1: registro, consulta y administración de destinos turísticos.
- Hito 2: creación de paquetes turísticos con itinerarios, fechas, precios y cupos.
- Hito 3: gestión de reservas, pasajeros, salidas y seguimiento de viajes.

El sistema cuenta con tres perfiles: visitante, cliente y administrador. Los clientes pueden realizar y cancelar sus reservas según las condiciones del sistema. El administrador gestiona el catálogo, las salidas y los reportes.

## Requisitos

- Python 3.10 o superior.
- Dependencias del archivo `requirements.txt`.

## Instalación y ejecución

Desde la carpeta principal del proyecto, crear un entorno virtual:

```bash
python -m venv .venv
```

Activarlo en Linux:

```bash
source .venv/bin/activate
```

En Windows (CMD):

```bat
.venv\Scripts\activate.bat
```

Instalar las dependencias:

```bash
python -m pip install -r requirements.txt
```

Copiar `.env.example` con el nombre `.env`. En Linux se puede hacer con `cp .env.example .env` y en Windows con `copy .env.example .env`.

Para crear una cuenta de administrador y ejecutar el programa:

```bash
python scripts/create_admin.py
python main.py
```

Si se necesitan datos de ejemplo, ejecutar `python scripts/seed_demo.py`.

## Base de datos y seguridad

El sistema utiliza SQLite por defecto y crea las tablas automáticamente en la primera ejecución. También incluye configuración y scripts para MySQL, probado en MySQL 8.0.46 mediante nueve pruebas automatizadas y comprobaciones manuales.

Las contraseñas se protegen mediante bcrypt. Se utilizan validaciones de datos, consultas parametrizadas y permisos según el perfil del usuario. El archivo `.env` no debe subirse al repositorio.

## Estructura del proyecto

```text
travel_adventure/
├── main.py                 # Inicio del programa
├── requirements.txt        # Dependencias
├── src/travel_adventure/   # Código fuente
├── scripts/                # Scripts de administración y datos de ejemplo
├── sql/                    # Esquemas de base de datos
├── tests/                  # Pruebas automatizadas
└── docs/                   # Diagramas y documentos del proyecto
```

## Pruebas

Para ejecutar las pruebas automatizadas:

```bash
python -m unittest discover -s tests -v
```

Resultados registrados: 162 pruebas SQLite y 9 pruebas seleccionadas MySQL, todas satisfactorias. Para MySQL, configurar una cuenta exclusiva de pruebas y las variables MYSQL_TEST_* antes de ejecutar `python scripts/test_mysql.py`.

## Documentación

En la carpeta `docs/` se encuentran los diagramas UML y BPMN, el modelo de base de datos, los requerimientos, el informe técnico y el anexo de uso de IA y seguridad.

El proyecto fue desarrollado de forma individual. Se utilizó IA como apoyo complementario en la revisión técnica y la documentación.
