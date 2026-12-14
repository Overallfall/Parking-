# -*- coding: utf-8 -*-
"""
===== Mini-projet Parking intelligent - Mission 2 : barriere de sortie =====
Serveur a lancer sur le PC.

Role :
  1. Garder une base de donnees (SQLite) des abonnes : badge + plaque + date de fin.
  2. Quand l'ESP8266 lit un badge a la sortie, il demande au serveur : "j'ouvre ?"
  3. Le serveur prend une image sur la camera IP (Heden ou RTSP),
     lit la plaque d'immatriculation, puis verifie :
        - le badge existe et l'abonnement est valide
        - la plaque lue = la plaque enregistree pour ce badge
        - (option) la plaque a bien ete enregistree a l'entree
  4. Il repond "OUVRIR" ou "REFUSER" a l'ESP8266 -> DOUBLE SECURITE.

Lancer :  python serveur_parking.py
Tableau de bord : http://localhost:5000
"""

import os
import re
import sqlite3
import time
from datetime import date, datetime

from flask import Flask, request, render_template_string, redirect

# =====================================================================
# REGLAGES A ADAPTER
# =====================================================================

# ----- Camera -----
# "heden"  = camera Heden CAMHEDP4IPWN (photo par http://IP/snapshot.cgi)
# "rtsp"   = camera avec flux RTSP (ex : TRENDnet TV-IP325PI)
# "webcam" = webcam du PC portable ou webcam USB (plan B, sans reseau)
CAMERA_TYPE = "heden"
WEBCAM_NUMERO = 0   # 0 = webcam integree, 1 = webcam USB (si la 0 n'est pas la bonne)

# Adresse IP de la camera : trouve-la avec la commande "arp -a" (voir LISEZMOI)
CAMERA_IP = "192.168.137.30"
CAMERA_PORT = 81               # port web de la camera (souvent 80, parfois 81 ou 8080)
CAMERA_UTILISATEUR = "admin"   # ecrit sous la camera
CAMERA_MOT_DE_PASSE = "0000"   # ecrit sous la camera

# Uniquement pour CAMERA_TYPE = "rtsp" :
CAMERA_CHEMIN_RTSP = "/Streaming/Channels/1"

# True  = utilise la vraie camera
# False = mode simulation : la plaque "vue" est celle tapee dans le tableau de bord
# Surcharge possible par variable d'environnement : UTILISER_CAMERA=0 (Raspberry sans camera)
UTILISER_CAMERA = os.environ.get("UTILISER_CAMERA", "1").strip().lower() not in (
    "0", "false", "non", "off", "")

# True = la plaque doit avoir ete enregistree a l'entree pour pouvoir sortir
VERIFIER_ENTREE = True

# Nombre d'images analysees par demande (plus = plus fiable, mais plus lent)
NB_IMAGES = 1

PORT = int(os.environ.get("PORT", "5000"))
FICHIER_BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "parking.db")
DOSSIER_CAPTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captures")

# =====================================================================
# BASE DE DONNEES
# =====================================================================

ABONNES_EXEMPLE = [
    # (badge UID,      plaque,      nom,                       fin d'abonnement)
    ("B6 3C A3 B4", "AB-123-CD", "Abonne test (ton badge)",  "2027-06-30"),
    ("11 22 33 44", "EF-456-GH", "Marie Dupont",             "2027-03-31"),
    ("55 66 77 88", "IJ-789-KL", "Lucas Martin",             "2026-10-31"),  # expire
    ("99 AA BB CC", "MN-012-PQ", "Sarah Bernard",            "2027-12-31"),
    ("DE AD BE EF", "GH-345-JK", "Karim Benali",             "2027-01-15"),
]


def connexion():
    con = sqlite3.connect(FICHIER_BASE)
    con.row_factory = sqlite3.Row
    return con


def creer_base():
    """Cree les tables et ajoute les abonnes d'exemple si la base est vide."""
    con = connexion()
    con.executescript("""
        CREATE TABLE IF NOT EXISTS abonnes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            badge_uid TEXT UNIQUE NOT NULL,
            plaque TEXT NOT NULL,
            nom TEXT NOT NULL,
            fin_abonnement TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS vehicules_presents (
            plaque TEXT PRIMARY KEY,
            heure_entree TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS passages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            heure TEXT NOT NULL,
            sens TEXT NOT NULL,
            badge_uid TEXT,
            plaque_lue TEXT,
            decision TEXT NOT NULL,
            raison TEXT
        );
        CREATE TABLE IF NOT EXISTS reglages (
            cle TEXT PRIMARY KEY,
            valeur TEXT
        );
    """)
    if con.execute("SELECT COUNT(*) FROM abonnes").fetchone()[0] == 0:
        for uid, plaque, nom, fin in ABONNES_EXEMPLE:
            con.execute(
                "INSERT INTO abonnes (badge_uid, plaque, nom, fin_abonnement) VALUES (?,?,?,?)",
                (uid, normaliser(plaque), nom, fin),
            )
        # Pour la demo : ces vehicules sont deja "entres" dans le parking
        maintenant = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for plaque in ("AB-123-CD", "EF-456-GH", "IJ-789-KL"):
            con.execute(
                "INSERT OR IGNORE INTO vehicules_presents (plaque, heure_entree) VALUES (?,?)",
                (normaliser(plaque), maintenant),
            )
    con.commit()
    con.close()


def lire_reglage(cle, defaut=""):
    con = connexion()
    ligne = con.execute("SELECT valeur FROM reglages WHERE cle=?", (cle,)).fetchone()
    con.close()
    return ligne["valeur"] if ligne else defaut


def ecrire_reglage(cle, valeur):
    con = connexion()
    con.execute("INSERT OR REPLACE INTO reglages (cle, valeur) VALUES (?,?)", (cle, valeur))
    con.commit()
    con.close()


def enregistrer_passage(sens, badge, plaque, decision, raison):
    con = connexion()
    con.execute(
        "INSERT INTO passages (heure, sens, badge_uid, plaque_lue, decision, raison) VALUES (?,?,?,?,?,?)",
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), sens, badge, plaque, decision, raison),
    )
    con.commit()
    con.close()


# =====================================================================
# PLAQUES : mise en forme et correction des erreurs de lecture
# =====================================================================

def normaliser(plaque):
    """'ab-123 cd' -> 'AB123CD' (on garde seulement lettres et chiffres)."""
    return re.sub(r"[^A-Z0-9]", "", (plaque or "").upper())


def afficher(plaque):
    """'AB123CD' -> 'AB-123-CD' (format francais SIV)."""
    p = normaliser(plaque)
    if len(p) == 7:
        return f"{p[0:2]}-{p[2:5]}-{p[5:7]}"
    return p


# Erreurs classiques de l'OCR : un 0 lu a la place d'un O, etc.
VERS_LETTRE = {"0": "O", "1": "I", "2": "Z", "5": "S", "6": "G", "8": "B"}
VERS_CHIFFRE = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "G": "6", "B": "8"}


def corriger_format_fr(plaque):
    """
    Une plaque francaise (SIV) = 2 lettres, 3 chiffres, 2 lettres (AB-123-CD).
    Si l'OCR a lu 7 caracteres, on corrige selon la position :
    positions 1,2,6,7 -> lettre ; positions 3,4,5 -> chiffre.
    """
    p = normaliser(plaque)
    if len(p) != 7:
        return p
    resultat = ""
    for i, c in enumerate(p):
        if i in (2, 3, 4):
            resultat += VERS_CHIFFRE.get(c, c)
        else:
            resultat += VERS_LETTRE.get(c, c)
    return resultat


# =====================================================================
# CAMERA + LECTURE DE PLAQUE
# =====================================================================

_alpr = None


def charger_alpr():
    """Charge le modele de lecture de plaques (une seule fois, c'est long)."""
    global _alpr
    if _alpr is not None:
        return _alpr
    from fast_alpr import ALPR
    detecteur = "yolo-v9-t-384-license-plate-end2end"
    # Les noms des modeles OCR changent selon la version de fast-alpr :
    # on essaie plusieurs noms jusqu'a ce qu'un marche.
    for modele_ocr in ("cct-s-v2-global-model", "cct-s-v1-global-model",
                       "global-plates-mobile-vit-v2-model",
                       "european-plates-mobile-vit-v2-model"):
        try:
            _alpr = ALPR(detector_model=detecteur, ocr_model=modele_ocr)
            print(f"[ALPR] modele charge : {modele_ocr}")
            return _alpr
        except Exception as e:
            print(f"[ALPR] modele {modele_ocr} indisponible ({e})")
    raise RuntimeError("Aucun modele de lecture de plaque n'a pu etre charge")


def url_rtsp():
    return (f"rtsp://{CAMERA_UTILISATEUR}:{CAMERA_MOT_DE_PASSE}"
            f"@{CAMERA_IP}:554{CAMERA_CHEMIN_RTSP}")


def url_snapshot():
    return (f"http://{CAMERA_IP}:{CAMERA_PORT}/snapshot.cgi"
            f"?user={CAMERA_UTILISATEUR}&pwd={CAMERA_MOT_DE_PASSE}")


def capturer_images(nb):
    """Prend nb images sur la camera. Renvoie une liste d'images (tableaux numpy)."""
    if CAMERA_TYPE == "heden":
        return capturer_images_heden(nb)
    if CAMERA_TYPE == "webcam":
        return capturer_images_webcam(nb)
    return capturer_images_rtsp(nb)


