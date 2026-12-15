"""Pruebas generales con una base SQLite temporal."""
import sys
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from travel_adventure.app import build_services                      # noqa: E402
from travel_adventure.config import Settings                         # noqa: E402
from travel_adventure.exceptions import (AccountLockedError, AuthenticationError,   # noqa: E402
                                         BusinessRuleError, NotFoundError,
                                         PermissionDeniedError, ValidationError)
from travel_adventure.data.database import Database           # noqa: E402
from travel_adventure.models import DestinationStatus  # noqa: E402
import travel_adventure.security as passwords                      # noqa: E402

passwords.BCRYPT_ROUNDS = 4          # En pruebas usamos un costo menor para que termine rápido.

GOOD_PASSWORD = "Secret123"
ADMIN_PASSWORD = "SecretAdmin123"      # La clave del administrador exige al menos 12 caracteres.


def make_settings(folder: Path) -> Settings:
    return Settings("sqlite", folder / "test.db", "", 3306, "", "", "", folder / "app.log")


class BaseCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = make_settings(Path(self.tmp.name))
        self.s = build_services(self.settings)
        self.start = (date.today() + timedelta(days=30)).isoformat()
        self.end = (date.today() + timedelta(days=37)).isoformat()

    def tearDown(self):
        self.tmp.cleanup()

    # Ayudas para preparar los casos de prueba.
    def admin_login(self):
        self.s.auth.create_admin("Admin", "admin@viajes.cl", ADMIN_PASSWORD)
        self.s.auth.login("admin@viajes.cl", ADMIN_PASSWORD)

    def client_login(self, email="ana@mail.com", name="Ana"):
        self.s.auth.logout()
        try:
            self.s.auth.register_user(name, email, GOOD_PASSWORD)
        except BusinessRuleError:
            pass
        self.s.auth.login(email, GOOD_PASSWORD)

    def make_package(self, slots=3):
        self.admin_login()
        d1 = self.s.destinations.register("Santiago", "Capital", "Chile", "50.00")
        d2 = self.s.destinations.register("Mendoza", "Vinos", "Argentina", "40.50")
        pkg = self.s.packages.create_package(
            "Ruta Andina", "Tour", self.start, self.end, slots,
            [(d1.destination_id, 3), (d2.destination_id, 2)])
        return pkg


class AuthTests(BaseCase):
    def test_register_stores_only_a_hash(self):
        self.s.auth.register_user("Ana", "Ana@Mail.com", GOOD_PASSWORD)
        with Database(self.settings).transaction() as conn:
            row = conn.execute("SELECT * FROM users").one()
        self.assertEqual(row["email"], "ana@mail.com")          # normalized
        self.assertNotIn(GOOD_PASSWORD, row["password_hash"])
        self.assertTrue(row["password_hash"].startswith("$2"))   # bcrypt format

    def test_duplicate_email_rejected(self):
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        with self.assertRaises(BusinessRuleError):
            self.s.auth.register_user("Ana María", "ANA@mail.com", GOOD_PASSWORD)

    def test_bad_input_rejected(self):
        bad = [("", "a@b.cl", GOOD_PASSWORD), ("Ana", "no-email", GOOD_PASSWORD),
               ("Ana", "a@b.cl", "short1A"), ("Ana", "a@b.cl", "alllowercase1"),
               ("Ana", "a@b.cl", "A1" + "x" * 80), ("x" * 121, "a@b.cl", GOOD_PASSWORD),
               ("Ana\x00", "a@b.cl", GOOD_PASSWORD)]
        for name, email, pw in bad:
            with self.subTest(name=name[:10], email=email, pw=pw[:6]):
                with self.assertRaises(ValidationError):
                    self.s.auth.register_user(name, email, pw)

    def test_sql_injection_text_is_just_text(self):
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        with self.assertRaises(AuthenticationError):
            self.s.auth.login("ana@mail.com' OR '1'='1", "x")
        with self.assertRaises(AuthenticationError):
            self.s.auth.login("ana@mail.com", "' OR '1'='1")

    def test_same_message_for_unknown_email_and_wrong_password(self):
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        msgs = set()
        for email, pw in [("nobody@mail.com", GOOD_PASSWORD), ("ana@mail.com", "Wrong123")]:
            try:
                self.s.auth.login(email, pw)
            except AuthenticationError as exc:
                msgs.add(str(exc))
        self.assertEqual(len(msgs), 1)

    def test_three_failures_lock_and_lock_survives_restart(self):
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        for _ in range(2):
            with self.assertRaises(AuthenticationError):
                self.s.auth.login("ana@mail.com", "Wrong123")
        with self.assertRaises(AccountLockedError):          # 3rd failure locks
            self.s.auth.login("ana@mail.com", "Wrong123")
        restarted = build_services(self.settings)            # "restart" the program
        with self.assertRaises(AccountLockedError):          # even the right password
            restarted.auth.login("ana@mail.com", GOOD_PASSWORD)

    def test_good_login_resets_counter(self):
        self.s.auth.register_user("Ana", "ana@mail.com", GOOD_PASSWORD)
        with self.assertRaises(AuthenticationError):
            self.s.auth.login("ana@mail.com", "Wrong123")
        self.s.auth.login("ana@mail.com", GOOD_PASSWORD)
        with Database(self.settings).transaction() as conn:
            self.assertEqual(conn.execute("SELECT failed_attempts FROM users").one()["failed_attempts"], 0)


