# 06 - Review changes (what was found, what was fixed, what is still open)

Every fix has a test in `tests/test_review_fixes.py` (or an adapted test in `test_system.py`).
Checks used: `python -m unittest discover -s tests`, `mypy src scripts --check-untyped-defs`,
`bandit -r src scripts`, `ruff check`, `pip-audit -r requirements.txt`.

## Fixed

| # | Area | Problem | Fix |
|---|---|---|---|
| 1 | Logging | The log file stayed at **0 bytes**: `if not logger.handlers` is always false because `__init__.py` adds a `NullHandler`. No security event was ever recorded (S-9 was false). | Check for our own handler type. Test reads the file. |
| 2 | Terminal | Ctrl+D / closed stdin in a menu -> **traceback**. | `run()` leaves cleanly; Ctrl+C inside a form only cancels that form. |
| 3 | Terminal | One bad field aborted the whole form (retype everything). | `ask_valid` re-asks only that field (max 5 tries). |
| 4 | Terminal | Input > 2000 chars was cut silently. | Refused with a message. |
| 5 | Terminal | Sign-up asked the password once: a typo = account locked out for good. | Asked twice. |
| 6 | Terminal | Admin could not see or reactivate INACTIVE destinations; destructive action had no confirmation. | `list_all`, `reactivate`, `confirm`. |
| 7 | Business | Visit order was **lost** (stops sorted by `stay_days DESC`). | New column `stop_order` (+ UNIQUE per package). |
| 8 | Business | Packages with 1 stop accepted; slides say "al menos dos destinos". | `MIN_DESTINATIONS_PER_PACKAGE = 2`. |
| 9 | Business | Stays could exceed the trip dates (2-day trip with 120 days of stays); dates up to year 9999. | Sum of stays <= trip days; start <= 3 years ahead; trip <= 365 days. |
| 10 | Limits | `MAX_PACKAGE_PRICE` was never used; price x 10 people could overflow `DECIMAL(12,2)`. | Limit enforced and chosen so the booking total always fits. |
| 11 | Validation | `clean_int` accepted `1_0`, `٣`, `+5`; money accepted `1e3`, `1_000` and **rounded `10.555` silently**. | ASCII-only regexes; strict `parse_money`. |
| 12 | Validation | Control check only `< 32`: DEL, zero-width and bidi (U+202E) passed; wrong error message. | Unicode category `C*`; message `INVALID_CHARS`. |
| 13 | Validation | Email regex used `$` (accepts trailing newline), `a@-b.com`, dots at the edges. | `fullmatch`, label rules, local part <= 64. |
| 14 | Credentials | `.env` parser cut `Pa#ss` to `Pa`. `Settings.__repr__` printed the MySQL password. MySQL user/db/password could be empty. | New parser; `repr=False`; `ConfigError`. |
| 15 | Credentials | DB file and log were world-readable (0644). | 0600 for DB, log and rotations; folders 0700. |
| 16 | Credentials | `create_admin.py` let anyone with the code add admins; admin password same as client. | Refuses if an admin exists (`--force`); admin password >= 12. |
| 17 | Credentials | MySQL error text (with emails) went to the log. | Only class + code at INFO/ERROR; full text at DEBUG. |
| 18 | Errors | `remove()` race: message said "INACTIVO" but the transaction was rolled back. | Retire in a new transaction. |
| 19 | Errors | `commit()` errors escaped as raw driver exceptions; failed `open` leaked a connection. | Wrapped in `DatabaseError`; connection closed. |
| 20 | Errors | `main.py` / scripts: no `OSError`, no Ctrl+C handling. | Handled with clean messages and exit codes. |
| 21 | Auth | A locked account had **no way back** (documented gap 1). | `scripts/unlock_user.py`. |
| 22 | Auth | Session kept the bcrypt hash in memory; NUL byte in password. | Hash removed after login; NUL refused. |
| 23 | Types | mypy: **31 errors** (services typed `int` but received `str`; `Optional` ids). | 0 errors. Untrusted input is `Raw`/`object`; trusted values are `int`. |
| 24 | Ops | Outdated schema failed with a SQL error. | `check_schema()` with a clear message; `DB_AUTO_CREATE=false` for least privilege. |

## Still open (decide with your teammate and your teacher)

1. **Sprint 3 slides ask for things the code does not have**: a *scheduled departure*
   (same package, different dates, independent slots), *passengers per booking*,
   *trip progress* (pending / in progress / completed, with date and responsible) and admin
   queries by package, period and state. Today `tour_packages` holds dates and slots, and
   `bookings` only has `people_count`. This is the biggest risk for the final delivery.
2. Update the `.drawio` physical model and class diagram: `stop_order` (class `ItineraryStop.order`).
3. Lock-out is permanent and by email: anyone can lock anyone, and the lock message reveals
   that the email exists. Better: `locked_until` (e.g. 15 minutes) and one generic message.
4. SQLite stores money as `REAL`. Safe at these magnitudes, but integer cents (or `TEXT`) is the correct type.
5. `validators.py` now sits at the package root and imports the consolidated models module; this was addressed in the structure refactor.
6. No booking cancellation (the `CANCELLED` status is never used) and no password change.
7. `IF NOT EXISTS` is not a migration tool. Next step: versioned migrations (`PRAGMA user_version`).
