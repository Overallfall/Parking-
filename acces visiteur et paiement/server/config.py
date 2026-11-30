"""Configuration du serveur de parking.

Toutes les valeurs peuvent etre surchargees par un fichier .env
(voir .env.example) ou par des variables d'environnement.
"""

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # permet de lancer init_db.py avant pip install
    def load_dotenv(*_args, **_kwargs):
        return False

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env_int(nom, defaut):
    try:
        return int(os.getenv(nom, defaut))
    except (TypeError, ValueError):
        return defaut


def _env_float(nom, defaut):
    try:
        return float(os.getenv(nom, defaut))
    except (TypeError, ValueError):
        return defaut


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-a-changer")

    # --- Connexion MySQL ---
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = _env_int("MYSQL_PORT", 3306)
    MYSQL_USER = os.getenv("MYSQL_USER", "parking")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "parking")
    MYSQL_DB = os.getenv("MYSQL_DB", "parking")

    # --- Regles du parking ---
    CAPACITE = _env_int("CAPACITE", 20)
    GRATUIT_MINUTES = _env_int("GRATUIT_MINUTES", 15)
    DELAI_GRACE_MINUTES = _env_int("DELAI_GRACE_MINUTES", 15)
    TARIF_HORAIRE_CENTS = _env_int("TARIF_HORAIRE_CENTS", 200)

    # Acceleration du temps : 60 = 1 seconde reelle -> 1 minute de parking
    # (regle du projet). Mettre 1 pour du temps reel.
    ACCELERATION_TEMPS = _env_float("ACCELERATION_TEMPS", 60)

    # --- Securite de l'API borne (ESP32) ---
    # Vide = pas de controle. Sinon la borne doit envoyer l'en-tete X-API-Key.
    API_KEY = os.getenv("API_KEY", "").strip()
