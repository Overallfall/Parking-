"""
Serveur des abonnés - Mission 1 : barrière d'entrée des abonnés
Flask + base MySQL/MariaDB CENTRALE du projet (Raspberry Pi)

Il lit et écrit dans les tables communes de la base `parking` :
  abonnes        -> badges RFID des abonnés (+ colonne date_fin ajoutée)
  acces_abonnes  -> chaque entrée d'un abonné (sens = 'ENTREE')
  evenements     -> chaque refus (type = 'REFUS_ABONNE'), lisible par toute l'équipe

API utilisée par l'ESP32 (inchangée) :
  GET  /api/acces/<uid>     -> le badge a-t-il le droit d'entrer ?
  POST /api/evenements      -> enregistre une entrée ou un refus
Pages web :
  /         -> journal des entrées et refus des abonnés
  /abonnes  -> gestion des abonnés (ajout, suspension, date de fin)

Lancement :  python app.py      (port 5001 : le 5000 est pris par la mission 7)
Réglages  :  variables d'environnement ou fichier .env à côté de app.py
"""
import os
import re
from datetime import date, datetime
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request


# ---------------------------------------------------------------- Réglages
def _lire_env(fichier):
    """Lit un fichier .env simple (NOM=valeur) s'il existe."""
    if fichier.exists():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            ligne = ligne.strip()
            if ligne and not ligne.startswith("#") and "=" in ligne:
                nom, valeur = ligne.split("=", 1)
                os.environ.setdefault(nom.strip(), valeur.strip())


_lire_env(Path(__file__).resolve().parent / ".env")

app = Flask(__name__)
app.json.ensure_ascii = False
app.config.update(
    MYSQL_HOST=os.getenv("MYSQL_HOST", "10.255.78.147"),   # Raspberry Pi
    MYSQL_PORT=int(os.getenv("MYSQL_PORT", "3306")),
    MYSQL_USER=os.getenv("MYSQL_USER", "parking"),
    MYSQL_PASSWORD=os.getenv("MYSQL_PASSWORD", "parking"),
    MYSQL_DB=os.getenv("MYSQL_DB", "parking"),
    PORT=int(os.getenv("PORT", "5001")),
    DB_FACTORY=None,          # utilisé par les tests pour remplacer MySQL
    # Service d'identification des véhicules par la plaque (clé dans le fichier .env)
    #   "zyla"     : zylalabs.com, "France License Plate API" (essai gratuit 7 jours / 50 appels)
    #   "apiplaque": apiplaqueimmatriculation.com (abonnement payant)
    PLAQUE_FOURNISSEUR=os.getenv("PLAQUE_FOURNISSEUR", "zyla").strip().lower(),
    PLAQUE_API_URL=os.getenv("PLAQUE_API_URL", ""),
    PLAQUE_API_TOKEN=os.getenv("PLAQUE_API_TOKEN", "").strip(),
    PLAQUE_API_HOST=os.getenv("PLAQUE_API_HOST", "localhost"),
    PLAQUE_API_APPEL=None,    # utilisé par les tests pour simuler le service
)

URL_FOURNISSEURS = {
    "zyla": "https://zylalabs.com/api/6418/france+license+plate+api+-+official+siv+vehicle+data"
            "/9216/identify+french+vehicle+by+license+plate",
    "apiplaque": "https://api.apiplaqueimmatriculation.com/carte-grise",
}

ENERGIES = {"1": "Essence/Diesel", "2": "GPL/GNV", "3": "Électrique", "4": "Hybride",
            "5": "Superéthanol E85", "6": "Bicarburation"}

RAISONS = {
    "badge_inconnu": "Badge inconnu",
    "abonne_suspendu": "Abonné suspendu",
    "abonnement_expire": "Abonnement expiré",
    "parking_complet": "Parking complet",
    "serveur_injoignable": "Serveur injoignable",
}


# ---------------------------------------------------------------- Base de données
def _connexion_mysql():
    import pymysql  # importé ici pour que les tests n'en aient pas besoin
    c = app.config
    return pymysql.connect(
        host=c["MYSQL_HOST"], port=c["MYSQL_PORT"], user=c["MYSQL_USER"],
        password=c["MYSQL_PASSWORD"], database=c["MYSQL_DB"],
        charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
        autocommit=False, connect_timeout=5,
    )


