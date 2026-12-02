"""Zone B (Mission 4) integree au serveur central SmartParking.

L'ESP32 de la zone B envoie l'etat des places B1-B3 sur ``POST /api/place``
et lit ce qu'il doit afficher sur ``GET /api/panneau``. La page ``/zoneb``
reprend l'interface de supervision d'origine.

Les donnees sont stockees dans les tables de la base centrale ``parking`` :
``places``, ``historique_places`` et ``messages_panneau``.
"""

import re
import unicodedata
from datetime import datetime

import pymysql
from flask import Blueprint, jsonify, render_template, request

from db import get_db

bp = Blueprint("zoneb", __name__)

ZONES = ("A", "B")
ZONES_DU_PANNEAU = ("B",)

_schema_pret = False


# ====================================================================
#  OUTILS
# ====================================================================
def _iso(valeur):
    if valeur is None:
        return None
    if isinstance(valeur, datetime):
        return valeur.isoformat(timespec="seconds")
    return str(valeur)


def _nettoyer_pour_lcd(texte):
    """Le LCD ne gere ni les accents ni les guillemets."""
    texte = unicodedata.normalize("NFD", texte or "")
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    texte = re.sub(r'["\\]', "", texte)
    return texte[:40]


def _assurer_schema(db):
    """Cree les tables de la zone B si la base centrale ne les a pas encore."""
    global _schema_pret
    if _schema_pret:
        return

    with db.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS `places` (
              `zone` CHAR(1) NOT NULL,
              `numero` INT NOT NULL,
              `occupee` TINYINT(1) NOT NULL DEFAULT 0,
              `maj` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
              PRIMARY KEY (`zone`, `numero`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS `historique_places` (
              `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
              `date` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
              `zone` CHAR(1) NOT NULL,
              `numero` INT NOT NULL,
              `occupee` TINYINT(1) NOT NULL,
              PRIMARY KEY (`id`),
              KEY `idx_historique_zone` (`zone`, `id`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS `messages_panneau` (
              `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
              `date` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
              `texte` VARCHAR(255) NOT NULL,
              PRIMARY KEY (`id`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS `materiel_etat` (
              `id` VARCHAR(32) NOT NULL,
              `derniere_vue` DATETIME NOT NULL,
              `ip` VARCHAR(45) NULL,
              PRIMARY KEY (`id`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """
        )
        for zone in ZONES:
            for numero in range(1, 4):
                cur.execute(
                    "INSERT IGNORE INTO places (zone, numero, occupee, maj) "
                    "VALUES (%s, %s, 0, NOW())",
                    (zone, numero),
                )
    db.commit()
    _schema_pret = True


def _signer_vie(db, identifiant):
    """Enregistre le dernier appel d'un materiel (Zone B, etc.)."""
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "")
    ip = ip.split(",")[0].strip()[:45] or None

    with db.cursor() as cur:
        cur.execute(
            "INSERT INTO materiel_etat (id, derniere_vue, ip) VALUES (%s, NOW(), %s) "
            "ON DUPLICATE KEY UPDATE derniere_vue = NOW(), ip = VALUES(ip)",
            (identifiant, ip),
        )
    db.commit()


def etat_zoneb(db):
    """Dernier signe de vie de l'ESP32 Zone B (qui interroge /api/panneau)."""
    try:
        _assurer_schema(db)
        with db.cursor() as cur:
            cur.execute(
                "SELECT derniere_vue, ip FROM materiel_etat WHERE id = 'zoneb'"
            )
            ligne = cur.fetchone()
    except pymysql.MySQLError:
        return {
            "en_ligne": False,
            "derniere_vue": None,
            "age_secondes": None,
            "ip": None,
        }

    if not ligne:
        return {
            "en_ligne": False,
            "derniere_vue": None,
            "age_secondes": None,
            "ip": None,
        }

    age = max(0, int((datetime.now() - ligne["derniere_vue"]).total_seconds()))
    return {
        "en_ligne": age <= 15,
        "derniere_vue": _iso(ligne["derniere_vue"]),
        "age_secondes": age,
        "ip": ligne["ip"],
    }


def _compter_libres(db, zones):
    marques = ", ".join(["%s"] * len(zones))
    with db.cursor() as cur:
        cur.execute(
            f"SELECT COUNT(*) AS n FROM places "
            f"WHERE zone IN ({marques}) AND occupee = 0",
            tuple(zones),
        )
        return int(cur.fetchone()["n"])


def _dernier_message(db):
    with db.cursor() as cur:
        cur.execute("SELECT texte FROM messages_panneau ORDER BY id DESC LIMIT 1")
        ligne = cur.fetchone()
    return ligne["texte"] if ligne else ""


def _places_en_objet(db):
    with db.cursor() as cur:
        cur.execute("SELECT zone, numero, occupee FROM places ORDER BY zone, numero")
        lignes = cur.fetchall()
    return {f"{p['zone']}{p['numero']}": int(p["occupee"]) == 1 for p in lignes}


# ====================================================================
#  PAGE WEB
# ====================================================================
@bp.get("/zoneb")
def page_zoneb():
    return render_template("zoneb.html")


# ====================================================================
#  API ESP32 ZONE B
# ====================================================================
@bp.post("/api/place")
def api_place():
    """Corps attendu : {"zone":"B","place":2,"occupee":true}"""
    donnees = request.get_json(silent=True) or {}
    zone = str(donnees.get("zone", "")).strip().upper()[:1]
    try:
        numero = int(donnees.get("place"))
    except (TypeError, ValueError):
        return jsonify({"erreur": "JSON invalide (zone, place, occupee)"}), 400

    occupee = donnees.get("occupee")
    if zone not in ZONES or not isinstance(occupee, bool):
        return jsonify({"erreur": "JSON invalide (zone, place, occupee)"}), 400

    db = get_db()
    _assurer_schema(db)
    _signer_vie(db, "zoneb")

    with db.cursor() as cur:
        cur.execute(
            "SELECT occupee FROM places WHERE zone = %s AND numero = %s",
            (zone, numero),
        )
        ligne = cur.fetchone()
        if ligne is None:
            return jsonify({"erreur": "place inconnue"}), 400

        nouvel_etat = 1 if occupee else 0
        if int(ligne["occupee"]) != nouvel_etat:  # on n'enregistre que les changements
            maintenant = datetime.now()
            cur.execute(
                "UPDATE places SET occupee = %s, maj = %s "
                "WHERE zone = %s AND numero = %s",
                (nouvel_etat, maintenant, zone, numero),
            )
            cur.execute(
                "INSERT INTO historique_places (date, zone, numero, occupee) "
                "VALUES (%s, %s, %s, %s)",
                (maintenant, zone, numero, nouvel_etat),
            )
            db.commit()

    return jsonify({"ok": True, "libres": _compter_libres(db, ZONES_DU_PANNEAU)})


@bp.get("/api/panneau")
def api_panneau():
    """Ce que l'ESP32 de la zone B affiche a l'entree du parking."""
    db = get_db()
    _assurer_schema(db)
    _signer_vie(db, "zoneb")
    libres = _compter_libres(db, ZONES_DU_PANNEAU)
    return jsonify(
        {
            "libres": libres,
            "complet": libres == 0,
            "message": _nettoyer_pour_lcd(_dernier_message(db)),
        }
    )


# ====================================================================
#  API INTERFACE DE SUPERVISION
# ====================================================================
@bp.post("/api/message")
def api_message():
    donnees = request.get_json(silent=True) or {}
    message = donnees.get("message")
    if not isinstance(message, str):
        return jsonify({"erreur": "JSON invalide (message)"}), 400

    db = get_db()
    _assurer_schema(db)
    with db.cursor() as cur:
        cur.execute(
            "INSERT INTO messages_panneau (date, texte) VALUES (NOW(), %s)",
            (message[:40],),
        )
    db.commit()
    return jsonify({"ok": True})


@bp.get("/api/zoneb/etat")
def api_etat_zoneb():
    db = get_db()
    _assurer_schema(db)

    with db.cursor() as cur:
        cur.execute(
            "SELECT date, zone, numero, occupee FROM historique_places "
            "WHERE zone = 'B' ORDER BY id DESC LIMIT 50"
        )
        historique = [
            {
                "date": _iso(h["date"]),
                "zone": h["zone"],
                "place": h["numero"],
                "occupee": int(h["occupee"]) == 1,
            }
            for h in cur.fetchall()
        ]

    return jsonify(
        {
            "places": _places_en_objet(db),
            "libres": _compter_libres(db, ZONES_DU_PANNEAU),
            "libresTotal": _compter_libres(db, ZONES),
            "message": _dernier_message(db),
            "historiqueB": historique,
        }
    )


@bp.get("/api/zoneb/historique")
def api_historique_zoneb():
    zone = (request.args.get("zone") or "B").upper()[:1]
    if zone not in ZONES:
        zone = "B"
    try:
        limite = int(request.args.get("limite", 200))
    except (TypeError, ValueError):
        limite = 200
    limite = max(1, min(limite, 1000))

    db = get_db()
    _assurer_schema(db)
    with db.cursor() as cur:
        cur.execute(
            "SELECT date, zone, numero, occupee FROM historique_places "
            "WHERE zone = %s ORDER BY id DESC LIMIT %s",
            (zone, limite),
        )
        lignes = [
            {
                "date": _iso(h["date"]),
                "zone": h["zone"],
                "numero": h["numero"],
                "occupee": int(h["occupee"]),
            }
            for h in cur.fetchall()
        ]
    return jsonify({"zone": zone, "lignes": lignes})


@bp.get("/api/zoneb/base")
def api_base_zoneb():
    """Contenu des tables, pour verifier d'un coup d'oeil."""
    db = get_db()
    _assurer_schema(db)

    with db.cursor() as cur:
        cur.execute(
            "SELECT zone, numero, occupee, maj FROM places ORDER BY zone, numero"
        )
        places = cur.fetchall()
        for p in places:
            p["maj"] = _iso(p["maj"])

        cur.execute(
            "SELECT id, date, zone, numero, occupee FROM historique_places "
            "ORDER BY id DESC LIMIT 100"
        )
        historique = cur.fetchall()
        for h in historique:
            h["date"] = _iso(h["date"])

        cur.execute(
            "SELECT id, date, texte FROM messages_panneau ORDER BY id DESC LIMIT 50"
        )
        messages = cur.fetchall()
        for m in messages:
            m["date"] = _iso(m["date"])

    return jsonify(
        {
            "fichier": "MySQL · base parking "
            "(places, historique_places, messages_panneau)",
            "tables": {
                "places": {"lignes": len(places), "contenu": places},
                "historique": {"lignes": len(historique), "contenu": historique},
                "messages": {"lignes": len(messages), "contenu": messages},
            },
        }
    )
