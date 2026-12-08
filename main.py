"""Start the program:  python main.py"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from travel_adventure.app import build_services            # noqa: E402
from travel_adventure.config import load_settings, startup_warnings   # noqa: E402
from travel_adventure.exceptions import AppError           # noqa: E402
from travel_adventure.logging_setup import setup_logging   # noqa: E402
from travel_adventure.presentation.menus import ConsoleApp  # noqa: E402


def main() -> int:
    try:
        settings = load_settings()
        setup_logging(settings.log_file, settings.log_level)
        services = build_services(settings)
        for warning in startup_warnings(settings):
            print(f"Aviso: {warning}", file=sys.stderr)
    except AppError as exc:                    # bad setting, DB down, outdated schema...
        print(f"No se pudo iniciar: {exc}", file=sys.stderr)
        return 1
    except OSError:                            # cannot create data/ or logs/, no permission...
        print("No se pudo iniciar: revisa los permisos de las carpetas data/ y logs/.",
              file=sys.stderr)
        return 1
    except KeyboardInterrupt:                  # Ctrl+C while starting up
        print(file=sys.stderr)
        return 130

    try:
        ConsoleApp(services).run()
    except Exception:                          # a bug outside any menu action
        logging.getLogger("travel_adventure").exception("Fatal error")
        print("Error inesperado. Revisa el archivo de log.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