class PermissionTests(BaseCase):
    def test_not_logged_in(self):
        with self.assertRaises(PermissionDeniedError):
            self.s.destinations.register("X", "Y", "Z", "10")
        with self.assertRaises(PermissionDeniedError):
            self.s.bookings.get_booking_history()

    def test_client_cannot_do_admin_work(self):
        self.client_login()
        with self.assertRaises(PermissionDeniedError):
            self.s.destinations.register("X", "Y", "Z", "10")
        with self.assertRaises(PermissionDeniedError):
            self.s.packages.create_package("N", "D", self.start, self.end, 2, [(1, 1)])

    def test_admin_cannot_book(self):
        pkg = self.make_package()
        with self.assertRaises(PermissionDeniedError):
            self.s.bookings.make_booking(pkg.package_id, 1, ['Ana'])


class DestinationTests(BaseCase):
    def test_crud_and_limits(self):
        self.admin_login()
        d = self.s.destinations.register("Lima", "Ciudad", "Perú", "30")
        self.s.destinations.modify(d.destination_id, daily_cost="35.5")
        self.assertEqual(self.s.destinations.list_available()[0].daily_cost, Decimal("35.50"))
        for bad_cost in ("0", "-5", "abc", "NaN", "1e99", "9999999"):
            with self.subTest(cost=bad_cost), self.assertRaises(ValidationError):
                self.s.destinations.register("Bad", "Bad", "Bad", bad_cost)
        with self.assertRaises(NotFoundError):
            self.s.destinations.modify(9999, name="X")
        with self.assertRaises(ValidationError):
            self.s.destinations.modify("abc", name="X")

    def test_unused_destination_is_deactivated_and_can_be_reactivated(self):
        self.admin_login()
        d = self.s.destinations.register("Lima", "Ciudad", "Perú", "30")
        deactivated = self.s.destinations.deactivate(d.destination_id)
        self.assertEqual(deactivated.status, DestinationStatus.INACTIVE)
        self.assertEqual(self.s.destinations.list_available(), [])
        inactive = self.s.destinations.list_inactive()
        self.assertEqual([item.destination_id for item in inactive], [d.destination_id])
        self.s.destinations.reactivate(d.destination_id)
        self.assertEqual([item.destination_id for item in self.s.destinations.list_available()],
                         [d.destination_id])

    def test_used_destination_becomes_inactive_not_deleted(self):
        pkg = self.make_package()
        used_id = pkg.stops[0].destination_id
        self.assertEqual(self.s.destinations.deactivate(used_id).status, DestinationStatus.INACTIVE)
        names = [d.name for d in self.s.destinations.list_available()]
        self.assertNotIn("Santiago", names)
        reloaded = self.s.packages.list_bookable()[0]            # package still shows its stop
        self.assertIn("Santiago", [s.destination_name for s in reloaded.stops])


