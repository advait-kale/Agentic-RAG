"""Entry point (also the PyInstaller target in run.spec).

    python run.py            terminal chat
    python run.py --server   FastAPI server on 127.0.0.1:8000
"""
import sys

if __name__ == "__main__":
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
