"""Create an administrator (admins cannot sign up from the menu).

    python scripts/create_admin.py            # only works while NO admin exists
    python scripts/create_admin.py --force    # add one more admin on purpose

The password is typed hidden and is never saved in a file.
Why the guard: anyone who can run this script could otherwise promote
themselves to admin. The first admin is a bootstrap; the next ones must be deliberate.
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from travel_adventure import config                        # noqa: E402
from travel_adventure.app import build_services            # noqa: E402
from travel_adventure.config import load_settings          # noqa: E402
from travel_adventure.exceptions import AppError           # noqa: E402
from travel_adventure.logging_setup import setup_logging   # noqa: E402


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
        name = input("Nombre del admin: ").strip()
        email = input("Correo del admin: ").strip()
        password = getpass.getpass(f"Contraseña (mínimo {config.PASSWORD_MIN_ADMIN}): ")
        if password != getpass.getpass("Repite la contraseña: "):
            print("Las contraseñas no coinciden.", file=sys.stderr)
            return 1
        admin = services.auth.create_admin(name, email, password)
    except AppError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nCancelado.", file=sys.stderr)
        return 130
    except OSError:
        print("Error: revisa los permisos de las carpetas data/ y logs/.", file=sys.stderr)
        return 1
    print(f"Admin creado con id {admin.user_id}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