class PackageTests(BaseCase):
    def test_cost_is_sum_of_stops(self):
        pkg = self.make_package()
        self.assertEqual(pkg.total_price, Decimal("50.00") * 3 + Decimal("40.50") * 2)  # 231.00
        self.assertEqual(pkg.available_slots, pkg.total_slots)

    def test_package_rules(self):
        self.admin_login()
        d = self.s.destinations.register("Lima", "Ciudad", "Perú", "30")
        d2 = self.s.destinations.register("Cusco", "Andes", "Perú", "25")
        ok = [(d.destination_id, 2), (d2.destination_id, 2)]       # a valid route has 2+ stops
        past = (date.today() - timedelta(days=1)).isoformat()
        cases = {
            "end before start": (self.end, self.start, 3, ok),
            "same day": (self.start, self.start, 3, ok),
            "past start": (past, self.end, 3, ok),
            "zero slots": (self.start, self.end, 0, ok),
            "too many slots": (self.start, self.end, 501, ok),
            "no stops": (self.start, self.end, 3, []),
            "repeated stop": (self.start, self.end, 3, ok + ok),
            "zero days": (self.start, self.end, 3, [(d.destination_id, 0), (d2.destination_id, 1)]),
            "only one stop": (self.start, self.end, 3, ok[:1]),
            "bad date text": ("31/12/2030", self.end, 3, ok),
        }
        for label, (start, end, slots, stops) in cases.items():
            with self.subTest(label), self.assertRaises(ValidationError):
                self.s.packages.create_package("P", "D", start, end, slots, stops)

    def test_unknown_or_inactive_destination(self):
        self.admin_login()
        with self.assertRaises(NotFoundError):
            self.s.packages.create_package("P", "D", self.start, self.end, 3, [(999, 1)])
        d = self.s.destinations.register("Lima", "Ciudad", "Perú", "30")
        d2 = self.s.destinations.register("Cusco", "Andes", "Perú", "25")
        self.s.destinations.modify(d.destination_id, status=DestinationStatus.INACTIVE)
        with self.assertRaises(BusinessRuleError):
            self.s.packages.create_package("P", "D", self.start, self.end, 3,
                                           [(d.destination_id, 1), (d2.destination_id, 1)])

    def test_failed_package_leaves_nothing_behind(self):
        self.admin_login()
        d = self.s.destinations.register("Lima", "Ciudad", "Perú", "30")
        with self.assertRaises(NotFoundError):                  # 2nd stop does not exist
            self.s.packages.create_package("P", "D", self.start, self.end, 3,
                                           [(d.destination_id, 1), (999, 1)])
        self.assertEqual(self.s.packages.list_bookable(), [])


