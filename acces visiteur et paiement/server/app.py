"""Serveur SmartParking.

Roles :
  - API JSON pour la borne ESP32 (entree, sortie, etat)
  - page "caisse" pour le client (paiement du ticket)
  - page "supervision" pour le gerant (temps reel + historique)

Lancement :  python app.py
"""

import json
import os
import re
import urllib.request
from datetime import datetime

import pymysql
from flask import Flask, jsonify, render_template, request

from config import Config
from db import close_db, get_db
from parking import (
    calculer_tarif,
    dernier_ticket,
    enrichir_ticket,
    evaluer_sortie_payee,
    generer_code,
    journaliser,
    places_libres,
    trouver_ticket_actif,
)
from zoneb import bp as zoneb_bp, etat_zoneb

app = Flask(__name__)
app.config.from_object(Config)
app.teardown_appcontext(close_db)
app.register_blueprint(zoneb_bp)

CODE_RE = re.compile(r"^\d{4}$")

# Assets maison : leur date de modification sert d'empreinte de cache.
ASSETS_MAISON = ("style.css", "common.js", "dashboard.js", "paiement.js")

# Sonde du serveur des abonnes RFID (processus separe sur le port 5001).
RFID_SANTE_URL = os.getenv("RFID_SANTE_URL", "http://127.0.0.1:5001/api/sante")


def _version_assets():
    """Empreinte simple : mtime le plus recent des assets maison."""
    try:
        return str(
            int(
                max(
                    os.path.getmtime(os.path.join(app.static_folder, nom))
                    for nom in ASSETS_MAISON
                )
            )
        )
    except OSError:
        return "1"


@app.context_processor
def _injecter_assets():
    return {"asset_version": _version_assets()}


# ====================================================================
#  OUTILS
# ====================================================================
def _api_autorisee():
    """Cle partagee avec l'ESP32. Desactivee si API_KEY est vide."""
    cle_attendue = app.config["API_KEY"]
    if not cle_attendue:
        return True
    return request.headers.get("X-API-Key", "") == cle_attendue


def _refus_cle():
    return jsonify({"ok": False, "motif": "CLE_API_INVALIDE"}), 401


def _code_depuis_requete():
    donnees = request.get_json(silent=True) or {}
    code = donnees.get("code") or donnees.get("ticket")
    if not code and request.form:
        code = request.form.get("code") or request.form.get("ticket")
    if not code:
        code = request.args.get("code") or request.args.get("ticket")
    return str(code or "").strip()


def _lire_borne(db):
    """Etat de la borne ESP32 (heartbeat toutes les 30 s cote firmware)."""
    try:
        with db.cursor() as cur:
            cur.execute("SELECT * FROM borne_etat WHERE id = 1")
            ligne = cur.fetchone()
    except pymysql.MySQLError:
        return {"disponible": False, "en_ligne": False, "derniere_vue": None}

    if not ligne:
        return {
            "disponible": True,
            "en_ligne": False,
            "derniere_vue": None,
            "ip": None,
            "rssi": None,
            "uptime_s": None,
        }

    age = max(0, int((datetime.now() - ligne["derniere_vue"]).total_seconds()))
    return {
        "disponible": True,
        "en_ligne": age <= 90,
        "derniere_vue": _iso(ligne["derniere_vue"]),
        "age_secondes": age,
        "ip": ligne["ip"],
        "rssi": ligne["rssi"],
        "uptime_s": ligne["uptime_s"],
    }


def _lire_rfid():
    """Sonde le serveur des abonnes RFID (port 5001) avec un timeout court."""
    try:
        with urllib.request.urlopen(RFID_SANTE_URL, timeout=0.4) as reponse:
            donnees = json.loads(reponse.read().decode("utf-8") or "{}")
    except Exception:  # service arrete, timeout, JSON invalide...
        return {"en_ligne": False, "url": RFID_SANTE_URL}

    return {
        "en_ligne": bool(donnees.get("ok", True)),
        "url": RFID_SANTE_URL,
        "abonnes": donnees.get("abonnes"),
    }


def _iso(valeur):
    return valeur.isoformat(timespec="seconds") if valeur else None


def _cloturer_sortie(db, ticket, maintenant, montant_final, message):
    """Passe un ticket au statut 'sorti' et journalise la sortie."""
    with db.cursor() as cur:
        cur.execute(
            "UPDATE tickets SET statut = 'sorti', sortie = %s, montant_cents = %s "
            "WHERE id = %s",
            (maintenant, montant_final, ticket["id"]),
        )
    journaliser(db, "sortie", message, ticket_id=ticket["id"], code=ticket["code"])
    db.commit()
    ticket["statut"] = "sorti"
    ticket["sortie"] = maintenant
    ticket["montant_cents"] = montant_final


