# 05 - Run and test

## Install (once)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

## Start with SQLite (default, nothing else to install)

```bash
python scripts/seed_demo.py        # optional demo catalogue; safe to run again
python scripts/create_admin.py     # first admin (hidden password, 12+ characters)
python main.py
```

Password rules: clients 8+ characters, admins 12+; both need an uppercase letter, a lowercase letter and a number.

Locked account (3 failed logins)? `python scripts/unlock_user.py`.

**Upgrading from the Push 1 version:** when `DB_AUTO_CREATE=true`, the application adds `tour_packages.status` to an existing database without removing packages or bookings. Old rows become `ACTIVE`; packages with no remaining seats are displayed as `AGOTADO`. With `DB_AUTO_CREATE=false`, apply the corresponding SQL migration using a database administrator before starting the application.

## Start with MySQL (8.0.16 or newer)

1. Create the database and an application user:
   ```sql
   CREATE DATABASE viajes_aventura CHARACTER SET utf8mb4;
   CREATE USER 'viajes_user'@'localhost' IDENTIFIED BY 'a_strong_password';
   GRANT SELECT, INSERT, UPDATE, DELETE ON viajes_aventura.* TO 'viajes_user'@'localhost';
   ```
2. With a database administrator account, create the tables once:
   ```bash
   mysql -u root -p viajes_aventura < sql/schema_mysql.sql
   ```
   When upgrading an existing Push 1 database, also apply `sql/migrate_push1_to_push2_mysql.sql` once. Do not apply it if the `status` column already exists.
3. In `.env`, set `DB_ENGINE=mysql`, the `MYSQL_*` values and `DB_AUTO_CREATE=false`. This lets the application user operate on data without schema privileges.
4. Run `python scripts/seed_demo.py` (optional), `python scripts/create_admin.py` and `python main.py`.

## Automatic tests

```bash
python -m unittest discover -s tests -v
```

The current test suite uses temporary SQLite files so local application data is not modified. It covers the previous system behavior and Push 2 additions: package status, migration, role restrictions, demo-seed idempotency and form cancellation. Run the command above to see the exact number of tests and their results for this version.

| Group | What it proves |
|---|---|
| AuthTests (7) | bcrypt hash only, duplicate email, bad input, SQL injection text, same error message, lock after 3 + restart, counter reset |
| PermissionTests (3) | no login, client vs admin work, admin cannot book |
| DestinationTests (3) | CRUD and limits, real delete, soft delete keeps old packages |
| PackageTests (4) | cost = sum of stops, 9 package rules, unknown / inactive destination, nothing saved on failure |
| BookingTests (4) | the **3-slot scenario**, invalid people / ids, private history after restart, price does not change later |
| IntegrityTests (3) | DB refuses bad rows, rollback, `RESTRICT` |

The **3-slot scenario** (from the class slides): a package has 3 slots. Ana books 2 -> 1 left. Pedro asks for 2 -> refused. A 1-person request -> confirmed -> 0 left.

## Manual check for MySQL (5 minutes)

Run the same flow with `DB_ENGINE=mysql`:
1. Admin: register 2 destinations, create a package, list packages (prices must show 2 decimals).
2. Client: sign up, log in with a wrong password 3 times (account locks), then use another client to book 2 people, view history.
3. Restart the program: bookings, slots and the lock are still there.
4. In MySQL: `INSERT INTO destinations (name,description,location,daily_cost) VALUES ('a','b','c',-1);` must fail (CHECK).

## Suggested Git flow (from the course)

Branch names: `feature/va-18-create-reservation`, `fix/va-21-validate-dates`, `docs/va-12-requirements`. Every change to `main` goes through an approved Pull Request. Never push directly.

## Quality checks (all free, all local)

```bash
pip install -r requirements-dev.txt
mypy src scripts --check-untyped-defs      # types: expect "Success: no issues found"
bandit -r src scripts                       # security linter (B105 on messages.py is a false positive: it is text)
ruff check src scripts                      # style / bugs
pip-audit -r requirements.txt               # known vulnerabilities in dependencies
```