class BookingTests(BaseCase):
    def test_three_slots_scenario(self):
        """Ana reserva dos cupos; Pedro no alcanza a reservar dos, pero sí uno."""
        pkg = self.make_package(slots=3)
        self.client_login("ana@mail.com", "Ana")
        b1 = self.s.bookings.make_booking(pkg.package_id, 2, ['Ana', 'Ana'])
        self.assertEqual(b1.total_price, Decimal("462.00"))
        self.client_login("pedro@mail.com", "Pedro")
        with self.assertRaises(BusinessRuleError):
            self.s.bookings.make_booking(pkg.package_id, 2, ['Ana', 'Ana'])
        self.s.bookings.make_booking(pkg.package_id, 1, ['Ana'])
        self.assertEqual(self.s.packages.list_bookable(), [])      # no slots left
        with self.assertRaises(BusinessRuleError):
            self.s.bookings.make_booking(pkg.package_id, 1, ['Ana'])

    def test_invalid_people_and_ids(self):
        pkg = self.make_package(slots=20)
        self.client_login()
        for people in ("0", "-1", "abc", "11", "", "2.5"):
            with self.subTest(people=people), self.assertRaises(ValidationError):
                self.s.bookings.make_booking(pkg.package_id, people)
        with self.assertRaises(NotFoundError):
            self.s.bookings.make_booking(9999, 1, ['Ana'])
        with self.assertRaises(ValidationError):
            self.s.bookings.make_booking("1; DROP TABLE users", 1, ['Ana'])

    def test_history_is_private_and_survives_restart(self):
        pkg = self.make_package()
        self.client_login("ana@mail.com", "Ana")
        self.s.bookings.make_booking(pkg.package_id, 1, ['Ana'])
        self.client_login("pedro@mail.com", "Pedro")
        self.assertEqual(self.s.bookings.get_booking_history(), [])   # cannot see Ana's
        restarted = build_services(self.settings)
        restarted.auth.login("ana@mail.com", GOOD_PASSWORD)
        history = restarted.bookings.get_booking_history()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].package_name, "Ruta Andina")

    def test_old_booking_keeps_price_when_destination_changes(self):
        pkg = self.make_package()
        self.client_login()
        booking = self.s.bookings.make_booking(pkg.package_id, 1, ['Ana'])
        self.admin_login_again()
        self.s.destinations.modify(pkg.stops[0].destination_id, daily_cost="999")
        self.client_login()
        self.assertEqual(self.s.bookings.get_booking_history()[0].total_price, booking.total_price)

    def admin_login_again(self):
        self.s.auth.logout()
        self.s.auth.login("admin@viajes.cl", ADMIN_PASSWORD)


class IntegrityTests(BaseCase):
    def test_database_rejects_bad_rows_directly(self):
        """La base también debe rechazar datos inválidos si se saltan los servicios."""
        from travel_adventure.exceptions import IntegrityViolation
        db = Database(self.settings)
        bad_statements = [
            "INSERT INTO users (name,email,password_hash,role) VALUES ('a','a@b.cl','h','HACKER')",
            "INSERT INTO destinations (name,description,location,daily_cost) VALUES ('a','b','c',-1)",
            "INSERT INTO tour_packages (name,description,start_date,end_date,total_slots,available_slots) "
            "VALUES ('a','b','2030-01-05','2030-01-01',3,3)",
            "INSERT INTO tour_packages (name,description,start_date,end_date,total_slots,available_slots) "
            "VALUES ('a','b','2030-01-01','2030-01-05',3,4)",
            "INSERT INTO bookings (user_id,package_id,booking_date,people_count,total_price) "
            "VALUES (99,99,'2030-01-01 00:00:00',1,10)",              # foreign keys
        ]
        for sql in bad_statements:
            with self.subTest(sql=sql[:50]), self.assertRaises(IntegrityViolation):
                with db.transaction() as conn:
                    conn.execute(sql)

    def test_rollback_on_error(self):
        db = Database(self.settings)
        with self.assertRaises(RuntimeError):
            with db.transaction() as conn:
                conn.execute("INSERT INTO destinations (name,description,location,daily_cost) "
                             "VALUES ('a','b','c',10)")
                raise RuntimeError("boom")
        with db.transaction() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) AS n FROM destinations").one()["n"], 0)

    def test_foreign_key_restrict_on_destination(self):
        from travel_adventure.exceptions import IntegrityViolation
        pkg = self.make_package()
        with self.assertRaises(IntegrityViolation):
            with Database(self.settings).transaction() as conn:
                conn.execute("DELETE FROM destinations WHERE destination_id = ?",
                             (pkg.stops[0].destination_id,))


if __name__ == "__main__":
    unittest.main()
