-- Agrega el estado administrativo a una base SQLite anterior.
-- Si la aplicación puede crear el esquema, realiza este cambio al iniciar.
ALTER TABLE tour_packages
ADD COLUMN status TEXT NOT NULL DEFAULT 'ACTIVE'
CHECK (status IN ('ACTIVE', 'INACTIVE'));
