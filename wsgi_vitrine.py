"""WSGI entry point for the Club JDR public site (``gunicorn wsgi_vitrine:app``)."""

from vitrine import create_app

app = create_app()

if __name__ == "__main__":
    app.run()
