# Modelos vigentes
Archivo único: `diagrams_en/Diagramas_Viajes_Aventura_FINAL.drawio`, seis páginas editables.

- Use cases: Visitor, Client y Administrator; UC-01 catálogo, UC-02 registro, UC-03 inicio, UC-04 cierre, UC-05 destinos, UC-06 paquetes, UC-07 salidas, UC-08 reserva, UC-09 historial, UC-10 cancelación, UC-11 avance consultado, UC-12 actualizar etapa, UC-13 reportes/reservas, UC-14 disponibilidad, UC-15 pasajeros, UC-16 total. Include expresa pasos obligatorios.
- Domain classes: diez clases de dominio; User abstracta, Admin y Client especializan rol. Las asociaciones persistidas usan identificadores; los repositorios se describen en 02_architecture_and_modules.md. booking_stages no tiene clase propia.
- Physical database — MySQL: nueve tablas, claves y restricciones; nota de diferencias SQLite. Los scripts SQL son la referencia exacta.
- Bpmn Hito1: destinos, confirmación, validación y listado.
- Bpmn Hito2: paquetes, modificación, salidas y listado administrativo.
- Bpmn Hito3: reserva atómica, historial, cancelación, avance por pasajero y reportes.

Se revisaron etiquetas y estructura XML; queda abrir las seis páginas en Draw.io para verificar visualmente el trazado y la legibilidad. No se certifica conformidad BPMN formal.
