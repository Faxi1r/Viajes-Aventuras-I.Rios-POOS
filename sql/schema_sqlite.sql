-- Esquema de Viajes Aventura para SQLite.
-- Foreign keys are switched on by the app with: PRAGMA foreign_keys = ON.

CREATE TABLE IF NOT EXISTS users (
    user_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    email           TEXT    NOT NULL UNIQUE CHECK (length(email) BETWEEN 3 AND 150),
    password_hash   TEXT    NOT NULL,                       -- Solo se guarda el hash de bcrypt.
    role            TEXT    NOT NULL CHECK (role IN ('ADMIN','CLIENT')),
    failed_attempts INTEGER NOT NULL DEFAULT 0 CHECK (failed_attempts >= 0),
    is_locked       INTEGER NOT NULL DEFAULT 0 CHECK (is_locked IN (0,1))
);

CREATE TABLE IF NOT EXISTS destinations (
    destination_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    description    TEXT NOT NULL CHECK (length(description) BETWEEN 1 AND 1000),
    location       TEXT NOT NULL CHECK (length(location) BETWEEN 1 AND 150),
    daily_cost     REAL NOT NULL CHECK (daily_cost > 0 AND daily_cost <= 1000000),
    status         TEXT NOT NULL DEFAULT 'AVAILABLE' CHECK (status IN ('AVAILABLE','INACTIVE'))
);

CREATE TABLE IF NOT EXISTS tour_packages (
    package_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    description     TEXT    NOT NULL CHECK (length(description) BETWEEN 1 AND 1000),
    start_date      TEXT    NOT NULL CHECK (date(start_date) IS start_date),   -- Fecha válida en formato AAAA-MM-DD.
    end_date        TEXT    NOT NULL CHECK (date(end_date) IS end_date),
    total_slots     INTEGER NOT NULL CHECK (total_slots BETWEEN 1 AND 500),
    available_slots INTEGER NOT NULL CHECK (available_slots >= 0),
    total_price     REAL    NOT NULL CHECK (total_price BETWEEN 0.01 AND 999999999),  -- Precio por persona.
    status          TEXT    NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','INACTIVE')),
    CHECK (end_date > start_date),
    CHECK (available_slots <= total_slots)
);

CREATE TABLE IF NOT EXISTS package_destinations (
    package_id      INTEGER NOT NULL,
    destination_id  INTEGER NOT NULL,
    stop_order      INTEGER NOT NULL CHECK (stop_order BETWEEN 1 AND 20), -- Orden de visita: 1, 2, 3...
    stay_days       INTEGER NOT NULL CHECK (stay_days BETWEEN 1 AND 60),
    associated_cost REAL    NOT NULL CHECK (associated_cost BETWEEN 0 AND 999999999),
    PRIMARY KEY (package_id, destination_id),
    UNIQUE (package_id, stop_order),
    FOREIGN KEY (package_id)     REFERENCES tour_packages (package_id) ON DELETE CASCADE,
    FOREIGN KEY (destination_id) REFERENCES destinations (destination_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL,
    package_id    INTEGER NOT NULL,
    booking_date  TEXT    NOT NULL CHECK (datetime(booking_date) IS booking_date),   -- YYYY-MM-DD HH:MM:SS
    people_count  INTEGER NOT NULL CHECK (people_count BETWEEN 1 AND 10),
    total_price   REAL    NOT NULL CHECK (total_price BETWEEN 0.01 AND 9999999990),
    status        TEXT    NOT NULL DEFAULT 'CONFIRMED' CHECK (status IN ('CONFIRMED','CANCELLED')),
    FOREIGN KEY (user_id)    REFERENCES users (user_id),
    FOREIGN KEY (package_id) REFERENCES tour_packages (package_id)
);

CREATE INDEX IF NOT EXISTS idx_bookings_user    ON bookings (user_id);
CREATE INDEX IF NOT EXISTS idx_bookings_package ON bookings (package_id);
CREATE INDEX IF NOT EXISTS idx_pkgdest_dest     ON package_destinations (destination_id);

CREATE TABLE IF NOT EXISTS departures (
    departure_id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_package_id INTEGER NOT NULL,
    offer_package_id INTEGER NOT NULL UNIQUE,
    FOREIGN KEY (template_package_id) REFERENCES tour_packages(package_id),
    FOREIGN KEY (offer_package_id) REFERENCES tour_packages(package_id)
);
CREATE TABLE IF NOT EXISTS passengers (
    passenger_id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER NOT NULL,
    name TEXT NOT NULL CHECK (LENGTH(name) BETWEEN 1 AND 120),
    UNIQUE (passenger_id, booking_id),
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
);
CREATE TABLE IF NOT EXISTS booking_stages (
    booking_id INTEGER NOT NULL,
    stop_order INTEGER NOT NULL CHECK (stop_order BETWEEN 1 AND 20),
    destination_name TEXT NOT NULL,
    stay_days INTEGER NOT NULL CHECK (stay_days BETWEEN 1 AND 60),
    PRIMARY KEY (booking_id, stop_order),
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
);
CREATE TABLE IF NOT EXISTS travel_progress (
    progress_id INTEGER PRIMARY KEY AUTOINCREMENT,
    passenger_id INTEGER NOT NULL,
    booking_id INTEGER NOT NULL,
    stop_order INTEGER NOT NULL,
    status VARCHAR(12) NOT NULL CHECK (status IN ('PENDING','IN_PROGRESS','COMPLETED')),
    changed_at TEXT NOT NULL,
    admin_id INTEGER NOT NULL,
    FOREIGN KEY (passenger_id, booking_id) REFERENCES passengers(passenger_id, booking_id),
    FOREIGN KEY (booking_id, stop_order) REFERENCES booking_stages(booking_id, stop_order),
    FOREIGN KEY (admin_id) REFERENCES users(user_id)
);
