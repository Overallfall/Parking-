# Parking intelligent — Accès visiteurs et paiement

Projet **BTS CIEL** : chaîne IoT complète autour d'un parking.

| Élément | Rôle |
|---|---|
| **ESP32** | Automate de terrain : clavier, écrans LCD, barrière, Wi-Fi |
| **Serveur Flask** | API JSON, calcul du tarif, encaissement, supervision |
| **MySQL** | Stockage des tickets et du journal d'événements |
| **Pages web** | Caisse client + tableau de bord gérant (thème sombre néon) |

---

## 1. Architecture

```
                 Wi-Fi / HTTP + JSON
  ┌──────────┐  ───────────────────────►  ┌──────────────────┐
  │  ESP32   │                            │  Serveur Flask   │
  │          │  ◄───────────────────────  │  (PC / Raspberry)│
  │ clavier  │   {ok, code, autorise…}    └────────┬─────────┘
  │ 2 LCD    │                                     │ SQL
  │ barrière │                            ┌────────▼─────────┐
  └──────────┘                            │      MySQL       │
                                          │ tickets          │
  Navigateur client ─── /paiement ───────►│ evenements       │
  Navigateur gérant ─── /dashboard ──────►└──────────────────┘
```

**Règle importante :** l'ESP32 commande la barrière localement, mais il ne
décide jamais qu'un ticket est payé. Cette décision appartient au serveur.
Sans cela, un utilisateur pourrait couper le Wi-Fi pour sortir gratuitement.

### Cycle de vie d'un ticket

```
ENTRÉE     POST /api/entree            statut = en_cours
PAIEMENT   POST /api/paiement          statut = paye
SORTIE     POST /api/sortie/verifier   statut = sorti
```

---

## 2. Arborescence

```
.
├── src/main.cpp              ← programme ESP32 (non bloquant)
├── include/config.h          ← Wi-Fi, adresse du serveur, clé API
├── backup/                   ← ancienne version locale du firmware (sans HTTP)
├── platformio.ini
└── server/
    ├── app.py                ← routes Flask + API JSON
    ├── parking.py            ← règles métier (tarif, codes, places)
    ├── db.py                 ← connexion MySQL
    ├── config.py             ← lecture du fichier .env
    ├── init_db.py            ← création de la base et des tables
    ├── schema.sql
    ├── requirements.txt
    ├── .env.example
    ├── templates/            ← pages HTML (Jinja)
    └── static/               ← CSS + JavaScript
        ├── style.css         ← compléments du thème sombre
        ├── common.js         ← statut global Flask + MySQL
        ├── paiement.js       ← clavier tactile, ticket, encaissement
        ├── dashboard.js      ← KPI, matrice, matériel, télémétrie
        └── vendor/           ← Tailwind, polices et icônes en local (hors ligne)
```

---

## 3. Mise en route du serveur

### 3.1 Prérequis

- **Python 3.10+**
- **MySQL 8** (MySQL Community Server, ou le MySQL fourni avec XAMPP/WAMP).
  MariaDB fonctionne aussi.

> Le serveur et l'ESP32 doivent être sur le **même réseau Wi-Fi 2,4 GHz**.
> L'ESP32 ne gère pas le Wi-Fi 5 GHz.

### 3.2 Installation

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

> Si PowerShell bloque l'activation du venv, utilise directement
> `.\.venv\Scripts\python.exe` devant chaque commande.

### 3.3 Création de la base

```powershell
.\.venv\Scripts\python.exe init_db.py
```

Le script demande le compte **admin MySQL** (`root`), crée :

- la base `parking` et les tables `tickets` / `evenements` / `borne_etat` ;
- un compte applicatif `parking` / `parking` (modifiable dans `.env`).

Alternative manuelle :

```powershell
mysql -u root -p < schema.sql
```

### 3.4 Configuration

```powershell
copy .env.example .env
```

Valeurs utiles dans `server/.env` :

