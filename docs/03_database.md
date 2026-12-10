# 03 - Database (physical model v2)

Diagram: `diagrams_en/04_physical_db_model_en.drawio`. Scripts: `sql/schema_sqlite.sql` and `sql/schema_mysql.sql`.

```
users 1 ──< bookings >── 1 tour_packages 1 ──< package_destinations >── 1 destinations
```

| Relation | Rule |
|---|---|
| users 1 : 0..* bookings | A client can have many bookings. |
| tour_packages 1 : 0..* bookings | A package receives many bookings. |
| tour_packages 1 : 0..* package_destinations | **ON DELETE CASCADE** - stops belong to the package. |
| destinations 1 : 0..* package_destinations | **ON DELETE RESTRICT** - protects destination rows referenced by package itineraries. |

## Tables

**users** - `user_id` PK, `name` (≤120), `email` UNIQUE (≤150), `password_hash` (bcrypt), `role` (`ADMIN`/`CLIENT`), `failed_attempts` (≥0), `is_locked` (0/1).

**destinations** - `destination_id` PK, `name`, `description`, `location` (≤150), `daily_cost` (>0), `status` (`AVAILABLE`/`INACTIVE`).

**tour_packages** - `package_id` PK, `name`, `description`, `start_date`, `end_date` (> start), `total_slots` (>0), `available_slots` (0..total), `total_price` (**price per person**), `status` (`ACTIVE`/`INACTIVE`).

The administrative status is stored. The operational status is calculated in `TourPackage.display_status()` and is not duplicated in the database:

| Calculated status | Rule |
|---|---|
| `INACTIVE` | Administrative status is `INACTIVE`. |
| `FINALIZADO` | `end_date` is before today. |
| `EN CURSO` | Today is between `start_date` and `end_date`, inclusive. |
| `AGOTADO` | The trip has not started and `available_slots` is 0. |
| `DISPONIBLE` | Active, departure is in the future and seats remain. |

**package_destinations** - PK (`package_id`, `destination_id`), `stop_order` (>0 and unique within a package), `stay_days` (>0), `associated_cost` (≥0).

**bookings** - `booking_id` PK, `user_id` FK, `package_id` FK, `booking_date`, `people_count` (>0), `total_price` (>0), `status` (`CONFIRMED`/`CANCELLED`).

## SQLite vs MySQL

| Topic | SQLite | MySQL |
|---|---|---|
| Foreign keys | `PRAGMA foreign_keys = ON` (the app does it on every connection) | InnoDB (always on) |
| Text | `TEXT` | `VARCHAR(n)` (a `UNIQUE` text column needs a length in MySQL) |
| Money | `REAL` (converted to `Decimal` in Python) | `DECIMAL(10,2)` / `DECIMAL(12,2)` |
| Dates | `TEXT` `YYYY-MM-DD` | `DATE` / `DATETIME` |
| Booleans | `INTEGER` 0/1 | `TINYINT(1)` |
| CHECK | always | needs **MySQL 8.0.16+** (older versions ignore CHECK silently) |

The app converts everything to `Decimal`, `date` and `datetime` when it reads (`repositories.py`), so the rest of the code does not care which engine is used.

## Two rules that protect the data

1. **Reversible deactivation (FR-05).** The application does not physically delete destinations from its normal menu. `Desactivar destino` sets `status = 'INACTIVE'` and retains the row whether or not it is already used by a package. Old itineraries keep working, and an administrator can later reactivate the same destination and ID. `ON DELETE RESTRICT` remains a database safeguard for destinations referenced by package itineraries.
2. **Price snapshot.** `package_destinations.associated_cost` saves `daily_cost × stay_days` when the package is created. Later price changes in `destinations` do not change old packages. A booking saves its own `total_price` too.

## Migration from the previous package flag

When `DB_AUTO_CREATE=true`, `Database.init_schema()` adds `tour_packages.status` to an existing database if that column is missing. Previous rows are kept and receive `ACTIVE`; a package with `available_slots = 0` is displayed as `AGOTADO`. The legacy `is_available` column may remain in an existing table, but the application no longer reads or writes it. With `DB_AUTO_CREATE=false`, the administrator must apply the schema migration manually before starting the application.

## Small additions to the diagram

These do not change the design. They only add safety. They are marked **(added)**.

- `CHECK (available_slots <= total_slots)` **(added)**.
- `CHECK (total_price >= 0)` on packages **(added)**.
- Length limits on text columns in SQLite (`length(name) BETWEEN 1 AND 120`...) so SQLite behaves like MySQL's `VARCHAR(n)` **(added)**.
- Indexes on `bookings(user_id)`, `bookings(package_id)`, `package_destinations(destination_id)` **(added)**.


## Documentation follow-up

The editable physical database and class diagrams still represent the previous model and must be updated after the code changes are frozen. In particular, replace `tour_packages.is_available` with `tour_packages.status` in the model, and show the calculated operational status as a domain rule rather than another stored database column. The existing `package_destinations.stop_order` field should also remain visible in the physical diagram.