def capturer_images_webcam(nb):
    """Webcam du PC : on l'ouvre, on prend nb images, on la referme."""
    import cv2
    cap = cv2.VideoCapture(WEBCAM_NUMERO, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(WEBCAM_NUMERO)
    if not cap.isOpened():
        raise RuntimeError(f"Impossible d'ouvrir la webcam numero {WEBCAM_NUMERO}")
    images = []
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        for _ in range(10):      # on laisse la webcam regler sa luminosite
            cap.read()
        for _ in range(nb):
            ok, image = cap.read()
            if ok:
                images.append(image)
            time.sleep(0.15)
    finally:
        cap.release()
    if not images:
        raise RuntimeError("La webcam n'a renvoye aucune image")
    return images


def capturer_images_heden(nb):
    """Camera Heden : on demande nb photos JPEG a l'adresse snapshot.cgi."""
    import urllib.request
    import numpy as np
    import cv2
    images = []
    for _ in range(nb):
        with urllib.request.urlopen(url_snapshot(), timeout=5) as reponse:
            donnees = reponse.read()
        image = cv2.imdecode(np.frombuffer(donnees, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is not None:
            images.append(image)
        time.sleep(0.2)
    if not images:
        raise RuntimeError("La camera n'a renvoye aucune image (verifie IP, port et mot de passe)")
    return images


def capturer_images_rtsp(nb):
    """Camera RTSP : on lit quelques images du flux video."""
    import cv2
    cap = cv2.VideoCapture(url_rtsp())
    if not cap.isOpened():
        raise RuntimeError("Impossible d'ouvrir le flux RTSP de la camera")
    images = []
    try:
        # On jette quelques images pour avoir une image recente (le flux a du retard)
        for _ in range(5):
            cap.grab()
        for _ in range(nb):
            ok, image = cap.read()
            if ok:
                images.append(image)
            time.sleep(0.15)
    finally:
        cap.release()
    if not images:
        raise RuntimeError("La camera n'a renvoye aucune image")
    return images


def lire_plaque():
    """
    Renvoie (plaque_lue, message).
    plaque_lue = '' si aucune plaque n'a ete reconnue.
    """
    if not UTILISER_CAMERA:
        plaque = normaliser(lire_reglage("plaque_simulee", ""))
        return plaque, "mode simulation"

    import cv2
    alpr = charger_alpr()
    images = capturer_images(NB_IMAGES)
    os.makedirs(DOSSIER_CAPTURES, exist_ok=True)

    meilleure, meilleure_confiance = "", 0.0
    for image in images:
        for resultat in alpr.predict(image):
            if resultat.ocr is None:
                continue
            texte = corriger_format_fr(resultat.ocr.text)
            conf = resultat.ocr.confidence
            if isinstance(conf, (list, tuple)):
                conf = sum(conf) / len(conf) if conf else 0.0
            if texte and float(conf) > meilleure_confiance:
                meilleure, meilleure_confiance = texte, float(conf)

    # On garde la derniere image pour pouvoir verifier ce que la camera a vu
    nom_image = datetime.now().strftime("%Y%m%d_%H%M%S") + ".jpg"
    cv2.imwrite(os.path.join(DOSSIER_CAPTURES, nom_image), images[-1])

    if not meilleure:
        return "", f"aucune plaque reconnue (image : captures/{nom_image})"
    return meilleure, f"confiance {meilleure_confiance:.0%} (image : captures/{nom_image})"


# =====================================================================
# DECISION DE SORTIE (double securite)
# =====================================================================

def decider_sortie(badge_uid):
    """Renvoie (decision, plaque_lue, raison). decision = 'OUVRIR' ou 'REFUSER'."""
    badge_uid = (badge_uid or "").strip().upper()
    con = connexion()
    abonne = con.execute("SELECT * FROM abonnes WHERE badge_uid=?", (badge_uid,)).fetchone()
    con.close()

    # 1) Le badge est-il connu ?
    if abonne is None:
        return "REFUSER", "", "badge inconnu"

    # 2) L'abonnement est-il encore valide ?
    if abonne["fin_abonnement"] < date.today().isoformat():
        return "REFUSER", "", f"abonnement expire le {abonne['fin_abonnement']}"

    # 3) Lecture de la plaque par la camera
    try:
        plaque_lue, info = plaque_sortie()
    except Exception as e:
        return "REFUSER", "", f"erreur camera : {e}"
    if not plaque_lue:
        return "REFUSER", "", info

    # 4) La plaque lue correspond-elle a celle du badge ?
    if plaque_lue != abonne["plaque"]:
        return ("REFUSER", plaque_lue,
                f"plaque lue {afficher(plaque_lue)} differente de {afficher(abonne['plaque'])} ({info})")

    # 5) (option) Le vehicule est-il bien entre par l'entree ?
    con = connexion()
    if VERIFIER_ENTREE:
        present = con.execute("SELECT 1 FROM vehicules_presents WHERE plaque=?", (plaque_lue,)).fetchone()
        if present is None:
            con.close()
            return "REFUSER", plaque_lue, "vehicule non enregistre a l'entree"
    # Le vehicule sort : on le retire des vehicules presents
    con.execute("DELETE FROM vehicules_presents WHERE plaque=?", (plaque_lue,))
    con.commit()
    con.close()
    return "OUVRIR", plaque_lue, f"{abonne['nom']} ({info})"


# =====================================================================
# SERVEUR WEB
# =====================================================================

app = Flask(__name__)


@app.route("/api/sortie")
def api_sortie():
    """
    Appele par l'ESP8266 : /api/sortie?badge=B6%203C%20A3%20B4
    Reponse en texte simple : OUVRIR;AB-123-CD;raison   ou   REFUSER;...;raison
    """
    badge = request.args.get("badge", "")
    decision, plaque, raison = decider_sortie(badge)
    enregistrer_passage("sortie", badge, afficher(plaque), decision, raison)
    print(f"[SORTIE] badge={badge} plaque={afficher(plaque)} -> {decision} ({raison})")
    return f"{decision};{afficher(plaque)};{raison}", 200, {"Content-Type": "text/plain; charset=utf-8"}


@app.route("/api/entree")
def api_entree():
    """
    Pour la barriere d'entree (mission 1) ou pour les tests :
    /api/entree?plaque=AB-123-CD  -> enregistre le vehicule comme present.
    """
    plaque = normaliser(request.args.get("plaque", ""))
    if not plaque:
        return "ERREUR;plaque manquante", 400
    con = connexion()
    con.execute("INSERT OR REPLACE INTO vehicules_presents (plaque, heure_entree) VALUES (?,?)",
                (plaque, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    con.commit()
    con.close()
    enregistrer_passage("entree", "", afficher(plaque), "ENREGISTRE", "entree du vehicule")
    return f"OK;{afficher(plaque)}"


@app.route("/api/test_camera")
def api_test_camera():
    """Lit une plaque tout de suite, sans badge : pratique pour regler la camera."""
    try:
        plaque, info = lire_plaque()
        return f"Plaque lue : {afficher(plaque) or 'aucune'} - {info}"
    except Exception as e:
        return f"Erreur : {e}", 500


PAGE = """
<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="30">
<title>Parking intelligent - Sortie</title>
<style>
 body{font-family:system-ui,sans-serif;margin:16px;color:#222;background:#f6f6f4}
 h1{font-size:20px} h2{font-size:16px;margin-top:24px}
 table{border-collapse:collapse;width:100%;background:#fff;font-size:14px}
 th,td{border:1px solid #ddd;padding:6px;text-align:left}
 th{background:#eee} .ok{color:#1a7f37;font-weight:600} .ko{color:#b42318;font-weight:600}
 form{background:#fff;padding:10px;border:1px solid #ddd;margin:8px 0}
 input{padding:4px;margin:2px} .info{font-size:13px;color:#555}
</style></head><body>
<h1>Parking intelligent - barriere de sortie</h1>
<p class="info">Camera : {{ 'reelle (' + cam + ')' if camera else 'SIMULATION' }}
 | Verification de l'entree : {{ 'oui' if entree else 'non' }}
 | Page actualisee toutes les 30 s</p>

{% if not camera %}
<form method="post" action="/simuler">
 <b>Plaque "vue" par la camera (simulation) :</b>
 <input name="plaque" value="{{ simulee }}" placeholder="AB-123-CD">
 <button>Valider</button>
</form>
{% endif %}

<h2>Derniers passages</h2>
<table><tr><th>Heure</th><th>Sens</th><th>Badge</th><th>Plaque lue</th><th>Decision</th><th>Raison</th></tr>
{% for p in passages %}
<tr><td>{{p.heure}}</td><td>{{p.sens}}</td><td>{{p.badge_uid}}</td><td>{{p.plaque_lue}}</td>
<td class="{{ 'ok' if p.decision in ('OUVRIR','ENREGISTRE') else 'ko' }}">{{p.decision}}</td><td>{{p.raison}}</td></tr>
{% endfor %}</table>

<h2>Vehicules presents dans le parking</h2>
<table><tr><th>Plaque</th><th>Entre a</th></tr>
{% for v in presents %}<tr><td>{{ fmt(v.plaque) }}</td><td>{{v.heure_entree}}</td></tr>{% endfor %}
</table>
<form method="post" action="/entree"><b>Enregistrer une entree :</b>
 <input name="plaque" placeholder="AB-123-CD"><button>Entree</button></form>

<h2>Abonnes</h2>
<table><tr><th>Nom</th><th>Badge</th><th>Plaque</th><th>Fin d'abonnement</th><th>Etat</th></tr>
{% for a in abonnes %}
<tr><td>{{a.nom}}</td><td>{{a.badge_uid}}</td><td>{{ fmt(a.plaque) }}</td><td>{{a.fin_abonnement}}</td>
<td class="{{ 'ok' if a.fin_abonnement >= today else 'ko' }}">{{ 'valide' if a.fin_abonnement >= today else 'expire' }}</td></tr>
{% endfor %}</table>
<form method="post" action="/abonne"><b>Ajouter un abonne :</b>
 <input name="nom" placeholder="Nom" required>
 <input name="badge" placeholder="B6 3C A3 B4" required>
 <input name="plaque" placeholder="AB-123-CD" required>
 <input name="fin" type="date" required>
 <button>Ajouter</button></form>
</body></html>
"""


@app.route("/ancien")
def tableau_de_bord():
    con = connexion()
    passages = con.execute("SELECT * FROM passages ORDER BY id DESC LIMIT 20").fetchall()
    presents = con.execute("SELECT * FROM vehicules_presents ORDER BY heure_entree DESC").fetchall()
    abonnes = con.execute("SELECT * FROM abonnes ORDER BY nom").fetchall()
    con.close()
    return render_template_string(
        PAGE, passages=passages, presents=presents, abonnes=abonnes, fmt=afficher,
        camera=UTILISER_CAMERA, cam=CAMERA_IP, entree=VERIFIER_ENTREE,
        simulee=afficher(lire_reglage("plaque_simulee", "")), today=date.today().isoformat(),
    )


@app.route("/simuler", methods=["POST"])
def simuler():
    ecrire_reglage("plaque_simulee", normaliser(request.form.get("plaque", "")))
    return redirect("/")


@app.route("/entree", methods=["POST"])
def entree_formulaire():
    plaque = normaliser(request.form.get("plaque", ""))
    if plaque:
        con = connexion()
        con.execute("INSERT OR REPLACE INTO vehicules_presents (plaque, heure_entree) VALUES (?,?)",
                    (plaque, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        con.commit()
        con.close()
        enregistrer_passage("entree", "", afficher(plaque), "ENREGISTRE", "saisie manuelle")
    return redirect("/")


@app.route("/abonne", methods=["POST"])
def ajouter_abonne():
    con = connexion()
    con.execute(
        "INSERT OR REPLACE INTO abonnes (badge_uid, plaque, nom, fin_abonnement) VALUES (?,?,?,?)",
        (request.form["badge"].strip().upper(), normaliser(request.form["plaque"]),
         request.form["nom"].strip(), request.form["fin"]),
    )
    con.commit()
    con.close()
    return redirect("/")


# ===== TEST EN DIRECT : http://localhost:5000/live =====

@app.route("/captures/<nom>")
def voir_capture(nom):
    from flask import send_from_directory
    return send_from_directory(DOSSIER_CAPTURES, nom)


@app.route("/api/lecture")
def api_lecture():
    """Prend une photo, lit la plaque et renvoie le resultat (utilise par /live)."""
    heure = datetime.now().strftime("%H:%M:%S")
    try:
        plaque, info = lire_plaque()
        trouve = re.search(r"captures/(\S+?\.jpg)", info)
        return {"ok": True, "heure": heure, "plaque": afficher(plaque), "info": info,
                "image": trouve.group(1) if trouve else ""}
    except Exception as e:
        return {"ok": False, "heure": heure, "plaque": "", "info": f"Erreur : {e}", "image": ""}


PAGE_LIVE = """
<!doctype html><html lang="fr"><head><meta charset="utf-8">
<title>Test camera en direct</title>
<style>
 body{font-family:system-ui,sans-serif;margin:16px;background:#f6f6f4;color:#222}
 h1{font-size:20px} img{max-width:640px;width:100%;border:1px solid #ccc;background:#ddd}
 #plaque{font-size:40px;font-weight:600;margin:8px 0;letter-spacing:2px}
 .ok{color:#1a7f37} .ko{color:#b42318}
 #journal{font-family:monospace;font-size:14px;background:#111;color:#ddd;padding:8px;height:260px;overflow-y:auto}
 button{font-size:16px;padding:6px 14px;margin:6px 0}
</style></head><body>
<h1>Test camera en direct (lecture de plaque)</h1>
<button id="bouton" onclick="basculer()">Pause</button>
<div id="plaque" class="ko">...</div>
<img id="image" alt="photo de la camera">
<p>Journal (comme le moniteur serie) :</p>
<div id="journal"></div>
<script>
let actif = true;
function basculer(){ actif = !actif; document.getElementById('bouton').textContent = actif ? 'Pause' : 'Reprendre'; if(actif) boucle(); }
async function boucle(){
  while(actif){
    try{
      const r = await fetch('/api/lecture'); const d = await r.json();
      const p = document.getElementById('plaque');
      p.textContent = d.plaque ? d.plaque : 'aucune plaque';
      p.className = d.plaque ? 'ok' : 'ko';
      if(d.image) document.getElementById('image').src = '/captures/' + d.image + '?t=' + Date.now();
      const j = document.getElementById('journal');
      const ligne = document.createElement('div');
      ligne.textContent = d.heure + ' -> ' + (d.plaque ? 'Plaque lue : ' + d.plaque : 'aucune plaque') + '  (' + d.info + ')';
      j.prepend(ligne);
    }catch(e){ console.log(e); }
    await new Promise(res => setTimeout(res, 500));
  }
}
boucle();
</script></body></html>
"""


@app.route("/live")
def live():
    return PAGE_LIVE


# ===== CAMERA PIVOTANTE ENTREE / SORTIE + ANALYSE EN DIRECT : http://localhost:5000/analyse =====
import threading

# ----- Reglages de la ronde de la camera -----
CAMERA_PIVOTANTE = False      # camera fixe : elle filme seulement l'entree
PRESET_ENTREE = 1             # position memorisee n 1 = vue sur la barriere d'entree
PRESET_SORTIE = 2             # position memorisee n 2 = vue sur la barriere de sortie
TEMPS_PIVOT = 4               # secondes pour que la camera finisse de tourner
TEMPS_PAR_COTE = 6            # secondes passees de chaque cote quand il n'y a aucune voiture
TEMPS_MAX_BLOQUE = 15         # plaque illisible : on abandonne au bout de 15 s
LECTURES_CONFIRMATION = 2     # meme plaque lue 2 fois de suite = plaque validee
VALIDITE_LECTURE_SORTIE = 60  # une plaque vue a la sortie reste valable 60 s pour le badge
ATTENTE_MAX_SORTIE = 15       # quand on badge, le serveur attend la plaque 15 s maximum

MOUVEMENTS = {"haut": 0, "stop_haut": 1, "bas": 2, "stop_bas": 3,
              "gauche": 4, "stop_gauche": 5, "droite": 6, "stop_droite": 7}

ETAT = {"jpeg": None, "plaques": [], "heure": "", "fps": 0.0, "erreur": "",
        "cote": "entree", "mode": "demarrage", "pause": False, "actif": False,
        "demande_sortie": 0.0, "sortie_plaque": "", "sortie_heure": 0.0, "journal": []}
VERROU = threading.Lock()


def commande_camera(numero):
    """Envoie un ordre de mouvement a la camera Heden (decoder_control.cgi)."""
    import urllib.request
    url = (f"http://{CAMERA_IP}:{CAMERA_PORT}/decoder_control.cgi?command={numero}"
           f"&user={CAMERA_UTILISATEUR}&pwd={CAMERA_MOT_DE_PASSE}")
    with urllib.request.urlopen(url, timeout=5) as r:
        r.read()


def aller_preset(n):
    commande_camera(31 + 2 * (n - 1))      # 31 = aller a la position 1, 33 = position 2


def memoriser_preset(n):
    commande_camera(30 + 2 * (n - 1))      # 30 = memoriser la position 1, 32 = position 2


def journal(texte):
    print("[CAMERA] " + texte)
    with VERROU:
        ETAT["journal"].insert(0, datetime.now().strftime("%H:%M:%S") + "  " + texte)
        del ETAT["journal"][30:]


def statut_plaque(plaque, cote):
    """Renvoie (ok, texte). ok = True -> cadre vert, False -> cadre rouge."""
    con = connexion()
    ab = con.execute("SELECT * FROM abonnes WHERE plaque = ?", (plaque,)).fetchone()
    present = con.execute("SELECT 1 FROM vehicules_presents WHERE plaque = ?", (plaque,)).fetchone()
    con.close()
    if ab is None:
        return False, "inconnue"
    if ab["fin_abonnement"] < date.today().isoformat():
        return False, ab["nom"] + " - abonnement expire"
    if cote == "sortie":
        if VERIFIER_ENTREE and present is None:
            return False, ab["nom"] + " - pas entree"
        return True, ab["nom"] + " - sortie autorisee"
    if present is not None:
        return True, ab["nom"] + " - deja dans le parking"
    return True, ab["nom"] + " - entree autorisee"


def dessiner(image, x1, y1, x2, y2, couleur, etiquette):
    """Cadre autour de la plaque + etiquette au-dessus."""
    import cv2
    cv2.rectangle(image, (x1, y1), (x2, y2), couleur, 3)
    police = cv2.FONT_HERSHEY_SIMPLEX
    (lw, lh), _ = cv2.getTextSize(etiquette, police, 0.6, 2)
    yt = max(y1 - 8, lh + 10)
    cv2.rectangle(image, (x1, yt - lh - 8), (x1 + lw + 10, yt + 4), couleur, -1)
    cv2.putText(image, etiquette, (x1 + 5, yt - 2), police, 0.6, (255, 255, 255), 2)


def analyser(image, alpr, cote):
    """Cherche les plaques, dessine les cadres vert/rouge et renvoie la liste."""
    plaques = []
    for r in alpr.predict(image):
        b = r.detection.bounding_box
        texte = corriger_format_fr(r.ocr.text) if r.ocr else ""
        conf = r.ocr.confidence if r.ocr else 0.0
        if isinstance(conf, (list, tuple)):
            conf = sum(conf) / len(conf) if conf else 0.0
        ok, info = statut_plaque(texte, cote) if texte else (False, "illisible")
        couleur = (60, 180, 40) if ok else (40, 40, 220)      # BGR : vert ou rouge
        dessiner(image, int(b.x1), int(b.y1), int(b.x2), int(b.y2), couleur,
                 (afficher(texte) or "?") + "  " + info)
        plaques.append({"brute": texte, "plaque": afficher(texte), "info": info, "ok": ok,
                        "confiance": round(float(conf) * 100)})
    return plaques


def valider(plaque, cote):
    if not CAMERA_PIVOTANTE:
        return   # camera fixe : c'est la barriere qui declenche l'enregistrement
    """Plaque confirmee : on l'enregistre a l'entree, ou on la garde pour le badge a la sortie."""
    ok, info = statut_plaque(plaque, cote)
    if cote == "entree":
        con = connexion()
        deja = con.execute("SELECT 1 FROM vehicules_presents WHERE plaque=?", (plaque,)).fetchone()
        if deja is None:
            con.execute("INSERT INTO vehicules_presents (plaque, heure_entree) VALUES (?,?)",
                        (plaque, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            con.commit()
        con.close()
        if deja is None:
            enregistrer_passage("entree", "", afficher(plaque), "ENREGISTRE", "lue par la camera - " + info)
            journal(f"ENTREE : {afficher(plaque)} enregistree ({info})")
        else:
            journal(f"ENTREE : {afficher(plaque)} deja enregistree")
    else:
        with VERROU:
            nouvelle = ETAT["sortie_plaque"] != plaque
            ETAT["sortie_plaque"], ETAT["sortie_heure"] = plaque, time.time()
        if nouvelle:
            journal(f"SORTIE : {afficher(plaque)} lue, en attente du badge ({info})")


def badge_en_attente():
    return time.time() - ETAT["demande_sortie"] < ATTENTE_MAX_SORTIE


def changer_cote(cote):
    ETAT["cote"] = cote
    if CAMERA_PIVOTANTE and CAMERA_TYPE == "heden":
        ETAT["mode"] = "pivot"
        try:
            aller_preset(PRESET_ENTREE if cote == "entree" else PRESET_SORTIE)
        except Exception as e:
            journal(f"rotation impossible : {e}")
        time.sleep(TEMPS_PIVOT)
    ETAT["mode"] = "surveillance"


def boucle_camera():
    """
    Ronde : la camera regarde l'entree, puis la sortie, puis l'entree...
    Des qu'une plaque apparait, elle reste bloquee dessus jusqu'a la lire 2 fois pareil,
    l'enregistre, puis repart de l'autre cote.
    """
    import cv2
    alpr = charger_alpr()
    changer_cote("entree")
    debut_cote, debut_blocage = time.time(), 0.0
    candidat, compteur = "", 0
    while True:
        autre = "sortie" if ETAT["cote"] == "entree" else "entree"

        # Un badge vient d'etre passe a la sortie : on tourne tout de suite vers la sortie
        if CAMERA_PIVOTANTE and not ETAT["pause"] and ETAT["cote"] != "sortie" and badge_en_attente():
            journal("badge passe a la sortie -> la camera tourne vers la sortie")
            changer_cote("sortie")
            debut_cote, candidat, compteur = time.time(), "", 0
            continue

        t0 = time.time()
        try:
            image = capturer_images(1)[0]
            plaques = analyser(image, alpr, ETAT["cote"])
        except Exception as e:
            ETAT["erreur"] = str(e)
            time.sleep(1)
            continue

        # Image envoyee au navigateur
        fps = 1.0 / max(time.time() - t0, 0.001)
        mode = "PAUSE" if ETAT["pause"] else ETAT["mode"].upper()
        cv2.putText(image, f"{ETAT['cote'].upper()} - {mode}  {datetime.now():%H:%M:%S}",
                    (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        _, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])
        with VERROU:
            ETAT.update(jpeg=jpeg.tobytes(), plaques=plaques, fps=round(fps, 1),
                        heure=datetime.now().strftime("%H:%M:%S"), erreur="")

        if ETAT["pause"]:
            continue

        if plaques:
            # Une voiture est la : la camera reste bloquee dessus
            if ETAT["mode"] != "bloquee":
                ETAT["mode"], debut_blocage = "bloquee", time.time()
                journal("vehicule detecte " + ("a l'entree" if ETAT["cote"] == "entree" else "a la sortie")
                        + " : la camera reste dessus")
            lisibles = [p for p in plaques if p["brute"]]
            if lisibles:
                meilleure = max(lisibles, key=lambda p: p["confiance"])["brute"]
                compteur = compteur + 1 if meilleure == candidat else 1
                candidat = meilleure
                if compteur >= LECTURES_CONFIRMATION:
                    valider(candidat, ETAT["cote"])
                    candidat, compteur = "", 0
                    if CAMERA_PIVOTANTE and not (ETAT["cote"] == "sortie" and badge_en_attente()):
                        changer_cote(autre)
                        debut_cote = time.time()
                    continue
            if time.time() - debut_blocage > TEMPS_MAX_BLOQUE:
                journal("plaque illisible depuis 15 s : la camera passe de l'autre cote")
                candidat, compteur = "", 0
                if CAMERA_PIVOTANTE:
                    changer_cote(autre)
                debut_cote = time.time()
        else:
            if ETAT["mode"] == "bloquee":
                ETAT["mode"] = "surveillance"
            candidat, compteur = "", 0
            # Rien a voir : on passe de l'autre cote (sauf si un badge attend a la sortie)
            if (CAMERA_PIVOTANTE and time.time() - debut_cote > TEMPS_PAR_COTE
                    and not (ETAT["cote"] == "sortie" and badge_en_attente())):
                changer_cote(autre)
                debut_cote = time.time()


def demarrer_camera():
    if not ETAT["actif"]:
        ETAT["actif"] = True
        threading.Thread(target=boucle_camera, daemon=True).start()


def plaque_sortie():
    """Plaque du vehicule a la sortie, donnee par la ronde de la camera."""
    if not (UTILISER_CAMERA and ETAT["actif"]):
        return lire_plaque()
    ETAT["demande_sortie"] = time.time()
    fin = time.time() + ATTENTE_MAX_SORTIE
    while time.time() < fin:
        with VERROU:
            p, h = ETAT["sortie_plaque"], ETAT["sortie_heure"]
            if p and time.time() - h < VALIDITE_LECTURE_SORTIE:
                ETAT["sortie_plaque"], ETAT["demande_sortie"] = "", 0.0
                return p, "lue par la camera a la sortie"
        time.sleep(0.2)
    ETAT["demande_sortie"] = 0.0
    return "", "aucune plaque lue a la sortie"


@app.route("/video")
def video():
    """Flux video MJPEG : le navigateur l'affiche comme une image qui bouge."""
    from flask import Response

    def flux():
        dernier = None
        while True:
            with VERROU:
                jpeg = ETAT["jpeg"]
            if jpeg is not None and jpeg is not dernier:
                dernier = jpeg
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            time.sleep(0.05)
    return Response(flux(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/api/analyse")
def api_analyse():
    with VERROU:
        return {"plaques": ETAT["plaques"], "heure": ETAT["heure"], "fps": ETAT["fps"],
                "erreur": ETAT["erreur"], "cote": ETAT["cote"], "mode": ETAT["mode"],
                "pause": ETAT["pause"], "journal": ETAT["journal"], "actif": ETAT["actif"]}


@app.route("/api/camera")
def api_camera():
    """Boutons de reglage : fleches, memoriser / aller aux positions, pause."""
    action = request.args.get("action", "")
    try:
        if action in MOUVEMENTS:
            ETAT["pause"] = True
            commande_camera(MOUVEMENTS[action])
        elif action in ("memo_entree", "memo_sortie"):
            memoriser_preset(PRESET_ENTREE if action == "memo_entree" else PRESET_SORTIE)
            journal("position " + action[5:].upper() + " memorisee")
        elif action in ("aller_entree", "aller_sortie"):
            ETAT["pause"] = True
            ETAT["cote"] = action[6:]
            aller_preset(PRESET_ENTREE if action == "aller_entree" else PRESET_SORTIE)
        elif action == "pause":
            ETAT["pause"] = True
        elif action == "reprendre":
            ETAT["pause"] = False
            journal("ronde reprise")
        else:
            return {"ok": False, "erreur": "action inconnue"}, 400
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "erreur": str(e)}


PAGE_ANALYSE = """
<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Analyse en direct - Parking</title>
<style>
 body{margin:0;font-family:system-ui,sans-serif;background:#101418;color:#e8e8e8}
 header{padding:12px 18px;background:#1a2027;display:flex;justify-content:space-between;align-items:center}
 h1{font-size:18px;margin:0} h2{font-size:15px;margin:14px 0 8px} a{color:#8ab4f8}
 main{display:flex;flex-wrap:wrap;gap:16px;padding:16px}
 #cadre{flex:2;min-width:300px} #cadre img{width:100%;border-radius:8px;background:#000;display:block}
 aside{flex:1;min-width:270px}
 #bandeau{display:flex;gap:8px;margin-bottom:10px}
 .badge{padding:6px 12px;border-radius:20px;font-weight:600;background:#2a323c}
 .carte{border-radius:8px;padding:12px;margin-bottom:10px;border-left:8px solid}
 .ok{background:#13301c;border-color:#2fb344} .ko{background:#3a1416;border-color:#e5484d}
 .plaque{font-size:28px;font-weight:700;letter-spacing:2px}
 .vide{color:#888} #etat{font-size:13px;color:#aaa}
 #journal{font-family:monospace;font-size:13px;background:#000;padding:8px;border-radius:6px;height:170px;overflow-y:auto}
 .commandes{display:grid;grid-template-columns:repeat(3,48px);gap:6px;margin:6px 0}
 button{background:#2a323c;color:#eee;border:1px solid #3c4652;border-radius:6px;padding:8px;font-size:15px;cursor:pointer}
 button:hover{background:#36404c} .large{width:100%;margin:4px 0}
</style></head><body>
<header><h1>Parking - camera entree / sortie en direct</h1><a href="/">Tableau de bord</a></header>
<main>
 <div id="cadre">
  <div id="bandeau"><span class="badge" id="cote">...</span><span class="badge" id="mode">...</span></div>
  <img src="/video" alt="flux camera">
  <div id="etat"></div>
  <h2>Journal</h2><div id="journal"></div>
 </div>
 <aside>
  <h2>Plaques detectees</h2><div id="liste" class="vide">Demarrage de l'analyse...</div>
  <h2>Reglage de la camera</h2>
  <div class="commandes">
   <span></span><button data-dir="haut">&#9650;</button><span></span>
   <button data-dir="gauche">&#9664;</button><span></span><button data-dir="droite">&#9654;</button>
   <span></span><button data-dir="bas">&#9660;</button><span></span>
  </div>
  <button class="large" onclick="cmd('memo_entree')">Memoriser cette vue = ENTREE</button>
  <button class="large" onclick="cmd('memo_sortie')">Memoriser cette vue = SORTIE</button>
  <button class="large" onclick="cmd('aller_entree')">Aller a l'entree</button>
  <button class="large" onclick="cmd('aller_sortie')">Aller a la sortie</button>
  <button class="large" onclick="cmd('pause')">Pause de la ronde</button>
  <button class="large" onclick="cmd('reprendre')">Reprendre la ronde</button>
 </aside>
</main>
<script>
function cmd(a){ fetch('/api/camera?action='+a); }
document.querySelectorAll('[data-dir]').forEach(b=>{
  const d=b.dataset.dir;
  b.onmousedown = b.ontouchstart = e=>{ e.preventDefault(); cmd(d); };
  b.onmouseup = b.onmouseleave = b.ontouchend = ()=> cmd('stop_'+d);
});
const MODES={surveillance:'Surveillance',bloquee:'Bloquee sur une voiture',pivot:'Rotation...',demarrage:'Demarrage'};
async function maj(){
  try{
    const d = await (await fetch('/api/analyse')).json();
    document.getElementById('cote').textContent = 'Cote : ' + d.cote.toUpperCase();
    document.getElementById('mode').textContent = d.pause ? 'PAUSE (reglage)' : (MODES[d.mode]||d.mode);
    const l = document.getElementById('liste');
    if(d.plaques.length === 0){ l.className='vide'; l.textContent='Aucune plaque dans l\\'image'; }
    else{
      l.className=''; l.innerHTML='';
      for(const p of d.plaques){
        const c=document.createElement('div'); c.className='carte '+(p.ok?'ok':'ko');
        c.innerHTML='<div class="plaque"></div><div></div>';
        c.children[0].textContent = p.plaque || '?';
        c.children[1].textContent = (p.ok?'OK - ':'REFUS - ') + p.info + ' (' + p.confiance + '%)';
        l.appendChild(c);
      }
    }
    document.getElementById('etat').textContent = d.erreur ? 'Erreur : '+d.erreur
      : (d.actif ? 'Derniere analyse : '+d.heure+' - '+d.fps+' img/s' : 'Camera desactivee');
    document.getElementById('journal').textContent = d.journal.join('\\n');
    document.getElementById('journal').style.whiteSpace='pre';
  }catch(e){}
  setTimeout(maj, 500);
}
maj();
</script></body></html>
"""


@app.route("/analyse")
def analyse():
    return PAGE_ANALYSE


# ===== INTERFACE WEB COMPLETE : http://localhost:5000 =====
# Supervision (barriere, feu, detecteur) - Camera - Abonnes - Historique

import logging
logging.getLogger("werkzeug").setLevel(logging.ERROR)   # evite d'afficher chaque requete dans le cmd

BARRIERE = {"pos": 0, "dir": 0, "capteur": 0, "maj": 0.0}


@app.route("/api/barriere")
def api_barriere():
    """Appele par l'ESP : /api/barriere?pos=0..100&dir=-1/0/1&capteur=0/1"""
    try:
        BARRIERE.update(pos=int(request.args.get("pos", 0)), dir=int(request.args.get("dir", 0)),
                        capteur=int(request.args.get("capteur", 0)), maj=time.time())
    except ValueError:
        return "ERREUR", 400
    return "OK"


def etat_barriere():
    b = dict(BARRIERE)
    b["en_ligne"] = time.time() - b.pop("maj") < 6
    if b["dir"] > 0:
        b["texte"] = "Ouverture"
    elif b["dir"] < 0:
        b["texte"] = "Fermeture"
    elif b["pos"] >= 100:
        b["texte"] = "Ouverte"
    elif b["pos"] <= 0:
        b["texte"] = "Fermee"
    else:
        b["texte"] = "Arretee"
    # Feu vert des que la barriere bouge, et jusqu'a ce qu'elle soit COMPLETEMENT fermee
    b["feu"] = "rouge" if (b["pos"] <= 0 and b["dir"] == 0) else "vert"
    return b


def ligne_passage(p):
    return {"heure": p["heure"], "sens": p["sens"], "badge": p["badge_uid"] or "",
            "plaque": p["plaque_lue"] or "", "decision": p["decision"], "raison": p["raison"] or ""}


@app.route("/api/etat")
def api_etat():
    con = connexion()
    aujourdhui = date.today().isoformat()
    stats = {
        "abonnes": con.execute("SELECT COUNT(*) FROM abonnes WHERE fin_abonnement >= ?", (aujourdhui,)).fetchone()[0],
        "presents": con.execute("SELECT COUNT(*) FROM vehicules_presents").fetchone()[0],
        "entrees": con.execute("SELECT COUNT(*) FROM passages WHERE sens='entree' AND heure LIKE ?",
                               (aujourdhui + "%",)).fetchone()[0],
        "sorties": con.execute("SELECT COUNT(*) FROM passages WHERE sens='sortie' AND decision='OUVRIR' "
                               "AND heure LIKE ?", (aujourdhui + "%",)).fetchone()[0],
        "refus": con.execute("SELECT COUNT(*) FROM passages WHERE decision='REFUSER' AND heure LIKE ?",
                             (aujourdhui + "%",)).fetchone()[0],
    }
    derniers = [ligne_passage(p) for p in
                con.execute("SELECT * FROM passages ORDER BY id DESC LIMIT 8").fetchall()]
    presents = [{"plaque": afficher(v["plaque"]), "heure": v["heure_entree"]} for v in
                con.execute("SELECT * FROM vehicules_presents ORDER BY heure_entree DESC").fetchall()]
    con.close()
    with VERROU:
        camera = {k: ETAT[k] for k in ("cote", "mode", "pause", "fps", "erreur", "actif", "heure", "journal")}
        camera["plaques"] = [{k: v for k, v in p.items() if k != "brute"} for p in ETAT["plaques"]]
    return {"barriere": etat_barriere(), "camera": camera, "stats": stats,
            "derniers": derniers, "presents": presents, "heure": datetime.now().strftime("%H:%M:%S")}


@app.route("/api/abonnes", methods=["GET", "POST", "DELETE"])
def api_abonnes():
    con = connexion()
    try:
        if request.method == "POST":
            d = request.get_json(force=True)
            badge = d.get("badge", "").strip().upper()
            plaque = normaliser(d.get("plaque", ""))
            nom, fin = d.get("nom", "").strip(), d.get("fin", "")
            if not (badge and plaque and nom and fin):
                return {"ok": False, "erreur": "tous les champs sont obligatoires"}, 400
            ancien = d.get("ancien_badge", "").strip().upper()
            if ancien and ancien != badge:
                con.execute("DELETE FROM abonnes WHERE badge_uid=?", (ancien,))
            con.execute("INSERT OR REPLACE INTO abonnes (badge_uid, plaque, nom, fin_abonnement) "
                        "VALUES (?,?,?,?)", (badge, plaque, nom, fin))
            con.commit()
            return {"ok": True}
        if request.method == "DELETE":
            con.execute("DELETE FROM abonnes WHERE badge_uid=?", (request.args.get("badge", "").upper(),))
            con.commit()
            return {"ok": True}
        aujourdhui = date.today().isoformat()
        liste = []
        for a in con.execute("SELECT * FROM abonnes ORDER BY nom").fetchall():
            present = con.execute("SELECT heure_entree FROM vehicules_presents WHERE plaque=?",
                                  (a["plaque"],)).fetchone()
            liste.append({"badge": a["badge_uid"], "plaque": afficher(a["plaque"]), "nom": a["nom"],
                          "fin": a["fin_abonnement"], "valide": a["fin_abonnement"] >= aujourdhui,
                          "present": present[0] if present else ""})
        return {"abonnes": liste}
    finally:
        con.close()


@app.route("/api/historique")
def api_historique():
    plaque = normaliser(request.args.get("plaque", ""))
    con = connexion()
    if plaque:
        lignes = con.execute("SELECT * FROM passages WHERE REPLACE(plaque_lue,'-','') = ? "
                             "ORDER BY id DESC LIMIT 300", (plaque,)).fetchall()
    else:
        lignes = con.execute("SELECT * FROM passages ORDER BY id DESC LIMIT 300").fetchall()
    con.close()
    return {"passages": [ligne_passage(p) for p in lignes]}


@app.route("/api/presents", methods=["DELETE"])
def api_retirer_present():
    """Retire a la main un vehicule du parking (ex : erreur de lecture)."""
    plaque = normaliser(request.args.get("plaque", ""))
    con = connexion()
    con.execute("DELETE FROM vehicules_presents WHERE plaque=?", (plaque,))
    con.commit()
    con.close()
    enregistrer_passage("sortie", "", afficher(plaque), "MANUEL", "retire a la main depuis l'interface")
    return {"ok": True}


PAGE_INTERFACE = r"""
<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Parking intelligent</title>
<style>
:root{--fond:#0d1117;--carte:#161b22;--bord:#2a313c;--texte:#e6edf3;--gris:#8b949e;
      --vert:#2ea043;--rouge:#f85149;--bleu:#58a6ff;--orange:#d29922}
*{box-sizing:border-box}
body{margin:0;font-family:"Segoe UI",system-ui,sans-serif;background:var(--fond);color:var(--texte)}
nav{position:fixed;inset:0 auto 0 0;width:220px;background:var(--carte);border-right:1px solid var(--bord);padding:20px 12px}
nav .logo{font-size:18px;font-weight:700;margin:0 8px 24px;display:flex;align-items:center;gap:10px}
nav .logo span{background:var(--bleu);color:#000;border-radius:8px;width:34px;height:34px;display:grid;place-items:center;font-size:20px}
nav a{display:flex;align-items:center;gap:10px;padding:11px 12px;border-radius:8px;color:var(--gris);text-decoration:none;margin-bottom:4px;cursor:pointer}
nav a:hover{background:#1f2630;color:var(--texte)} nav a.actif{background:#1f6feb22;color:var(--bleu);font-weight:600}
nav .pied{position:absolute;bottom:16px;left:20px;right:12px;font-size:12px;color:var(--gris)}
main{margin-left:220px;padding:24px 28px;max-width:1400px}
h1{font-size:22px;margin:0 0 4px} .sous{color:var(--gris);margin:0 0 20px;font-size:14px}
.grille{display:grid;gap:16px} .g4{grid-template-columns:repeat(4,1fr)} .g2{grid-template-columns:1.2fr 1fr}
.carte{background:var(--carte);border:1px solid var(--bord);border-radius:12px;padding:18px}
.carte h2{font-size:15px;margin:0 0 14px;color:var(--gris);font-weight:600;text-transform:uppercase;letter-spacing:.5px}
.stat .val{font-size:32px;font-weight:700} .stat .lib{color:var(--gris);font-size:13px}
.pastille{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:20px;font-size:13px;font-weight:600}
.p-vert{background:#2ea04322;color:#3fb950} .p-rouge{background:#f8514922;color:#ff7b72}
.p-gris{background:#8b949e22;color:var(--gris)} .p-bleu{background:#58a6ff22;color:var(--bleu)} .p-orange{background:#d2992222;color:#e3b341}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;color:var(--gris);font-weight:600;font-size:12px;text-transform:uppercase;padding:8px;border-bottom:1px solid var(--bord)}
td{padding:9px 8px;border-bottom:1px solid #21262d}
tr:hover td{background:#1c2128}
.plaque{display:inline-block;background:#fff;color:#000;font-weight:700;border-radius:4px;padding:2px 8px;letter-spacing:1px;
        border-left:8px solid #1f4aa8;border-right:8px solid #1f4aa8;font-family:Arial,sans-serif;cursor:pointer}
button,.bouton{background:#238636;color:#fff;border:0;border-radius:8px;padding:9px 16px;font-size:14px;font-weight:600;cursor:pointer}
button.sec{background:#30363d} button.danger{background:transparent;color:var(--rouge);border:1px solid #f8514955;padding:5px 10px}
button.petit{padding:5px 10px;font-size:13px}
input{background:#0d1117;border:1px solid var(--bord);color:var(--texte);border-radius:8px;padding:9px 11px;font-size:14px;width:100%}
input:focus{outline:2px solid var(--bleu);border-color:transparent}
label{font-size:13px;color:var(--gris);display:block;margin-bottom:4px}
.form{display:grid;grid-template-columns:1.3fr 1fr 1fr 1fr auto;gap:10px;align-items:end}
.page{display:none} .page.visible{display:block}
.video{width:100%;border-radius:10px;background:#000;display:block;aspect-ratio:4/3;object-fit:contain}
.cartep{border-radius:10px;padding:12px 14px;margin-bottom:10px;border-left:6px solid}
.cartep.ok{background:#2ea04318;border-color:var(--vert)} .cartep.ko{background:#f8514918;border-color:var(--rouge)}
.cartep .plaque{font-size:22px}
#journal,#journal2{font-family:Consolas,monospace;font-size:12.5px;color:#b1bac4;max-height:240px;overflow:auto;white-space:pre;line-height:1.6}
.vide{color:var(--gris);font-size:14px;padding:8px 0}
.scene{display:flex;align-items:center;gap:28px;flex-wrap:wrap}
.feu{background:#111;border:3px solid #333;border-radius:18px;padding:10px;display:flex;flex-direction:column;gap:10px}
.feu div{width:46px;height:46px;border-radius:50%;background:#2a2a2a;transition:.3s}
.feu .r.on{background:#ff3b30;box-shadow:0 0 22px #ff3b30} .feu .v.on{background:#30d158;box-shadow:0 0 22px #30d158}
.infos div{margin-bottom:12px} .infos b{display:block;font-size:20px}
.barre{height:8px;background:#21262d;border-radius:4px;overflow:hidden;margin-top:6px;width:200px}
.barre div{height:100%;background:var(--bleu);transition:width .3s}
@media(max-width:900px){nav{position:static;width:auto;display:flex;flex-wrap:wrap;gap:4px;padding:10px}
 nav .logo,nav .pied{display:none} main{margin:0;padding:16px} .g4{grid-template-columns:repeat(2,1fr)}
 .g2,.form{grid-template-columns:1fr}}
</style></head><body>
<nav>
 <div class="logo"><span>P</span>Parking intelligent</div>
 <a data-page="supervision" class="actif">&#9673; Supervision</a>
 <a data-page="camera">&#9673; Camera &amp; analyse</a>
 <a data-page="abonnes">&#9673; Abonnes</a>
 <a data-page="historique">&#9673; Historique</a>
 <div class="pied">BTS CIEL - Mission 2<br><span id="horloge"></span></div>
</nav>
<main>

<!-- ================= SUPERVISION ================= -->
<section class="page visible" id="supervision">
 <h1>Supervision</h1><p class="sous">Etat de la barriere de sortie et du parking en temps reel</p>
 <div class="grille g4" style="margin-bottom:16px">
  <div class="carte stat"><div class="val" id="s-presents">-</div><div class="lib">vehicules dans le parking</div></div>
  <div class="carte stat"><div class="val" id="s-entrees">-</div><div class="lib">entrees aujourd'hui</div></div>
  <div class="carte stat"><div class="val" id="s-sorties">-</div><div class="lib">sorties aujourd'hui</div></div>
  <div class="carte stat"><div class="val" id="s-refus" style="color:var(--rouge)">-</div><div class="lib">refus aujourd'hui</div></div>
 </div>
 <div class="grille g2">
  <div class="carte">
   <h2>Barriere de sortie <span id="esp" class="pastille p-gris" style="float:right">ESP ?</span></h2>
   <div class="scene">
    <div class="feu"><div class="r" id="feu-r"></div><div class="v" id="feu-v"></div></div>
    <svg viewBox="0 0 300 200" width="300" height="200">
     <rect x="0" y="182" width="300" height="18" fill="#21262d"/>
     <rect x="20" y="182" width="260" height="4" fill="#d29922" opacity=".5"/>
     <g id="voiture" opacity="0">
      <rect x="120" y="140" width="130" height="34" rx="8" fill="#58a6ff"/>
      <rect x="145" y="118" width="80" height="30" rx="8" fill="#58a6ff"/>
      <circle cx="148" cy="176" r="10" fill="#0d1117" stroke="#8b949e" stroke-width="3"/>
      <circle cx="222" cy="176" r="10" fill="#0d1117" stroke="#8b949e" stroke-width="3"/>
     </g>
     <rect x="22" y="100" width="26" height="84" rx="4" fill="#30363d"/>
     <g id="bras" style="transform-origin:35px 108px;transition:transform .3s linear">
      <rect x="35" y="102" width="250" height="12" rx="6" fill="#f0f6fc"/>
      <rect x="75" y="102" width="30" height="12" fill="#f85149"/><rect x="135" y="102" width="30" height="12" fill="#f85149"/>
      <rect x="195" y="102" width="30" height="12" fill="#f85149"/><rect x="255" y="102" width="28" height="12" fill="#f85149"/>
     </g>
     <circle cx="35" cy="108" r="9" fill="#8b949e"/>
    </svg>
    <div class="infos">
     <div><span class="lib" style="color:var(--gris);font-size:13px">Etat</span><b id="b-etat">-</b></div>
     <div><span style="color:var(--gris);font-size:13px">Ouverture</span><b id="b-pos">-</b>
      <div class="barre"><div id="b-barre" style="width:0"></div></div></div>
     <div><span style="color:var(--gris);font-size:13px">Detecteur de presence</span><br><span id="b-capteur" class="pastille p-gris">-</span></div>
    </div>
   </div>
  </div>
  <div class="carte">
   <h2>Camera <span id="cam-etat" class="pastille p-gris" style="float:right">-</span></h2>
   <img class="video" src="/video" alt="camera" style="aspect-ratio:auto;max-height:260px">
   <div id="cam-plaques-mini" style="margin-top:10px"></div>
  </div>
 </div>
 <div class="grille g2" style="margin-top:16px">
  <div class="carte"><h2>Derniers passages</h2><table><thead><tr><th>Heure</th><th>Sens</th><th>Plaque</th><th>Decision</th></tr></thead>
   <tbody id="derniers"></tbody></table></div>
  <div class="carte"><h2>Vehicules dans le parking</h2><table><thead><tr><th>Plaque</th><th>Entree</th><th></th></tr></thead>
   <tbody id="presents"></tbody></table></div>
 </div>
</section>

<!-- ================= CAMERA ================= -->
<section class="page" id="camera">
 <h1>Camera &amp; analyse</h1><p class="sous">Lecture des plaques en direct - cadre vert = autorise, rouge = refuse</p>
 <div class="grille g2">
  <div class="carte">
   <div style="display:flex;gap:8px;margin-bottom:12px"><span id="c-cote" class="pastille p-bleu">-</span><span id="c-mode" class="pastille p-gris">-</span>
    <span id="c-fps" style="margin-left:auto;color:var(--gris);font-size:13px"></span></div>
   <img class="video" src="/video" alt="camera">
  </div>
  <div>
   <div class="carte" style="margin-bottom:16px"><h2>Plaques detectees</h2><div id="c-plaques"></div></div>
   <div class="carte"><h2>Journal de la camera</h2><div id="journal"></div></div>
  </div>
 </div>
</section>

<!-- ================= ABONNES ================= -->
<section class="page" id="abonnes">
 <h1>Abonnes</h1><p class="sous">Badges et plaques autorises a sortir du parking</p>
 <div class="carte" style="margin-bottom:16px">
  <h2 id="f-titre">Ajouter un abonne</h2>
  <div class="form">
   <div><label>Nom</label><input id="f-nom" placeholder="Marie Dupont"></div>
   <div><label>Badge (UID)</label><input id="f-badge" placeholder="B6 3C A3 B4"></div>
   <div><label>Plaque</label><input id="f-plaque" placeholder="AB-123-CD"></div>
   <div><label>Fin d'abonnement</label><input id="f-fin" type="date"></div>
   <div style="display:flex;gap:6px"><button onclick="enregistrerAbonne()">Enregistrer</button>
    <button class="sec" id="f-annuler" style="display:none" onclick="viderForm()">Annuler</button></div>
  </div>
  <div id="f-msg" style="margin-top:10px;font-size:14px"></div>
 </div>
 <div class="carte"><table><thead><tr><th>Nom</th><th>Badge</th><th>Plaque</th><th>Fin</th><th>Abonnement</th><th>Dans le parking</th><th></th></tr></thead>
  <tbody id="liste-abonnes"></tbody></table></div>
</section>

<!-- ================= HISTORIQUE ================= -->
<section class="page" id="historique">
 <h1>Historique</h1><p class="sous">Toutes les entrees et sorties - clique sur une plaque pour voir l'historique du vehicule</p>
 <div class="carte" style="margin-bottom:16px;display:flex;gap:10px;align-items:end">
  <div style="flex:1;max-width:300px"><label>Filtrer par plaque</label><input id="h-plaque" placeholder="AB-123-CD" onkeydown="if(event.key==='Enter')chargerHistorique()"></div>
  <button onclick="chargerHistorique()">Rechercher</button><button class="sec" onclick="document.getElementById('h-plaque').value='';chargerHistorique()">Tout afficher</button>
 </div>
 <div class="carte"><table><thead><tr><th>Date et heure</th><th>Sens</th><th>Plaque</th><th>Badge</th><th>Decision</th><th>Detail</th></tr></thead>
  <tbody id="liste-historique"></tbody></table></div>
</section>
</main>

<script>
const $ = id => document.getElementById(id);
function esc(t){ const d=document.createElement('div'); d.textContent = t==null?'':t; return d.innerHTML; }
function plaque(p){ return p ? `<span class="plaque" onclick="voirVehicule('${esc(p)}')">${esc(p)}</span>` : '<span style="color:var(--gris)">-</span>'; }
function decision(d){
  const c = {OUVRIR:'p-vert',ENREGISTRE:'p-bleu',REFUSER:'p-rouge',MANUEL:'p-orange'}[d] || 'p-gris';
  const t = {OUVRIR:'Sortie autorisee',ENREGISTRE:'Entree enregistree',REFUSER:'Refuse',MANUEL:'Retrait manuel'}[d] || d;
  return `<span class="pastille ${c}">${t}</span>`;
}
function sens(s){ return s==='entree' ? '&#8600; Entree' : '&#8599; Sortie'; }

// ---------- navigation ----------
document.querySelectorAll('nav a').forEach(a => a.onclick = () => afficherPage(a.dataset.page));
function afficherPage(nom){
  document.querySelectorAll('nav a').forEach(x => x.classList.toggle('actif', x.dataset.page===nom));
  document.querySelectorAll('.page').forEach(x => x.classList.toggle('visible', x.id===nom));
  if(nom==='abonnes') chargerAbonnes();
  if(nom==='historique') chargerHistorique();
}

// ---------- etat en temps reel ----------
const MODES = {surveillance:'Surveillance',bloquee:'Bloquee sur un vehicule',pivot:'Rotation...',demarrage:'Demarrage'};
function cartesPlaques(liste){
  if(!liste.length) return '<div class="vide">Aucune plaque dans l\'image</div>';
  return liste.map(p => `<div class="cartep ${p.ok?'ok':'ko'}">${plaque(p.plaque||'?')}
    <div style="margin-top:6px;font-size:14px">${p.ok?'&#10004;':'&#10006;'} ${esc(p.info)} <span style="color:var(--gris)">(${p.confiance}%)</span></div></div>`).join('');
}
async function maj(){
  try{
    const d = await (await fetch('/api/etat')).json();
    const b = d.barriere, c = d.camera, s = d.stats;
    $('horloge').textContent = d.heure;
    $('s-presents').textContent = s.presents; $('s-entrees').textContent = s.entrees;
    $('s-sorties').textContent = s.sorties; $('s-refus').textContent = s.refus;
    // barriere
    $('esp').className = 'pastille ' + (b.en_ligne?'p-vert':'p-rouge');
    $('esp').textContent = b.en_ligne ? 'ESP connecte' : 'ESP hors ligne';
    $('bras').style.transform = `rotate(${-b.pos*0.9}deg)`;
    $('b-etat').textContent = b.en_ligne ? b.texte : 'Inconnu';
    $('b-pos').textContent = b.pos + ' %'; $('b-barre').style.width = b.pos + '%';
    $('feu-r').classList.toggle('on', b.en_ligne && b.feu==='rouge');
    $('feu-v').classList.toggle('on', b.en_ligne && b.feu==='vert');
    $('b-capteur').className = 'pastille ' + (b.capteur?'p-orange':'p-gris');
    $('b-capteur').textContent = b.capteur ? 'Vehicule detecte' : 'Aucun vehicule';
    $('voiture').setAttribute('opacity', b.capteur ? 1 : 0);
    // camera
    const mode = !c.actif ? 'Desactivee' : (c.erreur ? 'Erreur' : (c.pause ? 'Pause' : (MODES[c.mode]||c.mode)));
    $('cam-etat').textContent = c.cote ? c.cote.toUpperCase()+' - '+mode : mode;
    $('cam-etat').className = 'pastille ' + (c.erreur?'p-rouge':(c.mode==='bloquee'?'p-orange':'p-vert'));
    $('c-cote').textContent = 'Cote : ' + (c.cote||'-').toUpperCase();
    $('c-mode').textContent = c.erreur ? 'Erreur : '+c.erreur : mode;
    $('c-mode').className = 'pastille ' + (c.erreur?'p-rouge':(c.mode==='bloquee'?'p-orange':'p-gris'));
    $('c-fps').textContent = c.heure ? 'Derniere analyse '+c.heure+' - '+c.fps+' img/s' : '';
    $('c-plaques').innerHTML = cartesPlaques(c.plaques);
    $('cam-plaques-mini').innerHTML = c.plaques.length ? cartesPlaques(c.plaques) : '';
    $('journal').textContent = c.journal.join('\n') || 'Rien pour le moment';
    // tableaux
    $('derniers').innerHTML = d.derniers.map(p => `<tr><td>${esc(p.heure.slice(11))}</td><td>${sens(p.sens)}</td>
      <td>${plaque(p.plaque)}</td><td>${decision(p.decision)}</td></tr>`).join('') || '<tr><td colspan="4" class="vide">Aucun passage</td></tr>';
    $('presents').innerHTML = d.presents.map(v => `<tr><td>${plaque(v.plaque)}</td><td>${esc(v.heure)}</td>
      <td style="text-align:right"><button class="danger" onclick="retirer('${esc(v.plaque)}')">Retirer</button></td></tr>`).join('')
      || '<tr><td colspan="3" class="vide">Parking vide</td></tr>';
  }catch(e){ $('esp').textContent='Serveur injoignable'; $('esp').className='pastille p-rouge'; }
  setTimeout(maj, 400);
}
async function retirer(p){
  if(!confirm('Retirer '+p+' du parking ?')) return;
  await fetch('/api/presents?plaque='+encodeURIComponent(p), {method:'DELETE'});
}

// ---------- abonnes ----------
let enEdition = '', ABONNES = [];
async function chargerAbonnes(){
  const d = await (await fetch('/api/abonnes')).json();
  ABONNES = d.abonnes;
  $('liste-abonnes').innerHTML = d.abonnes.map((a, i) => `<tr><td><b>${esc(a.nom)}</b></td><td style="font-family:Consolas,monospace">${esc(a.badge)}</td>
    <td>${plaque(a.plaque)}</td><td>${esc(a.fin)}</td>
    <td>${a.valide?'<span class="pastille p-vert">Valide</span>':'<span class="pastille p-rouge">Expire</span>'}</td>
    <td>${a.present?'<span class="pastille p-bleu">Oui</span>':'<span class="pastille p-gris">Non</span>'}</td>
    <td style="text-align:right;white-space:nowrap"><button class="sec petit" onclick="modifier(ABONNES[${i}])">Modifier</button>
    <button class="danger" onclick="supprimer(ABONNES[${i}])">Supprimer</button></td></tr>`).join('');
}
function modifier(a){
  enEdition = a.badge; $('f-titre').textContent = 'Modifier ' + a.nom;
  $('f-nom').value=a.nom; $('f-badge').value=a.badge; $('f-plaque').value=a.plaque; $('f-fin').value=a.fin;
  $('f-annuler').style.display='inline-block'; window.scrollTo(0,0);
}
function viderForm(){
  enEdition=''; $('f-titre').textContent='Ajouter un abonne';
  ['f-nom','f-badge','f-plaque','f-fin'].forEach(i=>$(i).value=''); $('f-annuler').style.display='none';
}
async function enregistrerAbonne(){
  const corps = {nom:$('f-nom').value, badge:$('f-badge').value, plaque:$('f-plaque').value, fin:$('f-fin').value, ancien_badge:enEdition};
  const r = await (await fetch('/api/abonnes', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(corps)})).json();
  $('f-msg').innerHTML = r.ok ? '<span class="pastille p-vert">Abonne enregistre</span>' : '<span class="pastille p-rouge">'+esc(r.erreur)+'</span>';
  if(r.ok){ viderForm(); chargerAbonnes(); }
  setTimeout(()=>$('f-msg').innerHTML='', 3000);
}
async function supprimer(a){
  if(!confirm('Supprimer l\'abonne '+a.nom+' ?')) return;
  await fetch('/api/abonnes?badge='+encodeURIComponent(a.badge), {method:'DELETE'}); chargerAbonnes();
}

// ---------- historique ----------
async function chargerHistorique(){
  const p = $('h-plaque').value;
  const d = await (await fetch('/api/historique?plaque='+encodeURIComponent(p))).json();
  $('liste-historique').innerHTML = d.passages.map(x => `<tr><td>${esc(x.heure)}</td><td>${sens(x.sens)}</td><td>${plaque(x.plaque)}</td>
    <td style="font-family:Consolas,monospace">${esc(x.badge)||'-'}</td><td>${decision(x.decision)}</td><td style="color:var(--gris)">${esc(x.raison)}</td></tr>`).join('')
    || '<tr><td colspan="6" class="vide">Aucun passage</td></tr>';
}
function voirVehicule(p){ $('h-plaque').value = p; afficherPage('historique'); }

maj();
</script></body></html>
"""


@app.route("/")
def interface():
    return PAGE_INTERFACE


# ===== ENTREE : la barriere signale un passage, la camera enregistre la plaque =====
@app.route("/api/entree_passage")
def api_entree_passage():
    """Appele par l'ESP de la barriere d'entree quand une voiture vient de passer."""
    badge = request.args.get("badge", "").strip().upper()
    etait_en_pause = None
    if UTILISER_CAMERA and CAMERA_PIVOTANTE and ETAT["actif"]:
        etait_en_pause = ETAT["pause"]
        ETAT["pause"] = True                      # on arrete la ronde pendant la lecture
        try:
            aller_preset(PRESET_ENTREE)           # la camera regarde l'entree
            ETAT["cote"] = "entree"
            time.sleep(TEMPS_PIVOT)
        except Exception as e:
            journal(f"rotation impossible : {e}")
    plaque, info = "", ""
    for essai in range(3):                        # 3 essais de lecture
        plaque, info = lire_plaque()
        if plaque:
            break
        time.sleep(0.5)
    if etait_en_pause is not None:
        ETAT["pause"] = etait_en_pause
    if not plaque:
        enregistrer_passage("entree", badge, "", "REFUSER", "plaque non lue apres le passage")
        journal(f"ENTREE badge {badge} : plaque non lue")
        return "ERREUR;;plaque non lue"
    plaque = normaliser(plaque)
    con = connexion()
    deja = con.execute("SELECT 1 FROM vehicules_presents WHERE plaque=?", (plaque,)).fetchone()
    if deja is None:
        con.execute("INSERT INTO vehicules_presents (plaque, heure_entree) VALUES (?,?)",
                    (plaque, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        con.commit()
    con.close()
    enregistrer_passage("entree", badge, afficher(plaque), "ENREGISTRE", "photo apres le passage de la barriere")
    journal(f"ENTREE : {afficher(plaque)} enregistree (badge {badge})")
    return f"OK;{afficher(plaque)};enregistree"


# ===== CAMERA FIXE : elle est retrouvee toute seule si son adresse change (partage Windows 192.168.137.x) =====
PORTS_CAMERA = [81, 80, 88, 8080]               # apres un reset usine, le port peut changer
MOTS_DE_PASSE_CAMERA = ["0000", "", "admin"]    # et le mot de passe peut revenir a vide


def camera_repond(ip, port=None):
    import socket
    try:
        with socket.create_connection((ip, port or CAMERA_PORT), timeout=0.4):
            return True
    except OSError:
        return False


def est_la_camera(ip, port, mdp):
    import urllib.request
    url = f"http://{ip}:{port}/snapshot.cgi?user={CAMERA_UTILISATEUR}&pwd={mdp}"
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return r.read(2) == b"\xff\xd8"   # le debut d'une image JPEG
    except Exception:
        return False


def trouver_camera():
    """Cherche la camera sur le reseau Ethernet du PC (192.168.137.2 a .254)."""
    global CAMERA_IP, CAMERA_PORT, CAMERA_MOT_DE_PASSE
    from concurrent.futures import ThreadPoolExecutor
    candidats = [(f"192.168.137.{i}", p) for i in range(2, 255) for p in PORTS_CAMERA]
    with ThreadPoolExecutor(128) as ex:
        reponses = list(ex.map(lambda c: camera_repond(*c), candidats))
    ouverts = [c for c, ok in zip(candidats, reponses) if ok]
    for ip, port in ouverts:
        for mdp in MOTS_DE_PASSE_CAMERA:
            if est_la_camera(ip, port, mdp):
                CAMERA_IP, CAMERA_PORT, CAMERA_MOT_DE_PASSE = ip, port, mdp
                return f"{ip}:{port}"
    if ouverts:
        journal(f"appareil trouve {ouverts} mais pas d'image : mot de passe different ?")
    return None


def surveiller_camera():
    time.sleep(3)
    while True:
        if UTILISER_CAMERA and CAMERA_TYPE == "heden" and not camera_repond(CAMERA_IP):
            journal(f"camera absente en {CAMERA_IP} : recherche sur le reseau...")
            ip = trouver_camera()
            journal(f"camera retrouvee en {ip}" if ip else "camera introuvable (cable ? alimentation ?)")
        time.sleep(15)


threading.Thread(target=surveiller_camera, daemon=True).start()


# ===== ENTREE : badge + plaque lue par la camera -> OUVRIR ou REFUSER =====
@app.route("/api/entree_badge")
def api_entree_badge():
    """Appele par l'ESP de la barriere d'entree quand on passe un badge."""
    badge = request.args.get("badge", "").strip().upper()
    con = connexion()
    ab = con.execute("SELECT * FROM abonnes WHERE badge_uid = ?", (badge,)).fetchone()
    con.close()
    if ab is None:
        enregistrer_passage("entree", badge, "", "REFUSER", "badge inconnu")
        return "REFUSER;;badge inconnu"
    if ab["fin_abonnement"] < date.today().isoformat():
        enregistrer_passage("entree", badge, "", "REFUSER", "abonnement expire")
        return "REFUSER;;abonnement expire"
    plaque, info = "", ""
    for essai in range(3):                         # 3 essais de lecture
        try:
            plaque, info = lire_plaque()
        except Exception as e:
            plaque, info = "", f"camera : {e}"
        if plaque == ab["plaque"]:
            break
        time.sleep(0.3)
    if not plaque:
        enregistrer_passage("entree", badge, "", "REFUSER", "aucune plaque lue")
        journal(f"ENTREE refusee : badge {badge}, aucune plaque lue")
        return "REFUSER;;aucune plaque lue"
    if plaque != ab["plaque"]:
        raison = f"plaque differente de celle du badge ({afficher(ab['plaque'])})"
        enregistrer_passage("entree", badge, afficher(plaque), "REFUSER", raison)
        journal(f"ENTREE refusee : {afficher(plaque)} ne correspond pas au badge {badge}")
        return f"REFUSER;{afficher(plaque)};plaque differente"
    con = connexion()
    deja = con.execute("SELECT 1 FROM vehicules_presents WHERE plaque=?", (plaque,)).fetchone()
    if deja is None:
        con.execute("INSERT INTO vehicules_presents (plaque, heure_entree) VALUES (?,?)",
                    (plaque, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        con.commit()
    con.close()
    enregistrer_passage("entree", badge, afficher(plaque), "ENREGISTRE", f"{ab['nom']} : badge + plaque OK")
    journal(f"ENTREE autorisee : {afficher(plaque)} ({ab['nom']})")
    return f"OUVRIR;{afficher(plaque)};{ab['nom']}"


if __name__ == "__main__":
    creer_base()
    print("=== Serveur parking - barrieres d'entree et de sortie ===")
    print(f"Base de donnees : {FICHIER_BASE}")
    if not UTILISER_CAMERA:
        print("Camera : SIMULATION")
    elif CAMERA_TYPE == "webcam":
        print(f"Camera : webcam du PC (numero {WEBCAM_NUMERO})")
    elif CAMERA_TYPE == "heden":
        print(f"Camera Heden : http://{CAMERA_IP}:{CAMERA_PORT}/snapshot.cgi")
    else:
        print(f"Camera RTSP : rtsp://{CAMERA_IP}:554{CAMERA_CHEMIN_RTSP}")
    if UTILISER_CAMERA:
        try:
            charger_alpr()      # on charge le modele de lecture au demarrage
            demarrer_camera()   # la ronde entree / sortie commence
            print(f"Camera en direct : http://localhost:{PORT}/analyse")
        except Exception as e:
            print(f"[ATTENTION] lecture de plaque indisponible : {e}")
    print(f"Tableau de bord : http://localhost:{PORT}")
    # host 0.0.0.0 = accessible depuis l'ESP8266 sur le meme reseau Wi-Fi
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)
