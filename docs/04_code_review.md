# 04 - Code review: validations, limits, errors, security, persistence, integrity

How to read this file: every item has an ID, what the rule is, **where it lives in the code**, and **which test proves it** (tests are in `tests/test_system.py`).

## 1. Validations (NFR-02)

| ID | Rule | Where | Test |
|---|---|---|---|
| V-1 | Text is trimmed; empty required text is refused; control characters (like `\x00`) are refused. | `validators.clean_text` | `test_bad_input_rejected` |
| V-2 | Email: lowercase, valid format, no `..`, ≤150, **unique**. | `validators.clean_email`, `AuthService._create` | `test_duplicate_email_rejected` |
| V-3 | Password: 8+ chars, upper + lower + digit, ≤72 bytes. | `validators.check_password_strength` | `test_bad_input_rejected` |
| V-4 | Numbers: only whole numbers for ids, days, slots, people. `True`, `2.5`, `abc` are refused. | `validators.clean_int` | `test_invalid_people_and_ids` |
| V-5 | Money: only finite numbers with ≤2 decimals after rounding; `NaN`, `Infinity`, `1e99` refused. | `money.to_money`, `validators.clean_money` | `test_crud_and_limits` |
| V-6 | Dates: format `YYYY-MM-DD` only. | `validators.clean_date` | `test_package_rules` (bad date text) |
| V-7 | Package: `end > start`, start strictly in the future, `slots > 0`, at least 2 stops, no repeated destination, stops must be `AVAILABLE`. | `validators.validate_package`, `PackageService` | `test_package_rules`, `test_unknown_or_inactive_destination` |
| V-8 | Booking: people between 1 and 10, package open, not started, enough slots. | `BookingService.make_booking` | `test_invalid_people_and_ids`, `test_three_slots_scenario` |
| V-9 | Menu input is cut at 2000 characters. | `console.ask` | - (manual) |

## 2. Limits (all in `config.py`)

| Limit | Value | Same as DB? |
|---|---|---|
| Failed logins before lock | 3 | `users.failed_attempts` |
| Name | 120 chars | `VARCHAR(120)` |
| Email | 150 chars | `VARCHAR(150)` |
| Location | 150 chars | `VARCHAR(150)` |
| Description | 1000 chars | `TEXT` has no limit, so the app sets one |
| Password | 8 chars to 72 bytes | bcrypt reads only 72 bytes |
| People per booking | 1 to 10 | `CHECK (people_count > 0)` |
| Slots per package | 1 to 500 | `CHECK (total_slots > 0)` |
| Stops per package | 2 to 20 | - |
| Days per stop | 1 to 60 | `CHECK (stay_days > 0)` |
| Daily cost | 0.01 to 1,000,000 | `DECIMAL(10,2)` |

## 3. Basic errors

| ID | Behavior | Where |
|---|---|---|
| E-1 | Every known error is an `AppError`. The menu prints its Spanish message and **keeps running**. | `menus._safe` |
| E-2 | Unknown errors are written to the log with the stack trace. The user sees only a generic message. | `menus._safe`, `logging_setup.py` |
| E-3 | Database errors show a generic message. The real reason goes to the log (no SQL, no values in the screen). | `database.Connection.execute` |
| E-4 | `Ctrl+C` or `Ctrl+D` while typing cancels the action, not the program. | `menus._safe` |
| E-5 | A missing / wrong setting stops the start with a clear message. | `main.py`, `config.load_settings` |

## 4. Security

| ID | Rule | Where | Test |
|---|---|---|---|
| S-1 | Passwords are stored only as **bcrypt** hashes (cost 12). Plain password is never saved or logged. | `security.py` | `test_register_stores_only_a_hash` |
| S-2 | **SQL injection**: every SQL uses `?` parameters. No string building. | `repositories.py` | `test_sql_injection_text_is_just_text`, `test_invalid_people_and_ids` |
| S-3 | **Roles** (OWASP A01): each service method calls `require_role`. The menu hides options, but the real check is in the service. | `services/auth.py` | `PermissionTests` (3 tests) |
| S-4 | **Little user enumeration**: unknown email and wrong password give the same message and take the same time (dummy hash). A locked account has its own message, so 3 wrong passwords can still reveal that an email exists (see 06, open item 3). | `AuthService.login` | `test_same_message_for_unknown_email_and_wrong_password` |
| S-5 | **Lock after 3 failures**, saved in the DB, survives a restart. A good login resets the counter. | `AuthService.login` | `test_three_failures_lock_and_lock_survives_restart`, `test_good_login_resets_counter` |
| S-6 | A client reads only **their own** bookings: the user id comes from the session, never from input. | `BookingService.get_booking_history` | `test_history_is_private_and_survives_restart` |
| S-7 | Admins cannot sign up from the menu. The first admin is created with `scripts/create_admin.py` (hidden password, nothing stored in a file). | `scripts/create_admin.py` | - (manual) |
| S-8 | Secrets live in `.env` (ignored by Git). `.env.example` has only fake values. | `.gitignore`, `config.py` | - |
| S-9 | Security events are logged: failed login, lock, access denied, user created. No passwords. | `logging.getLogger("travel_adventure.security")` | - |
| S-10 | The password prompt uses `getpass` (not shown on screen). | `console.ask_secret` | - |

