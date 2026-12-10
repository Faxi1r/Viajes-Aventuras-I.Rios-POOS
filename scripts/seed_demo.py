"""Insert a small, repeatable catalogue for demonstrations.

Run explicitly with: python scripts/seed_demo.py
The script never deletes user data and skips demo records that already exist.
"""
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from travel_adventure.config import Settings, load_settings  # noqa: E402
from travel_adventure.data.database import Database  # noqa: E402
from travel_adventure.models import (  # noqa: E402
    Destination, PackageStatus, TourPackage,
)
from travel_adventure.repositories import DestinationRepository, PackageRepository  # noqa: E402
from travel_adventure.validators import validate_package  # noqa: E402

DESTINATIONS = [
    ("La Serena", "Ciudad costera, playas y patrimonio regional.", "Región de Coquimbo", "45000.00"),
    ("Valle del Elqui", "Paisajes cordilleranos y rutas de observación astronómica.", "Región de Coquimbo", "32000.00"),
    ("Vicuña", "Localidad del valle con oferta cultural y astronómica.", "Región de Coquimbo", "28000.00"),
    ("Bahía Inglesa", "Playas de aguas tranquilas y entorno desértico.", "Región de Atacama", "52000.00"),
    ("San Pedro de Atacama", "Pueblo altiplánico y paisajes del desierto.", "Región de Antofagasta", "65000.00"),
    ("Pisco Elqui", "Localidad del valle rodeada de cerros y viñedos.", "Región de Coquimbo", "35000.00"),
]


def seed_demo(settings: Settings | None = None) -> tuple[int, int]:
    settings = settings or load_settings()
    database = Database(settings)
    if settings.auto_create_schema:
        database.init_schema()
    else:
        database.check_schema()

    destinations = DestinationRepository()
    packages = PackageRepository()
    created_destinations = 0
    created_packages = 0
    today = date.today()

    package_specs = [
        {
            "name": "Ruta Costera del Norte",
            "description": "Un recorrido por ciudades costeras y paisajes del norte de Chile.",
            "days": 4, "offset": 30, "slots": 12, "available": 12,
            "status": PackageStatus.ACTIVE,
            "stops": [("La Serena", 2), ("Bahía Inglesa", 2)],
        },
        {
            "name": "Valle del Elqui y sus Pueblos",
            "description": "Una experiencia por localidades y paisajes del Valle del Elqui.",
            "days": 5, "offset": 60, "slots": 10, "available": 10,
            "status": PackageStatus.ACTIVE,
            "stops": [("Vicuña", 2), ("Valle del Elqui", 3)],
        },
        {
            "name": "Circuito del Desierto de Atacama",
            "description": "Un itinerario por el desierto y los paisajes de altura.",
            "days": 4, "offset": 90, "slots": 8, "available": 0,
            "status": PackageStatus.ACTIVE,
            "stops": [("San Pedro de Atacama", 2), ("Bahía Inglesa", 2)],
        },
        {
            "name": "Escapada a Pisco Elqui",
            "description": "Un recorrido tranquilo por el interior de la Región de Coquimbo.",
            "days": 4, "offset": 120, "slots": 8, "available": 8,
            "status": PackageStatus.INACTIVE,
            "stops": [("Pisco Elqui", 2), ("Valle del Elqui", 2)],
        },
    ]

    with database.transaction() as conn:
        by_name = {}
        for name, description, location, cost in DESTINATIONS:
            destination = destinations.get_by_name(conn, name)
            if destination is None:
                destination = Destination(
                    name=name, description=description, location=location,
                    daily_cost=Decimal(cost))
                destination.destination_id = destinations.add(conn, destination)
                created_destinations += 1
            by_name[name] = destination

        for spec in package_specs:
            if packages.get_by_name(conn, spec["name"]) is not None:
                continue
            start = today + timedelta(days=spec["offset"])
            end = start + timedelta(days=spec["days"])
            if any(not by_name[name].is_available for name, _ in spec["stops"]):
                continue
            package = TourPackage(
                name=spec["name"], description=spec["description"],
                start_date=start, end_date=end,
                total_slots=spec["slots"], available_slots=spec["available"],
                status=spec["status"])
            for name, stay_days in spec["stops"]:
                package.add_destination(by_name[name], stay_days)
            package.total_price = package.calculate_cost()
            validate_package(package, today=today)
            package.package_id = packages.add(conn, package)
            created_packages += 1

    return created_destinations, created_packages


def main() -> int:
    try:
        destinations, packages = seed_demo()
    except Exception as exc:
        print(f"No se pudieron cargar los datos de demostración: {exc}", file=sys.stderr)
        return 1
    print("Carga de demostración finalizada.")
    print(f"Destinos nuevos: {destinations}")
    print(f"Paquetes nuevos: {packages}")
    print("Puedes ejecutar este script nuevamente: no duplicará los registros existentes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
