-- Viajes Aventura - physical model v2 (MySQL 8.0.16+ because of CHECK constraints).
-- Create the database first:  CREATE DATABASE viajes_aventura CHARACTER SET utf8mb4;

CREATE TABLE IF NOT EXISTS users (
    user_id         INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(120) NOT NULL,
    email           VARCHAR(150) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,                  -- bcrypt hash only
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
    total_price     DECIMAL(12,2) NOT NULL,                 -- price per person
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
    stop_order      INT           NOT NULL,                     -- visit order: 1, 2, 3...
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
