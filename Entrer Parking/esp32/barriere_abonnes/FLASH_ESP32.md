# Flasher l'ESP32 — Barrière abonnés RFID (`Entrer Parking`)

> Guide autonome pour une personne **ou un agent IA** qui doit flasher cette carte
> sans connaître le reste du projet. Suivre les sections dans l'ordre.

## 0. En 30 secondes

| Élément | Valeur |
|---|---|
| Dossier du sketch | `Entrer Parking/esp32/barriere_abonnes/` |
| Fichier à ouvrir et flasher | `barriere_abonnes.ino` (ne pas le renommer ni le déplacer) |
| Carte | **ESP32 Dev Module** |
| Bibliothèques | **MFRC522** (GithubCommunity) et **ESP32Servo** (Kevin Harrington) |
| Fichier de config à créer | `secrets.h`, à côté du `.ino` |
| Moniteur série | **115200 bauds** |
| Serveur abonnés | Flask sur la Raspberry Pi, **port 5001** |
| Serveur central | Flask sur la Raspberry Pi, **port 5000** (places libres) |

> ⚠️ `secrets.h` est **ignoré par Git** : il n'existe pas après un `git clone`.
> Il faut le créer (section 5) avec les valeurs fournies par le responsable du projet.
> Ne jamais le commiter.

## 1. Ce que fait cette carte

Un abonné passe son badge **MIFARE Classic 13,56 MHz** devant le lecteur RC522.
L'ESP32 :

1. demande au serveur abonnés : `GET http://<IP_DE_LA_PI>:5001/api/acces/<UID>` ;
2. ouvre la barrière **uniquement** si le serveur répond `"autorise": true`
   (abonné connu, non suspendu, abonnement en cours) ;
3. vérifie qu'il reste une place : `GET http://<IP_DE_LA_PI>:5000/api/etat` ;
   si `"libres": 0`, il refuse avec la raison `parking_complet` ;
4. enregistre chaque passage ou refus : `POST /api/evenements`.

Si le serveur central (5000) ne répond pas, l'abonné **n'est pas bloqué** : seule
la vérification « parking complet » est ignorée.

Pages web du serveur abonnés : `http://<IP_DE_LA_PI>:5001/` (journal) et
`http://<IP_DE_LA_PI>:5001/abonnes` (gestion des abonnés).

## 2. Où est le code ?

```
Entrer Parking/
├── esp32/
│   └── barriere_abonnes/
│       ├── barriere_abonnes.ino   ← LE programme à flasher
│       ├── secrets.example.h      ← modèle de configuration
│       └── secrets.h              ← à créer (ignoré par Git)
└── server/                        ← serveur Flask (tourne sur la Pi, pas sur l'ESP32)
```

Le dossier **doit** s'appeler `barriere_abonnes` et contenir
`barriere_abonnes.ino` : Arduino IDE refuse d'ouvrir un sketch si les noms diffèrent.

## 3. Matériel et câblage

