"""Entry point aplikasi web RentCar dan perintah CLI inisialisasi database."""

from __future__ import annotations

import os

import click

from app import create_app
from app.services import init_database

app = create_app()


@app.cli.command("init-db")
@click.option(
    "--with-samples/--no-samples",
    default=None,
    help="Sertakan data contoh kendaraan dan pelanggan.",
)
def init_db_command(with_samples: bool | None) -> None:
    """Membuat tabel database dan mengisi akun awal dari environment variables."""
    result = init_database(seed_samples=with_samples)
    click.echo(f"Inisialisasi database selesai: {result}")


if __name__ == "__main__":
    with app.app_context():
        init_database()
    host = os.environ.get("FLASK_RUN_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_RUN_PORT", "5000"))
    app.run(host=host, port=port)
