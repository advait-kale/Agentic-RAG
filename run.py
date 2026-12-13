"""Entry point (also the PyInstaller target in run.spec).

    python run.py            terminal chat
    python run.py --server   FastAPI server on 127.0.0.1:8000
"""
import os
import sys

FROZEN = getattr(sys, "frozen", False)   # True inside the PyInstaller exe


def config_error(e) -> None:
    """Explain a missing/bad .env instead of dumping a traceback."""
    fields = ", ".join(str(err["loc"][0]).upper() for err in e.errors())
    print(f"\nSetup problem: missing or invalid settings: {fields}")
    print(f"Put a .env file (copy .env.example) in {os.getcwd()} and fill these in.")
    if FROZEN:
        input("\nPress Enter to close.")


if __name__ == "__main__":
    if FROZEN:
        # Look for .env, client_secret.json and gmail_token.json next to the
        # exe, wherever it was started from (double-click, another folder...).
        os.chdir(os.path.dirname(sys.executable))
    from pydantic import ValidationError
    try:
        from app.config.settings import get_settings
        get_settings()
    except ValidationError as e:
        config_error(e)
        sys.exit(1)

    if "--server" in sys.argv[1:]:
        import uvicorn
        from app.main import app

        uvicorn.run(app, host="127.0.0.1", port=8000)
    else:
        # The banner uses block characters; older Windows code pages can't
        # encode them, so ask for UTF-8 output (the CLI still falls back to ASCII).
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        from app.cli import main

        main()