- ESP32 Dev Module
- Lecteur **SBC-RFID-RC522** (lire les noms imprimés : l'ordre diffère du RC522 classique)
- Servomoteur 25 kg pour la barrière
- LED Grove rouge et verte
- Capteur infrarouge (optionnel, via optocoupleur)

| Élément | Broches ESP32 |
|---|---|
| RC522 — VCC | **3V3** |
| RC522 — RST | **D22** |
| RC522 — GND | **GND** |
| RC522 — MISO | **D19** |
| RC522 — MOSI | **D23** |
| RC522 — SCK | **D18** |
| RC522 — NSS (SDA/SS) | **D5** |
| Servo — signal (orange) | **D13** |
| Servo — + (rouge) | **VIN 5 V** (alimentation externe 5 V recommandée) |
| Servo — − (marron) | **GND** |
| LED rouge | SIG (jaune) → **D25** |
| LED verte | SIG (jaune) → **D26** |
| Capteur IR (optionnel) | sortie → **D27** via optocoupleur PC817 |

Comportement des LED : **rouge fixe** = barrière fermée ou en descente,
**verte** = barrière ouverte, **rouge clignotante** = accès refusé.

> Le servo 25 kg peut consommer beaucoup au démarrage : si l'ESP32 redémarre ou
> si la barrière tremble, alimenter le servo avec une alimentation 5 V séparée
> (GND commun avec l'ESP32).

Badges compatibles : **MIFARE Classic 13,56 MHz** (porte-clés bleu du kit).
Les bracelets DESFire ne sont pas lus de façon fiable par le RC522.

## 4. Préparer l'ordinateur

### Arduino IDE (méthode recommandée)

1. Installer **Arduino IDE 2.x**.
2. Ajouter le support ESP32 : *Fichier → Préférences → URL de gestionnaire de
   cartes supplémentaires* :
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
3. *Outils → Gestionnaire de cartes* → installer **esp32 by Espressif Systems**.
4. *Outils → Gérer les bibliothèques* → installer :
   - **MFRC522** (auteur : GithubCommunity)
   - **ESP32Servo** (auteur : Kevin Harrington)
5. Sélectionner la carte **ESP32 Dev Module** et le bon port COM.

### Ligne de commande (utile pour un agent IA)

```bash
# Support ESP32
arduino-cli core update-index --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core install esp32:esp32 --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json

# Bibliothèques
arduino-cli lib install "MFRC522"
arduino-cli lib install "ESP32Servo"

# Carte branchée ?
arduino-cli board list

# Compiler puis téléverser (adapter COM5)
arduino-cli compile --fqbn esp32:esp32:esp32 .
arduino-cli upload -p COM5 --fqbn esp32:esp32:esp32 .
```

## 5. Créer `secrets.h`

Copier `secrets.example.h` en `secrets.h`, puis renseigner **quatre** valeurs :

```cpp
#pragma once

const char* WIFI_SSID = "NOM_DU_WIFI";                     // réseau 2,4 GHz du projet
const char* WIFI_MDP  = "MOT_DE_PASSE";                    // mot de passe du réseau
const char* SERVEUR   = "http://IP_DE_LA_PI:5001";         // serveur abonnés
const char* SERVEUR_CENTRAL = "http://IP_DE_LA_PI:5000";   // places libres
```

À demander au responsable du projet (valeurs volontairement absentes du dépôt) :

| Valeur | Remarque |
|---|---|
| SSID du Wi-Fi | **2,4 GHz obligatoire** (l'ESP32 ne voit pas le 5 GHz) |
| Mot de passe Wi-Fi | — |
| IP de la Raspberry Pi | change parfois : sur la Pi, `hostname -I` |

> **Ne pas changer les ports** : `5001` = serveur abonnés, `5000` = serveur central.
> Les autres cartes du projet pointent déjà vers ces ports.
>
> `secrets.h` est dans `.gitignore` : ne pas le commiter.

## 6. Téléverser

1. Brancher l'ESP32 en USB.
2. Ouvrir `barriere_abonnes.ino`.
3. Vérifier : carte **ESP32 Dev Module**, port COM correct.
4. **Fermer le moniteur série** (sinon le port est occupé).
5. Cliquer sur **Téléverser**.
6. Si `Connecting...` bloque : maintenir le bouton **BOOT** pendant le début du
   téléversement, puis relâcher.

## 7. Vérifier que ça marche

### Avant de flasher : le serveur doit tourner

```bash
curl http://<IP_DE_LA_PI>:5001/api/sante    # → {"ok": true, "base": "connectee", ...}
curl http://<IP_DE_LA_PI>:5000/api/sante    # → {"ok": true, ...}
```

Si `5001` ne répond pas, l'ESP32 affichera `serveur injoignable` et refusera
tous les badges : il faut d'abord démarrer le serveur abonnés sur la Pi
(voir `Entrer Parking/README.md`).

### Moniteur série (115200)

Attendu :

```
Connexion au Wi-Fi ... OK
Adresse IP : 10.255.78.xxx
Pret. Passez un badge...
```

Puis, à chaque badge :

```
Badge D978EB9D -> autorise (NOM Prenom)
Barriere ouverte
```

ou un refus motivé : `badge_inconnu`, `abonne_suspendu`, `abonnement_expire`,
`parking_complet`.

### Test serveur sans carte

```bash
# Autorisation d'un badge (UID sans ":" ni espace, ex. D978EB9D)
curl http://<IP_DE_LA_PI>:5001/api/acces/D978EB9D

# Places libres
curl http://<IP_DE_LA_PI>:5000/api/etat
```

Le badge doit exister dans la table `abonnes` avec `actif = 1` et une `date_fin`
future. Pour l'ajouter : page `http://<IP_DE_LA_PI>:5001/abonnes`.

## 8. Dépannage

| Symptôme | Cause probable |
|---|---|
| `serveur injoignable` | serveur 5001 arrêté sur la Pi, mauvaise IP, ou Pi hors Wi-Fi |
| `Hors ligne:WiFi` / pas de Wi-Fi | mauvais mot de passe, ou partage en 5 GHz |
| Toujours `badge_inconnu` | badge absent de `abonnes`, ou UID mal saisi (sans `:`) |
| `abonnement_expire` | `date_fin` passée dans la table `abonnes` |
| `parking_complet` | le serveur central 5000 renvoie `libres: 0` |
| Le badge n'est pas lu | mauvais câblage SPI, ou bracelet DESFire (non compatible) |
| `Connecting...` à l'infini | maintenir BOOT ; vérifier le câble USB (données) |
| L'ESP32 redémarre à l'ouverture | servo sous-alimenté → alimentation 5 V séparée |

## 9. Checklist pour un agent IA

- [ ] Le dépôt est cloné et le dossier courant est `Entrer Parking/esp32/barriere_abonnes/`.
- [ ] `barriere_abonnes.ino` est présent (ne pas renommer le dossier).
- [ ] `secrets.h` existe et ne contient **aucun** placeholder (`NOM_DU_WIFI`,
      `MOT_DE_PASSE`, `IP_DE_LA_PI`).
- [ ] Le Wi-Fi configuré est en **2,4 GHz**.
- [ ] Les bibliothèques **MFRC522** et **ESP32Servo** sont installées.
- [ ] `GET http://<IP_DE_LA_PI>:5001/api/sante` répond `ok: true`
      (serveur abonnés déjà lancé sur la Pi).
- [ ] `arduino-cli board list` (ou l'IDE) voit la carte sur un port COM.
- [ ] La compilation passe.
- [ ] Le téléversement passe.
- [ ] Le moniteur série à 115200 affiche `Connexion au Wi-Fi ... OK`.
- [ ] Un badge de test produit `autorise` et la barrière s'ouvre.
- [ ] **Ne pas changer les ports 5000 / 5001.**
- [ ] **Ne pas commiter `secrets.h`.**
