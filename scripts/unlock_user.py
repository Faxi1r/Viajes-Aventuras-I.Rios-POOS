"""Unlock an account locked by too many failed logins.

    python scripts/unlock_user.py

Operator tool: it needs access to the machine and the .env, so it is not in the menu.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from travel_adventure.app import build_services            # noqa: E402
from travel_adventure.config import load_settings          # noqa: E402
from travel_adventure.exceptions import AppError           # noqa: E402
from travel_adventure.logging_setup import setup_logging   # noqa: E402


def main() -> int:
    try:
        settings = load_settings()
        setup_logging(settings.log_file, settings.log_level)
        services = build_services(settings)
        services.auth.unlock_account(input("Correo de la cuenta a desbloquear: "))
    except AppError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nCancelado.", file=sys.stderr)
        return 130
    except OSError:
        print("Error: revisa los permisos de las carpetas data/ y logs/.", file=sys.stderr)
        return 1
    print("Cuenta desbloqueada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