| Variable | Défaut | Rôle |
|---|---|---|
| `CAPACITE` | 20 | Nombre de places |
| `GRATUIT_MINUTES` | 15 | Seuil de gratuité |
| `TARIF_HORAIRE_CENTS` | 200 | 2 € par heure entamée |
| `ACCELERATION_TEMPS` | 60 | 1 s réelle = 1 min de parking |
| `API_KEY` | `parking-2026` | Clé partagée avec l'ESP32 (vide = désactivée) |

`ACCELERATION_TEMPS=1` permet de repasser en temps réel pour la soutenance.

### 3.5 Lancement

```powershell
.\.venv\Scripts\python.exe app.py
```

- Caisse client : <http://localhost:5000/paiement>
- Supervision : <http://localhost:5000/dashboard>
- Accueil : <http://localhost:5000/>

L'interface reprend le design sombre « SmartParking BTS CIEL » (cyan `#4cd7f6`,
vert `#4edea3`, indigo `#c0c1ff`) mais affiche **les vraies données** MySQL :
aucun ticket ni capteur factice. Tailwind, les polices et les icônes Material
Symbols sont servis depuis `static/vendor/`, donc les pages fonctionnent sans
connexion Internet. La pastille en haut à droite interroge `/api/sante` toutes
les 10 s ; le dashboard se rafraîchit toutes les 5 s (mode Auto) et affiche
l'état réel de la borne ESP32 via son heartbeat.

### 3.6 Accès depuis l'ESP32

1. Trouver l'adresse IP locale du PC :

   ```powershell
   ipconfig
   ```

   Exemple : `192.168.1.50`.

2. Autoriser le port 5000 dans le pare-feu Windows (PowerShell **admin**) :

   ```powershell
   New-NetFirewallRule -DisplayName "Parking Flask 5000" `
     -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow
   ```

3. Vérifier depuis un navigateur ou un téléphone :
   `http://192.168.1.50:5000/api/sante`

---

## 4. Configuration et téléversement de l'ESP32

Éditer `include/config.h` :

```cpp
#define WIFI_SSID     "TON_RESEAU_WIFI"
#define WIFI_PASSWORD "TON_MOT_DE_PASSE"
#define SERVEUR_URL   "http://192.168.1.50:5000"
#define API_KEY       "parking-2026"   // identique à server/.env
```

Puis :

```powershell
pio run -t upload
pio device monitor
```

### Câblage utilisé

| Élément | Broche |
|---|---|
| LCD sortie 20×4 (I²C) | SDA 21, SCL 22 |
| LCD entrée 16×2 (I²C) | SDA 32, SCL 33 |
| Clavier 4×3 | lignes 19/18/5/4, colonnes 13/12/14 |
| Bouton d'entrée | GPIO 26 (INPUT_PULLUP) |
| Barrière (relais) | GPIO 25 (HIGH = ouverture 3 s) |

> La barrière est pilotée par un niveau HIGH sur GPIO 25. Avec un servo,
> remplacer `digitalWrite` par la bibliothèque `ESP32Servo`.

---

## 5. Utilisation (scénario de démonstration)

1. **Entrée** : appuyer sur `*` (ou sur le bouton).
   Le ticket s'affiche **10 secondes** sur les deux écrans.
   → noter le code, par exemple `4589`.
2. **Caisse** : ouvrir `/paiement`, saisir `4589`.
   Le serveur calcule la durée et le montant, puis le ticket passe à « payé ».
3. **Sortie** : taper `4589` puis `#` sur le clavier.
   → la barrière s'ouvre et le ticket passe à « sorti ».
4. **Contrôle** : le ticket `4589` est maintenant refusé
   (`TICKET DEJA SORTI`).
5. **Supervision** : `/dashboard` affiche places libres, véhicules présents,
   montants et historique, rafraîchis toutes les 5 s.

Avec `ACCELERATION_TEMPS=60` : 15 s réelles = 15 min (gratuit),
60 s réelles = 1 h (2 €), 61 s = 2 h entamées (4 €).