_base_preparee = False


def preparer_base(db):
    """Complète la base commune si besoin :
       - colonne date_fin dans `abonnes`
       - table `vehicules` (fiche de chaque véhicule, retrouvée par sa plaque)"""
    global _base_preparee
    if _base_preparee:
        return
    try:
        with db.cursor() as cur:
            cur.execute("SELECT date_fin FROM abonnes LIMIT 1")
            cur.fetchall()
    except Exception:
        db.rollback()
        with db.cursor() as cur:
            cur.execute("ALTER TABLE abonnes ADD COLUMN date_fin DATE NULL")
        db.commit()
    with db.cursor() as cur:
        cur.execute(
            "CREATE TABLE IF NOT EXISTS vehicules ("
            " immatriculation VARCHAR(20) NOT NULL PRIMARY KEY,"
            " marque VARCHAR(50) DEFAULT NULL,"
            " modele VARCHAR(80) DEFAULT NULL,"
            " couleur VARCHAR(30) DEFAULT NULL,"
            " energie VARCHAR(30) DEFAULT NULL,"
            " mise_en_circulation DATE DEFAULT NULL,"
            " source VARCHAR(10) NOT NULL DEFAULT 'manuel',"
            " maj DATETIME DEFAULT NULL)"
        )
    db.commit()
    _base_preparee = True


def get_db():
    if "db" not in g:
        fabrique = app.config["DB_FACTORY"] or _connexion_mysql
        g.db = fabrique()
        preparer_base(g.db)
    return g.db


@app.teardown_appcontext
def fermer_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.errorhandler(Exception)
def erreur_base(err):
    """Base injoignable -> réponse claire (l'ESP32 refusera : serveur_injoignable)."""
    from werkzeug.exceptions import HTTPException
    if isinstance(err, HTTPException):      # 404, 405... : comportement normal
        return err
    nom = type(err).__name__
    if "MySQL" in nom or "Operational" in nom or "Interface" in nom:
        app.logger.error("Base indisponible : %s", err)
        return jsonify({"erreur": "base de données injoignable", "detail": str(err)}), 503
    raise err


# ---------------------------------------------------------------- Outils
def normaliser_uid(uid):
    """'d9:78:eb:9d', 'D9 78 EB 9D' ou 'D978EB9D' -> 'D978EB9D' (format de la base)."""
    hexa = re.sub(r"[^0-9A-Fa-f]", "", uid or "").upper()
    if not hexa or len(hexa) % 2:
        return None
    return hexa


def uid_lisible(uid):
    """'D978EB9D' -> 'D9:78:EB:9D'."""
    return ":".join(uid[i:i + 2] for i in range(0, len(uid), 2)) if uid else ""


def en_date(valeur):
    """DATE MySQL (date) ou texte -> 'AAAA-MM-JJ' (ou None)."""
    return str(valeur)[:10] if valeur else None


def en_heure(valeur):
    return str(valeur)[:19] if valeur else ""


def date_valide(texte):
    try:
        datetime.strptime(texte, "%Y-%m-%d")
        return True
    except (TypeError, ValueError):
        return False


def maintenant():
    return datetime.now().replace(microsecond=0)


def erreur(message, code=400):
    return jsonify({"erreur": message}), code


def abonne_par_uid(db, uid):
    with db.cursor() as cur:
        cur.execute("SELECT * FROM abonnes WHERE uid_rfid = %s", (uid,))
        return cur.fetchone()


def nom_complet(a):
    return f"{a['prenom'] or ''} {a['nom'] or ''}".strip()


def abonne_en_dict(a):
    date_fin = en_date(a.get("date_fin"))
    return {
        "id": a["id"],
        "uid": uid_lisible(a["uid_rfid"]),
        "nom": a["nom"],
        "prenom": a["prenom"] or "",
        "immatriculation": a.get("immatriculation") or "",
        "actif": bool(a["actif"]),
        "date_fin": date_fin,
        "expire": date_fin is None or date_fin < date.today().isoformat(),
        "vehicule": vehicule_en_dict(a) if a.get("marque") or a.get("modele") else None,
    }

