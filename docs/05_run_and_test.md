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
python scripts/create_admin.py     # first admin (hidden password, 12+ characters)
python main.py
```

Password rules: clients 8+ characters, admins 12+; both need an uppercase letter, a lowercase letter and a number.

Locked account (3 failed logins)? `python scripts/unlock_user.py`.

**Upgrading from an older version:** the table `package_destinations` has a new column (`stop_order`). In development, delete `data/*.db` (or `DROP` the tables in MySQL) and start again; the app tells you if the schema is old.

## Start with MySQL (8.0.16 or newer)

1. Create the database and a user:
   ```sql
   CREATE DATABASE viajes_aventura CHARACTER SET utf8mb4;
   CREATE USER 'viajes_user'@'localhost' IDENTIFIED BY 'a_strong_password';
   -- Least privilege: create the tables ONCE with an admin account, then give the app only data rights.
   --   mysql -u root -p viajes_aventura < sql/schema_mysql.sql
   GRANT SELECT, INSERT, UPDATE, DELETE ON viajes_aventura.* TO 'viajes_user'@'localhost';
   ```
   Then set `DB_AUTO_CREATE=false` in `.env` so the app never runs `CREATE TABLE`.
2. In `.env`: `DB_ENGINE=mysql` and the `MYSQL_*` values.
3. Run `python scripts/create_admin.py` and `python main.py`. Tables are created on first start.

## Automatic tests

```bash
python -m unittest discover -s tests -v
```

The current test suite uses temporary SQLite files so local application data is not modified. Run the command above to see the exact number of tests and their results for this version.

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
