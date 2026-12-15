# Auditoría técnica — alcance y evidencia

## Resultados locales
- 162 pruebas unittest con SQLite y bcrypt 4.2.0 (ver test_results.txt).
- 7 casos adicionales: seis carreras concurrentes y una prueba de rollback; diez repeticiones del módulo sin fallos antes del ajuste final del cursor MySQL.
- SQL extraído de BookingService y TravelService a cinco repositorios. Las transacciones siguen en los servicios. No se cambió el esquema.
- Revisión estática focalizada: consultas parametrizadas, bcrypt con 12 rondas en producción, límite de 72 bytes, bloqueo de cuentas, permisos, rollback y archivo SQLite con permisos 0600. No se observó uso de eval/exec/shell=True en src/scripts. No equivale a auditoría exhaustiva.
- Dependencias declaradas: bcrypt >=4,<5 y mysql-connector-python >=8,<10. No se certifica ausencia de CVE: pip-audit y Bandit no están instalados y la instalación no obtuvo paquetes. MySQL tampoco está instalado. No se modificaron versiones sin verificar compatibilidad.
- Pendientes: ejecutar auditoría con acceso a PyPI/OSV, resolver hallazgos, ampliar carreras a procesos separados, fallos de conexión y operaciones cruzadas. Para MySQL remoto configurar TLS con verificación de identidad; el proyecto no lo exige actualmente.

## Auditoría reproducible
Activar el entorno virtual del proyecto, instalar `python -m pip install -r requirements-dev.txt` y ejecutar `bash scripts/audit_security.sh`. Revisar los JSON y logs de audit-results. Un fallo de herramienta no equivale a ausencia de vulnerabilidades.

## MySQL real (8.0.16+; preferible 8.4)
En un servidor local MySQL, crear una BD de aplicación y un usuario no root. Configurar `.env` con DB_ENGINE=mysql, MYSQL_HOST=127.0.0.1, MYSQL_PORT=3306, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE y DB_AUTO_CREATE=true para la primera inicialización. Luego ejecutar `python main.py`. No utilizar datos reales para las pruebas.

Para las pruebas automatizadas crear una cuenta exclusiva local con permisos CREATE, DROP, SELECT, INSERT, UPDATE, DELETE, ALTER, INDEX, REFERENCES sobre esquemas `va_test_%` (escapar los guiones bajos en el GRANT). El script crea un esquema aleatorio por prueba y lo elimina al terminar. Exportar MYSQL_TEST_USER, MYSQL_TEST_PASSWORD, MYSQL_TEST_HOST y MYSQL_TEST_PORT; ejecutar `python scripts/test_mysql.py`. No utilizar root ni la BD de producción. El script usa collation de MySQL 8 y no está validado en MariaDB.

Los modelos vigentes se consolidaron en un archivo de seis páginas. Se corrigieron etiquetas de permisos y protección de paquetes vinculados; falta revisión visual en Draw.io. Nueva ejecución: 162 pruebas OK, ver test_results.txt.

## Resultado posterior

MySQL 8.0.46: el 14/12/2026 el estudiante comprobó nueve tablas, registro y consulta de usuarios, hashes bcrypt de 60 caracteres con coste 12, bloqueo tras tres fallos, persistencia tras reiniciar y rechazo de acceso a la cuenta bloqueada. scripts/test_mysql.py: 9 pruebas, 3,990 segundos, OK. Evidencia: docs/evidencias/mysql/. Las pruebas seleccionadas no equivalen a una auditoría exhaustiva.
