"""Regression tests for the original terminal style and clearer navigation."""
import io
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from travel_adventure.models import PackageDestination, PackageStatus, TourPackage  # noqa: E402
from travel_adventure.presentation import console as ui  # noqa: E402


class OriginalInterfaceStyleTests(unittest.TestCase):
    def setUp(self):
        start = date.today() + timedelta(days=30)
        self.package = TourPackage(
            name="Escapada por el Norte",
            description="Un recorrido de prueba por destinos del norte.",
            start_date=start,
            end_date=start + timedelta(days=4),
            total_slots=12,
            available_slots=8,
            total_price=Decimal("185000.00"),
            status=PackageStatus.ACTIVE,
            package_id=4,
            stops=[
                PackageDestination(1, 2, Decimal("90000.00"), 1, "La Serena"),
                PackageDestination(2, 2, Decimal("70000.00"), 2, "Valle del Elqui"),
                PackageDestination(3, 1, Decimal("25000.00"), 3, "Vicuña"),
            ],
        )

    def test_banner_restores_route_brand_mark_without_emoji(self):
        output = io.StringIO()
        with mock.patch.object(ui, "_COLOR", False), \
             mock.patch.object(ui, "_UTF8", True), \
             redirect_stdout(output):
            ui.banner()
        self.assertIn("Viajes Aventura", output.getvalue())
        self.assertIn("●──○──○", output.getvalue())

    def test_package_ticket_shows_status_and_explicit_available_seats(self):
        output = io.StringIO()
        with mock.patch.object(ui, "_COLOR", False), redirect_stdout(output):
            ui.show_packages([self.package])
        text = output.getvalue()
        self.assertIn("[DISPONIBLE]", text)
        self.assertIn("8 disponibles de 12", text)
        self.assertIn("4 ocupados", text)
        self.assertIn("Itinerario:", text)

    def test_menu_options_are_presented_in_one_ordered_column(self):
        output = io.StringIO()
        with mock.patch.object(ui, "_COLOR", False), redirect_stdout(output):
            ui.menu("Gestión de destinos", [
                "Registrar destino", "Consultar destinos", "Modificar destino",
                "Desactivar destino", "Reactivar destino",
            ], "Volver al menú anterior")
        text = output.getvalue()
        positions = [text.index(f"{number:>2}  {label}") for number, label in enumerate([
            "Registrar destino", "Consultar destinos", "Modificar destino",
            "Desactivar destino", "Reactivar destino",
        ], 1)]
        self.assertEqual(positions, sorted(positions))
        self.assertIn(" 0  Volver al menú anterior", text)

    def test_package_detail_uses_correct_singular_for_one_day(self):
        self.package.stops[2].stay_days = 1
        output = io.StringIO()
        with mock.patch.object(ui, "_COLOR", False), redirect_stdout(output):
            ui.show_package_detail(self.package)
        self.assertIn("Estadía: 1 día", output.getvalue())
        self.assertNotIn("Estadía: 1 días", output.getvalue())

    def test_package_ticket_and_detail_fit_a_narrow_terminal(self):
        self.package.name = "Escapada por el Norte " * 4
        output = io.StringIO()
        with mock.patch.object(ui, "_COLOR", False), \
             mock.patch("shutil.get_terminal_size", return_value=__import__("os").terminal_size((64, 24))), \
             redirect_stdout(output):
            ui.show_packages([self.package])
            ui.show_package_detail(self.package)
        for line in output.getvalue().splitlines():
            self.assertLessEqual(ui._vlen(line), 64, line)


if __name__ == "__main__":
    unittest.main()
