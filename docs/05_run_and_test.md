# Instalación, ejecución y pruebas

## SQLite

SQLite es la opción predeterminada y no necesita un servidor aparte.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\\Scripts\\activate
python -m pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python scripts/seed_demo.py        # opcional
python scripts/create_admin.py
python main.py
```

Si ya existe un administrador en esa base de datos, no es necesario crearlo otra vez. `seed_demo.py` se puede repetir sin duplicar sus registros.

Para desbloquear una cuenta desde la máquina donde se ejecuta el proyecto:

```bash
python scripts/unlock_user.py
```

## MySQL

Se requiere MySQL 8.0.16 o superior.

1. Crear la base de datos y un usuario para la aplicación:

```sql
CREATE DATABASE viajes_aventura CHARACTER SET utf8mb4;
CREATE USER 'viajes_user'@'localhost' IDENTIFIED BY 'cambia_esta_clave';
GRANT SELECT, INSERT, UPDATE, DELETE ON viajes_aventura.* TO 'viajes_user'@'localhost';
```

2. Crear las tablas con una cuenta administradora:

```bash
mysql -u root -p viajes_aventura < sql/schema_mysql.sql
```

3. En `.env`, configurar `DB_ENGINE=mysql`, `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` y `DB_AUTO_CREATE=false`.

4. Ejecutar los scripts y el programa como en el apartado SQLite.

El código contempla los dos motores, pero la conexión de extremo a extremo con MySQL debe probarse con un servidor real. La suite automática no reemplaza esa comprobación.

## Pruebas automáticas

```bash
python -m unittest discover -s tests -v
```

Las pruebas usan bases SQLite temporales y cubren registro, autenticación, permisos, validaciones, destinos, paquetes, reservas, cancelaciones, devolución de cupos, navegación y seguimiento administrativo.

## Pruebas manuales recomendadas

1. Crear un destino y un paquete con al menos dos destinos.
2. Intentar guardar un nombre de persona inválido y comprobar que el formulario lo vuelve a pedir.
3. Reservar para dos pasajeros y revisar el total antes de confirmar.
4. Revisar el historial del cliente y el seguimiento administrativo por paquete.
5. Cancelar una reserva confirmada y comprobar que los cupos regresan una sola vez.
6. Reiniciar el programa y comprobar que los datos siguen guardados.
