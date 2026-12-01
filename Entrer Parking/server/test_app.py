"""
Tests du serveur abonnés.   Lancement :  python -m pytest -v

Les tests n'ont pas besoin de la Raspberry : ils utilisent une base SQLite
qui reprend les tables de la base centrale (abonnes SANS date_fin, comme sur
la Raspberry, pour vérifier que le serveur ajoute bien la colonne).
"""
import sqlite3
from datetime import date, timedelta

import pytest

import app as serveur

DEMAIN = (date.today() + timedelta(days=1)).isoformat()
HIER = (date.today() - timedelta(days=1)).isoformat()
AUJOURDHUI = date.today().isoformat()

SCHEMA_CENTRAL = """
CREATE TABLE abonnes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid_rfid VARCHAR(32) NOT NULL UNIQUE,
  nom VARCHAR(50) NOT NULL,
  prenom VARCHAR(50) NOT NULL,
  immatriculation VARCHAR(20) DEFAULT NULL,
  actif TINYINT NOT NULL DEFAULT 1,
  cree_le DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE acces_abonnes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  abonne_id INTEGER NOT NULL REFERENCES abonnes(id),
  date_heure DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  sens TEXT NOT NULL CHECK (sens IN ('ENTREE', 'SORTIE'))
);
CREATE TABLE evenements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type VARCHAR(32) NOT NULL,
  ticket_id INTEGER DEFAULT NULL,
  code CHAR(4) DEFAULT NULL,
  message VARCHAR(255) NOT NULL,
  cree_le DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO abonnes (uid_rfid, nom, prenom, immatriculation, actif)
VALUES ('A1B2C3D4', 'Dupont', 'Jean', 'AB-123-CD', 1);
"""


class CurseurFaçonPyMySQL:
    """Imite un curseur PyMySQL (DictCursor, paramètres %s) au-dessus de SQLite."""
    def __init__(self, conn):
        self.cur = conn.cursor()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cur.close()

    def execute(self, sql, params=()):
        self.cur.execute(sql.replace("%s", "?"), tuple(str(p) if hasattr(p, "isoformat") else p
                                                       for p in params))

    def fetchone(self):
        ligne = self.cur.fetchone()
        return dict(ligne) if ligne else None

    def fetchall(self):
        return [dict(l) for l in self.cur.fetchall()]

    @property
    def rowcount(self):
        return self.cur.rowcount


class ConnexionFaçonPyMySQL:
    def __init__(self, conn):
        self.conn = conn

    def cursor(self):
        return CurseurFaçonPyMySQL(self.conn)

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        pass  # la base de test reste ouverte pendant tout le test


@pytest.fixture
def client():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_CENTRAL)
    serveur._base_preparee = False
    serveur.app.config["DB_FACTORY"] = lambda: ConnexionFaçonPyMySQL(conn)
    serveur.app.config["TESTING"] = True
    with serveur.app.test_client() as c:
        c.base = conn
        yield c


def ajouter(client, uid="D9:78:EB:9D", nom="Preciot Sellin", date_fin=DEMAIN):
    return client.post("/api/abonnes", json={"uid": uid, "nom": nom, "prenom": "Noha",
                                             "immatriculation": "GH-789-IJ", "date_fin": date_fin})


# --- Base centrale
def test_colonne_date_fin_ajoutee_automatiquement(client):
    client.get("/api/abonnes")
    colonnes = [c[1] for c in client.base.execute("PRAGMA table_info(abonnes)")]
    assert "date_fin" in colonnes


def test_abonne_existant_sans_date_fin_est_refuse(client):
    r = client.get("/api/acces/A1B2C3D4").get_json()
    assert r["autorise"] is False and r["raison"] == "abonnement_expire"


def test_uid_stocke_sans_deux_points(client):
    ajouter(client, uid="d9 78 eb 9d")
    uid = client.base.execute("SELECT uid_rfid FROM abonnes WHERE nom='Preciot Sellin'").fetchone()[0]
    assert uid == "D978EB9D"


# --- Vérification d'accès (appelée par l'ESP32)
def test_badge_inconnu_refuse(client):
    r = client.get("/api/acces/DEADBEEF").get_json()
    assert r["autorise"] is False and r["raison"] == "badge_inconnu"


def test_abonne_actif_autorise(client):
    ajouter(client)
    for forme in ("D978EB9D", "d9:78:eb:9d"):
        r = client.get(f"/api/acces/{forme}").get_json()
        assert r["autorise"] is True and r["nom"] == "Noha Preciot Sellin"