# ====================================================================
#  PAGES WEB
# ====================================================================
@app.get("/")
def index():
    return render_template("index.html")


@app.get("/paiement")
def paiement():
    return render_template("paiement.html")


@app.get("/dashboard")
def dashboard():
    return render_template("dashboard.html")


# ====================================================================
#  API BORNE ESP32
# ====================================================================
@app.post("/api/entree")
def api_entree():
    """Delivre un ticket et renvoie son code a la borne d'entree."""
    if not _api_autorisee():
        return _refus_cle()

    donnees = request.get_json(silent=True) or {}
    plaque = (donnees.get("plaque") or "").strip()[:20] or None

    db = get_db()
    libres = places_libres(db, app.config["CAPACITE"], app.config)

    if libres <= 0:
        journaliser(db, "entree_refusee", "Parking complet")
        db.commit()
        return jsonify(
            {
                "ok": False,
                "motif": "PARKING_PLEIN",
                "message": "Parking complet",
                "places_libres": 0,
                "capacite": app.config["CAPACITE"],
            }
        )

    code = generer_code(db)
    with db.cursor() as cur:
        cur.execute(
            "INSERT INTO tickets (code, plaque, entree, statut) "
            "VALUES (%s, %s, %s, 'en_cours')",
            (code, plaque, datetime.now()),
        )
        ticket_id = cur.lastrowid

    journaliser(db, "entree", f"Ticket {code} delivre", ticket_id=ticket_id, code=code)
    db.commit()

    return jsonify(
        {
            "ok": True,
            "ticket": {
                "id": ticket_id,
                "code": code,
                "plaque": plaque,
                "statut": "en_cours",
            },
            "places_libres": libres - 1,
            "capacite": app.config["CAPACITE"],
        }
    )


@app.post("/api/sortie/verifier")
def api_sortie_verifier():
    """Verifie un ticket. La barriere ne s'ouvre que si le serveur autorise."""
    if not _api_autorisee():
        return _refus_cle()

    code = _code_depuis_requete()
    if not CODE_RE.match(code):
        return jsonify({"autorise": False, "motif": "CODE_INVALIDE"}), 400

    db = get_db()
    ticket = trouver_ticket_actif(db, code)
    maintenant = datetime.now()

    # --- Ticket inconnu ou deja sorti ---
    if ticket is None:
        ancien = dernier_ticket(db, code)
        motif = "DEJA_SORTI" if ancien else "TICKET_INCONNU"
        journaliser(db, "sortie_refusee", f"Ticket {code} : {motif}", code=code)
        db.commit()
        return jsonify(
            {
                "autorise": False,
                "motif": motif,
                "ticket": enrichir_ticket(ancien, app.config, maintenant),
            }
        )

    tarif = calculer_tarif(ticket["entree"], maintenant, app.config)

    # --- Ticket encore a payer (jamais paye et hors periode gratuite) ---
    if ticket["statut"] == "en_cours" and tarif["montant_cents"] > 0:
        journaliser(
            db,
            "sortie_refusee",
            f"Ticket {code} non paye ({tarif['montant_cents']} cents)",
            ticket_id=ticket["id"],
            code=code,
        )
        db.commit()
        return jsonify(
            {
                "autorise": False,
                "motif": "NON_PAYE",
                "montant_cents": tarif["montant_cents"],
                "montant_euros": tarif["montant_euros"],
                "duree_minutes": tarif["duree_minutes"],
                "ticket": enrichir_ticket(ticket, app.config, maintenant),
            }
        )

    # --- Ticket paye mais delai de grace apres paiement depasse ---
    if ticket["statut"] == "paye":
        grace = evaluer_sortie_payee(ticket, maintenant, app.config)
        if grace["delai_depasse"]:
            supplement = grace["supplement_cents"]
            journaliser(
                db,
                "sortie_refusee",
                f"Ticket {code} delai de grace depasse (+{supplement} cents)",
                ticket_id=ticket["id"],
                code=code,
            )
            db.commit()
            return jsonify(
                {
                    "autorise": False,
                    "motif": "NON_PAYE",
                    "detail_motif": "DELAI_DEPASSE",
                    "montant_cents": supplement,
                    "montant_euros": round(supplement / 100, 2),
                    "duree_minutes": tarif["duree_minutes"],
                    "ticket": enrichir_ticket(ticket, app.config, maintenant),
                }
            )

    # --- Autorisation : on cloture le ticket ---
    montant_final = (
        ticket["montant_cents"] if ticket["statut"] == "paye" else tarif["montant_cents"]
    )
    _cloturer_sortie(
        db,
        ticket,
        maintenant,
        montant_final,
        f"Ticket {code} sorti ({montant_final} cents)",
    )

    return jsonify(
        {
            "autorise": True,
            "motif": "OK",
            "montant_cents": montant_final,
            "montant_euros": round(montant_final / 100, 2),
            "duree_minutes": tarif["duree_minutes"],
            "places_libres": places_libres(db, app.config["CAPACITE"], app.config),
            "ticket": enrichir_ticket(ticket, app.config, maintenant),
        }
    )


