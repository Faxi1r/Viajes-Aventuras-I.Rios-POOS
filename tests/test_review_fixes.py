"""Tests for the fixes of the code review (docs/06_review_changes.md).

Each test name says the BUG it proves is gone.   Run:  python -m unittest discover -s tests -v
"""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_system import ADMIN_PASSWORD, GOOD_PASSWORD, BaseCase      # noqa: E402
from travel_adventure import config                                    # noqa: E402
from travel_adventure.config import Settings, _parse_env_line, load_settings  # noqa: E402
from travel_adventure.models import DestinationStatus  # noqa: E402
from travel_adventure.exceptions import (AccountLockedError, AuthenticationError, ConfigError,  # noqa: E402
                                         DatabaseError, IntegrityViolation, ValidationError)
from travel_adventure.logging_setup import setup_logging               # noqa: E402
from travel_adventure.data.database import Database            # noqa: E402
from travel_adventure.presentation.menus import ConsoleApp             # noqa: E402
import travel_adventure.validators as v                  # noqa: E402


class ValidatorTests(unittest.TestCase):
    def test_int_accepts_only_ascii_digits(self):
        for bad in ("1_0", "٣", "+5", "1.0", " ", "1e2", "١٢"):
            with self.subTest(bad), self.assertRaises(ValidationError):
                v.clean_int(bad, "x", 1, 100)
        self.assertEqual(v.clean_int(" 42 ", "x", 1, 100), 42)

    def test_money_is_strict_and_never_rounds_silently(self):
        for bad in ("1e3", "1_000", "10.555", "1,5", "NaN", "٣", "-1", ""):
            with self.subTest(bad), self.assertRaises(ValidationError):
                v.clean_money(bad, "x", Decimal("0.01"), Decimal("1000000"))
        self.assertEqual(v.clean_money("1500.5", "x", Decimal("0.01"), Decimal("1000000")),
                         Decimal("1500.50"))

    def test_text_rejects_invisible_and_bidi_characters(self):
        for bad in ("a\x7fb", "a\u202eb", "a\u200bb", "a\x00b", "a\tb"):
            with self.subTest(repr(bad)), self.assertRaises(ValidationError):
                v.clean_text(bad, "x", 50)

    def test_email_regex_is_anchored(self):
        for bad in ("a@-b.com", ".a@b.com", "a.@b.com", "a@b..com", "a" * 65 + "@b.com"):
            with self.subTest(repr(bad)), self.assertRaises(ValidationError):
                v.clean_email(bad)
        self.assertIsNone(v.EMAIL_RE.fullmatch("a@b.co\n"))      # '$' would have accepted it
        self.assertEqual(v.clean_email("  Ana@Mail.com "), "ana@mail.com")


class ConfigTests(unittest.TestCase):
    def test_env_hash_inside_a_value_is_kept(self):
        self.assertEqual(_parse_env_line("MYSQL_PASSWORD=Pa#ss1word"), ("MYSQL_PASSWORD", "Pa#ss1word"))
        self.assertEqual(_parse_env_line("DB_ENGINE=sqlite   # sqlite | mysql"), ("DB_ENGINE", "sqlite"))
        self.assertEqual(_parse_env_line('K="a # b"  # note'), ("K", "a # b"))
        self.assertEqual(_parse_env_line("export K=v"), ("K", "v"))
        self.assertIsNone(_parse_env_line("# comment"))

    def test_password_never_in_repr(self):
        s = Settings("mysql", Path("x"), "h", 3306, "u", "TopSecret!", "db", Path("l"))
        self.assertNotIn("TopSecret!", repr(s))

    def test_mysql_needs_user_password_and_database(self):
        with mock.patch.dict(os.environ, {"DB_ENGINE": "mysql", "MYSQL_USER": "",
                                          "MYSQL_PASSWORD": "", "MYSQL_DATABASE": ""}):
            with self.assertRaises(ConfigError) as ctx:
                load_settings()
        self.assertIn("MYSQL_USER", str(ctx.exception))

    def test_bad_port_and_engine(self):
        for env in ({"MYSQL_PORT": "abc"}, {"MYSQL_PORT": "70000"}, {"DB_ENGINE": "oracle"}):
            with self.subTest(env), mock.patch.dict(os.environ, env), self.assertRaises(ConfigError):
                load_settings()

    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_log_and_db_files_are_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings("sqlite", Path(tmp) / "d" / "t.db", "", 3306, "", "", "", Path(tmp) / "l" / "a.log")
            setup_logging(settings.log_file)
            import logging
            logging.getLogger("travel_adventure").info("security event")
            Database(settings).init_schema()
            for path in (settings.log_file, settings.sqlite_path):
                self.assertEqual(os.stat(path).st_mode & 0o077, 0, f"{path} must be 0600")
            self.assertGreater(os.path.getsize(settings.log_file), 0, "security events must reach the file")
            logger = logging.getLogger("travel_adventure")
            for h in [h for h in logger.handlers if not isinstance(h, logging.NullHandler)]:
                h.close()
                logger.removeHandler(h)


