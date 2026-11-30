"""Regles metier du parking : places, codes, tarif, journal.

Ce module ne depend pas de Flask : il recoit une connexion MySQL ouverte.
"""

import math
import secrets
from datetime import datetime

STATUTS_ACTIFS = ("en_cours", "paye")


def _iso(valeur):
    return valeur.isoformat(timespec="seconds") if valeur else None


def evaluer_sortie_payee(ticket, maintenant, config):
    """Evalue le delai de grace apres paiement et le supplement eventuel."""
    grace_minutes = config.get("DELAI_GRACE_MINUTES", 15)
    accel = config["ACCELERATION_TEMPS"]

    if ticket["statut"] != "paye" or not ticket.get("paye_le"):
        return {
            "delai_grace_minutes": grace_minutes,
            "delai_depasse": False,
            "supplement_cents": 0,
            "grace_restante_minutes": 0,
            "grace_restante_secondes": 0,
            "occupe_place": ticket["statut"] == "en_cours",
        }

    secondes_depuis_paiement = max(0, int((maintenant - ticket["paye_le"]).total_seconds()))
    minutes_depuis_paiement = int(secondes_depuis_paiement * accel / 60)
    delai_depasse = minutes_depuis_paiement > grace_minutes

    grace_restante_minutes = max(0, grace_minutes - minutes_depuis_paiement)
    grace_duree_reelle_s = (grace_minutes * 60 / accel) if accel > 0 else 0
    grace_restante_secondes = max(
        0, int(math.ceil(grace_duree_reelle_s - secondes_depuis_paiement))
    )

    supplement_cents = 0
    if delai_depasse:
        tarif_supp = calculer_tarif(
            ticket["paye_le"],
            maintenant,
            {
                "ACCELERATION_TEMPS": accel,
                "GRATUIT_MINUTES": grace_minutes,
                "TARIF_HORAIRE_CENTS": config["TARIF_HORAIRE_CENTS"],
            },
        )
        supplement_cents = tarif_supp["montant_cents"]

    return {
        "delai_grace_minutes": grace_minutes,
        "delai_depasse": delai_depasse,
        "supplement_cents": supplement_cents,
        "grace_restante_minutes": grace_restante_minutes,
        "grace_restante_secondes": grace_restante_secondes,
        "occupe_place": delai_depasse,
    }


def compter_places_occupees(db, config=None):
    """Un ticket 'en_cours' occupe une place ; 'paye' libere la place durant le delai de grace."""
    if config is None:
        with db.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS n FROM tickets WHERE statut IN (%s, %s)",
                STATUTS_ACTIFS,
            )
            return cur.fetchone()["n"]

    maintenant = datetime.now()
    with db.cursor() as cur:
        cur.execute(
            "SELECT statut, paye_le FROM tickets WHERE statut IN (%s, %s)",
            STATUTS_ACTIFS,
        )
        lignes = cur.fetchall()

    return sum(
        1 for ligne in lignes if evaluer_sortie_payee(ligne, maintenant, config)["occupe_place"]
    )


def places_libres(db, capacite, config=None):
    return max(0, capacite - compter_places_occupees(db, config))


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

    grace = evaluer_sortie_payee(ticket, maintenant, config)
    if ticket["statut"] == "en_cours":
        montant_a_payer_cents = tarif["montant_cents"]
    elif ticket["statut"] == "paye":
        montant_a_payer_cents = grace["supplement_cents"]
    else:
        montant_a_payer_cents = 0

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
        "montant_a_payer_cents": montant_a_payer_cents,
        "montant_a_payer_euros": round(montant_a_payer_cents / 100, 2),
        "supplement_cents": grace["supplement_cents"],
        "delai_depasse": grace["delai_depasse"],
        "delai_grace_minutes": grace["delai_grace_minutes"],
        "grace_restante_minutes": grace["grace_restante_minutes"],
        "grace_restante_secondes": grace["grace_restante_secondes"],
        "occupe_place": grace["occupe_place"],
        "gratuit": montant_cents == 0 and montant_a_payer_cents == 0,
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