# ====================================================================
#  API CAISSE / SUPERVISION
# ====================================================================
@app.get("/api/ticket/<code>")
def api_ticket(code):
    """Consultation d'un ticket par la page de paiement."""
    code = code.strip()
    if not CODE_RE.match(code):
        return jsonify({"ok": False, "motif": "CODE_INVALIDE"}), 400

    db = get_db()
    ticket = trouver_ticket_actif(db, code)

    if ticket is None:
        ancien = dernier_ticket(db, code)
        if ancien:
            return jsonify(
                {
                    "ok": False,
                    "motif": "DEJA_SORTI",
                    "ticket": enrichir_ticket(ancien, app.config),
                }
            )
        return jsonify({"ok": False, "motif": "TICKET_INTROUVABLE"})

    return jsonify({"ok": True, "ticket": enrichir_ticket(ticket, app.config)})


@app.post("/api/paiement")
def api_paiement():
    """Encaissement simule (ou supplement si delai de grace depasse) : libere la place."""
    code = _code_depuis_requete()
    if not CODE_RE.match(code):
        return jsonify({"ok": False, "motif": "CODE_INVALIDE"}), 400

    db = get_db()
    ticket = trouver_ticket_actif(db, code)
    maintenant = datetime.now()

    if ticket is None:
        ancien = dernier_ticket(db, code)
        motif = "DEJA_SORTI" if ancien else "TICKET_INTROUVABLE"
        return jsonify(
            {
                "ok": False,
                "motif": motif,
                "ticket": enrichir_ticket(ancien, app.config, maintenant),
            }
        )

    if ticket["statut"] == "paye":
        grace = evaluer_sortie_payee(ticket, maintenant, app.config)
        if not grace["delai_depasse"]:
            return jsonify(
                {
                    "ok": False,
                    "motif": "DEJA_PAYE",
                    "ticket": enrichir_ticket(ticket, app.config, maintenant),
                }
            )
        montant_encaisse = grace["supplement_cents"]
        nouveau_total = ticket["montant_cents"] + montant_encaisse
        libelle_journal = f"Supplement ticket {code} paye ({montant_encaisse} cents)"
    else:
        tarif = calculer_tarif(ticket["entree"], maintenant, app.config)
        montant_encaisse = tarif["montant_cents"]
        nouveau_total = montant_encaisse
        libelle_journal = f"Ticket {code} paye ({montant_encaisse} cents)"

    with db.cursor() as cur:
        cur.execute(
            "UPDATE tickets SET statut = 'paye', paye_le = %s, montant_cents = %s "
            "WHERE id = %s",
            (maintenant, nouveau_total, ticket["id"]),
        )

    journaliser(
        db,
        "paiement",
        libelle_journal,
        ticket_id=ticket["id"],
        code=code,
    )
    db.commit()

    ticket["statut"] = "paye"
    ticket["paye_le"] = maintenant
    ticket["montant_cents"] = nouveau_total

    grace_min = app.config["DELAI_GRACE_MINUTES"]
    return jsonify(
        {
            "ok": True,
            "motif": "PAYE",
            "montant_cents": montant_encaisse,
            "montant_euros": round(montant_encaisse / 100, 2),
            "delai_grace_minutes": grace_min,
            "places_libres": places_libres(db, app.config["CAPACITE"], app.config),
            "message": f"Place liberee. Vous avez {grace_min} min pour passer la borne de sortie.",
            "ticket": enrichir_ticket(ticket, app.config, maintenant),
        }
    )


