-- Apply once to an existing Push 1 MySQL database if DB_AUTO_CREATE is disabled.
-- If the application is allowed to create the schema, it runs this migration itself.
ALTER TABLE tour_packages
ADD COLUMN status VARCHAR(10) NOT NULL DEFAULT 'ACTIVE'
CHECK (status IN ('ACTIVE', 'INACTIVE'));
