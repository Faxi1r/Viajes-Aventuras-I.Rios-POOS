"""Crea una cuenta administradora desde la terminal."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from travel_adventure import config, validators as v  # noqa: E402
from travel_adventure.app import build_services            # noqa: E402
from travel_adventure.config import load_settings          # noqa: E402
from travel_adventure.exceptions import AppError, FormCancelled  # noqa: E402
from travel_adventure.logging_setup import setup_logging   # noqa: E402
from travel_adventure.presentation import console as ui   # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an administrator.")
    parser.add_argument("--force", action="store_true", help="create one even if an admin exists")
    args = parser.parse_args()
    try:
        settings = load_settings()
        setup_logging(settings.log_file, settings.log_level)
        services = build_services(settings)
        if services.auth.admin_exists() and not args.force:
            print("Ya existe un administrador. Usa --force si quieres crear otro.", file=sys.stderr)
            return 1
        print("\nCreación de administrador. Ingresa 0 en un campo para cancelar.\n")
        name = ui.ask_valid("Nombre del administrador", v.clean_person_name)
        email = ui.ask_valid("Correo del administrador", v.clean_email)
        password = ui.new_password(lambda raw: v.check_password_strength(
            raw, config.PASSWORD_MIN_ADMIN))
        admin = services.auth.create_admin(name, email, password)
    except FormCancelled:
        print("\nCreación cancelada.", file=sys.stderr)
        return 130
    except AppError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nCancelado.", file=sys.stderr)
        return 130
    except OSError:
        print("Error: revisa los permisos de las carpetas data/ y logs/.", file=sys.stderr)
        return 1
    ui.ok(f"Administrador creado con ID {admin.user_id}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
