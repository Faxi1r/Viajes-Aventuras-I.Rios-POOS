"""Pruebas de navegación, catálogo y estados de paquetes."""

import io
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from seed_demo import seed_demo  # noqa: E402
from travel_adventure.app import build_services  # noqa: E402
from travel_adventure.config import Settings  # noqa: E402
from travel_adventure.data.database import Database  # noqa: E402
from travel_adventure.exceptions import (  # noqa: E402
    BusinessRuleError, PermissionDeniedError, ValidationError,
)
from travel_adventure.models import (  # noqa: E402
    PackageDisplayStatus, PackageStatus,
)
from travel_adventure.presentation.menus import ConsoleApp  # noqa: E402
import travel_adventure.security as passwords  # noqa: E402

passwords.BCRYPT_ROUNDS = 4
ADMIN_PASSWORD = "SecretAdmin123"
CLIENT_PASSWORD = "Secret123"


def make_settings(folder: Path) -> Settings:
    return Settings("sqlite", folder / "viajes.db", "", 3306, "", "", "", folder / "app.log")


class Push2Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = make_settings(Path(self.temp.name))
        self.services = build_services(self.settings)
        self.start = date.today() + timedelta(days=30)
        self.end = self.start + timedelta(days=4)

    def tearDown(self):
        self.temp.cleanup()

    def admin_login(self):
        self.services.auth.create_admin("Admin", "admin@viajes.cl", ADMIN_PASSWORD)
        self.services.auth.login("admin@viajes.cl", ADMIN_PASSWORD)

    def make_package(self, slots=3):
        self.admin_login()
        first = self.services.destinations.register("La Serena", "Ciudad costera", "Coquimbo", "30")
        second = self.services.destinations.register("Valle del Elqui", "Valle", "Coquimbo", "20")
        return self.services.packages.create_package(
            "Ruta del Norte", "Un recorrido de prueba", self.start.isoformat(),
            self.end.isoformat(), slots,
            [(first.destination_id, 2), (second.destination_id, 2)])


class PackageStatusTests(Push2Base):
    def test_operational_status_is_derived_from_dates_seats_and_admin_status(self):
        package = self.make_package(slots=3)
        self.assertEqual(package.display_status(), PackageDisplayStatus.AVAILABLE)

        with Database(self.settings).transaction() as conn:
            conn.execute("UPDATE tour_packages SET available_slots = 0 WHERE package_id = ?",
                         (package.package_id,))
        sold_out = self.services.packages.get(package.package_id)
        self.assertEqual(sold_out.display_status(), PackageDisplayStatus.SOLD_OUT)
        self.assertEqual(sold_out.status, PackageStatus.ACTIVE)

        with Database(self.settings).transaction() as conn:
            conn.execute("UPDATE tour_packages SET start_date = ?, end_date = ? WHERE package_id = ?",
                         (date.today().isoformat(), (date.today() + timedelta(days=2)).isoformat(),
                          package.package_id))
        in_progress = self.services.packages.get(package.package_id)
        self.assertEqual(in_progress.display_status(), PackageDisplayStatus.IN_PROGRESS)

        with Database(self.settings).transaction() as conn:
            conn.execute("UPDATE tour_packages SET start_date = ?, end_date = ? WHERE package_id = ?",
                         ((date.today() - timedelta(days=3)).isoformat(),
                          (date.today() - timedelta(days=1)).isoformat(), package.package_id))
        finished = self.services.packages.get(package.package_id)
        self.assertEqual(finished.display_status(), PackageDisplayStatus.FINISHED)

        self.services.packages.set_inactive(package.package_id)
        inactive = self.services.packages.get(package.package_id)
        self.assertEqual(inactive.display_status(), PackageDisplayStatus.INACTIVE)

    def test_sold_out_does_not_unpublish_package(self):
        package = self.make_package(slots=1)
        self.services.auth.logout()
        self.services.auth.register_user("Ana", "ana@mail.com", CLIENT_PASSWORD)
        self.services.auth.login("ana@mail.com", CLIENT_PASSWORD)
        self.services.bookings.make_booking(package.package_id, 1, ['Ana'])

        self.services.auth.logout()
        self.services.auth.login("admin@viajes.cl", ADMIN_PASSWORD)
        updated = self.services.packages.get(package.package_id)
        self.assertEqual(updated.status, PackageStatus.ACTIVE)
        self.assertEqual(updated.display_status(), PackageDisplayStatus.SOLD_OUT)
        self.assertEqual(len(self.services.packages.list_public()), 1)
        self.assertEqual(self.services.packages.list_bookable(), [])

    def test_inactive_package_is_hidden_and_cannot_be_booked(self):
        package = self.make_package()
        self.services.packages.set_inactive(package.package_id)
        self.assertEqual(self.services.packages.list_public(), [])

        self.services.auth.logout()
        self.services.auth.register_user("Ana", "ana@mail.com", CLIENT_PASSWORD)
        self.services.auth.login("ana@mail.com", CLIENT_PASSWORD)
        with self.assertRaises(BusinessRuleError):
            self.services.bookings.make_booking(package.package_id, 1, ['Ana'])

    def test_client_cannot_access_admin_package_or_booking_lists(self):
        self.make_package()
        self.services.auth.logout()
        self.services.auth.register_user("Ana", "ana@mail.com", CLIENT_PASSWORD)
        self.services.auth.login("ana@mail.com", CLIENT_PASSWORD)
        with self.assertRaises(PermissionDeniedError):
            self.services.packages.list_all()
        with self.assertRaises(PermissionDeniedError):
            self.services.bookings.list_all()

    def test_admin_booking_list_includes_client_name(self):
        package = self.make_package()
        self.services.auth.logout()
        self.services.auth.register_user("Ana", "ana@mail.com", CLIENT_PASSWORD)
        self.services.auth.login("ana@mail.com", CLIENT_PASSWORD)
        self.services.bookings.make_booking(package.package_id, 2, ['Ana', 'Ana'])
        self.services.auth.logout()
        self.services.auth.login("admin@viajes.cl", ADMIN_PASSWORD)
        rows = self.services.bookings.list_all()
        self.assertEqual(rows[0].client_name, "Ana")
        self.assertEqual(rows[0].package_name, "Ruta del Norte")

    def test_date_of_departure_must_be_after_today(self):
        self.admin_login()
        first = self.services.destinations.register("A", "Primero", "Chile", "10")
        second = self.services.destinations.register("B", "Segundo", "Chile", "10")
        today = date.today()
        with self.assertRaises(ValidationError):
            self.services.packages.create_package(
                "Salida hoy", "No debe publicarse", today.isoformat(),
                (today + timedelta(days=2)).isoformat(), 2,
                [(first.destination_id, 1), (second.destination_id, 1)])


