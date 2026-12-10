"""All text shown to the user (Spanish, as the course convention says).

Code, names and comments stay in English. Only this file and the menu
texts hold Spanish. Use `.format(...)` for the {placeholders}.
"""

# --- validation --------------------------------------------------------------
REQUIRED = "El campo '{field}' es obligatorio."
TOO_LONG = "El campo '{field}' no puede superar {max} caracteres."
OUT_OF_RANGE = "El campo '{field}' debe estar entre {min} y {max}."
INVALID_NUMBER = "El campo '{field}' debe ser un número entero válido."
INVALID_MONEY = ("El campo '{field}' debe ser un monto válido: solo dígitos, punto decimal "
                 "y máximo 2 decimales (ej. 1500 o 1500.50).")
INVALID_CHARS = "El campo '{field}' contiene caracteres no permitidos."
INVALID_DATE = "El campo '{field}' debe tener formato AAAA-MM-DD."
INVALID_EMAIL = "El correo no tiene un formato válido."
PASSWORD_WEAK = ("La contraseña debe tener entre {min} y {max} bytes, "
                 "con mayúscula, minúscula y número.")
DATE_ORDER = "La fecha de fin debe ser posterior a la fecha de inicio."
DATE_PAST = "La fecha de inicio no puede estar en el pasado."
DATE_NOT_FUTURE = "La fecha de salida debe ser posterior a hoy."
DUPLICATE_DESTINATION_IN_PACKAGE = "Un destino no puede repetirse en el mismo paquete."
NEED_MIN_DESTINATIONS = "El paquete debe combinar al menos {min} destinos."
TOO_MANY_DESTINATIONS = "Un paquete admite como máximo {max} destinos."
INVALID_ROLE = "Rol no permitido."
STAYS_EXCEED_TRIP = "La suma de días de estadía ({stays}) supera la duración del viaje ({trip})."
DATE_TOO_FAR = "La fecha de inicio no puede superar los {days} días desde hoy."
TRIP_TOO_LONG = "El viaje no puede durar más de {days} días."
PRICE_TOO_HIGH = "El precio por persona supera el máximo permitido ({max})."
PASSWORD_MISMATCH = "Las contraseñas no coinciden."
TOO_MANY_RETRIES = "Demasiados intentos. Acción cancelada."

# --- security ----------------------------------------------------------------
LOGIN_REQUIRED = "Debes iniciar sesión para continuar."
ACCESS_DENIED = "Acceso denegado: tu rol no permite esta acción."
BAD_CREDENTIALS = "Correo o contraseña incorrectos."
ACCOUNT_LOCKED = "Cuenta bloqueada por demasiados intentos fallidos."
USER_NOT_FOUND = "No existe un usuario con ese correo."

# --- destinations / packages / bookings ---------------------------------------
DESTINATION_NOT_FOUND = "El destino no existe."
DESTINATION_NOT_AVAILABLE = "El destino '{name}' no está disponible."
DESTINATION_RETIRED = "El destino está en uso: quedó INACTIVO (no se borró)."
DESTINATION_DELETED = "Destino eliminado."
DESTINATION_SAVED = "Destino guardado con id {id}."
DESTINATION_UPDATED = "Destino actualizado."
DESTINATION_REACTIVATED = "Destino reactivado."
NOTHING_TO_CHANGE = "No hay cambios."
PACKAGE_NOT_FOUND = "El paquete no existe."
PACKAGE_SAVED = "Paquete publicado con id {id}. Precio por persona: {price}."
PACKAGE_NOT_BOOKABLE = "El paquete no está disponible para reservar."
PACKAGE_INACTIVE = "El paquete está retirado y no admite reservas."
PACKAGE_SAVED_STATUS = "Estado del paquete actualizado a {status}."
PACKAGE_STATUS_INVALID = "Estado de paquete no válido."
PACKAGE_LIST_EMPTY = "No hay paquetes para mostrar."
BOOKINGS_EMPTY = "No hay reservas registradas."
EMAIL_TAKEN = "Ya existe una cuenta con ese correo. Ingresa otro."
PACKAGE_ALREADY_STARTED = "El paquete ya comenzó y no admite reservas."
NOT_ENOUGH_SLOTS = "No hay cupos suficientes. Cupos disponibles: {available}."
BOOKING_SAVED = "Reserva {id} confirmada. Total: {total}."
ACCOUNT_CREATED = "Cuenta creada. Ahora puedes iniciar sesión."
WELCOME = "Bienvenido/a, {name}."
LOGGED_OUT = "Sesión cerrada."

# --- generic -----------------------------------------------------------------
DB_ERROR = "Ocurrió un problema con la base de datos. Intenta de nuevo."
UNEXPECTED_ERROR = "Ocurrió un error inesperado. Revisa el archivo de log."
INVALID_OPTION = "Opción no válida."
CANCELLED = "Acción cancelada. Regresaste al menú anterior."
FORM_HINT = "Escribe :volver en cualquier campo para cancelar esta operación."
MENU_CANCEL_HINT = "En el menú, utiliza 0 para regresar."
BYE = "Hasta pronto."
SCHEMA_OUTDATED = ("La base de datos no tiene el esquema esperado (faltan tablas o es antiguo). "
                   "Activa DB_AUTO_CREATE=true o ejecuta el script de sql/. En desarrollo también "
                   "puedes borrar el archivo de datos (ver docs/03_database.md).")

# --- configuration -----------------------------------------------------------
CONFIG_ENGINE = "DB_ENGINE debe ser 'sqlite' o 'mysql'."
CONFIG_PORT = "MYSQL_PORT debe ser un número entre 1 y 65535."
CONFIG_LOG_LEVEL = "LOG_LEVEL debe ser DEBUG, INFO, WARNING o ERROR."
CONFIG_ENV_UNREADABLE = "No se pudo leer el archivo .env (revisa permisos y codificación UTF-8)."
CONFIG_MYSQL_MISSING = "Faltan variables para MySQL: {names}."
CONFIG_PLACEHOLDER = "MYSQL_PASSWORD todavía tiene el valor de ejemplo. Escribe tu contraseña real en .env."
CONFIG_BOOL = "{name} debe ser true o false."
WARN_MYSQL_ROOT = "MySQL usa el usuario 'root'. Crea un usuario limitado a esta base de datos."
WARN_ENV_PERMISSIONS = "El archivo .env puede ser leído por otros usuarios. Ejecuta: chmod 600 .env"