# Abonnés + fiche de leur véhicule (jointure sur la plaque)
SELECT_ABONNES = (
    "SELECT a.*, v.marque, v.modele, v.couleur, v.energie, v.mise_en_circulation, v.source "
    "FROM abonnes a LEFT JOIN vehicules v ON v.immatriculation = a.immatriculation "
)


# ---------------------------------------------------------------- Véhicules (plaques)
class ErreurPlaque(Exception):
    pass


def normaliser_plaque(plaque):
    """'ab123cd', 'AB 123 CD' -> 'AB-123-CD'.  Ancien format (FNI) : gardé en majuscules."""
    brut = re.sub(r"[^0-9A-Za-z]", "", plaque or "").upper()
    if not brut or len(brut) > 12:
        return None
    if re.fullmatch(r"[A-Z]{2}\d{3}[A-Z]{2}", brut):
        return f"{brut[:2]}-{brut[2:5]}-{brut[5:]}"
    return brut


def vehicule_par_plaque(db, plaque):
    with db.cursor() as cur:
        cur.execute("SELECT * FROM vehicules WHERE immatriculation = %s", (plaque,))
        return cur.fetchone()


def vehicule_en_dict(v):
    if not v:
        return None
    return {
        "immatriculation": v["immatriculation"],
        "marque": v["marque"] or "", "modele": v["modele"] or "",
        "couleur": v["couleur"] or "", "energie": v["energie"] or "",
        "mise_en_circulation": en_date(v.get("mise_en_circulation")) or "",
        "annee": (en_date(v.get("mise_en_circulation")) or "")[:4],
        "source": v["source"],
    }