@app.post("/api/sortie/forcer")
def api_sortie_forcer():
    """Permet au gerant sur le dashboard de cloturer une sortie autorisee sans attendre le clavier."""
    code = _code_depuis_requete()
    if not CODE_RE.match(code):
        return jsonify({"ok": False, "motif": "CODE_INVALIDE"}), 400

    db = get_db()
    ticket = trouver_ticket_actif(db, code)
    maintenant = datetime.now()

    if ticket is None:
        ancien = dernier_ticket(db, code)
        motif = "DEJA_SORTI" if ancien else "TICKET_INTROUVABLE"
        return jsonify({"ok": False, "motif": motif}), 404

    tarif = calculer_tarif(ticket["entree"], maintenant, app.config)
    if ticket["statut"] == "en_cours" and tarif["montant_cents"] > 0:
        return jsonify({"ok": False, "motif": "NON_PAYE", "montant_cents": tarif["montant_cents"]}), 400

    if ticket["statut"] == "paye":
        grace = evaluer_sortie_payee(ticket, maintenant, app.config)
        if grace["delai_depasse"]:
            return jsonify(
                {
                    "ok": False,
                    "motif": "DELAI_DEPASSE",
                    "montant_cents": grace["supplement_cents"],
                }
            ), 400
        montant_final = ticket["montant_cents"]
    else:
        montant_final = tarif["montant_cents"]

    _cloturer_sortie(
        db,
        ticket,
        maintenant,
        montant_final,
        f"Ticket {code} cloture depuis supervision ({montant_final} cents)",
    )

    return jsonify(
        {
            "ok": True,
            "places_libres": places_libres(db, app.config["CAPACITE"], app.config),
            "ticket": enrichir_ticket(ticket, app.config, maintenant),
        }
    )


@app.post("/api/parking/reinitialiser")
def api_parking_reinitialiser():
    """Reinitialise le parking : sort tous les vehicules et libere toutes les places."""
    db = get_db()
    with db.cursor() as cur:
        cur.execute(
            "UPDATE tickets SET statut = 'sorti', sortie = NOW() "
            "WHERE statut IN ('en_cours', 'paye')"
        )
        cur.execute("UPDATE places SET occupee = 0, maj = NOW()")
    journaliser(db, "admin", "Reinitialisation complete du parking par le superviseur")
    db.commit()
    return jsonify({
        "ok": True,
        "message": "Parking reinitialise avec succes : 0 vehicule, toutes les places sont libres !",
        "places_libres": app.config["CAPACITE"],
        "places_occupees": 0,
    })


@app.get("/api/etat")
def api_etat():
    """Instantane pour le tableau de bord du gerant."""
    db = get_db()
    cfg = app.config
    maintenant = datetime.now()

    with db.cursor() as cur:
        # Seuls les tickets non payes occupent encore une place et apparaissent
        # dans le tableau. Des qu'un ticket est paye, sa place est liberee et il
        # disparait du dashboard ; son code reste utilisable a la borne de sortie.
        cur.execute(
            "SELECT * FROM tickets WHERE statut = 'en_cours' "
            "ORDER BY entree DESC"
        )
        presents = [enrichir_ticket(t, cfg, maintenant) for t in cur.fetchall()]

        cur.execute(
            "SELECT COALESCE(SUM(montant_cents), 0) AS cents "
            "FROM tickets WHERE paye_le >= CURDATE()"
        )
        # PyMySQL renvoie un Decimal : on force un entier pour le JSON.
        recette = int(cur.fetchone()["cents"])

        cur.execute(
            "SELECT COUNT(*) AS n FROM tickets WHERE DATE(sortie) = CURDATE()"
        )
        sorties_jour = cur.fetchone()["n"]

        cur.execute(
            "SELECT COUNT(*) AS n FROM tickets WHERE DATE(entree) = CURDATE()"
        )
        entrees_jour = cur.fetchone()["n"]

        cur.execute(
            "SELECT COUNT(*) AS n FROM tickets WHERE paye_le >= CURDATE()"
        )
        paiements_jour = cur.fetchone()["n"]

    occupes = sum(1 for t in presents if t["occupe_place"])
    borne = _lire_borne(db)

    return jsonify(
        {
            "ok": True,
            "serveur": maintenant.isoformat(timespec="seconds"),
            "capacite": cfg["CAPACITE"],
            "occupes": occupes,
            "libres": max(0, cfg["CAPACITE"] - occupes),
            "a_payer": sum(1 for t in presents if t["statut"] == "en_cours" or t["delai_depasse"]),
            "payes_en_attente": sum(
                1 for t in presents if t["statut"] == "paye" and not t["delai_depasse"]
            ),
            "recette_jour_cents": recette,
            "sorties_jour": sorties_jour,
            "entrees_jour": entrees_jour,
            "paiements_jour": paiements_jour,
            "tarif_horaire_cents": cfg["TARIF_HORAIRE_CENTS"],
            "gratuit_minutes": cfg["GRATUIT_MINUTES"],
            "delai_grace_minutes": cfg["DELAI_GRACE_MINUTES"],
            "acceleration_temps": cfg["ACCELERATION_TEMPS"],
            "borne": borne,
            "tickets_presents": presents,
        }
    )


