-- Agrega el estado administrativo a una base MySQL anterior.
-- Si la aplicación puede crear el esquema, realiza este cambio al iniciar.
ALTER TABLE tour_packages
ADD COLUMN status VARCHAR(10) NOT NULL DEFAULT 'ACTIVE'
CHECK (status IN ('ACTIVE', 'INACTIVE'));
