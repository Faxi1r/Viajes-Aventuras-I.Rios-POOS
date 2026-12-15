# Evidencias MySQL

MySQL 8.0.46: el 14/12/2026 el estudiante comprobó nueve tablas, registro y consulta de usuarios, hashes bcrypt de 60 caracteres con coste 12, bloqueo tras tres fallos, persistencia tras reiniciar y rechazo de acceso a la cuenta bloqueada. scripts/test_mysql.py: 9 pruebas, 3,990 segundos, OK. Evidencia: docs/evidencias/mysql/. Las pruebas seleccionadas no equivalen a una auditoría exhaustiva.

Las diez capturas están ordenadas cronológicamente; se ocultaron datos sensibles. El reinicio y uso de contraseña correcta fueron confirmados por el estudiante.

01. servidor tablas
02. registro usuarios
03. estructura usuarios
04. bcrypt
05. estado inicial
06. bloqueo
07. persistencia
08. pruebas mysql
09. bloqueo persistente
10. rechazo acceso