def test_suspendu_puis_reactive(client):
    a = ajouter(client).get_json()
    client.put(f"/api/abonnes/{a['id']}", json={"actif": False})
    assert client.get("/api/acces/D978EB9D").get_json()["raison"] == "abonne_suspendu"
    client.put(f"/api/abonnes/{a['id']}", json={"actif": True})
    assert client.get("/api/acces/D978EB9D").get_json()["autorise"] is True


def test_expire_hier_et_valide_aujourdhui(client):
    a = ajouter(client, date_fin=HIER).get_json()
    assert client.get("/api/acces/D978EB9D").get_json()["raison"] == "abonnement_expire"
    client.put(f"/api/abonnes/{a['id']}", json={"date_fin": AUJOURDHUI})
    assert client.get("/api/acces/D978EB9D").get_json()["autorise"] is True


def test_uid_invalide(client):
    assert client.get("/api/acces/XYZ").status_code == 400


# --- Abonnés
def test_doublon_refuse(client):
    ajouter(client)
    assert ajouter(client, uid="D978EB9D", nom="Autre").status_code == 409


def test_date_invalide_refusee(client):
    assert ajouter(client, date_fin="31/12/2026").status_code == 400


def test_liste_et_suppression(client):
    a = ajouter(client).get_json()
    liste = client.get("/api/abonnes").get_json()
    assert {x["uid"] for x in liste} == {"A1:B2:C3:D4", "D9:78:EB:9D"}
    client.post("/api/evenements", json={"type": "entree", "source": "badge", "identifiant": "D978EB9D"})
    assert client.delete(f"/api/abonnes/{a['id']}").status_code == 204
    assert client.base.execute("SELECT COUNT(*) FROM acces_abonnes").fetchone()[0] == 0
    assert client.delete(f"/api/abonnes/{a['id']}").status_code == 404


# --- Journal dans les tables communes
def test_entree_ecrite_dans_acces_abonnes(client):
    ajouter(client)
    r = client.post("/api/evenements", json={"type": "entree", "source": "badge",
                                             "identifiant": "D9:78:EB:9D", "raison": ""})
    assert r.status_code == 201
    ligne = client.base.execute("SELECT sens FROM acces_abonnes").fetchone()
    assert ligne[0] == "ENTREE"


def test_refus_ecrit_dans_evenements(client):
    ajouter(client, date_fin=HIER)
    client.post("/api/evenements", json={"type": "refus", "source": "badge",
                                         "identifiant": "D978EB9D", "raison": "abonnement_expire"})
    type_, message = client.base.execute("SELECT type, message FROM evenements").fetchone()
    assert type_ == "REFUS_ABONNE"
    assert message == "Refus badge D9:78:EB:9D : Abonnement expiré (Noha Preciot Sellin)"


def test_journal_melange_entrees_et_refus(client):
    ajouter(client)
    client.post("/api/evenements", json={"type": "refus", "source": "badge",
                                         "identifiant": "AABBCCDD", "raison": "badge_inconnu"})
    client.post("/api/evenements", json={"type": "entree", "source": "badge",
                                         "identifiant": "D978EB9D"})
    journal = client.get("/api/evenements").get_json()
    assert len(journal) == 2
    refus = next(e for e in journal if e["type"] == "refus")
    entree = next(e for e in journal if e["type"] == "entree")
    assert refus["identifiant"] == "AA:BB:CC:DD" and refus["raison_texte"] == "Badge inconnu"
    assert entree["identifiant"] == "D9:78:EB:9D" and entree["nom"] == "Noha Preciot Sellin"


def test_refus_sans_raison_rejete(client):
    r = client.post("/api/evenements", json={"type": "refus", "source": "badge", "identifiant": "D978EB9D"})
    assert r.status_code == 400


def test_pages_et_sante(client):
    assert client.get("/").status_code == 200
    assert client.get("/abonnes").status_code == 200
    assert client.get("/api/sante").get_json()["abonnes"] == 1
    assert client.get("/page-qui-nexiste-pas").status_code == 404


# --- Véhicules (service de plaques simulé : pas d'appel Internet pendant les tests)
REPONSE_SERVICE = {"data": {"immat": "gh-789-ij", "marque": "PEUGEOT", "modele": "208",
                            "couleur": "GRIS", "energieNGC": "ESSENCE",
                            "date1erCir_us": "2019-03-15"},
                   "message": "", "code_erreur": 200}


@pytest.fixture
def service(client):
    """Configure une clé et un faux service ; compte les appels."""
    appels = []

    def faux_service(plaque):
        appels.append(plaque)
        return REPONSE_SERVICE

    serveur.app.config["PLAQUE_FOURNISSEUR"] = "apiplaque"
    serveur.app.config["PLAQUE_API_TOKEN"] = "cle-de-test"
    serveur.app.config["PLAQUE_API_APPEL"] = faux_service
    yield appels
    serveur.app.config["PLAQUE_FOURNISSEUR"] = "zyla"
    serveur.app.config["PLAQUE_API_TOKEN"] = ""
    serveur.app.config["PLAQUE_API_APPEL"] = None