> This file began as a review of the previous version. Push 2 updates the package-status behavior described in I-4 and the destination deactivation behavior described in I-2 and D-2.

## 5. Persistence

| ID | Rule | Test |
|---|---|---|
| P-1 | Data is in a file (SQLite) or server (MySQL), so it **survives a restart**: users, lock state, bookings, slots. | `test_history_is_private_and_survives_restart`, lock test |
| P-2 | `init_schema()` uses `CREATE TABLE IF NOT EXISTS`, so starting twice is safe. | every test calls it |
| P-3 | Each use case runs in **one transaction**: all steps succeed or none is saved. | `test_rollback_on_error`, `test_failed_package_leaves_nothing_behind` |
| P-4 | One code base, two engines: `?` is changed to `%s` for MySQL; values are converted back to `Decimal` / `date`. | SQLite tested; see "Not tested here" below |

## 6. Integrity

| ID | Rule | Test |
|---|---|---|
| I-1 | The database refuses bad rows **even if the app is skipped**: bad role, negative cost, end before start, more available than total slots, missing foreign key. | `test_database_rejects_bad_rows_directly` |
| I-2 | Destinations are deactivated instead of physically deleted in the application; the row remains available for reactivation and existing itineraries. | `test_unused_destination_is_deactivated_and_can_be_reactivated`, `test_used_destination_becomes_inactive_not_deleted` |
| I-3 | **No overbooking.** Taking slots is one `UPDATE ... WHERE available_slots >= ?`. Two clients can never take the same last slot. | `test_three_slots_scenario` |
| I-4 | When slots reach 0, the package stays administratively `ACTIVE` and its calculated status becomes `AGOTADO`. | `test_sold_out_does_not_unpublish_package` |
| I-5 | Old data is not changed by new prices: package stops and bookings save their own cost. | `test_old_booking_keeps_price_when_destination_changes` |
| I-6 | Money is `Decimal` (2 places), never `float`, in all calculations. | `test_cost_is_sum_of_stops` |

## 7. Differences and doubts found in the diagrams (decisions taken)

Please read these. Some of them are good points to explain in the defense.

| ID | What the diagrams say | Problem | Decision in the code |
|---|---|---|---|
| D-1 | Class `AuthService` has an attribute `failed_attempts`. | A counter inside a service object is lost when the program closes, and it is shared by all users. | Counter is the column `users.failed_attempts` (the DB diagram already has it). |
| D-2 | UC-05 calls the operation "delete destination". | Physical deletion made reactivation impossible and could confuse the menu. | The application exposes `DestinationService.deactivate()`: every destination is retained as `INACTIVE` and can be reactivated. |
| D-3 | `TourPackage.total_price` and `Booking.calculate_total(unit_price)`. | It is not written whether the package price is for the group or per person. | `tour_packages.total_price` = **price per person**. Booking total = price × people. |
| D-4 | `PackageDestination.costo_asociado`. | The formula is not written. | `associated_cost = daily_cost × stay_days`. Package price = sum of stops. |
| D-5 | DB note: "minimum 1 destination checked in DataValidator". | The week-1/2 slides say "al menos dos destinos". | **Changed to minimum 2** (`config.MIN_DESTINATIONS_PER_PACKAGE`). Update the DB note in the diagram. |
| D-6 | Class methods `Booking.create_booking()` / `save_booking()` and `Destination.register()` touch the database. | Mixes entities with persistence. | Moved to services/repositories (table in `02_architecture_and_modules.md`). |
| D-7 | Roles `CLIENTE` / states `DISPONIBLE`, ... | Spanish values in the DB. | Translated to `CLIENT`, `AVAILABLE`, `INACTIVE`, `CONFIRMED`, `CANCELLED`. |
| D-8 | Sign-up (UC-01) is only for Client. | Nobody can create the first Admin. | `scripts/create_admin.py` (S-7). |
| D-9 | `status = CANCELLED` exists, but no use case cancels a booking. | Dead value. | Kept in the DB. **Not implemented** (see gaps). |
| D-10 | BPMN "attempts < 3?" and DB `is_locked`. | Nothing says how an Admin unlocks an account. | **Not implemented** (see gaps). |

## 8. Added rules (not in the diagrams, small and safe)

- Package start date cannot be in the past (V-7).
- A package that already started cannot be booked (V-8).
- Max 10 people per booking and 500 slots per package (limits table).
- `available_slots <= total_slots` in the DB.

## 9. Known gaps (honest list)

1. ~~No unlock~~ -> `scripts/unlock_user.py` (see 06).
2. **No booking cancellation** (and no slot return) - there is no use case for it.
3. **No password change / reset.**
4. **Lock by email**, so someone can lock another person's account by typing wrong passwords (a known trade-off of lock-out rules). A time-based unlock would fix it.
5. **One database connection per action.** Fine for a console app. A real server would use a pool.
6. **Not tested here:** the MySQL engine (no server available in the test environment). Run the automated suite on your computer after `pip install -r requirements.txt` so it uses the real bcrypt dependency; with `DB_ENGINE=mysql`, also run the manual checks in `05_run_and_test.md`.
