"""Tests for review round 3 (docs/07_review_v3.md): each name says the bug it proves is gone.

Run:  python -m unittest discover -s tests -v
"""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_system import GOOD_PASSWORD, BaseCase                          # noqa: E402
from travel_adventure import config                                      # noqa: E402
from travel_adventure.config import load_settings, startup_warnings      # noqa: E402
from travel_adventure.exceptions import (BusinessRuleError, ConfigError,  # noqa: E402
                                         IntegrityViolation, PermissionDeniedError)
from travel_adventure.data.database import Database               # noqa: E402
from travel_adventure.presentation import console as ui                  # noqa: E402
from travel_adventure.presentation.menus import ConsoleApp               # noqa: E402


def _expire(case: BaseCase, package_id: int) -> None:
    """Make a package look like it started two days ago (the service never allows creating one)."""
    with Database(case.settings).transaction() as conn:
        conn.execute("UPDATE tour_packages SET start_date = ?, end_date = ? WHERE package_id = ?",
                     ((date.today() - timedelta(days=2)).isoformat(),
                      (date.today() + timedelta(days=5)).isoformat(), package_id))


class StartedPackageTests(BaseCase):
    def test_started_package_is_not_listed_as_bookable(self):
        pkg = self.make_package()
        _expire(self, pkg.package_id)
        self.assertEqual(self.s.packages.list_bookable(), [])

    def test_availability_is_false_once_the_trip_started(self):
        pkg = self.make_package()
        self.assertTrue(self.s.packages.check_availability(pkg.package_id, 1))
        _expire(self, pkg.package_id)
        self.assertFalse(self.s.packages.check_availability(pkg.package_id, 1))


class QuoteTests(BaseCase):
    def test_quote_matches_the_booking_total_and_changes_nothing(self):
        pkg = self.make_package(slots=5)
        self.client_login()
        quoted = self.s.bookings.quote(pkg.package_id, 2)
        self.assertEqual(self.s.packages.list_bookable()[0].available_slots, 5)   # nothing taken
        self.assertEqual(self.s.bookings.make_booking(pkg.package_id, 2).total_price, quoted)

    def test_quote_applies_the_same_rules_as_booking(self):
        pkg = self.make_package(slots=2)
        self.client_login()
        with self.assertRaises(BusinessRuleError):
            self.s.bookings.quote(pkg.package_id, 3)                # more than the slots
        _expire(self, pkg.package_id)
        with self.assertRaises(BusinessRuleError):
            self.s.bookings.quote(pkg.package_id, 1)                # already started

    def test_quote_needs_a_client_session(self):
        pkg = self.make_package()
        with self.assertRaises(PermissionDeniedError):              # an admin is logged in
            self.s.bookings.quote(pkg.package_id, 1)


class TerminalSafetyTests(BaseCase):
    def run_app(self, inputs):
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=list(inputs)), redirect_stdout(out):
            ConsoleApp(self.s).run()
        return out.getvalue()

    def test_huge_paste_at_the_menu_prompt_does_not_crash(self):
        text = self.run_app(["x" * 2500, "0"])                       # used to end the program with exit 2
        self.assertIn("no puede superar", text)
        self.assertIn("Hasta pronto", text)

    def test_empty_table_does_not_raise(self):
        with redirect_stdout(io.StringIO()):
            ui.table(["a", "b"], [])                                 # used to raise TypeError

    def test_escape_sequences_from_the_database_never_reach_the_screen(self):
        self.admin_login()
        d = self.s.destinations.register("Santiago", "Capital", "Chile", "50.00")
        with Database(self.settings).transaction() as conn:
            conn.execute("UPDATE destinations SET name = ? WHERE destination_id = ?",
                         ("EVIL\x1b[2J\x1b]0;pwned\x07", d.destination_id))
        out = io.StringIO()
        with redirect_stdout(out):
            ui.show_destinations(self.s.destinations.list_all(), with_status=True)
        self.assertNotIn("\x1b", out.getvalue())
        self.assertNotIn("\x07", out.getvalue())

    def test_output_fits_a_narrow_terminal(self):
        self.admin_login()
        d1 = self.s.destinations.register("Un nombre de destino bastante largo " * 3, "x", "Chile", "50")
        d2 = self.s.destinations.register("Otro destino con nombre muy largo " * 3, "x", "Chile", "50")
        self.s.packages.create_package("Paquete " * 12, "x", self.start, self.end, 5,
                                       [(d1.destination_id, 2), (d2.destination_id, 2)])
        out = io.StringIO()
        with mock.patch.object(ui, "_COLOR", False), \
             mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((64, 24))), \
             redirect_stdout(out):
            ui.show_packages(self.s.packages.list_bookable())
            ui.show_destinations(self.s.destinations.list_all())
        for line in out.getvalue().splitlines():
            self.assertLessEqual(ui._vlen(line), 64, line)

    def test_gauge_never_looks_empty_while_seats_remain(self):
        with mock.patch.object(ui, "_COLOR", False):
            self.assertIn(ui._GAUGE_ON, ui.gauge(1, 500))
            self.assertNotIn(ui._GAUGE_ON, ui.gauge(0, 10))
            self.assertEqual(ui.gauge(10, 10).count(ui._GAUGE_ON), ui.GAUGE_CELLS)

    def test_spanish_period_and_money(self):
        with mock.patch.object(ui, "_UTF8", True):
            self.assertIn("10 ene", ui.period(date(2027, 1, 10), date(2027, 1, 17)))
        self.assertEqual(ui.money(ui.Decimal("1250")), "$1,250.00")

    def test_client_flow_confirms_with_a_total_from_the_service(self):
        pkg = self.make_package(slots=3)
        self.s.auth.logout()
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=["3", "ana@mail.com", "1", str(pkg.package_id),
                                                       "s", "2", "s", "2", "0", "0"]), \
             mock.patch("getpass.getpass", side_effect=[GOOD_PASSWORD]), redirect_stdout(out):
            ConsoleApp(self.s).run()
        text = out.getvalue()
        self.assertIn("Reserva 1 confirmada. Total: $462.00", text)  # (3*50 + 2*40.50) * 2 people
        self.assertNotIn("?1 activa", text)                           # newline must not become '?'
        self.assertIn("1 activa", text)


