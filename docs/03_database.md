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
| destinations 1 : 0..* package_destinations | **ON DELETE RESTRICT** - a used destination cannot be deleted. |

## Tables

**users** - `user_id` PK, `name` (≤120), `email` UNIQUE (≤150), `password_hash` (bcrypt), `role` (`ADMIN`/`CLIENT`), `failed_attempts` (≥0), `is_locked` (0/1).

**destinations** - `destination_id` PK, `name`, `description`, `location` (≤150), `daily_cost` (>0), `status` (`AVAILABLE`/`INACTIVE`).

**tour_packages** - `package_id` PK, `name`, `description`, `start_date`, `end_date` (> start), `total_slots` (>0), `available_slots` (0..total), `total_price` (**price per person**), `is_available` (0/1).

**package_destinations** - PK (`package_id`, `destination_id`), `stay_days` (>0), `associated_cost` (≥0).

**bookings** - `booking_id` PK, `user_id` FK, `package_id` FK, `booking_date`, `people_count` (>0), `total_price` (>0), `status` (`CONFIRMED`/`CANCELLED`).

## SQLite vs MySQL

| Topic | SQLite | MySQL |
|---|---|---|
| Foreign keys | `PRAGMA foreign_keys = ON` (the app does it on every connection) | InnoDB (always on) |
| Text | `TEXT` | `VARCHAR(n)` (a `UNIQUE` text column needs a length in MySQL) |
| Money | `REAL` (as in the diagram) | `DECIMAL(10,2)` / `DECIMAL(12,2)` |
| Dates | `TEXT` `YYYY-MM-DD` | `DATE` / `DATETIME` |
| Booleans | `INTEGER` 0/1 | `TINYINT(1)` |
| CHECK | always | needs **MySQL 8.0.16+** (older versions ignore CHECK silently) |

The app converts everything to `Decimal`, `date` and `datetime` when it reads (`repositories.py`), so the rest of the code does not care which engine is used.

## Two rules that protect the data

1. **Safe delete (FR-05).** If a destination is in any package, "delete" only sets `status = 'INACTIVE'`. Old packages and bookings keep working. If it is not used, it is really deleted.
2. **Price snapshot.** `package_destinations.associated_cost` saves `daily_cost × stay_days` when the package is created. Later price changes in `destinations` do not change old packages. A booking saves its own `total_price` too.

## Small additions to the diagram

These do not change the design. They only add safety. They are marked **(added)**.

- `CHECK (available_slots <= total_slots)` **(added)**.
- `CHECK (total_price >= 0)` on packages **(added)**.
- Length limits on text columns in SQLite (`length(name) BETWEEN 1 AND 120`...) so SQLite behaves like MySQL's `VARCHAR(n)` **(added)**.
- Indexes on `bookings(user_id)`, `bookings(package_id)`, `package_destinations(destination_id)` **(added)**.


## Update (review): `package_destinations.stop_order`

Visit order of the stops inside a package (1, 2, 3...). `UNIQUE (package_id, stop_order)` stops two stops from sharing a position. The model in `docs/diagrams_en/04_physical_db_model_en.drawio` must be updated to show it.
