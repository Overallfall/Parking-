"""Initialisation de la base MySQL (a lancer une seule fois).

Usage :
    python init_db.py

Le script demande les identifiants d'un compte MySQL administrateur
(par exemple root), cree la base `parking`, les tables, puis un compte
applicatif `parking` utilise ensuite par Flask.
"""

import getpass
from pathlib import Path

import pymysql

from config import Config

BASE_DIR = Path(__file__).resolve().parent


def main():
    print("=" * 58)
    print("  Initialisation de la base du parking")
    print("=" * 58)

    hote = input(f"Hote MySQL [{Config.MYSQL_HOST}] : ").strip() or Config.MYSQL_HOST
    port = input(f"Port MySQL [{Config.MYSQL_PORT}] : ").strip() or str(Config.MYSQL_PORT)
    admin = input("Utilisateur admin MySQL [root] : ").strip() or "root"
    mot_de_passe = getpass.getpass("Mot de passe admin MySQL : ")

    schema = (BASE_DIR / "schema.sql").read_text(encoding="utf-8")
    instructions = [bloc.strip() for bloc in schema.split(";") if bloc.strip()]

    connexion = pymysql.connect(
        host=hote,
        port=int(port),
        user=admin,
        password=mot_de_passe,
        charset="utf8mb4",
        autocommit=True,
    )

    try:
        with connexion.cursor() as cur:
            for instruction in instructions:
                cur.execute(instruction)

            # Compte utilise par Flask (.env). '%' autorise la borne ESP32
            # a passer par le reseau local.
            cur.execute(
                "CREATE USER IF NOT EXISTS %s@'%%' IDENTIFIED BY %s",
                (Config.MYSQL_USER, Config.MYSQL_PASSWORD),
            )
            # Si le compte existait deja avec un autre mot de passe, on le met a jour.
            cur.execute(
                "ALTER USER %s@'%%' IDENTIFIED BY %s",
                (Config.MYSQL_USER, Config.MYSQL_PASSWORD),
            )
            cur.execute(
                "GRANT ALL PRIVILEGES ON %s.* TO %s@'%%'",
                (Config.MYSQL_DB, Config.MYSQL_USER),
            )
            cur.execute("FLUSH PRIVILEGES")
    finally:
        connexion.close()

    print()
    print("Base 'parking' et tables creees.")
    print(f"Compte applicatif : {Config.MYSQL_USER}@'%'")
    print("Etape suivante : copier .env.example en .env puis lancer python app.py")


if __name__ == "__main__":
    main()