@app.get("/api/historique")
def api_historique():
    limite = request.args.get("limit", default=30, type=int)
    limite = max(1, min(limite, 200))

    db = get_db()
    with db.cursor() as cur:
        cur.execute(
            "SELECT * FROM tickets WHERE sortie IS NOT NULL "
            "ORDER BY sortie DESC LIMIT %s",
            (limite,),
        )
        tickets = [enrichir_ticket(t, app.config) for t in cur.fetchall()]

    return jsonify({"ok": True, "tickets": tickets})


@app.get("/api/evenements")
def api_evenements():
    """Journal recent pour la console de telemetrie du dashboard."""
    limite = request.args.get("limit", default=10, type=int)
    limite = max(1, min(limite, 50))

    db = get_db()
    with db.cursor() as cur:
        cur.execute(
            "SELECT type, code, message, cree_le FROM evenements "
            "ORDER BY id DESC LIMIT %s",
            (limite,),
        )
        lignes = cur.fetchall()

    return jsonify(
        {
            "ok": True,
            "evenements": [
                {
                    "type": ligne["type"],
                    "code": ligne["code"],
                    "message": ligne["message"],
                    "cree_le": _iso(ligne["cree_le"]),
                }
                for ligne in lignes
            ],
        }
    )


@app.post("/api/borne/heartbeat")
def api_borne_heartbeat():
    """Signe de vie de l'ESP32 (toutes les 30 s)."""
    if not _api_autorisee():
        return _refus_cle()

    donnees = request.get_json(silent=True) or {}
    ip = (donnees.get("ip") or "").strip()[:45] or None

    try:
        rssi = int(donnees.get("rssi")) if donnees.get("rssi") is not None else None
    except (TypeError, ValueError):
        rssi = None

    try:
        uptime = int(donnees.get("uptime")) if donnees.get("uptime") is not None else None
    except (TypeError, ValueError):
        uptime = None

    db = get_db()
    maintenant = datetime.now()

    with db.cursor() as cur:
        cur.execute(
            "INSERT INTO borne_etat (id, derniere_vue, ip, rssi, uptime_s) "
            "VALUES (1, %s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE derniere_vue = VALUES(derniere_vue), "
            "ip = VALUES(ip), rssi = VALUES(rssi), uptime_s = VALUES(uptime_s)",
            (maintenant, ip, rssi, uptime),
        )

    db.commit()
    return jsonify({"ok": True, "serveur": _iso(maintenant)})


@app.get("/api/sante")
def api_sante():
    try:
        db = get_db()
        with db.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM tickets")
            total = cur.fetchone()["n"]

        reponse = {"ok": True, "base": "connectee", "tickets": total}

        # Sonde complete demandee par le dashboard : etat de chaque materiel.
        if request.args.get("complet"):
            reponse["services"] = {
                "flask": True,
                "mysql": True,
                "borne": _lire_borne(db),
                "zoneb": etat_zoneb(db),
                "rfid": _lire_rfid(),
            }

        return jsonify(reponse)
    except pymysql.MySQLError as erreur:
        return jsonify({"ok": False, "base": "indisponible", "detail": str(erreur)}), 503


# ====================================================================
#  ERREURS
# ====================================================================
@app.errorhandler(pymysql.MySQLError)
def _erreur_mysql(erreur):
    if request.path.startswith("/api/"):
        return (
            jsonify(
                {
                    "ok": False,
                    "motif": "BASE_INDISPONIBLE",
                    "detail": str(erreur),
                }
            ),
            503,
        )
    return (
        render_template(
            "erreur.html",
            message="La base MySQL est indisponible. Verifiez le fichier .env.",
        ),
        503,
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
        # Un seul thread = une reponse lente (Wi-Fi du partage) bloque tout le
        # reste, y compris les heartbeats de la borne et les appels de l'ESP32.
        threaded=True,
    )
