-- Apply once to an existing Push 1 SQLite database if DB_AUTO_CREATE is disabled.
-- If the application is allowed to create the schema, it runs this migration itself.
ALTER TABLE tour_packages
ADD COLUMN status TEXT NOT NULL DEFAULT 'ACTIVE'
CHECK (status IN ('ACTIVE', 'INACTIVE'));
