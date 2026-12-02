# Entrer Parking — Mission 1 : barrière d'entrée des abonnés (RFID)

Projet SmartParking — parking connecté.
Un abonné passe son badge RFID devant le lecteur : l'ESP32 demande au serveur si le badge
appartient à un **abonné actif dont l'abonnement est en cours**, vérifie qu'il reste **au moins
une place libre**, puis ouvre la barrière. Chaque entrée et chaque refus (avec sa raison) est
enregistré dans la **base centrale `parking`** de la Raspberry Pi.

```
 Badge ─► RC522 ─► ESP32 ──Wi-Fi du projet──► Serveur abonnés (Flask, port 5001)
                     │                            │
                     │                            └──► MySQL/MariaDB « parking » (Raspberry Pi)
                     │                                  tables abonnes, acces_abonnes, evenements, vehicules
                     └──► Serveur central (port 5000) : GET /api/etat → places libres
```

## Contenu du dossier

| Chemin | Rôle |
|---|---|
| `esp32/barriere_abonnes/barriere_abonnes.ino` | Programme de l'ESP32 (Arduino IDE) |
| `server/app.py` | Serveur Flask des abonnés (API pour l'ESP32 + pages web) |
| `server/templates/` | Pages web : journal (`/`) et gestion des abonnés (`/abonnes`) |
| `server/test_app.py` | 24 tests unitaires (`python -m pytest -v`) |
| `server/lancer_serveur.bat` | Lancement en double-clic sous Windows |
| `server/.env.example` | Réglages optionnels (clé du service de plaques) |

## Matériel et câblage (ESP32)

| Élément | Broches |
|---|---|
| Lecteur RFID **SBC-RFID-RC522** (lire les noms imprimés : l'ordre diffère du RC522 classique) | VCC→**3V3**, RST→**D22**, GND→GND, MISO→**D19**, MOSI→**D23**, SCK→**D18**, NSS→**D5** |
| Servomoteur 25 kg (barrière) | orange (signal)→**D13**, rouge (+)→**VIN 5V**, marron (−)→**GND** |
| LED Grove rouge | SIG (jaune)→**D25**, VCC→3V3, GND→GND |
| LED Grove verte | SIG (jaune)→**D26**, VCC→3V3, GND→GND |
| Capteur infrarouge (à venir) | sortie→**D27** via optocoupleur PC817 (jamais en direct : capteur 12/24 V) |

Comportement des LED : **rouge fixe** = barrière fermée ou en train de descendre,
**verte** = barrière ouverte, **rouge clignotante** = accès refusé.

Badges compatibles : **MIFARE Classic 13,56 MHz** (porte-clés bleu du kit). Les bracelets
DESFire ne sont pas lus de façon fiable par le RC522.

## Mise en route

### 1. Serveur des abonnés (sur la Raspberry Pi)

Le serveur tourne sur la Raspberry Pi, à côté du serveur central (port 5000).
Il écoute sur le port **5001** et utilise la base MySQL `parking` de la Pi.

```bash
cd ~/Parking-/"Entrer Parking"/server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

Vérification : `http://<IP_DE_LA_PI>:5001/api/sante` doit répondre `"ok": true`.

Pour un démarrage automatique, voir la documentation interne (service `systemd`).

Au premier lancement, le serveur complète la base centrale **sans rien casser** :
ajout de la colonne `date_fin` à `abonnes` et création de la table `vehicules`.

Réglages par variables d'environnement ou fichier `server/.env` :
`MYSQL_HOST` (`127.0.0.1` sur la Pi), `MYSQL_USER`/`MYSQL_PASSWORD` (compte de la
base `parking` — voir la documentation interne), `MYSQL_DB` (`parking`), `PORT` (`5001`),
`PLAQUE_FOURNISSEUR`, `PLAQUE_API_TOKEN`.

### 2. ESP32

> Guide de flashage détaillé (câblage, bibliothèques, `secrets.h`, dépannage,
> checklist) : [`esp32/barriere_abonnes/FLASH_ESP32.md`](esp32/barriere_abonnes/FLASH_ESP32.md).

1. Arduino IDE : bibliothèques **MFRC522** (GithubCommunity) et **ESP32Servo** (Kevin Harrington).
2. Copier `esp32/barriere_abonnes/secrets.example.h` en `esp32/barriere_abonnes/secrets.h`,
   puis renseigner le Wi-Fi et les deux adresses :

```cpp
const char* WIFI_SSID = "NOM_DU_WIFI";
const char* WIFI_MDP  = "MOT_DE_PASSE";
const char* SERVEUR   = "http://IP_DE_LA_PI:5001";   // serveur des abonnés
const char* SERVEUR_CENTRAL = "http://IP_DE_LA_PI:5000"; // places libres
```

   `secrets.h` est ignoré par Git : les vraies valeurs ne sont jamais publiées.
3. Carte **ESP32 Dev Module**, téléverser. **Fermer le Serial Monitor avant de téléverser**,
   sinon le port est occupé. Si `Connecting...` bloque : maintenir **BOOT**.
4. Serial Monitor à **115200** : `Connexion au Wi-Fi ... OK` puis `Pret. Passez un badge...`

## API du serveur

| Méthode | URL | Rôle |
|---|---|---|
| GET | `/api/acces/<uid>` | `{"autorise": true/false, "raison": ..., "nom": ...}` — raisons : `badge_inconnu`, `abonne_suspendu`, `abonnement_expire` |
| POST | `/api/evenements` | `{"type": "entree"/"refus", "source": "badge"/"ticket", "identifiant": ..., "raison": ...}` |
| GET | `/api/evenements` | Journal (entrées + refus) |
| GET / POST | `/api/abonnes` | Liste / ajout d'un abonné (`uid`, `nom`, `prenom`, `immatriculation`, `date_fin`) |
| PUT / DELETE | `/api/abonnes/<id>` | Modification (suspension, date de fin...) / suppression |
| GET / PUT | `/api/vehicules/<plaque>` | Fiche du véhicule (service de plaques ou saisie manuelle) |
| GET | `/api/sante` | Test de connexion à la base centrale |

L'ESP32 refuse aussi l'entrée (`parking_complet`) si `GET http://<IP_DE_LA_PI>:5000/api/etat`
indique `"libres": 0`. Si le serveur central ne répond pas, l'abonné n'est pas bloqué.

## Base de données (tables utilisées dans `parking`)

| Table | Usage |
|---|---|
| `abonnes` | badge (`uid_rfid` sans « : », ex. `D978EB9D`), nom, prénom, immatriculation, `actif`, **`date_fin`** (ajoutée) |
| `acces_abonnes` | une ligne `sens = 'ENTREE'` à chaque entrée d'un abonné |
| `evenements` | une ligne `type = 'REFUS_ABONNE'` à chaque refus, lisible par toute l'équipe |
| `vehicules` (créée) | plaque → marque, modèle, couleur, énergie, mise en circulation |

Un abonné **sans date de fin** est refusé (`abonnement_expire`) : renseigner la date dans la page Abonnés.

## Identification des véhicules par la plaque

Dans la page Abonnés, dès qu'une plaque complète est tapée, la marque, le modèle et l'année
s'affichent. Les données viennent d'un service externe (clé dans `server/.env`) :
- `PLAQUE_FOURNISSEUR=zyla` : « France License Plate API » de zylalabs.com (essai gratuit 7 jours / 50 appels)
- `PLAQUE_FOURNISSEUR=apiplaque` : apiplaqueimmatriculation.com (payant)

Chaque plaque n'est demandée qu'une fois (elle est ensuite lue dans la table `vehicules`).
Sans clé, le bouton **Saisir** permet d'entrer le véhicule à la main. Le service ne donne
jamais le propriétaire du véhicule (donnée personnelle).

## Dépannage

| Symptôme | Cause probable |
|---|---|
| `Could not open COM…` | Pilote **CP210x** absent (Gestionnaire de périphériques) |
| `Failed to connect to ESP32` | Serial Monitor ouvert dans une autre fenêtre, ou maintenir **BOOT** |
| `ECHEC (code 6)` au Wi-Fi | Point d'accès en 5 GHz : activer « Maximiser la compatibilité » (iPhone) |
| `serveur_injoignable` | Serveur arrêté, ou adresse `SERVEUR` à mettre à jour |
| Badge jamais détecté | Mauvais type de badge (125 kHz, DESFire), ou fils du lecteur |
| Accès autorisé mais la barrière ne bouge pas | Fils du servo : orange→D13, rouge→VIN, marron→GND |
| `/api/sante` en erreur | Raspberry éteinte ou PC pas sur le Wi-Fi du projet |

## À faire

- [ ] Capteur infrarouge de présence (D27 via optocoupleur) : la barrière ne se referme jamais sur un véhicule (déjà prévu dans le code)
- [x] Installer le serveur des abonnés directement sur la Raspberry (adresse fixe)
- [ ] Ouverture par ticket visiteur (mission 7) si leur borne doit commander cette barrière
