# Passage de relais — Parking intelligent (BTS CIEL)

> Document de reprise destiné à Claude (ou à tout autre assistant).
> Dernière mise à jour : **9 novembre 2026**.
> Projet PlatformIO + serveur Flask + MySQL, réalisé dans le cadre du BTS CIEL.

---

## 1. Le projet en une phrase

Un parking connecté : l'**ESP32** gère les bornes (clavier, 2 écrans LCD, barrière),
le **serveur Flask** centralise les tickets dans **MySQL**, la **page caisse** permet
au client de payer, et le **dashboard** donne au gérant une vue temps réel.

**Principe non négociable :** l'ESP32 commande la barrière, mais ne décide **jamais**
qu'un ticket est payé. Le statut « payé » vient uniquement du serveur.

---

## 2. État actuel — ce qui fonctionne

| Élément | État |
|---|---|
| Firmware ESP32 | ✅ compile (`pio run` : SUCCESS, RAM 14,5 %, Flash 72,7 %) |
| Configuration Wi-Fi / IP de l'ESP32 | ❌ **pas encore renseignée** (placeholders dans `include/config.h`) |
| Firmware téléversé sur la carte | ❌ pas encore (à faire par l'utilisateur) |
| Serveur Flask | ✅ tourne actuellement sur le port 5000 (PID à vérifier avec `Get-NetTCPConnection`) |
| Base MySQL XAMPP | ✅ `parking` créée, compte `parking` créé, tables vides (0 ticket) |
| Page caisse `/paiement` | ✅ répond en HTTP 200, thème sombre néon |
| Dashboard `/dashboard` | ✅ répond en HTTP 200, thème sombre néon |
| API testée de bout en bout | ✅ 15 scénarios sur MariaDB temporaire + cycle réel sur MySQL XAMPP |
| Connexion Flask ↔ MySQL XAMPP | ✅ testée (`/api/sante` → `{"ok": true}`) |
| Heartbeat ESP32 | ✅ endpoint testé, affiché dans « Statut Matériel » |
| Rendu des deux pages | ✅ vérifié par capture headless (ticket chargé, matrice, console) |

**Important :** l'affichage du ticket pendant **10 secondes** à l'entrée est
**volontaire** (temps de recopie du code). Il est non bloquant (machine à états,
pas de `delay(10000)`). **Ne pas le raccourcir ou le supprimer sans demander à
l'utilisateur.**

---

## 3. Architecture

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

Cycle de vie d'un ticket :

```
ENTRÉE     POST /api/entree            statut = en_cours
PAIEMENT   POST /api/paiement          statut = paye
SORTIE     POST /api/sortie/verifier   statut = sorti + barrière
```

---

## 4. Matériel et brochage

| Élément | Broche / adresse |
|---|---|
| LCD sortie 20×4 (I²C, bus 0) | SDA **21**, SCL **22**, adresse `0x27` |
| LCD entrée 16×2 (I²C, bus 1) | SDA **32**, SCL **33**, adresse `0x27` |
| Clavier matriciel 4×3 | lignes **19, 18, 5, 4** ; colonnes **13, 12, 14** |
| Bouton d'entrée (optionnel) | GPIO **26**, `INPUT_PULLUP` |
| Barrière (relais / LED) | GPIO **25** — `HIGH` = ouverture pendant 3 s |
| Carte | ESP32 Dev Module, port série `COM6` |

> La barrière est pilotée par un simple niveau HIGH. Pour un servo, remplacer
> `digitalWrite` par `ESP32Servo` (non installé actuellement).

---

## 5. Pile technique

- **Firmware** : Arduino / PlatformIO, `espressif32`, `Keypad 3.1.1`,
  `ArduinoJson 7.4.3`, `HTTPClient`, `WiFi`.
- **Serveur** : Python 3.12, Flask 3.1.3, PyMySQL 2.2.8, python-dotenv.
- **Base** : MySQL / MariaDB (XAMPP), port 3306.
- **Front** : HTML/Jinja, Tailwind compilé/servi en local (`static/vendor/`),
  polices Inter / JetBrains Mono / Plus Jakarta Sans et icônes Material Symbols
  également en local. Aucun CDN : fonctionne hors ligne.
- **Design** : maquette sombre fournie dans `Site/` (`1.html` = caisse,
  `code.html` = cockpit). Les placeholders de la maquette (tickets factices,
  capteurs HC-SR04, MQTT) ont été remplacés par les vraies données Flask/MySQL.
- Pas de dépôt Git initialisé.

---

## 6. Arborescence utile

```
.
├── README.md                     ← documentation complète du projet
├── HANDOFF_CLAUDE.md             ← ce fichier
├── platformio.ini
├── include/config.h              ← Wi-Fi + IP serveur + clé API (À REMPLIR)
├── src/main.cpp                  ← firmware complet (machine à états)
├── backup/main_ancien_2026-11-09.cpp.bak  ← ancienne version locale (sans HTTP)
└── server/
    ├── .venv/                    ← environnement Python déjà créé
    ├── app.py                    ← routes Flask + API
    ├── parking.py                ← règles métier (tarif, codes, places)
    ├── db.py                     ← connexion MySQL par requête
    ├── config.py                 ← lecture .env + valeurs par défaut
    ├── init_db.py                ← création base/tables/compte (interactif)
    ├── schema.sql
    ├── requirements.txt
    ├── .env.example              ← modèle de configuration
    ├── templates/                ← base, index, dashboard, paiement, erreur (thème sombre)
    └── static/                   ← style.css, common.js, dashboard.js, paiement.js
        └── vendor/               ← Tailwind, polices et icônes en local
```

**Fichiers à lire en premier :** `README.md`, `server/app.py`, `server/parking.py`,
`src/main.cpp`, `include/config.h`.

---

## 7. État réel de la base MySQL

- MySQL est fourni par **XAMPP** et tourne sur `127.0.0.1:3306`.
- **Apache ne sert à rien** pour ce projet : il peut être arrêté.
- `root` XAMPP : **mot de passe vide** (configuration par défaut).
- Base créée : `parking`.
- Compte applicatif créé : `parking` / `parking`, hôte `%`.
- Tables : `tickets`, `evenements` et `borne_etat` (voir `server/schema.sql`).
- Contenu actuel : **0 ticket**.
- Le fichier **`server/.env` n'existe pas** : Flask utilise donc les valeurs par
  défaut de `config.py` (3306, `parking`/`parking`, `parking`, capacité 20,
  15 min gratuites, 2 €/h, accélération 60).
- Conséquence : `API_KEY` est **vide** côté serveur → la clé envoyée par l'ESP32
  (`parking-2026`) n'est **pas contrôlée** actuellement. Pour l'activer :
  copier `.env.example` en `.env`, puis **redémarrer Flask**.

Schéma simplifié :

```sql
tickets(id, code CHAR(4), plaque, entree, sortie, paye_le,
        montant_cents, statut ENUM('en_cours','paye','sorti'),
        cree_le, maj_le)

evenements(id, type, ticket_id, code, message, cree_le)

borne_etat(id = 1, derniere_vue, ip, rssi, uptime_s)
```

---

## 8. Lancer / arrêter le serveur

```powershell
cd "C:\Users\S1CIELA\Documents\PlatformIO\Projects\Acces visiteurs et paiement\server"
.\.venv\Scripts\python.exe app.py
```

Attendu :

```
* Running on http://0.0.0.0:5000
```

Vérifier qu'il tourne :

```powershell
Get-NetTCPConnection -LocalPort 5000 -State Listen
```

Le tuer si besoin (remplacer l'ID) :

```powershell
Stop-Process -Id 10692 -Force
```

> MySQL XAMPP doit rester démarré. Flask peut être arrêté/relancé sans risque.

---

## 9. Pages web

| URL | Public | Rôle |
|---|---|---|
| `/` | — | Page d'accueil / explication de la chaîne IoT |
| `/paiement` | Client | Saisie du code, calcul du montant, encaissement simulé |
| `/paiement?code=4589` | Client | Pré-remplissage depuis le dashboard |
| `/dashboard` | Gérant | Places libres, véhicules présents, recette, historique (5 s) |

Le dashboard s'appuie sur `GET /api/etat`, `GET /api/historique`, `GET /api/evenements`
et `GET /api/sante`. Il affiche :

- 4 KPI (places libres, véhicules présents, tickets à encaisser, recette du jour) ;
- le tableau des véhicules présents avec lien direct vers la caisse ;
- la matrice réelle des 20 places (aucune place factice) ;
- le statut matériel : Flask, MySQL, **heartbeat de la borne ESP32** (vert si vu
  il y a moins de 90 s, orange sinon) et barrière GPIO 25 ;
- les dernières sorties du jour et la console du journal `evenements`.

Le mode **Auto** rafraîchit toutes les 5 s ; **Manuel** suspend l'auto-refresh
(le bouton « Rafraîchir » reste actif). La caisse propose un clavier tactile,
un justificatif digital, une modale de confirmation et un encaissement simulé.

---

## 10. Contrat API

Les refus **métier** sont renvoyés en **HTTP 200** avec `ok` / `autorise` à `false`
(choix volontaire pour simplifier le client ESP32). Les erreurs techniques
(JSON invalide, base indisponible, clé API) utilisent 400/401/503.

| Méthode | Route | Appelant | Réponse utile |
|---|---|---|---|
| `POST` | `/api/entree` | ESP32 | `{ok, ticket:{code}, places_libres, capacite}` |
| `POST` | `/api/sortie/verifier` | ESP32 | `{autorise, motif, montant_cents, duree_minutes}` |
| `GET` | `/api/ticket/<code>` | Caisse | `{ok, ticket}` avec montant estimé |
| `POST` | `/api/paiement` | Caisse | `{ok, montant_cents, ticket}` |
| `GET` | `/api/etat` | Dashboard | places, présents, recette, `borne` |
| `GET` | `/api/historique` | Dashboard | 30 dernières sorties |
| `GET` | `/api/evenements` | Dashboard | journal récent (max 50) |
| `POST` | `/api/borne/heartbeat` | ESP32 | `{ip, rssi, uptime}` → `{ok, serveur}` |
| `GET` | `/api/sante` | Test | état de la connexion MySQL |

Motifs de refus : `PARKING_PLEIN`, `NON_PAYE`, `DEJA_SORTI`,
`TICKET_INCONNU`, `DEJA_PAYE`, `CODE_INVALIDE`, `CLE_API_INVALIDE`,
`BASE_INDISPONIBLE`.

Exemples :

```powershell
# Entrée (avec .env : ajouter -Headers @{ "X-API-Key" = "parking-2026" })
Invoke-RestMethod -Method Post -Uri http://localhost:5000/api/entree `
  -ContentType "application/json" -Body "{}"

# Sortie
Invoke-RestMethod -Method Post -Uri http://localhost:5000/api/sortie/verifier `
  -ContentType "application/json" -Body '{"code":"4589"}'
```

---

## 11. Règles métier

- Capacité : **20 places** (`.env` / `CAPACITE`).
- **15 premières minutes gratuites** (`GRATUIT_MINUTES`).
- Ensuite **2 € par heure entamée** (`TARIF_HORAIRE_CENTS=200`).
- `ACCELERATION_TEMPS=60` : **1 seconde réelle = 1 minute de parking**
  (donc 1 minute réelle = 1 heure de parking).
  `ACCELERATION_TEMPS=1` = temps réel.
- Un véhicule occupe une place tant que son ticket n'est pas `sorti`
  (donc un ticket `paye` occupe encore la place).
- Un ticket gratuit (≤ 15 min) peut sortir directement sans passer par la caisse ;
  la sortie le clôture avec un montant de 0 €.
- Vérifié : 15 min → 0 € ; 16 min → 2 € ; 60 min → 2 € ; 61 min → 4 €.

---

## 12. Fonctionnement du firmware

- `*` sans chiffre saisi → **entrée** : `POST /api/entree`, affichage du code
  **10 secondes** sur les deux écrans, ouverture barrière 3 s.
- `*` avec des chiffres saisis → efface la saisie.
- `0–9` → saisie du code à la sortie (4 chiffres max).
- `#` → `POST /api/sortie/verifier`.
  - `autorise: true` → affichage durée/montant + ouverture barrière.
  - `NON_PAYE` → affiche le montant, invite à payer sur la caisse web.
  - `DEJA_SORTI`, `TICKET_INCONNU`, `CLE_API_INVALIDE` → messages dédiés.
- Pendant un message, le clavier est ignoré (volontaire pour la recopie),
  mais le Wi-Fi et la fermeture de barrière continuent (aucun `delay` long).
- Reconnexion Wi-Fi automatique toutes les 10 s en arrière-plan.
- **Heartbeat** : `POST /api/borne/heartbeat` au démarrage puis toutes les 30 s
  (IP, RSSI, uptime). C'est ce qui allume réellement la borne dans le dashboard.
- En cas de serveur injoignable : entrée refusée (choix assumé : un ticket non
  enregistré ne pourrait pas être payé). Pas de mode hors-ligne.
- Toutes les réponses JSON sont parsées même si le code HTTP n'est pas 2xx.

---

## 13. Tests déjà réalisés

1. `pio run` → **SUCCESS** (RAM 14,5 %, Flash 72,7 %).
2. Tests d'intégration sur une **MariaDB temporaire isolée** (port 3307,
   supprimée ensuite) — 15 scénarios :
   santé, clé API, entrée, consultation, sortie gratuite, refus `NON_PAYE`,
   paiement, double paiement, sortie après paiement, double sortie, ticket
   inconnu, dashboard, historique, parking plein.
3. Bug corrigé : `SUM(montant_cents)` renvoyait un `Decimal` sérialisé en chaîne
   JSON → conversion `int()` dans `app.py`.
4. Base injoignable : `/api/etat` → **503 `BASE_INDISPONIBLE`**.
5. Connexion réelle à MySQL XAMPP : `/api/sante` → `{"ok": true, "base": "connectee"}`.
6. Syntaxe Python (`py_compile`) et JavaScript (`node --check`) validée.
7. Nouveau design : deux pages capturées en headless (Edge), IDs JavaScript
   vérifiés, ticket chargé (montant + TVA), matrice P01 occupée, journal affiché.
8. Cycle réel sur MySQL XAMPP : entrée → attente 16 s → `NON_PAYE` (200 cents)
   → paiement → sortie autorisée. Données de test supprimées après coup.
9. Heartbeat testé : `en_ligne=true`, IP/RSSI/âge affichés ; ligne de test
   supprimée ensuite.
10. `src/main.cpp` réécrit (machine à états non bloquante, Wi-Fi/HTTP/JSON,
    ticket 10 s, heartbeat). L'ancienne version locale (20 s, sans réseau) est
    conservée dans `backup/main_ancien_2026-11-09.cpp.bak`.

---

## 14. Réseau — ce qu'il reste à faire

Adresses actuelles du PC :

| Interface | IP |
|---|---|
| Wi-Fi | `10.204.200.152` |
| Ethernet 2 | `192.168.67.4` |

**`include/config.h` est encore en placeholder :**

```cpp
#define WIFI_SSID     "TON_RESEAU_WIFI"
#define WIFI_PASSWORD "TON_MOT_DE_PASSE"
#define SERVEUR_URL   "http://192.168.1.50:5000"   // ← à remplacer
#define API_KEY       "parking-2026"
```

À faire :

1. Choisir l'interface utilisée par l'ESP32 (même Wi-Fi 2,4 GHz → `10.204.200.152`).
2. Renseigner SSID / mot de passe / `SERVEUR_URL`.
3. Ouvrir le port 5000 (PowerShell admin) :

   ```powershell
   New-NetFirewallRule -DisplayName "Parking Flask 5000" `
     -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow
   ```

4. Tester depuis un téléphone sur le même réseau :
   `http://10.204.200.152:5000/api/sante`.
   ⚠️ Le réseau `10.204.x.x` peut isoler les clients (réseau d'établissement).
   Si le téléphone ne répond pas, utiliser un partage de connexion et refaire
   `ipconfig` (l'IP change).
5. `pio run -t upload` puis `pio device monitor`.
6. Test complet : `*` → noter le code → payer sur `/paiement` → `code#` → barrière.

---

## 15. Prochaines étapes suggérées (par priorité)

**P0 — indispensable pour la démo**
- Renseigner `include/config.h` et téléverser.
- Vérifier l'accès réseau depuis le téléphone.
- Faire un cycle entrée → paiement → sortie réel.

**P1 — finition**
- Créer `server/.env` (copie de `.env.example`) puis redémarrer Flask pour
  activer `API_KEY` et figer les paramètres.
- Ajouter quelques tickets de démonstration / un script de *seed* si besoin.
- Vérifier le rendu du dashboard sur téléphone.

**P2 — évolutions possibles**
- Servo de barrière (`ESP32Servo`) au lieu du relais.
- Lecteur RFID / saisie de plaque pour identifier le véhicule.
- Déploiement Raspberry Pi + service `systemd` + sauvegarde MySQL.
- HTTPS / authentification du dashboard (actuellement ouvert).
- Mode hors-ligne avec cache local (actuellement refusé volontairement).

---

## 16. Contraintes à respecter

- **Ne pas supprimer l'affichage 10 s** du ticket à l'entrée (demande explicite).
- **Ne pas déplacer la décision « payé »** vers l'ESP32.
- Interface et messages en **français**.
- Garder la compatibilité **MySQL et MariaDB** (XAMPP).
- Ne pas versionner `server/.env` ni `server/.venv`.
- Ne pas modifier le brochage sans vérifier le câblage réel.
- Le projet n'est pas sous Git : éviter les opérations destructrices.

---

## 17. Prompt à coller dans Claude

```text
Je reprends un projet BTS CIEL « Parking intelligent » (ESP32 + Flask + MySQL).
Lis le fichier HANDOFF_CLAUDE.md à la racine du projet, puis les fichiers
README.md, server/app.py, server/parking.py, src/main.cpp et include/config.h.

Contexte : le serveur Flask tourne sur le port 5000, MySQL XAMPP sur 3306,
la base `parking` et le compte `parking`/`parking` sont créés. Le firmware
compile mais include/config.h contient encore les placeholders Wi-Fi/IP.
L'affichage du ticket pendant 10 secondes à l'entrée est volontaire : ne le
supprime pas.

Aide-moi à terminer la mise en route : renseigner l'IP du serveur, tester
l'accès depuis le téléphone, téléverser le firmware, puis valider le cycle
entrée → paiement → sortie. Avant toute modification importante, explique-moi
ce que tu vas changer et pourquoi.
```
