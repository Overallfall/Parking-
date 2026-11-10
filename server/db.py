"""Acces MySQL : une connexion par requete Flask, fermee automatiquement."""

import pymysql
from flask import current_app, g


def get_db():
    """Retourne la connexion MySQL de la requete courante."""
    if "db" not in g:
        cfg = current_app.config
        g.db = pymysql.connect(
            host=cfg["MYSQL_HOST"],
            port=cfg["MYSQL_PORT"],
            user=cfg["MYSQL_USER"],
            password=cfg["MYSQL_PASSWORD"],
            database=cfg["MYSQL_DB"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    return g.db


def close_db(_exception=None):
    """Ferme la connexion en fin de requete."""
    db = g.pop("db", None)
    if db is not None:
        db.close()