class PackageMigrationTests(unittest.TestCase):
    def test_old_is_available_column_is_migrated_without_deleting_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = make_settings(Path(folder))
            raw = sqlite3.connect(settings.sqlite_path)
            raw.execute("""CREATE TABLE tour_packages (
                package_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, description TEXT NOT NULL,
                start_date TEXT NOT NULL, end_date TEXT NOT NULL,
                total_slots INTEGER NOT NULL, available_slots INTEGER NOT NULL,
                total_price REAL NOT NULL DEFAULT 0,
                is_available INTEGER NOT NULL DEFAULT 1
            )""")
            raw.execute("INSERT INTO tour_packages (name,description,start_date,end_date,total_slots,available_slots,is_available) "
                        "VALUES ('Paquete previo','Descripción','2030-01-02','2030-01-05',4,0,0)")
            raw.commit()
            raw.close()

            Database(settings).init_schema()
            with Database(settings).transaction() as conn:
                row = conn.execute("SELECT name, available_slots, status FROM tour_packages").one()
            self.assertEqual(row["name"], "Paquete previo")
            self.assertEqual(row["available_slots"], 0)
            self.assertEqual(row["status"], "ACTIVE")


class DemoSeedTests(unittest.TestCase):
    def test_seed_is_repeatable_and_does_not_duplicate_records(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = make_settings(Path(folder))
            first_result = seed_demo(settings)
            second_result = seed_demo(settings)
            self.assertEqual(first_result, (6, 4))
            self.assertEqual(second_result, (0, 0))
            with Database(settings).transaction() as conn:
                destination_count = conn.execute("SELECT COUNT(*) AS n FROM destinations").one()["n"]
                package_count = conn.execute("SELECT COUNT(*) AS n FROM tour_packages").one()["n"]
            self.assertEqual(destination_count, 6)
            self.assertEqual(package_count, 4)


class TerminalFlowTests(Push2Base):
    def run_app(self, inputs, secrets=()):
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=list(inputs)), \
             mock.patch("getpass.getpass", side_effect=list(secrets)), \
             redirect_stdout(output):
            ConsoleApp(self.services).run()
        return output.getvalue()

    def test_form_can_be_cancelled_with_zero_without_saving(self):
        output = self.run_app(["2", "Ana", "0", "0"])
        self.assertIn("Acción cancelada", output)
        self.assertFalse(self.services.auth.email_exists("ana@mail.com"))

    def test_secret_field_can_be_cancelled_with_zero(self):
        output = self.run_app(["2", "Ana", "ana@mail.com", "0"], secrets=["0"])
        self.assertIn("Acción cancelada", output)
        self.assertFalse(self.services.auth.email_exists("ana@mail.com"))

    def test_duplicate_email_is_checked_before_password_is_requested(self):
        self.services.auth.register_user("Ana", "ana@mail.com", CLIENT_PASSWORD)
        output = self.run_app(["2", "Otra Ana", "ANA@mail.com", "ana2@mail.com", "0", "0"],
                              secrets=[CLIENT_PASSWORD, CLIENT_PASSWORD])
        self.assertIn("Ya existe una cuenta", output)
        self.assertIn("Cuenta creada", output)
        self.assertTrue(self.services.auth.email_exists("ana2@mail.com"))

    def test_guest_menu_uses_one_package_catalogue_and_no_separate_destination_option(self):
        output = self.run_app(["0"])
        self.assertIn("Explorar paquetes turísticos", output)
        self.assertNotIn("Ver destinos", output)
        self.assertNotIn("Ver paquetes", output)


    def test_destination_lists_are_stable_in_id_order_not_name_order(self):
        self.admin_login()
        created = [
            self.services.destinations.register("Zulu", "Destino", "Chile", "10"),
            self.services.destinations.register("Alfa", "Destino", "Chile", "10"),
            self.services.destinations.register("Mike", "Destino", "Chile", "10"),
        ]
        ids = [item.destination_id for item in self.services.destinations.list_all()]
        self.assertEqual(ids, sorted(item.destination_id for item in created))

    def test_client_logged_in_can_book_from_package_details(self):
        package = self.make_package(slots=4)
        self.services.auth.logout()
        self.services.auth.register_user("Ana", "ana@mail.com", CLIENT_PASSWORD)
        self.services.auth.login("ana@mail.com", CLIENT_PASSWORD)

        output = self.run_app(["1", str(package.package_id), "s", "2", "Ana", "Pedro", "s", "0", "0"])

        self.assertNotIn("inicia sesión o crea una cuenta", output.lower())
        self.assertIn("Reserva", output)
        self.services.auth.login("ana@mail.com", CLIENT_PASSWORD)
        history = self.services.bookings.get_booking_history()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].people_count, 2)

    def test_guest_can_login_from_package_details_and_continue_booking(self):
        package = self.make_package(slots=4)
        self.services.auth.logout()
        self.services.auth.register_user("Ana", "ana@mail.com", CLIENT_PASSWORD)

        output = self.run_app([
            "1", str(package.package_id),  # explore and select package
            "1",                           # login from access prompt
            "ana@mail.com",
            "s", "1", "Ana", "s",        # confirm booking, people, confirm payment
            "0", "0",                     # logout, exit
        ], secrets=[CLIENT_PASSWORD])

        self.assertIn("Reserva", output)
        self.services.auth.login("ana@mail.com", CLIENT_PASSWORD)
        self.assertEqual(len(self.services.bookings.get_booking_history()), 1)

    def test_new_account_is_logged_in_automatically(self):
        output = self.run_app(["2", "Ana", "ana@mail.com", "0", "0"],
                              secrets=[CLIENT_PASSWORD, CLIENT_PASSWORD])
        self.assertIn("Cuenta creada y sesión iniciada", output)
        self.assertTrue(self.services.auth.email_exists("ana@mail.com"))

    def test_reactivation_list_only_contains_inactive_destinations(self):
        self.admin_login()
        active = self.services.destinations.register("Activa", "Destino", "Chile", "10")
        inactive = self.services.destinations.register("Inactiva", "Destino", "Chile", "10")
        self.services.destinations.deactivate(inactive.destination_id)
        found = self.services.destinations.list_inactive()
        self.assertEqual([item.destination_id for item in found], [inactive.destination_id])
        self.assertNotIn(active.destination_id, [item.destination_id for item in found])


    def test_guest_can_create_account_from_package_details_and_continue_booking(self):
        package = self.make_package(slots=4)
        self.services.auth.logout()

        output = self.run_app([
            "1", str(package.package_id),  # explore and select package
            "2",                           # create account from access prompt
            "Ana", "ana@mail.com",
            "s", "1", "Ana", "s",        # confirm booking, people, confirm payment
            "0", "0",                     # logout, exit
        ], secrets=[CLIENT_PASSWORD, CLIENT_PASSWORD])

        self.assertIn("Cuenta creada y sesión iniciada", output)
        self.assertIn("Reserva", output)
        self.services.auth.login("ana@mail.com", CLIENT_PASSWORD)
        self.assertEqual(len(self.services.bookings.get_booking_history()), 1)

    def test_active_destination_cannot_be_reactivated_twice(self):
        self.admin_login()
        destination = self.services.destinations.register("Activa", "Destino", "Chile", "10")
        with self.assertRaises(BusinessRuleError):
            self.services.destinations.reactivate(destination.destination_id)

    def test_guest_is_not_asked_to_login_for_package_that_cannot_be_booked(self):
        package = self.make_package(slots=1)
        with Database(self.settings).transaction() as conn:
            conn.execute("UPDATE tour_packages SET available_slots = 0 WHERE package_id = ?",
                         (package.package_id,))
        self.services.auth.logout()
        output = self.run_app(["1", str(package.package_id), "0", "0"])
        self.assertIn("no admite nuevas reservas", output.lower())
        self.assertNotIn("inicia sesión o crea una cuenta", output.lower())

if __name__ == "__main__":
    unittest.main()