class ConfigHardeningTests(unittest.TestCase):
    def _load(self, **env):
        base = {"DB_ENGINE": "mysql", "MYSQL_USER": "viajes_user", "MYSQL_PASSWORD": "S3cure-pass",
                "MYSQL_DATABASE": "viajes"}
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(config, "PROJECT_ROOT", Path(tmp)), \
             mock.patch.dict(os.environ, {**base, **env}, clear=True):
            return load_settings()

    def test_example_password_from_env_example_is_refused(self):
        with self.assertRaises(ConfigError):
            self._load(MYSQL_PASSWORD="change_me")
        with self.assertRaises(ConfigError):
            self._load(MYSQL_PASSWORD="Password")

    def test_a_real_password_is_accepted(self):
        self.assertEqual(self._load().mysql_user, "viajes_user")

    def test_typo_in_db_auto_create_is_an_error_not_a_silent_true(self):
        with self.assertRaises(ConfigError):
            self._load(DB_AUTO_CREATE="flase")
        self.assertFalse(self._load(DB_AUTO_CREATE="false").auto_create_schema)
        self.assertFalse(self._load(DB_AUTO_CREATE="0").auto_create_schema)
        self.assertTrue(self._load(DB_AUTO_CREATE="TRUE").auto_create_schema)

    def test_warnings_for_root_and_open_env_file(self):
        settings = self._load(MYSQL_USER="root")
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text("X=1\n")
            os.chmod(env_file, 0o644)
            with mock.patch.object(config, "PROJECT_ROOT", Path(tmp)):
                found = startup_warnings(settings)
        self.assertEqual(len(found), 2 if os.name == "posix" else 1)
        self.assertTrue(any("root" in w for w in found))


class SchemaConstraintTests(BaseCase):
    def _insert(self, sql, params=()):
        with Database(self.settings).transaction() as conn:
            conn.execute(sql, params)

    def test_database_refuses_a_giant_description(self):
        with self.assertRaises(IntegrityViolation):
            self._insert("INSERT INTO destinations (name, description, location, daily_cost) "
                         "VALUES ('z', ?, 'l', 5)", ("x" * 5000,))

    def test_database_refuses_text_that_is_not_a_date(self):
        with self.assertRaises(IntegrityViolation):
            self._insert("INSERT INTO tour_packages (name, description, start_date, end_date, "
                         "total_slots, available_slots) VALUES ('p', 'd', 'garbage', 'zzzz', 1, 1)")
        with self.assertRaises(IntegrityViolation):
            self._insert("INSERT INTO tour_packages (name, description, start_date, end_date, "
                         "total_slots, available_slots) VALUES ('p', 'd', '2027-02-31', '2027-03-05', 1, 1)")

    def test_login_dummy_hash_is_built_lazily(self):
        import travel_adventure.security as passwords
        passwords.dummy_hash.cache_clear()
        self.assertEqual(passwords.dummy_hash(), passwords.dummy_hash())


if __name__ == "__main__":
    unittest.main()
