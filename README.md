# SmartParking

Système de parking connecté : gestion des entrées/sorties, paiement et supervision
en temps réel.

Un ESP32 équipé d'un clavier, de deux écrans LCD et d'une barrière sert de borne
de terrain. Un serveur Flask centralise les tickets dans une base MySQL, calcule
les tarifs et expose deux interfaces web : une caisse pour les visiteurs et un
tableau de bord pour le gérant. Le projet regroupe aussi la détection d'occupation
des places de la zone B et une station de surveillance de la qualité de l'air.

---

## Fonctionnalités

- **Entrée** — un ticket à 4 chiffres est créé par le serveur et affiché 10 secondes
  sur les écrans ; la barrière s'ouvre.
- **Paiement** — la caisse calcule le montant (15 premières minutes gratuites,
  puis 2 € par heure entamée), encaisse et libère immédiatement la place.
- **Sortie** — le visiteur saisit son code puis `#` ; le serveur seul décide
  d'ouvrir la barrière, après vérification du paiement (15 min de grâce).
- **Supervision** — places disponibles, véhicules présents, recette du jour,
  historique, journal des événements et état de la borne (heartbeat).
- **Zone B** — état temps réel des places B1–B3, messages sur le panneau d'entrée
  et historique d'occupation.
- **Station Air** — relevés de gaz, température et humidité, courbes, alertes et
  export CSV.
- **Abonnés RFID** — validation des badges, contrôle de la validité de l'abonnement
  et journal des passages.

---

## Architecture

```
  ESP32 (clavier, LCD, barrière)
        │  HTTP / JSON
        ▼
  Serveur Flask ────── MySQL (base centrale)
        ▲
        │  navigateur
  ┌─────┴─────────────────────┐
  │  /paiement   /dashboard    │
  │  Caisse      Supervision   │
  └───────────────────────────┘
```

L'ESP32 est un automate : il commande la barrière, mais ne décide jamais qu'un
ticket est payé. Cette décision appartient au serveur, sinon il suffirait de
couper le Wi-Fi pour sortir gratuitement.

---

## Technologies

| Élément | Technologie |
|---|---|
| Bornes de terrain | ESP32, Arduino / PlatformIO |
| Capteurs de places | HC-SR04, écran LCD I²C, servomoteur |
| Serveur applicatif | Python, Flask, PyMySQL |
| Base de données | MySQL / MariaDB |
| Interfaces web | HTML, Tailwind (local), JavaScript |
| Station Air | PHP, Apache |

---

## Structure du dépôt

```
.
├── database_centrale_parking.sql     Schéma complet de la base centrale
├── importer_bdd_centrale.py          Import automatique du schéma
│
├── acces visiteur et paiement/       Borne visiteurs (firmware + serveur Flask)
│   ├── platformio.ini
│   ├── include/                      Configuration du firmware
│   ├── src/main.cpp                  Firmware (machine à états non bloquante)
│   ├── lib/                          Bibliothèque LCD locale
│   └── server/
│       ├── app.py                    Routes Flask et API JSON
│       ├── zoneb.py                  Zone B : places, panneau, historique
│       ├── parking.py                Règles métier (tarifs, codes, places)
│       ├── db.py                     Accès MySQL
│       ├── schema.sql
│       └── templates/ + static/      Caisse, dashboard et page Zone B
│
├── capteur_voiture/                  Zone B (ESP32, intégrée au serveur central)
│   ├── arduino/                      Programmes ESP32 (principal + secours)
│   ├── serveur.js                    Serveur local hors ligne (port 3000)
│   ├── interface.html                Page de supervision hors ligne
│   ├── docs/                         Documentation de la base locale
│   └── tests/                        Programmes de test du matériel
│
├── Entrer Parking/                   Barrière d'entrée des abonnés (RFID)
│   ├── esp32/                        Programme ESP32 (RC522 + servomoteur)
│   └── server/                       Serveur Flask des abonnés
│
└── station_air/                      Station qualité de l'air (PHP)
    ├── enregistrer.php               Réception des mesures ESP32
    ├── index.php                     Page web (jauges, courbes, alertes)
    └── config.example.php            Modèle de configuration
```

---

## Démarrage rapide

### Serveur Flask

```powershell
cd "acces visiteur et paiement/server"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

copy .env.example .env      # puis renseigner les accès MySQL
.\.venv\Scripts\python.exe init_db.py
.\.venv\Scripts\python.exe app.py
```

Pages : `/` (accueil), `/paiement` (caisse), `/dashboard` (supervision),
`/zoneb` (places B1–B3 et panneau d'entrée).

### Firmware ESP32

1. Copier `include/secrets.example.h` en `include/secrets.h`.
2. Y renseigner le Wi-Fi, l'adresse du serveur et la clé API.
3. Téléverser :

```powershell
cd "acces visiteur et paiement"
pio run -t upload
pio device monitor
```

### Base de données

```bash
python importer_bdd_centrale.py
# ou : mysql -u root -p < database_centrale_parking.sql
```

---

## Configuration et déploiement

Les paramètres d'exploitation (réseau, adresses, identifiants, procédures de
déploiement sur la Raspberry Pi, dépannage) sont volontairement **hors du dépôt** :
ils sont regroupés dans `INFOS_INTERNES.md`, distribué uniquement à l'équipe.

Fichiers ignorés par Git, à créer localement :

| Fichier | Contenu |
|---|---|
| `acces visiteur et paiement/server/.env` | Accès MySQL et réglages du parking |
| `acces visiteur et paiement/include/secrets.h` | Wi-Fi, adresse serveur, clé API |
| `station_air/config.php` | Accès à la base pour la Station Air |
| `INFOS_INTERNES.md` | Documentation d'exploitation interne |

> Ne jamais commiter de mot de passe, d'adresse IP privée ou de clé API.
> Le schéma SQL, le code applicatif et les modèles `.example` suffisent à
> comprendre et reproduire le projet.

---

## Règles métier

- Capacité : 20 places.
- 15 premières minutes gratuites, puis 2 € par heure entamée.
- La place est libérée dès le paiement ; 15 minutes de grâce pour sortir.
- Un ticket gratuit peut sortir directement.
- Accélération du temps configurable pour les démonstrations.
- Refus renvoyés par l'API : `PARKING_PLEIN`, `NON_PAYE`, `DEJA_SORTI`,
  `TICKET_INCONNU`, `CODE_INVALIDE`, `CLE_API_INVALIDE`.