class PackageRuleTests(BaseCase):
    def _dests(self, n=3, cost="10"):
        self.admin_login()
        return [self.s.destinations.register(f"D{i}", "d", "x", cost) for i in range(n)]

    def test_visit_order_is_kept(self):
        a, b, c = self._dests()
        pkg = self.s.packages.create_package("P", "d", self.start, self.end, 5,
                                             [(c.destination_id, 1), (a.destination_id, 3), (b.destination_id, 2)])
        names = [s.destination_name for s in self.s.packages.list_bookable()[0].stops]
        self.assertEqual(names, ["D2", "D0", "D1"])
        self.assertEqual([s.stop_order for s in pkg.stops], [1, 2, 3])

    def test_stays_must_fit_in_the_trip(self):
        a, b, _ = self._dests()                      # trip = 7 days
        with self.assertRaises(ValidationError):
            self.s.packages.create_package("P", "d", self.start, self.end, 5,
                                           [(a.destination_id, 5), (b.destination_id, 5)])
        self.s.packages.create_package("P", "d", self.start, self.end, 5,
                                       [(a.destination_id, 4), (b.destination_id, 3)])

    def test_dates_have_a_horizon(self):
        a, b, _ = self._dests()
        far = (date.today() + timedelta(days=config.MAX_DAYS_AHEAD + 5)).isoformat()
        far_end = (date.today() + timedelta(days=config.MAX_DAYS_AHEAD + 9)).isoformat()
        with self.assertRaises(ValidationError):
            self.s.packages.create_package("P", "d", far, far_end, 5,
                                           [(a.destination_id, 1), (b.destination_id, 1)])
        with self.assertRaises(ValidationError):                  # absurd trip length
            self.s.packages.create_package("P", "d", self.start, "9999-12-31", 5,
                                           [(a.destination_id, 1), (b.destination_id, 1)])

    def test_price_limit_keeps_booking_total_inside_decimal_12_2(self):
        dests = self._dests(20, cost="1000000")                  # 20 x 60 days x 1,000,000
        start = (date.today() + timedelta(days=5))
        end = start + timedelta(days=1300)
        with self.assertRaises(ValidationError):
            self.s.packages.create_package("P", "d", start.isoformat(), end.isoformat(), 5,
                                           [(d.destination_id, 60) for d in dests[:20]])
        self.assertLessEqual(config.MAX_BOOKING_TOTAL, Decimal("9999999999.99"))


class DestinationFixTests(BaseCase):
    def test_admin_sees_inactive_and_can_reactivate(self):
        pkg = self.make_package()
        used = pkg.stops[0].destination_id
        self.s.destinations.deactivate(used)
        self.assertNotIn(used, [d.destination_id for d in self.s.destinations.list_available()])
        every = {d.destination_id: d.status for d in self.s.destinations.list_all()}
        self.assertEqual(every[used], DestinationStatus.INACTIVE)
        self.s.destinations.reactivate(used)
        self.assertIn(used, [d.destination_id for d in self.s.destinations.list_available()])

    def test_removing_unused_destination_is_reversible_and_never_deletes_row(self):
        self.admin_login()
        destination = self.s.destinations.register("Lima", "Ciudad", "Perú", "30")
        deactivated = self.s.destinations.deactivate(destination.destination_id)
        self.assertEqual(deactivated.status, DestinationStatus.INACTIVE)
        self.assertEqual(self.s.destinations.get(destination.destination_id).status,
                         DestinationStatus.INACTIVE)
        self.s.destinations.reactivate(destination.destination_id)
        self.assertEqual(self.s.destinations.get(destination.destination_id).status,
                         DestinationStatus.AVAILABLE)

    def test_get_is_admin_only(self):
        from travel_adventure.exceptions import PermissionDeniedError
        with self.assertRaises(PermissionDeniedError):
            self.s.destinations.get(1)
        with self.assertRaises(PermissionDeniedError):
            self.s.destinations.list_all()


class AuthFixTests(BaseCase):
    def test_admin_password_needs_12_characters(self):
        with self.assertRaises(ValidationError):
            self.s.auth.create_admin("A", "a@b.cl", GOOD_PASSWORD)
        self.s.auth.create_admin("A", "a@b.cl", ADMIN_PASSWORD)
        self.assertTrue(self.s.auth.admin_exists())

    def test_nul_in_password_is_refused(self):
        with self.assertRaises(ValidationError):
            self.s.auth.register_user("Ana", "a@b.cl", "Abcdefg1\x00zz")

    def test_session_does_not_keep_the_hash(self):
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        self.s.auth.login("ana@mail.com", GOOD_PASSWORD)
        self.assertEqual(self.s.session.user.password_hash, "")

    def test_operator_can_unlock(self):
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        for _ in range(3):
            with self.assertRaises((AuthenticationError, AccountLockedError)):
                self.s.auth.login("ana@mail.com", "wrong")
        with self.assertRaises(AccountLockedError):
            self.s.auth.login("ana@mail.com", GOOD_PASSWORD)
        self.s.auth.unlock_account("ana@mail.com")
        self.s.auth.login("ana@mail.com", GOOD_PASSWORD)


