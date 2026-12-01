# Parking Intelligent — BTS CIEL

Documentation **unique** du projet. Elle remplace les anciens fichiers :
`A_LIRE_DABORD.md`, `BASE_DE_DONNEES.md`, `GUIDE_BASE_DE_DONNEES_CENTRALE.md`,
`RACCORDEMENT_SERVEUR_CENTRAL.md`, `guide_de_raccordement_serveur_central.md`,
`acces visiteur et paiement/README.md`, `acces visiteur et paiement/HANDOFF_CLAUDE.md`
et `station_air/YOUNES_STATION_AIR_RASPBERRY.md` (supprimés, historique Git conservé).

> ⚠️ **Dépôt public** : les identifiants Wi-Fi et MySQL ci-dessous sont déjà exposés.
> Pour une vraie mise en production, changez au moins le mot de passe MySQL et la clé API.

---

## Sommaire

1. [Le projet](#1-le-projet)
2. [Arborescence du dépôt](#2-arborescence-du-dépôt)
3. [Infrastructure centrale (Raspberry Pi)](#3-infrastructure-centrale-raspberry-pi)
4. [Base de données `parking`](#4-base-de-données-parking)
5. [Module « Accès visiteurs & paiement » (Mission 7)](#5-module--accès-visiteurs--paiement-mission-7)
6. [Module « Zone B & panneau » (Mission 4)](#6-module--zone-b--panneau-mission-4)
7. [Module « Station Air » (Younes)](#7-module--station-air-younes)
8. [Consignes de reprise / agents IA](#8-consignes-de-reprise--agents-ia)
9. [Aide-mémoire des commandes](#9-aide-mémoire-des-commandes)

---

## 1. Le projet

Chaîne IoT complète autour d'un parking, découpée en missions confiées à des
membres différents, réunies par **une seule base de données centrale** (Option A).

| Mission | Porteur | Matériel / logiciel | Rôle |
|---|---|---|---|
| **Accès visiteurs & paiement** | Mission 7 | ESP32 + Flask + MySQL | Tickets, tarif, caisse, dashboard gérant |
| **Zone B & panneau d'entrée** | Noha | ESP32 + Node.js + SQLite local | Détection des places B1–B3, affichage LCD |
| **Station qualité de l'air** | Younes | ESP32 + PHP/Apache | Mesures gaz/température/humidité, alertes |
| **Abonnés RFID** | — | RC522 + MySQL | Badges, historique des passages |
| **Infrastructure** | — | Raspberry Pi + MariaDB + Flask | Serveur et base communs |

**Règle d'or :** l'ESP32 commande la barrière localement, mais ne décide **jamais**
qu'un ticket est payé. Le statut « payé » vient uniquement du serveur — sinon il
suffirait de couper le Wi-Fi pour sortir gratuitement.

---

## 2. Arborescence du dépôt

```
.
├── README.md                        ← ce document (doc unique)
├── database_centrale_parking.sql    ← création complète de la base `parking`
├── importer_bdd_centrale.py         ← import en 1 clic du .sql ci-dessus
│
├── serveur.js                       ← Zone B : serveur Node.js (port 3000)
├── interface.html                   ← Zone B : page web du panneau / simulateur
├── base.db                          ← Zone B : base SQLite locale (ancienne)
├── LANCER_PARKING.bat               ← Zone B : lance serveur.js + navigateur
│
├── station_air/                     ← Station Air (PHP, déployé sur la Pi)
│   ├── enregistrer.php              ← POST de l'ESP32 → base
│   ├── index.php                    ← page web : jauges, courbes, alertes
│   ├── config.example.php           ← modèle de configuration
│   └── station_air.sql              ← ancien schéma local (ne pas exécuter)
│
└── acces visiteur et paiement/      ← Mission 7 (PlatformIO + Flask)
    ├── platformio.ini               ← ESP32, port COM6, 115200 bauds
    ├── include/config.h             ← Wi-Fi, IP du serveur, clé API
    ├── src/main.cpp                 ← firmware (machine à états non bloquante)
    ├── backup/                      ← ancienne version du firmware (sans HTTP)
    ├── lib/LiquidCrystal_I2C/       ← bibliothèque LCD locale
    └── server/
        ├── app.py                   ← routes Flask + API JSON
        ├── parking.py               ← règles métier (tarif, codes, places)
        ├── db.py                    ← connexion MySQL par requête
        ├── config.py                ← lecture `.env` + valeurs par défaut
        ├── init_db.py               ← création base/tables/compte
        ├── schema.sql               ← schéma Mission 7 seul
        ├── requirements.txt
        ├── .env.example
        ├── templates/               ← pages HTML (Jinja, thème sombre néon)
        └── static/                  ← CSS/JS + vendor/ (Tailwind, polices, icônes)
```

Le dossier `wokwi/` de l'ancien projet est **périmé** (écran 20×4 I2C) : ne plus l'utiliser.

---

## 3. Infrastructure centrale (Raspberry Pi)

### 3.1 Réseau

| Élément | Valeur |
|---|---|
| Wi-Fi commun | SSID `S22+` — mot de passe `btvq1514` |
| Bande | **2,4 GHz obligatoire** (l'ESP32 ne voit pas le 5 GHz) |
| IP de la Raspberry Pi | `10.255.78.147` (peut changer : `hostname -I` sur la Pi) |

> À propos du SSID : `acces visiteur et paiement/include/config.h` contient `"S22+"`.
> Certains téléphones diffusent un nom terminé par un espace (`"S22+ "`). Si la
> connexion échoue, vérifiez le nom exact dans le moniteur série puis alignez
> `config.h`. Sur iPhone, activez **Partage de connexion → Maximiser la compatibilité**.

### 3.2 Services de la Pi

| Service | URL / port | État |
|---|---|---|
| API Flask (Mission 7) | `http://10.255.78.147:5000` | ✅ en service |
| Dashboard central | `http://10.255.78.147:5000/dashboard` | ✅ |
| Caisse visiteurs | `http://10.255.78.147:5000/paiement` | ✅ |
| Station Air (Apache/PHP) | `http://10.255.78.147/station_air/` | ⚠️ à déployer |
| MariaDB | `10.255.78.147:3306` | ✅ |

### 3.3 Base de données centrale

| Paramètre | Valeur |
|---|---|
| Hôte | `10.255.78.147` (en local sur la Pi : `127.0.0.1`) |
| Port | `3306` |
| Base | `parking` |
| Utilisateur | `parking` |
| Mot de passe | `parking` |

Chaque module doit lire/écrire dans **cette base unique**. Les anciennes bases
séparées (SQLite `base.db`, MySQL `station_air`, base RFID) sont abandonnées.

---

## 4. Base de données `parking`

### 4.1 Tables officielles

| Module | Table | Rôle |
|---|---|---|
| Mission 7 | `tickets` | Codes 4 chiffres, heures entrée/paiement/sortie, montants, statut |
| | `evenements` | Journal d'audit (entrées, paiements, sorties, refus) |
| | `borne_etat` | Heartbeat de la borne ESP32 (IP, RSSI, uptime) |
| Mission 4 | `places` | État des 6 places A1–A3 / B1–B3 (`0` libre, `1` occupée) |
| | `historique_places` | Historique des stationnements |
| | `messages_panneau` | Messages affichés sur le panneau d'entrée |
| Station Air | `mesures_air` | Relevés gaz / température / humidité |
| | `alertes_air` | Alertes et fins d'alerte |
| Abonnés | `abonnes` | Badges RFID (UID, nom, véhicule, actif) |
| | `acces_abonnes` | Journal des passages (entrée / sortie) |

**Vues de compatibilité** (pour les anciens scripts, ne pas écrire dedans) :
`historique` → `historique_places`, `messages` → `messages_panneau`,
`mesures` → `mesures_air`, `alertes` → `alertes_air`.

### 4.2 Colonnes essentielles

```sql
tickets(id, code CHAR(4), plaque, entree, sortie, paye_le, montant_cents,
        statut ENUM('en_cours','paye','sorti'), cree_le, maj_le)

evenements(id, type, ticket_id, code, message, cree_le)

borne_etat(id=1, derniere_vue, ip, rssi, uptime_s)

places(zone CHAR(1), numero, occupee TINYINT, maj)          -- PK (zone, numero)

historique_places(id, date, zone, numero, occupee)

messages_panneau(id, date, texte)

mesures_air(id, date_heure, gaz, temperature, humidite)

alertes_air(id, date_heure, type_evenement ENUM('ALERTE','FIN_ALERTE'),
            gaz, seuil, temperature, humidite)

abonnes(id, uid_rfid UNIQUE, nom, prenom, immatriculation, actif, cree_le)

acces_abonnes(id, abonne_id, date_heure, sens ENUM('ENTREE','SORTIE'))
```

La table `places` est initialisée avec les 6 places vides (A1–A3, B1–B3).

### 4.3 Installer / mettre à jour la base

**Méthode 1 — script Python (recommandé)**

```bash
python importer_bdd_centrale.py
# ou avec le venv :
& "acces visiteur et paiement\server\.venv\Scripts\python.exe" importer_bdd_centrale.py
```

**Méthode 2 — phpMyAdmin** : ouvrir `http://localhost/phpmyadmin`, onglet
**Importer**, choisir `database_centrale_parking.sql`, **Exécuter**.

**Méthode 3 — Raspberry Pi (Linux)**

```bash
mysql -u root -p < database_centrale_parking.sql
```

### 4.4 Se connecter depuis chaque technologie

| Technologie | Bibliothèque | Cible |
|---|---|---|
| Flask (Python) | `pymysql` | base `parking` |
| Node.js (`serveur.js`) | `mysql2` (à installer) | base `parking` |
| PHP (`station_air`) | PDO MySQL | `DB_HOTE='127.0.0.1'`, `DB_NOM='parking'` |
| ESP32 | HTTP/JSON | passe par les serveurs, jamais la base directement |

### 4.5 Requêtes à montrer au jury

```sql
-- Places libres de la zone B
SELECT zone, numero FROM places WHERE zone = 'B' AND occupee = 0;

-- Nombre total de places libres
SELECT COUNT(*) AS libres FROM places WHERE occupee = 0;

-- 20 derniers mouvements de la zone B
SELECT date, numero, occupee FROM historique_places
WHERE zone = 'B' ORDER BY id DESC LIMIT 20;

-- Place la plus utilisée
SELECT numero, COUNT(*) AS nb_arrivees FROM historique_places
WHERE zone = 'B' AND occupee = 1
GROUP BY numero ORDER BY nb_arrivees DESC;

-- Recette du jour
SELECT SUM(montant_cents)/100 AS euros FROM tickets
WHERE DATE(paye_le) = CURDATE();

-- Dernier message affiché sur le panneau
SELECT date, texte FROM messages_panneau ORDER BY id DESC LIMIT 1;
```

Consultation rapide depuis le navigateur, serveur Flask lancé :

- `http://<serveur>:5000/api/etat` — places, véhicules présents, recette
- `http://<serveur>:5000/api/evenements` — journal récent
- `http://<serveur>:5000/api/sante` — état de la connexion MySQL

### 4.6 Ancienne base SQLite locale (Zone B, héritage)

`serveur.js` utilise encore **SQLite** dans `base.db` (module `node:sqlite`,
Node ≥ 22, aucun `npm install`). Trois tables : `places`, `historique`, `messages`
— mêmes rôles que `places`, `historique_places`, `messages_panneau`.
*Migration vers la base centrale : à faire (voir §6.5).*

Outils : **DB Browser for SQLite** (sqlitebrowser.org) pour parcourir/modifier,
ou `http://localhost:3000/api/base` pour voir le contenu en JSON.
**Fermer le serveur avant toute modification manuelle** du fichier.

Repartir de zéro : fermer le serveur, supprimer `base.db`, relancer — les 6 places
sont recréées vides. Garder une copie avant la soutenance.

---

## 5. Module « Accès visiteurs & paiement » (Mission 7)

### 5.1 Architecture

```
                 Wi-Fi / HTTP + JSON
  ┌──────────┐  ───────────────────────►  ┌──────────────────┐
  │  ESP32   │                            │  Serveur Flask   │
  │ clavier  │  ◄───────────────────────  │  (Pi / PC)       │
  │ 2 LCD    │   {ok, code, autorise…}    └────────┬─────────┘
  │ barrière │                                     │ SQL
  └──────────┘                            ┌────────▼─────────┐
  Navigateur client ─── /paiement ───────►│      MySQL       │
  Navigateur gérant ─── /dashboard ──────►│ tickets, ...     │
                                          └──────────────────┘
```

Cycle d'un ticket :

```
ENTRÉE     POST /api/entree            statut = en_cours
PAIEMENT   POST /api/paiement          statut = paye   (place libérée)
SORTIE     POST /api/sortie/verifier   statut = sorti  (barrière)
```

### 5.2 Installation du serveur

Prérequis : Python 3.10+, MySQL 8 ou MariaDB. Serveur et ESP32 sur le même
Wi-Fi **2,4 GHz**.

```powershell
cd "acces visiteur et paiement/server"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Création de la base et du compte applicatif :

```powershell
.\.venv\Scripts\python.exe init_db.py
```

(ou importer `database_centrale_parking.sql`, cf. §4.3)

### 5.3 Configuration `server/.env`

```powershell
copy .env.example .env
```

| Variable | Défaut | Rôle |
|---|---|---|
| `MYSQL_HOST` / `MYSQL_PORT` | `127.0.0.1` / `3306` | Serveur MySQL (sur la Pi : `10.255.78.147`) |
| `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_DB` | `parking` / `parking` / `parking` | Compte applicatif |
| `CAPACITE` | 20 | Nombre de places |
| `GRATUIT_MINUTES` | 15 | Seuil de gratuité |
| `DELAI_GRACE_MINUTES` | 15 | Délai pour sortir après paiement |
| `TARIF_HORAIRE_CENTS` | 200 | 2 € par heure entamée |
| `ACCELERATION_TEMPS` | 60 | 1 s réelle = 1 min de parking (`1` = temps réel) |
| `API_KEY` | vide | Clé partagée avec l'ESP32 (vide = contrôle désactivé) |

Si `.env` est absent, les valeurs par défaut de `config.py` s'appliquent.

### 5.4 Lancer et utiliser

```powershell
cd "acces visiteur et paiement/server"
.\.venv\Scripts\python.exe app.py
```

| URL | Public | Rôle |
|---|---|---|
| `/` | — | Accueil / explication de la chaîne IoT |
| `/paiement` | Client | Saisie du code, montant, encaissement simulé |
| `/paiement?code=4589` | Client | Pré-remplissage depuis le dashboard |
| `/dashboard` | Gérant | Places, véhicules, recette, historique (5 s) |

Scénario de démonstration :

1. `*` sur le clavier → ticket affiché **10 s** sur les deux écrans (volontaire).
2. Noter le code, ouvrir `/paiement`, le saisir → montant calculé, ticket « payé ».
3. Taper `code` + `#` → barrière ouverte, ticket « sorti ».
4. Re-taper le code → refus `DEJA_SORTI`.

### 5.5 API JSON

Les refus **métier** renvoient HTTP 200 avec `ok`/`autorise` à `false`.
Les erreurs techniques utilisent 400/401/503.

| Méthode | Route | Appelant | Réponse utile |
|---|---|---|---|
| `POST` | `/api/entree` | ESP32 | `{ok, ticket:{code}, places_libres, capacite}` |
| `POST` | `/api/sortie/verifier` | ESP32 | `{autorise, motif, montant_cents, duree_minutes}` |
| `GET` | `/api/ticket/<code>` | Caisse | `{ok, ticket}` + montant estimé |
| `POST` | `/api/paiement` | Caisse | `{ok, montant_cents, ticket}` |
| `POST` | `/api/sortie/forcer` | Dashboard | Clôture une sortie autorisée sans clavier |
| `POST` | `/api/parking/reinitialiser` | Dashboard | Sort tous les véhicules, libère les places |
| `GET` | `/api/etat` | Dashboard | Places, présents, recette, état borne |
| `GET` | `/api/historique?limit=30` | Dashboard | Dernières sorties (max 200) |
| `GET` | `/api/evenements?limit=10` | Dashboard | Journal récent (max 50) |
| `POST` | `/api/borne/heartbeat` | ESP32 | `{ip, rssi, uptime}` → `{ok, serveur}` |
| `GET` | `/api/sante` | Test | État de la connexion MySQL |

Motifs de refus : `PARKING_PLEIN`, `NON_PAYE` (dont `DELAI_DEPASSE`),
`DEJA_SORTI`, `TICKET_INCONNU`, `DEJA_PAYE`, `CODE_INVALIDE`,
`CLE_API_INVALIDE`, `BASE_INDISPONIBLE`.

```powershell
# Entrée
Invoke-RestMethod -Method Post -Uri http://localhost:5000/api/entree `
  -Headers @{ "X-API-Key" = "parking-2026" } `
  -ContentType "application/json" -Body "{}"

# Sortie
Invoke-RestMethod -Method Post -Uri http://localhost:5000/api/sortie/verifier `
  -Headers @{ "X-API-Key" = "parking-2026" } `
  -ContentType "application/json" -Body '{"code":"4589"}'
```

### 5.6 Règles métier

- Capacité : **20 places** (`CAPACITE`).
- **15 premières minutes gratuites** ; ensuite **2 € par heure entamée**.
- `ACCELERATION_TEMPS=60` : 15 s réelles = 15 min (gratuit), 60 s = 1 h (2 €).
- Une place n'est occupée que tant que le ticket est `en_cours` : **le paiement
  libère la place** et retire le ticket du dashboard ; son code reste valable à
  la sortie.
- Après paiement, **15 min de grâce** pour sortir. Au-delà, un supplément
  (tarif horaire) est exigé : `autorise=false`, `detail_motif=DELAI_DEPASSE`.
- Un ticket gratuit (≤ 15 min) peut sortir directement ; la sortie le clôture à 0 €.
- Vérifié : 15 min → 0 € ; 16 min → 2 € ; 60 min → 2 € ; 61 min → 4 €.

### 5.7 Firmware et câblage

| Élément | Broche / adresse |
|---|---|
| LCD sortie 20×4 (I²C) | SDA **21**, SCL **22**, adresse `0x27` |
| LCD entrée 16×2 (I²C) | SDA **32**, SCL **33**, adresse `0x27` |
| Clavier matriciel 4×3 | lignes **19, 18, 5, 4** ; colonnes **13, 12, 14** |
| Bouton d'entrée (option) | GPIO **26**, `INPUT_PULLUP` |
| Barrière (relais / LED) | GPIO **25** — `HIGH` = ouverture 3 s |
| Carte / port | ESP32 Dev Module, **COM6**, 115200 bauds |

`include/config.h` (déjà renseigné pour la Pi) :

```cpp
#define WIFI_SSID     "S22+"
#define WIFI_PASSWORD "btvq1514"
#define SERVEUR_URL   "http://10.255.78.147:5000"
#define API_KEY       "parking-2026"   // identique à API_KEY dans server/.env
```

```powershell
pio run -t upload
pio device monitor
```

Fonctionnement :

- `*` sans chiffre → **entrée** (`POST /api/entree`) : code affiché **10 s**,
  barrière 3 s. `*` avec chiffres → efface la saisie.
- `0–9` → code de sortie (4 chiffres max) ; `#` → `POST /api/sortie/verifier`.
  - `autorise:true` → durée + montant, ouverture barrière ;
  - `NON_PAYE` → montant à régler sur `/paiement` ;
  - `DEJA_SORTI`, `TICKET_INCONNU`, `CLE_API_INVALIDE` → messages dédiés.
- Aucun `delay()` long : machine à états ; Wi-Fi et barrière continuent pendant
  l'affichage. Reconnexion Wi-Fi automatique toutes les 10 s.
- **Heartbeat** : `POST /api/borne/heartbeat` au démarrage puis toutes les 30 s
  (IP, RSSI, uptime) — c'est ce qui allume la borne dans le dashboard.
- Serveur injoignable → entrée refusée (pas de mode hors-ligne, choix assumé).
- La barrière est pilotée par un niveau HIGH ; avec un servo, remplacer
  `digitalWrite` par `ESP32Servo` (déjà dans `lib_deps`).

### 5.8 Accès réseau depuis l'ESP32

1. `ipconfig` pour l'IP du serveur (ou `10.255.78.147` pour la Pi).
2. Ouvrir le pare-feu Windows (PowerShell **admin**) si le serveur est sur un PC :

   ```powershell
   New-NetFirewallRule -DisplayName "Parking Flask 5000" `
     -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow
   ```

3. Tester depuis un téléphone : `http://<ip>:5000/api/sante`.

### 5.9 Tests déjà réalisés

1. `pio run` → **SUCCESS** (RAM ≈ 14,5 %, Flash ≈ 72,7 %).
2. 15 scénarios d'intégration sur MariaDB temporaire (santé, clé API, entrée,
   consultation, sortie gratuite, refus `NON_PAYE`, paiement, double paiement,
   sortie après paiement, double sortie, ticket inconnu, dashboard, historique,
   parking plein).
3. Bug corrigé : `SUM(montant_cents)` sérialisé en chaîne JSON (conversion `int()`).
4. Base injoignable → `/api/etat` = 503 `BASE_INDISPONIBLE`.
5. `/api/sante` → `{"ok": true, "base": "connectee"}` sur MySQL XAMPP.
6. Syntaxe Python (`py_compile`) et JavaScript (`node --check`) validée.
7. Deux pages capturées en headless (Edge), IDs JavaScript vérifiés.
8. Cycle réel : entrée → `NON_PAYE` (200 cents) → paiement → sortie autorisée.
9. Heartbeat testé (`en_ligne=true`, IP/RSSI/âge affichés).
10. `src/main.cpp` réécrit en machine à états non bloquante ; ancienne version
    dans `backup/main_ancien_2026-11-09.cpp.bak`.

### 5.10 Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `Base MySQL est indisponible` | MySQL arrêté / mauvais `.env` | Démarrer MySQL, vérifier les identifiants |
| LCD « SERVEUR INJOIGNABLE » | IP erronée, pare-feu, Wi-Fi 5 GHz | Corriger `SERVEUR_URL`, ouvrir le port 5000 |
| `CLE API INVALIDE` | `API_KEY` différent | Même valeur dans `config.h` et `.env` |
| Dashboard vide | Aucun ticket en base | Faire une entrée avec `*` |
| Borne « Aucun signal » | Firmware non téléversé / IP erronée | Vérifier `config.h` et le moniteur série |
| Icônes/polices absentes | `static/vendor/` incomplet | Restaurer les fichiers (aucun CDN) |
| `python` introuvable | Pas dans le PATH | Réinstaller en cochant « Add to PATH » |
| `mysql` introuvable | Pas dans le PATH | Utiliser `init_db.py` ou ajouter `...\MySQL\bin` |

### 5.11 Limites et évolutions

- Paiement **simulé** (aucun débit réel).
- Un ticket par véhicule, plaque facultative.
- Pas de mode hors-ligne.
- Pistes : servo de barrière, lecteur RFID / plaque, sauvegarde MySQL,
  `systemd` sur la Pi, HTTPS + authentification du dashboard.

---

## 6. Module « Zone B & panneau » (Mission 4)

Serveur Node.js **local** (port 3000) + page `interface.html` + base SQLite
`base.db`, alimenté par un ESP32 équipé de 3 capteurs HC-SR04 et d'un écran
Grove LCD RGB.

### 6.1 Câblage

**Écran Grove LCD RGB** (4 fils repérés par la couleur) :

| Fil | Signal | ESP32 |
|---|---|---|
| jaune | SCL | **D22** |
| blanc | SDA | **D21** |
| rouge | VCC | **VIN** (5 V) |
| noir | GND | **GND** |

**Capteurs HC-SR04 :**

| Place | TRIG | ECHO | VCC | GND |
|---|---|---|---|---|
| B1 | **D5** | **D34** | 3V3 | GND |
| B2 | **D18** | **D35** | 3V3 | GND |
| B3 (PMR) | **D19** | **D32** | 3V3 | GND |

- L'écran **doit** être sur **VIN (5 V)** : en 3,3 V le rétroéclairage et l'I²C
  fonctionnent mais les caractères restent invisibles.
- Les capteurs restent en 3,3 V (ECHO sort en 3,3 V → aucun diviseur de tension).
- Tous les GND sont un seul point électrique (Wago ou ligne bleue de breadboard).

### 6.2 Réglages du code (sketch sur le PC de Noha)

```cpp
const int  NB_PLACES     = 3;       // nombre de capteurs réellement branchés
const bool LED_PRESENTES = false;   // true quand les LED + résistances sont câblées
```

Tant que `LED_PRESENTES = false`, le rétroéclairage sert de voyant :
**vert** = places libres, **rouge** = COMPLET, **orange** = serveur injoignable.

### 6.3 Lancer

1. Double-clic sur `LANCER_PARKING.bat` (ouvre `node serveur.js` puis
   `http://localhost:3000`). Laisser la fenêtre noire ouverte.
2. Téléverser le sketch de la zone B, moniteur série à **115200**.

Attendu : `PARKING BTS / Demarrage...`, `WiFi OK` + IP, puis le panneau vert
`Places libres: 6`. À chaque passage de main :
`Envoi place B1 (occupee) -> code HTTP 200`. À 6 places occupées : **COMPLET**
et écran rouge.

### 6.4 API (serveur.js)

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/` | Page `interface.html` |
| `POST` | `/api/place` | ESP32 : `{"zone":"B","place":2,"occupee":true}` |
| `GET` | `/api/panneau` | ESP32 : `{libres, complet, message}` |
| `POST` | `/api/message` | Interface : nouveau message (`≤ 40 car.`) |
| `GET` | `/api/etat` | Interface : places, libres, message, historique B |
| `GET` | `/api/historique?zone=B&limite=200` | Historique (max 1000) |
| `GET` | `/api/base` | Contenu brut des tables (contrôle) |

Le serveur écoute sur `0.0.0.0:3000` pour être joignable par l'ESP32.

### 6.5 Base et migration vers le centre

`serveur.js` écrit encore dans **SQLite** `base.db` (tables `places`,
`historique`, `messages`). Pour respecter l'Option A, il doit être migré vers
MySQL (`mysql2`) et les tables officielles `places`, `historique_places`,
`messages_panneau` (voir §4.4 et §8.1). C'est le principal reste-à-faire du module.

### 6.6 Ce qu'il reste à valider

- [ ] Les 3 capteurs branchés et `NB_PLACES = 3`
- [ ] 3 LED bicolores + 1 LED bleue (PMR) + 7 résistances 220 Ω, puis `LED_PRESENTES = true`
- [ ] Une breadboard pour câbler les LED
- [ ] Faire valider l'écran 16×2 par le prof (la feuille demande 20×4 ou MAX7219)
- [ ] Migrer `serveur.js` sur la base centrale `parking`

### 6.7 Dépannage

| Symptôme | Cause probable |
|---|---|
| Écran noir, aucune lueur | fil rouge pas sur VIN, ou noir pas sur GND |
| Écran allumé mais aucun texte | SDA/SCL inversés (jaune/blanc) |
| Couleurs OK mais aucun texte | fil rouge sur 3V3 au lieu de VIN |
| `WiFi KO` | hotspot en 5 GHz → activer « Maximiser la compatibilité » |
| `SERVEUR KO` malgré WiFi OK | `LANCER_PARKING.bat` non lancé, IP erronée |
| Rien au scanner I²C | fil rouge mal enfoncé sur VIN |
| Une place toujours libre | TRIG/ECHO inversés sur ce capteur |
| Compteur qui saute seul | capteurs trop proches, les écarter |

Deux sketches de test existent sur le Bureau : `test_ecran` (fait défiler les
couleurs) et `scan_i2c` (liste les adresses I²C qui répondent).

---

## 7. Module « Station Air » (Younes)

But : héberger la Station Air **directement sur la Pi**, pour que l'ESP32 envoie
ses mesures sans passer par le PC de Younes.

### 7.1 État

| Élément | État |
|---|---|
| Tables `mesures_air` / `alertes_air` dans `parking` | ✅ créées, vides |
| Flask Mission 7 sur `:5000` | ✅ ne pas toucher |
| Apache + PHP sur la Pi | ❌ à installer |
| Dossier `station_air/` sur la Pi | ❌ à déployer |

Chaîne actuelle : ESP32 → PHP sur le PC de Younes → MariaDB de la Pi.
Objectif : ESP32 → PHP sur la Pi → MariaDB de la Pi.

### 7.2 Contenu de `station_air/`

| Fichier | Rôle |
|---|---|
| `enregistrer.php` | Reçoit `cle`, `type`, `gaz`, `seuil`, `temp`, `hum` et écrit en base |
| `index.php` | Jauge de gaz, température, humidité, courbes, alertes, export CSV |
| `config.example.php` | Modèle à copier en `config.php` |
| `station_air.sql` | Ancien schéma local — **ne pas exécuter** |

`MESURE` → `mesures_air` ; `ALERTE` / `FIN_ALERTE` → `alertes_air`.
`CLE_SECRETE` doit être identique dans `config.php` et le code ESP32.

### 7.3 Déploiement sur la Pi

```bash
sudo apt update
sudo apt install -y apache2 php libapache2-mod-php php-mysql git
sudo systemctl enable --now apache2

cd ~
git clone https://github.com/Overallfall/Parking-.git || (cd ~/Parking- && git pull)

sudo mkdir -p /var/www/html/station_air
sudo cp ~/Parking-/station_air/enregistrer.php ~/Parking-/station_air/index.php /var/www/html/station_air/
sudo cp ~/Parking-/station_air/config.example.php /var/www/html/station_air/config.php
```

Configurer `/var/www/html/station_air/config.php` :

```php
const DB_HOTE = '127.0.0.1';
const DB_NOM  = 'parking';
const DB_USER = 'parking';          // compte de la base centrale
const DB_PASS = 'parking';
const CLE_SECRETE = '<clé ESP32>';  // fournie par Younes
```

```bash
cd /var/www/html/station_air
sudo sed -i "s/const DB_HOTE = '.*';/const DB_HOTE = '127.0.0.1';/" config.php
sudo sed -i "s/const DB_NOM  = '.*';/const DB_NOM  = 'parking';/" config.php
sudo nano config.php      # DB_USER, DB_PASS, CLE_SECRETE
grep "const " config.php
```

Utiliser les vraies tables (les anciens noms `mesures`/`alertes` sont des vues) :

```bash
sudo sed -i -E 's/\b(FROM|INTO) mesures\b/\1 mesures_air/g; s/\b(FROM|INTO) alertes\b/\1 alertes_air/g' enregistrer.php index.php
grep -nE "(FROM|INTO) (mesures|alertes)" enregistrer.php index.php   # doit finir par _air
php -l enregistrer.php && php -l index.php
```

Lien vers le dashboard central, dans `index.php` avant `<div class="conn">` :

```html
<a class="chip" href="http://10.255.78.147:5000/dashboard">← Dashboard central</a>
```

Droits et redémarrage :

```bash
sudo chown -R www-data:www-data /var/www/html/station_air
sudo chmod 640 /var/www/html/station_air/config.php
sudo ufw allow 80/tcp 2>/dev/null || true
sudo systemctl restart apache2
```

### 7.4 Tests

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost/station_air/            # 200
curl -s -d "cle=faux&type=MESURE&gaz=1" http://localhost/station_air/enregistrer.php   # Cle invalide
curl -s -d "cle=<CLE_SECRETE>&type=MESURE&gaz=300&seuil=500&temp=21.5&hum=45" http://localhost/station_air/enregistrer.php   # OK
mysql -u parking -p parking -e "SELECT * FROM mesures_air ORDER BY id DESC LIMIT 3;"
mysql -u parking -p parking -e "DELETE FROM mesures_air WHERE gaz=300 AND temperature=21.5 AND humidite=45;"
```

Depuis un PC sur `S22+` : `http://10.255.78.147/station_air/` doit afficher la page.

### 7.5 Côté ESP32 (chez Younes, Arduino IDE)

Une seule ligne à changer dans `sketch_oct12a_copy_20261111182158.ino` :

```cpp
const char* URL_SERVEUR = "http://10.255.78.147/station_air/enregistrer.php";
```

Carte **ESP32S3 Dev Module**, port **COM9**, puis Téléverser. L'ESP32 garde sa
page locale `http://192.168.4.1` en secours. Attendu : une ligne dans
`mesures_air` toutes les **10 s**, PC de Younes éteint.

### 7.6 Interdits

- ❌ Ne pas exécuter `station_air.sql` (il crée une base `station_air` séparée).
- ❌ Ne pas supprimer/recréer `parking` ni les tables des autres missions.
- ❌ Ne pas arrêter ni modifier le Flask du port 5000.
- ❌ Ne pas changer `CLE_SECRETE` sans changer aussi le code ESP32.
- ❌ Ne jamais pousser `config.php` (vrais mots de passe) sur GitHub.

### 7.7 Dépannage

| Symptôme | Cause probable |
|---|---|
| Page Apache par défaut / 404 | fichiers absents de `/var/www/html/station_air/` |
| « Impossible de lire la base » | mauvais `config.php` ou `php-mysql` absent |
| `enregistrer.php` → `Erreur base de donnees` | tables mal renommées (§7.3) ou droits MariaDB |
| L'ESP32 n'envoie rien | pas sur `S22+` (5 GHz ?) ou mauvaise `URL_SERVEUR` |
| Plus rien après redémarrage du téléphone | IP de la Pi changée : `hostname -I` puis mettre à jour l'ESP32 |

---

## 8. Consignes de reprise / agents IA

### 8.1 À ne pas casser

- **Affichage 10 s** du ticket à l'entrée : volontaire, ne pas raccourcir.
- La décision « payé » reste **côté serveur**, jamais sur l'ESP32.
- Interface et messages en **français** ; conserver le **thème sombre néon** et
  les ressources **locales** (aucun CDN).
- Compatibilité **MySQL et MariaDB** (XAMPP en dev).
- Ne pas versionner `server/.env` ni `server/.venv`, ni `config.php`.
- Ne pas modifier le brochage sans vérifier le câblage réel.

### 8.2 Adapter un module à l'infrastructure centrale

**Firmware ESP32 / Arduino** (`.ino`, `main.cpp`, `config.h`) :
1. Wi-Fi `S22+` / `btvq1514`.
2. Pointer vers la Pi : `http://10.255.78.147:5000/...` (Flask) ou
   `http://10.255.78.147/station_air/enregistrer.php` (Station Air).
3. Compiler/téléverser, vérifier au moniteur série (115200) : IP en
   `10.255.78.xxx` et code HTTP `200`.

**Serveur Node.js / Python** :
1. Remplacer SQLite/local par MySQL (`mysql2` ou `pymysql`) sur
   `10.255.78.147:3306`, base `parking`.
2. Adapter les requêtes aux tables officielles (§4.1).
3. Écouter sur `0.0.0.0` et un port libre ≠ `5000` et ≠ `80` (3000 ou 5001).

**Interface web** :
1. Thème sombre néon + ressources locales.
2. Lien vers le dashboard : `<a href="http://10.255.78.147:5000/dashboard">← Dashboard central</a>`.

**Vérification** : depuis l'appareil, tester `10.255.78.147`, puis provoquer une
action (badge, détection de place, mesure) et vérifier la ligne correspondante
dans `parking`.

### 8.3 Prochaines étapes par priorité

- **P0 (démo)** : téléverser le firmware Mission 7 avec la config de la Pi,
  tester depuis un téléphone, faire un cycle entrée → paiement → sortie réel ;
  déployer la Station Air sur la Pi (Apache manquant).
- **P1** : créer `server/.env` (clé API active), migrer `serveur.js` sur la base
  centrale, vérifier le dashboard sur téléphone, jeu de tickets de démonstration.
- **P2** : servo de barrière, RFID/plaque, `systemd` + sauvegarde MySQL,
  HTTPS + authentification du dashboard.

### 8.4 Prompt prêt à coller dans un assistant

```text
Je reprends un projet BTS CIEL « Parking intelligent » (ESP32 + Flask + MySQL +
Raspberry Pi). Lis le README.md à la racine du dépôt : il contient toute la
documentation (infrastructure, base `parking`, modules Mission 4 / 7 / Station Air).

Contexte : la Pi 10.255.78.147 héberge Flask sur :5000 et MariaDB (base
`parking`, compte parking/parking). Le firmware Mission 7 compile et pointe
déjà sur la Pi. L'affichage du ticket pendant 10 s à l'entrée est volontaire.
Le serveur Node.js de la zone B utilise encore SQLite (base.db) : sa migration
vers la base centrale est à faire.

Avant toute modification importante, explique-moi ce que tu vas changer et
pourquoi, sans casser le thème sombre néon ni les fonctionnalités existantes.
```

---

## 9. Aide-mémoire des commandes

```powershell
# --- Mission 7 : serveur Flask ---
cd "acces visiteur et paiement/server"
.\.venv\Scripts\python.exe app.py
Get-NetTCPConnection -LocalPort 5000 -State Listen
Stop-Process -Id <PID> -Force

# --- Mission 7 : firmware ---
cd "acces visiteur et paiement"
pio run
pio run -t upload
pio device monitor

# --- Zone B : serveur Node ---
node serveur.js          # http://localhost:3000
```

```bash
# --- Raspberry Pi : station air ---
sudo systemctl restart apache2
curl -s -o /dev/null -w "%{http_code}\n" http://localhost/station_air/
hostname -I
```

```bash
# --- Base centrale ---
python importer_bdd_centrale.py
mysql -u parking -p parking -e "SELECT zone, numero, occupee FROM places ORDER BY zone, numero;"
```