def test_table_vehicules_creee(client):
    client.get("/api/abonnes")
    tables = [t[0] for t in client.base.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    assert "vehicules" in tables


def test_plaque_normalisee(client):
    assert serveur.normaliser_plaque("gh 789 ij") == "GH-789-IJ"
    assert serveur.normaliser_plaque("GH789IJ") == "GH-789-IJ"
    assert serveur.normaliser_plaque("") is None


def test_sans_cle_le_vehicule_reste_inconnu(client):
    r = client.get("/api/vehicules/GH-789-IJ")
    assert r.status_code == 404
    assert r.get_json()["service_configure"] is False


def test_service_appele_une_seule_fois(client, service):
    r1 = client.get("/api/vehicules/gh789ij").get_json()
    r2 = client.get("/api/vehicules/GH-789-IJ").get_json()
    assert r1["marque"] == "PEUGEOT" and r1["modele"] == "208" and r1["source"] == "api"
    assert r1["mise_en_circulation"] == "2019-03-15" and r1["annee"] == "2019" and r2 == r1
    assert service == ["GH-789-IJ"]                       # le 2e appel vient de la base
    client.get("/api/vehicules/GH-789-IJ?rafraichir=1")
    assert len(service) == 2


def test_cle_expiree(client):
    serveur.app.config["PLAQUE_FOURNISSEUR"] = "apiplaque"
    serveur.app.config["PLAQUE_API_TOKEN"] = "vieille-cle"
    serveur.app.config["PLAQUE_API_APPEL"] = lambda p: {
        "data": [], "message": "Abonnement expiré", "code_erreur": 401}
    try:
        r = client.get("/api/vehicules/AA-123-ZE")
        assert r.status_code == 404 and "Abonnement expiré" in r.get_json()["erreur"]
        # l'ajout d'un abonné marche quand même
        assert ajouter(client).status_code == 201
    finally:
        serveur.app.config["PLAQUE_FOURNISSEUR"] = "zyla"
        serveur.app.config["PLAQUE_API_TOKEN"] = ""
        serveur.app.config["PLAQUE_API_APPEL"] = None


def test_saisie_manuelle(client):
    r = client.put("/api/vehicules/GH-789-IJ", json={"marque": "Renault", "modele": "Clio",
                                                     "couleur": "Bleu"})
    assert r.status_code == 200 and r.get_json()["source"] == "manuel"
    assert client.put("/api/vehicules/GH-789-IJ", json={}).status_code == 400


def test_abonne_relie_a_son_vehicule(client, service):
    a = ajouter(client).get_json()                       # plaque GH-789-IJ
    assert a["immatriculation"] == "GH-789-IJ"
    assert a["vehicule"]["marque"] == "PEUGEOT"
    liste = client.get("/api/abonnes").get_json()
    noha = next(x for x in liste if x["nom"] == "Preciot Sellin")
    assert noha["vehicule"]["modele"] == "208"
    client.post("/api/evenements", json={"type": "entree", "source": "badge",
                                         "identifiant": "D978EB9D"})
    entree = client.get("/api/evenements").get_json()[0]
    assert entree["vehicule"] == "PEUGEOT 208 GRIS (GH-789-IJ)"


def test_fournisseur_zyla(client):
    """Format de réponse de la « France License Plate API » de Zylalabs."""
    recu = []

    def faux_zyla(plaque):
        recu.append(plaque)
        return {"data": {"AWN_marque": "RENAULT", "AWN_modele": "CLIO IV",
                         "AWN_couleur": "BLEU", "AWN_energie": "DIESEL",
                         "AWN_date_mise_en_circulation": "14-09-2017"}}

    serveur.app.config.update(PLAQUE_FOURNISSEUR="zyla", PLAQUE_API_TOKEN="cle",
                              PLAQUE_API_APPEL=faux_zyla)
    try:
        v = client.get("/api/vehicules/fh 034 dd").get_json()
        assert (v["marque"], v["modele"], v["annee"]) == ("RENAULT", "CLIO IV", "2017")
        assert v["mise_en_circulation"] == "2017-09-14" and v["couleur"] == "BLEU"
        # quota épuisé / clé refusée : message clair
        serveur.app.config["PLAQUE_API_APPEL"] = lambda p: {"message": "You have exceeded your quota"}
        r = client.get("/api/vehicules/AA-111-BB")
        assert r.status_code == 404 and "quota" in r.get_json()["erreur"]
    finally:
        serveur.app.config.update(PLAQUE_API_TOKEN="", PLAQUE_API_APPEL=None)