class DatabaseFixTests(BaseCase):
    def test_commit_error_becomes_database_error(self):
        db = Database(self.settings)
        probe = db._open()
        conn_cls = type(probe)
        probe.close()
        with mock.patch.object(conn_cls, "commit", side_effect=DatabaseError("boom")):
            with self.assertRaises(DatabaseError), db.transaction() as conn:
                conn.execute("SELECT 1")

    def test_outdated_schema_is_detected(self):
        with Database(self.settings).transaction() as conn:
            conn.execute("DROP TABLE bookings")
            conn.execute("DROP TABLE package_destinations")
            conn.execute("CREATE TABLE package_destinations (package_id INTEGER, destination_id INTEGER)")
        with self.assertRaises(DatabaseError) as ctx:
            Database(self.settings).init_schema()
        self.assertIn("esquema", str(ctx.exception))

    def test_integrity_log_has_no_values(self):
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        with self.assertLogs("travel_adventure.db", level="WARNING") as logs:
            with self.assertRaises(IntegrityViolation), Database(self.settings).transaction() as conn:
                conn.execute("INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,?)",
                             ("x", "ana@mail.com", "h", "CLIENT"))
        self.assertNotIn("ana@mail.com", "\n".join(logs.output))


class TerminalTests(BaseCase):
    """Drive the real menus with scripted keyboard input."""

    def run_app(self, inputs, secrets=()):
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=list(inputs)), \
             mock.patch("getpass.getpass", side_effect=list(secrets)), redirect_stdout(out):
            ConsoleApp(self.s).run()
        return out.getvalue()

    def test_ctrl_d_in_main_menu_exits_cleanly(self):
        text = self.run_app([EOFError()])                 # used to print a traceback
        self.assertIn("Hasta pronto", text)

    def test_ctrl_c_in_main_menu_exits_cleanly(self):
        self.assertIn("Hasta pronto", self.run_app([KeyboardInterrupt()]))

    def test_invalid_option_asks_again_without_redrawing(self):
        text = self.run_app(["x", "99", "-1", "0"])
        self.assertEqual(text.count("Opción no válida"), 3)
        self.assertEqual(text.count("Crear cuenta"), 1)

    def test_form_asks_again_only_the_bad_field(self):
        text = self.run_app(["2", "Ana", "correo-malo", "ana@mail.com", "0", "0"],
                            secrets=["Secret123", "Secret123"])
        self.assertEqual(text.count("formato válido"), 1)
        self.assertIn("Cuenta creada", text)
        self.s.auth.login("ana@mail.com", GOOD_PASSWORD)

    def test_password_typo_is_caught_by_confirmation(self):
        text = self.run_app(["2", "Ana", "ana@mail.com", "0", "0"],
                            secrets=["Secret123", "Secret124", "Secret123", "Secret123"])
        self.assertIn("no coinciden", text)
        self.assertIn("Cuenta creada", text)

    def test_ctrl_c_inside_a_form_cancels_only_the_action(self):
        text = self.run_app(["2", "Ana", KeyboardInterrupt(), "0"])
        self.assertIn("Acción cancelada", text)
        self.assertIn("Hasta pronto", text)

    def test_too_many_wrong_answers_cancel_the_form(self):
        text = self.run_app(["2", "Ana"] + ["mal"] * 5 + ["0"])
        self.assertIn("Demasiados intentos", text)

    def test_unexpected_error_hides_traceback_but_logs_it(self):
        with mock.patch.object(self.s.packages, "list_public", side_effect=RuntimeError("boom")):
            with self.assertLogs("travel_adventure.ui", level="ERROR"):
                text = self.run_app(["1", "0"])
        self.assertIn("error inesperado", text)
        self.assertNotIn("Traceback", text)
        self.assertNotIn("boom", text)

    def test_oversized_input_is_refused_not_truncated(self):
        text = self.run_app(["2", "x" * 2001, KeyboardInterrupt(), "0"])
        self.assertIn("no puede superar", text)
        self.assertIn("Acción cancelada", text)            # the field was asked AGAIN, then Ctrl+C

    def test_full_client_flow_with_confirmation(self):
        pkg = self.make_package(slots=3)
        self.s.auth.logout()
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        text = self.run_app(["3", "ana@mail.com", "1", str(pkg.package_id), "s",
                             "2", "s", "0", "0"], secrets=[GOOD_PASSWORD])
        self.assertIn("Reserva 1 confirmada", text)
        self.assertIn("Ruta Andina", text)
        self.assertEqual(self.s.packages.list_bookable()[0].available_slots, 1)


if __name__ == "__main__":
    unittest.main()