---

## 6. API JSON

Toutes les réponses sont en JSON. Les refus métier sont renvoyés en HTTP 200
avec un indicateur `ok` / `autorise` à `false` (plus simple pour l'ESP32).

| Méthode | Route | Appelant | Description |
|---|---|---|---|
| `POST` | `/api/entree` | ESP32 | Crée un ticket, renvoie `code` et `places_libres` |
| `POST` | `/api/sortie/verifier` | ESP32 | Autorise ou refuse l'ouverture |
| `GET` | `/api/ticket/<code>` | Page caisse | Détail + montant estimé |
| `POST` | `/api/paiement` | Page caisse | Passe le ticket à `paye` |
| `GET` | `/api/etat` | Dashboard | Places, présents, recette du jour, état de la borne |
| `GET` | `/api/historique` | Dashboard | Dernières sorties |
| `GET` | `/api/evenements` | Dashboard | Journal récent (console de télémétrie) |
| `POST` | `/api/borne/heartbeat` | ESP32 | Signe de vie (IP, RSSI, uptime) toutes les 30 s |
| `GET` | `/api/sante` | Test | Vérifie la connexion MySQL |

Exemples PowerShell :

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

---

## 7. Points techniques à présenter au jury

- **Chaîne IoT complète** : acquisition (clavier) → transmission (Wi-Fi/HTTP)
  → stockage (MySQL) → restitution (HTML/JS).
- **Séparation terrain / système d'information** : l'ESP32 est un automate,
  le serveur est la source de vérité.
- **Sécurité** : clé API partagée, statut « payé » non modifiable depuis la borne.
- **Robustesse** : aucune fonction `delay()` longue dans la boucle ; le ticket
  reste affiché 10 s tout en laissant le Wi-Fi et la barrière fonctionner.
- **Traçabilité** : table `evenements` (entrées, paiements, sorties, refus),
  restituée en direct dans la console du dashboard.
- **Supervision matérielle** : heartbeat ESP32 (`borne_etat`) pour distinguer
  une borne réellement connectée d'un simple historique en base.
- **Tarification paramétrable** dans `.env`, sans recompiler l'ESP32.

---

## 8. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `Base MySQL est indisponible` | MySQL arrêté / mauvais `.env` | Démarrer MySQL, vérifier les identifiants |
| LCD « SERVEUR INJOIGNABLE » | IP erronée, pare-feu, Wi-Fi 5 GHz | Corriger `SERVEUR_URL`, ouvrir le port 5000 |
| `CLE API INVALIDE` sur le LCD | `API_KEY` différent | Même valeur dans `config.h` et `.env` |
| Le dashboard reste vide | Aucun ticket en base | Faire une entrée avec `*` |
| Borne ESP32 « Aucun signal » | Firmware non téléversé / IP ou Wi-Fi erroné | Vérifier `include/config.h`, le moniteur série et le heartbeat |
| Icônes ou polices absentes | Dossier `static/vendor/` incomplet | Restaurer les fichiers téléchargés (aucun CDN requis) |
| `python` introuvable | Python absent du PATH | Réinstaller Python en cochant « Add to PATH » |
| `mysql` introuvable | MySQL absent du PATH | Utiliser `init_db.py`, ou ajouter `C:\Program Files\MySQL\MySQL Server 8.0\bin` au PATH |

---

## 9. Limites assumées (et pistes d'évolution)

- Paiement **simulé** (aucun débit réel) : c'est la borne de caisse du projet.
- Un seul ticket par véhicule, sans plaque obligatoire.
- Pas de mode hors-ligne : si le serveur tombe, l'entrée est refusée
  (choix de cohérence : un ticket non enregistré ne pourrait pas être payé).
- Évolutions possibles : servo de barrière, lecteur RFID, sauvegarde MySQL,
  déploiement du serveur sur Raspberry Pi avec `systemd`.
