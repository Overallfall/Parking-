"""Regles metier du parking : places, codes, tarif, journal.

Ce module ne depend pas de Flask : il recoit une connexion MySQL ouverte.
"""

import math
import secrets
from datetime import datetime

STATUTS_ACTIFS = ("en_cours", "paye")


def _iso(valeur):
    return valeur.isoformat(timespec="seconds") if valeur else None


def compter_places_occupees(db):
    """Un vehicule occupe une place tant qu'il n'est pas sorti."""
    with db.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM tickets WHERE statut IN (%s, %s)",
            STATUTS_ACTIFS,
        )
        return cur.fetchone()["n"]


def places_libres(db, capacite):
    return max(0, capacite - compter_places_occupees(db))


def generer_code(db):
    """Code a 4 chiffres unique parmi les tickets encore presents."""
    for _ in range(100):
        code = f"{secrets.randbelow(9000) + 1000}"
        with db.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM tickets WHERE code = %s AND statut IN (%s, %s) LIMIT 1",
                (code, *STATUTS_ACTIFS),
            )
            if cur.fetchone() is None:
                return code
    raise RuntimeError("Impossible de generer un code de ticket unique")


def trouver_ticket_actif(db, code):
    """Dernier ticket non sorti portant ce code."""
    with db.cursor() as cur:
        cur.execute(
            "SELECT * FROM tickets WHERE code = %s AND statut IN (%s, %s) "
            "ORDER BY id DESC LIMIT 1",
            (code, *STATUTS_ACTIFS),
        )
        return cur.fetchone()


def dernier_ticket(db, code):
    """Dernier ticket connu avec ce code, quel que soit son statut."""
    with db.cursor() as cur:
        cur.execute(
            "SELECT * FROM tickets WHERE code = %s ORDER BY id DESC LIMIT 1",
            (code,),
        )
        return cur.fetchone()


def calculer_tarif(entree, fin, config):
    """Duree et montant.

    Regle du projet : ACCELERATION_TEMPS = 60 signifie
    1 seconde reelle = 1 minute de parking.
    15 premieres minutes gratuites, puis 2 EUR par heure entamee.
    """
    secondes_reelles = max(0, int((fin - entree).total_seconds()))
    minutes = int(secondes_reelles * config["ACCELERATION_TEMPS"] / 60)
    heures = minutes // 60
    reste = minutes % 60

    if minutes <= config["GRATUIT_MINUTES"]:
        montant_cents = 0
    else:
        heures_facturees = math.ceil(minutes / 60)
        montant_cents = heures_facturees * config["TARIF_HORAIRE_CENTS"]

    return {
        "secondes_reelles": secondes_reelles,
        "duree_minutes": minutes,
        "duree_heures": heures,
        "duree_reste_minutes": reste,
        "montant_cents": montant_cents,
        "montant_euros": round(montant_cents / 100, 2),
    }


def enrichir_ticket(ticket, config, maintenant=None):
    """Ajoute duree et montant a une ligne MySQL (dict)."""
    if ticket is None:
        return None

    maintenant = maintenant or datetime.now()
    fin = ticket["sortie"] or maintenant
    tarif = calculer_tarif(ticket["entree"], fin, config)

    if ticket["statut"] in ("paye", "sorti"):
        montant_cents = ticket["montant_cents"]
    else:
        montant_cents = tarif["montant_cents"]

    return {
        "id": ticket["id"],
        "code": ticket["code"],
        "plaque": ticket["plaque"],
        "entree": _iso(ticket["entree"]),
        "sortie": _iso(ticket["sortie"]),
        "paye_le": _iso(ticket["paye_le"]),
        "statut": ticket["statut"],
        "montant_cents": montant_cents,
        "montant_euros": round(montant_cents / 100, 2),
        "gratuit": montant_cents == 0,
        "duree_minutes": tarif["duree_minutes"],
        "duree_heures": tarif["duree_heures"],
        "duree_reste_minutes": tarif["duree_reste_minutes"],
    }


def journaliser(db, type_evenement, message, ticket_id=None, code=None):
    """Trace une action dans la table evenements (audit / jury)."""
    with db.cursor() as cur:
        cur.execute(
            "INSERT INTO evenements (type, ticket_id, code, message) "
            "VALUES (%s, %s, %s, %s)",
            (type_evenement, ticket_id, code, message[:255]),
        )
