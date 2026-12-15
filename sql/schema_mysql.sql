-- Esquema de Viajes Aventura para MySQL 8.0.16 o superior.
-- Crea primero la base de datos con juego de caracteres utf8mb4.

CREATE TABLE IF NOT EXISTS users (
    user_id         INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(120) NOT NULL,
    email           VARCHAR(150) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,                  -- Solo se guarda el hash de bcrypt.
    role            VARCHAR(10)  NOT NULL,
    failed_attempts INT          NOT NULL DEFAULT 0,
    is_locked       TINYINT(1)   NOT NULL DEFAULT 0,
    CONSTRAINT chk_users_role     CHECK (role IN ('ADMIN','CLIENT')),
    CONSTRAINT chk_users_attempts CHECK (failed_attempts >= 0),
    CONSTRAINT chk_users_locked   CHECK (is_locked IN (0,1))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS destinations (
    destination_id INT AUTO_INCREMENT PRIMARY KEY,
    name           VARCHAR(120)  NOT NULL,
    description    TEXT          NOT NULL,
    location       VARCHAR(150)  NOT NULL,
    daily_cost     DECIMAL(10,2) NOT NULL,
    status         VARCHAR(10)   NOT NULL DEFAULT 'AVAILABLE',
    CONSTRAINT chk_dest_desc   CHECK (CHAR_LENGTH(description) BETWEEN 1 AND 1000),
    CONSTRAINT chk_dest_cost   CHECK (daily_cost > 0 AND daily_cost <= 1000000),
    CONSTRAINT chk_dest_status CHECK (status IN ('AVAILABLE','INACTIVE'))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tour_packages (
    package_id      INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(120)  NOT NULL,
    description     TEXT          NOT NULL,
    start_date      DATE          NOT NULL,
    end_date        DATE          NOT NULL,
    total_slots     INT           NOT NULL,
    available_slots INT           NOT NULL,
    total_price     DECIMAL(12,2) NOT NULL,                 -- Precio por persona.
    status          VARCHAR(10)   NOT NULL DEFAULT 'ACTIVE',
    CONSTRAINT chk_pkg_desc   CHECK (CHAR_LENGTH(description) BETWEEN 1 AND 1000),
    CONSTRAINT chk_pkg_dates  CHECK (end_date > start_date),
    CONSTRAINT chk_pkg_total  CHECK (total_slots BETWEEN 1 AND 500),
    CONSTRAINT chk_pkg_avail  CHECK (available_slots >= 0 AND available_slots <= total_slots),
    CONSTRAINT chk_pkg_price  CHECK (total_price BETWEEN 0.01 AND 999999999),
    CONSTRAINT chk_pkg_status CHECK (status IN ('ACTIVE','INACTIVE'))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS package_destinations (
    package_id      INT           NOT NULL,
    destination_id  INT           NOT NULL,
    stop_order      INT           NOT NULL,                     -- Orden de visita: 1, 2, 3...
    stay_days       INT           NOT NULL,
    associated_cost DECIMAL(12,2) NOT NULL,
    PRIMARY KEY (package_id, destination_id),
    UNIQUE KEY uq_pd_order (package_id, stop_order),
    CONSTRAINT fk_pd_package FOREIGN KEY (package_id)
        REFERENCES tour_packages (package_id) ON DELETE CASCADE,
    CONSTRAINT fk_pd_destination FOREIGN KEY (destination_id)
        REFERENCES destinations (destination_id) ON DELETE RESTRICT,
    CONSTRAINT chk_pd_order CHECK (stop_order BETWEEN 1 AND 20),
    CONSTRAINT chk_pd_days CHECK (stay_days BETWEEN 1 AND 60),
    CONSTRAINT chk_pd_cost CHECK (associated_cost BETWEEN 0 AND 999999999)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS bookings (
    booking_id    INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT           NOT NULL,
    package_id    INT           NOT NULL,
    booking_date  DATETIME      NOT NULL,
    people_count  INT           NOT NULL,
    total_price   DECIMAL(12,2) NOT NULL,
    status        VARCHAR(10)   NOT NULL DEFAULT 'CONFIRMED',
    CONSTRAINT fk_bk_user    FOREIGN KEY (user_id)    REFERENCES users (user_id),
    CONSTRAINT fk_bk_package FOREIGN KEY (package_id) REFERENCES tour_packages (package_id),
    CONSTRAINT chk_bk_people CHECK (people_count BETWEEN 1 AND 10),
    CONSTRAINT chk_bk_total  CHECK (total_price BETWEEN 0.01 AND 9999999990),
    CONSTRAINT chk_bk_status CHECK (status IN ('CONFIRMED','CANCELLED')),
    INDEX idx_bookings_user (user_id),
    INDEX idx_bookings_package (package_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS departures (
    departure_id INT AUTO_INCREMENT PRIMARY KEY,
    template_package_id INT NOT NULL,
    offer_package_id INT NOT NULL UNIQUE,
    FOREIGN KEY (template_package_id) REFERENCES tour_packages(package_id),
    FOREIGN KEY (offer_package_id) REFERENCES tour_packages(package_id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS passengers (
    passenger_id INT AUTO_INCREMENT PRIMARY KEY,
    booking_id INT NOT NULL,
    name VARCHAR(120) NOT NULL CHECK (CHAR_LENGTH(name) BETWEEN 1 AND 120),
    UNIQUE (passenger_id, booking_id),
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS booking_stages (
    booking_id INT NOT NULL,
    stop_order INT NOT NULL CHECK (stop_order BETWEEN 1 AND 20),
    destination_name VARCHAR(120) NOT NULL,
    stay_days INT NOT NULL CHECK (stay_days BETWEEN 1 AND 60),
    PRIMARY KEY (booking_id, stop_order),
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS travel_progress (
    progress_id INT AUTO_INCREMENT PRIMARY KEY,
    passenger_id INT NOT NULL,
    booking_id INT NOT NULL,
    stop_order INT NOT NULL,
    status VARCHAR(12) NOT NULL CHECK (status IN ('PENDING','IN_PROGRESS','COMPLETED')),
    changed_at DATETIME NOT NULL,
    admin_id INT NOT NULL,
    FOREIGN KEY (passenger_id, booking_id) REFERENCES passengers(passenger_id, booking_id),
    FOREIGN KEY (booking_id, stop_order) REFERENCES booking_stages(booking_id, stop_order),
    FOREIGN KEY (admin_id) REFERENCES users(user_id)
) ENGINE=InnoDB;