def enregistrer_vehicule(db, plaque, infos, source):
    valeurs = (infos.get("marque") or None, infos.get("modele") or None,
               infos.get("couleur") or None, infos.get("energie") or None,
               infos.get("mise_en_circulation") or None, source, maintenant())
    with db.cursor() as cur:
        if vehicule_par_plaque(db, plaque):
            cur.execute(
                "UPDATE vehicules SET marque = %s, modele = %s, couleur = %s, energie = %s,"
                " mise_en_circulation = %s, source = %s, maj = %s WHERE immatriculation = %s",
                (*valeurs, plaque))
        else:
            cur.execute(
                "INSERT INTO vehicules (marque, modele, couleur, energie, mise_en_circulation,"
                " source, maj, immatriculation) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (*valeurs, plaque))
    db.commit()
    return vehicule_par_plaque(db, plaque)


def _appel_http_service(plaque):
    """Appel réel au service de plaques choisi (renvoie le JSON décodé)."""
    import json
    import urllib.error
    import urllib.parse
    import urllib.request
    c = app.config
    fournisseur = c["PLAQUE_FOURNISSEUR"]
    url = c["PLAQUE_API_URL"] or URL_FOURNISSEURS.get(fournisseur, "")
    if fournisseur == "apiplaque":
        url += "?" + urllib.parse.urlencode({
            "host_name": c["PLAQUE_API_HOST"], "immatriculation": plaque,
            "token": c["PLAQUE_API_TOKEN"], "format": "json"})
        req = urllib.request.Request(url, data=b"", method="POST",
                                     headers={"Accept": "application/json"})
    else:  # zyla : GET ?plaque=FH034DD + en-tête Authorization: Bearer <clé>
        url += "?" + urllib.parse.urlencode({"plaque": plaque.replace("-", "")})
        req = urllib.request.Request(url, method="GET", headers={
            "Accept": "application/json",
            "Authorization": "Bearer " + c["PLAQUE_API_TOKEN"]})
    try:
        with urllib.request.urlopen(req, timeout=10) as rep:
            return json.loads(rep.read().decode("utf-8"))
    except urllib.error.HTTPError as err:       # 401 = clé refusée ou expirée, 429 = quota...
        try:
            corps = json.loads(err.read().decode("utf-8"))
        except ValueError:
            corps = {}
        if not isinstance(corps, dict):
            corps = {}
        corps.setdefault("message", f"le service de plaques a répondu HTTP {err.code}")
        return corps
    except (urllib.error.URLError, TimeoutError, ValueError) as err:
        raise ErreurPlaque(f"service de plaques injoignable ({err})")


def _premier(d, *cles):
    """Première valeur non vide parmi plusieurs noms de champs possibles."""
    for cle in cles:
        v = d.get(cle)
        if v not in (None, "", "INCONNU"):
            return str(v).strip()
    return ""


def _date_iso(texte):
    """'02-06-2009', '02/06/2009' ou '2009-06-02' -> '2009-06-02' (sinon None)."""
    texte = (texte or "").strip()[:10]
    m = re.fullmatch(r"(\d{2})[-/](\d{2})[-/](\d{4})", texte)
    if m:
        texte = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return texte if date_valide(texte) else None


def interroger_service_plaques(plaque):
    """Demande au service la fiche du véhicule. Renvoie un dict ou lève ErreurPlaque."""
    if not app.config["PLAQUE_API_TOKEN"]:
        raise ErreurPlaque("aucune clé du service de plaques n'est configurée "
                           "(PLAQUE_API_TOKEN dans le fichier .env)")
    appel = app.config["PLAQUE_API_APPEL"] or _appel_http_service
    reponse = appel(plaque) or {}
    if not isinstance(reponse, dict):
        raise ErreurPlaque("service de plaques : réponse incompréhensible")
    donnees = reponse.get("data") if isinstance(reponse.get("data"), dict) else reponse

    if app.config["PLAQUE_FOURNISSEUR"] == "apiplaque":
        infos = {
            "marque": _premier(donnees, "marque"),
            "modele": _premier(donnees, "modele"),
            "couleur": _premier(donnees, "couleur"),
            "energie": _premier(donnees, "energieNGC") or ENERGIES.get(str(donnees.get("energie")), ""),
            "mise_en_circulation": _date_iso(_premier(donnees, "date1erCir_us", "date1erCir_fr")),
        }
    else:  # zyla (champs AWN_...)
        mec = _date_iso(_premier(donnees, "AWN_date_mise_en_circulation"))
        annee = _premier(donnees, "AWN_annee_de_debut_modele")
        if not mec and re.fullmatch(r"\d{4}", annee):
            mec = f"{annee}-01-01"      # à défaut, l'année du modèle
        infos = {
            "marque": _premier(donnees, "AWN_marque", "AWN_marque_carrosserie"),
            "modele": _premier(donnees, "AWN_modele", "AWN_nom_commercial", "AWN_label"),
            "couleur": _premier(donnees, "AWN_couleur"),
            "energie": _premier(donnees, "AWN_energie", "AWN_carburant"),
            "mise_en_circulation": mec,
        }

    if not (infos["marque"] or infos["modele"]):
        message = (reponse.get("message") or reponse.get("erreur") or reponse.get("error")
                   or "véhicule introuvable")
        raise ErreurPlaque(f"service de plaques : {message}")
    infos["marque"] = infos["marque"][:50]
    infos["modele"] = infos["modele"][:80]
    infos["couleur"] = infos["couleur"][:30]
    infos["energie"] = infos["energie"][:30]
    return infos


def identifier_vehicule(db, plaque, forcer=False):
    """Fiche du véhicule : d'abord la base (pour ne pas payer deux fois le même appel),
    sinon le service de plaques. Lève ErreurPlaque si rien n'est trouvé."""
    if not forcer:
        v = vehicule_par_plaque(db, plaque)
        if v:
            return v
    return enregistrer_vehicule(db, plaque, interroger_service_plaques(plaque), "api")


@app.get("/api/vehicules/<plaque>")
def api_vehicule(plaque):
    """Fiche du véhicule d'une plaque.  ?rafraichir=1 pour redemander au service."""
    p = normaliser_plaque(plaque)
    if p is None:
        return erreur("plaque invalide")
    db = get_db()
    try:
        v = identifier_vehicule(db, p, forcer=request.args.get("rafraichir") == "1")
    except ErreurPlaque as err:
        return jsonify({"erreur": str(err), "immatriculation": p,
                        "service_configure": bool(app.config["PLAQUE_API_TOKEN"])}), 404
    return jsonify(vehicule_en_dict(v))


@app.put("/api/vehicules/<plaque>")
def api_vehicule_manuel(plaque):
    """Saisie (ou correction) à la main de la fiche d'un véhicule."""
    p = normaliser_plaque(plaque)
    if p is None:
        return erreur("plaque invalide")
    d = request.get_json(silent=True) or {}
    infos = {k: str(d.get(k, "")).strip() for k in ("marque", "modele", "couleur", "energie")}
    if not (infos["marque"] or infos["modele"]):
        return erreur("indiquez au moins la marque ou le modèle")
    mec = d.get("mise_en_circulation")
    infos["mise_en_circulation"] = mec if date_valide(mec) else None
    return jsonify(vehicule_en_dict(enregistrer_vehicule(get_db(), p, infos, "manuel")))


def chercher_vehicule_sans_bloquer(db, plaque):
    """À l'ajout d'un abonné : tente d'identifier son véhicule, sans jamais faire échouer l'ajout."""
    if plaque and app.config["PLAQUE_API_TOKEN"]:
        try:
            identifier_vehicule(db, plaque)
        except Exception as err:  # service en panne, clé expirée... : on continue
            db.rollback()
            app.logger.warning("Véhicule %s non identifié : %s", plaque, err)


# ---------------------------------------------------------------- API ESP32
@app.get("/api/acces/<uid>")
def verifier_acces(uid):
    uid_norm = normaliser_uid(uid)
    if uid_norm is None:
        return erreur("UID invalide")
    a = abonne_par_uid(get_db(), uid_norm)
    reponse = {"uid": uid_lisible(uid_norm)}

    if a is None:
        return jsonify({**reponse, "autorise": False, "raison": "badge_inconnu"})
    reponse["nom"] = nom_complet(a)
    date_fin = en_date(a.get("date_fin"))
    reponse["date_fin"] = date_fin or ""
    if not a["actif"]:
        return jsonify({**reponse, "autorise": False, "raison": "abonne_suspendu"})
    # pas de date de fin, ou date dépassée = abonnement pas en cours
    if date_fin is None or date_fin < date.today().isoformat():
        return jsonify({**reponse, "autorise": False, "raison": "abonnement_expire"})
    return jsonify({**reponse, "autorise": True, "raison": ""})


@app.post("/api/evenements")
def ajouter_evenement():
    d = request.get_json(silent=True) or {}
    type_ev = d.get("type")
    source = d.get("source")
    identifiant = str(d.get("identifiant", "")).strip()
    raison = str(d.get("raison", "")).strip()

    if type_ev not in ("entree", "refus"):
        return erreur("type doit valoir 'entree' ou 'refus'")
    if source not in ("badge", "ticket"):
        return erreur("source doit valoir 'badge' ou 'ticket'")
    if not identifiant:
        return erreur("identifiant manquant")
    if type_ev == "refus" and not raison:
        return erreur("un refus doit avoir une raison")

    db = get_db()
    heure = maintenant()
    with db.cursor() as cur:
        if source == "badge":
            uid = normaliser_uid(identifiant) or identifiant.upper()
            a = abonne_par_uid(db, uid)
            if type_ev == "entree" and a is not None:
                # table officielle du projet pour les passages des abonnés
                cur.execute(
                    "INSERT INTO acces_abonnes (abonne_id, date_heure, sens) "
                    "VALUES (%s, %s, 'ENTREE')",
                    (a["id"], heure),
                )
            if type_ev == "refus":
                texte = RAISONS.get(raison, raison)
                message = f"Refus badge {uid_lisible(uid)} : {texte}"
                if a is not None:
                    message += f" ({nom_complet(a)})"
                cur.execute(
                    "INSERT INTO evenements (type, message, cree_le) VALUES (%s, %s, %s)",
                    ("REFUS_ABONNE", message[:255], heure),
                )
        else:  # ticket visiteur (mission 7)
            type_bdd = "ENTREE_TICKET_M1" if type_ev == "entree" else "REFUS_TICKET_M1"
            message = f"Barriere abonnes - ticket {identifiant}"
            if raison:
                message += f" : {RAISONS.get(raison, raison)}"
            cur.execute(
                "INSERT INTO evenements (type, message, cree_le) VALUES (%s, %s, %s)",
                (type_bdd, message[:255], heure),
            )
    db.commit()
    return jsonify({"ok": True, "heure": en_heure(heure)}), 201


REFUS_RE = re.compile(r"^Refus badge ([0-9A-F:]+) : ([^(]+?)(?: \((.*)\))?$")


@app.get("/api/evenements")
def lister_evenements():
    """Journal : entrées (acces_abonnes) + refus (evenements), du plus récent au plus ancien."""
    limite = max(1, min(request.args.get("limite", 200, type=int), 1000))
    db = get_db()
    with db.cursor() as cur:
        cur.execute(
            "SELECT x.date_heure, ab.uid_rfid, ab.nom, ab.prenom, ab.immatriculation, "
            "v.marque, v.modele, v.couleur "
            "FROM acces_abonnes x JOIN abonnes ab ON ab.id = x.abonne_id "
            "LEFT JOIN vehicules v ON v.immatriculation = ab.immatriculation "
            "WHERE x.sens = 'ENTREE' ORDER BY x.id DESC LIMIT %s",
            (limite,),
        )
        entrees = cur.fetchall()
        cur.execute(
            "SELECT cree_le, message FROM evenements WHERE type = 'REFUS_ABONNE' "
            "ORDER BY id DESC LIMIT %s",
            (limite,),
        )
        refus = cur.fetchall()

    journal = [
        {
            "heure": en_heure(e["date_heure"]), "type": "entree", "source": "badge",
            "identifiant": uid_lisible(e["uid_rfid"]), "nom": nom_complet(e),
            "raison": "", "raison_texte": "",
            "vehicule": " ".join(x for x in (e.get("marque"), e.get("modele"), e.get("couleur"),
                                             e.get("immatriculation") and f"({e['immatriculation']})")
                                 if x),
        }
        for e in entrees
    ]
    for r in refus:
        m = REFUS_RE.match(r["message"] or "")
        journal.append({
            "heure": en_heure(r["cree_le"]), "type": "refus", "source": "badge",
            "identifiant": m.group(1) if m else "",
            "nom": (m.group(3) or "") if m else "",
            "raison": "", "raison_texte": m.group(2).strip() if m else r["message"],
        })
    journal.sort(key=lambda ev: ev["heure"], reverse=True)
    return jsonify(journal[:limite])


# ---------------------------------------------------------------- API abonnés
@app.get("/api/abonnes")
def lister_abonnes():
    with get_db().cursor() as cur:
        cur.execute(SELECT_ABONNES + "ORDER BY a.nom, a.prenom")
        return jsonify([abonne_en_dict(a) for a in cur.fetchall()])


@app.post("/api/abonnes")
def ajouter_abonne():
    d = request.get_json(silent=True) or {}
    uid = normaliser_uid(d.get("uid"))
    nom = str(d.get("nom", "")).strip()
    prenom = str(d.get("prenom", "")).strip()
    immat = normaliser_plaque(d.get("immatriculation"))
    date_fin = d.get("date_fin")

    if uid is None:
        return erreur("UID invalide (ex. D9:78:EB:9D)")
    if not nom:
        return erreur("nom manquant")
    if not date_valide(date_fin):
        return erreur("date_fin invalide (format AAAA-MM-JJ)")

    db = get_db()
    if abonne_par_uid(db, uid) is not None:
        return erreur("ce badge est déjà attribué à un abonné", 409)
    with db.cursor() as cur:
        cur.execute(
            "INSERT INTO abonnes (uid_rfid, nom, prenom, immatriculation, actif, date_fin) "
            "VALUES (%s, %s, %s, %s, 1, %s)",
            (uid, nom, prenom, immat, date_fin),
        )
    db.commit()
    chercher_vehicule_sans_bloquer(db, immat)
    with db.cursor() as cur:
        cur.execute(SELECT_ABONNES + "WHERE a.uid_rfid = %s", (uid,))
        return jsonify(abonne_en_dict(cur.fetchone())), 201


@app.put("/api/abonnes/<int:abonne_id>")
def modifier_abonne(abonne_id):
    db = get_db()
    with db.cursor() as cur:
        cur.execute("SELECT id FROM abonnes WHERE id = %s", (abonne_id,))
        if cur.fetchone() is None:
            return erreur("abonné introuvable", 404)

    d = request.get_json(silent=True) or {}
    champs, valeurs = [], []
    if "nom" in d:
        if not str(d["nom"]).strip():
            return erreur("nom vide")
        champs.append("nom = %s"); valeurs.append(str(d["nom"]).strip())
    if "prenom" in d:
        champs.append("prenom = %s"); valeurs.append(str(d["prenom"]).strip())
    if "immatriculation" in d:
        champs.append("immatriculation = %s"); valeurs.append(normaliser_plaque(d["immatriculation"]))
    if "actif" in d:
        champs.append("actif = %s"); valeurs.append(1 if d["actif"] else 0)
    if "date_fin" in d:
        if not date_valide(d["date_fin"]):
            return erreur("date_fin invalide (format AAAA-MM-JJ)")
        champs.append("date_fin = %s"); valeurs.append(d["date_fin"])
    if not champs:
        return erreur("rien à modifier")

    with db.cursor() as cur:
        cur.execute(f"UPDATE abonnes SET {', '.join(champs)} WHERE id = %s", (*valeurs, abonne_id))
    db.commit()
    if "immatriculation" in d:
        chercher_vehicule_sans_bloquer(db, normaliser_plaque(d["immatriculation"]))
    with db.cursor() as cur:
        cur.execute(SELECT_ABONNES + "WHERE a.id = %s", (abonne_id,))
        a = cur.fetchone()
    return jsonify(abonne_en_dict(a))


@app.delete("/api/abonnes/<int:abonne_id>")
def supprimer_abonne(abonne_id):
    db = get_db()
    with db.cursor() as cur:
        cur.execute("DELETE FROM acces_abonnes WHERE abonne_id = %s", (abonne_id,))
        cur.execute("DELETE FROM abonnes WHERE id = %s", (abonne_id,))
        supprime = cur.rowcount
    db.commit()
    if supprime == 0:
        return erreur("abonné introuvable", 404)
    return "", 204


@app.get("/api/sante")
def sante():
    """Vérifie la connexion à la base centrale : http://localhost:5001/api/sante"""
    with get_db().cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM abonnes")
        n = cur.fetchone()["n"]
    return jsonify({"ok": True, "base": app.config["MYSQL_HOST"], "abonnes": n})


# ---------------------------------------------------------------- Pages web
@app.get("/")
def page_journal():
    return render_template("journal.html")


@app.get("/abonnes")
def page_abonnes():
    return render_template("abonnes.html")


if __name__ == "__main__":
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.78.147", 80))
        ip = s.getsockname()[0]
        s.close()
    except OSError:
        ip = "?"
    port = app.config["PORT"]
    print("=" * 64)
    print(f"  Base centrale : {app.config['MYSQL_HOST']}:{app.config['MYSQL_PORT']}"
          f"  (base '{app.config['MYSQL_DB']}')")
    print(f"  Adresse a mettre dans l'ESP32 (SERVEUR) : http://{ip}:{port}")
    print(f"  Pages web : http://localhost:{port}  et  http://localhost:{port}/abonnes")
    print(f"  Test de la base : http://localhost:{port}/api/sante")
    print("=" * 64)
    # threaded=True : sans cela le serveur traite une seule requete a la fois.
    # Les pages web interrogent /api/evenements toutes les 3 s ; sur un Wi-Fi
    # lent (partage du telephone) l'envoi d'une reponse bloquait le serveur et
    # les requetes de l'ESP32 expiraient -> "serveur injoignable".
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
