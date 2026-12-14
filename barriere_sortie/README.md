# Parking intelligent – Barrière avec badge RFID + lecture de plaque

Mini-projet BTS CIEL (option A – Informatique et Réseaux), lycée Jean Jaurès d'Argenteuil.
Mission 2 : barrière à **double sécurité** — la barrière ne s'ouvre que si le **badge RFID** est celui d'un abonné valide **et** si la **plaque lue par la caméra** correspond à ce badge.

> 🤖 **Remise en service par un agent IA** : tout est décrit pas à pas dans
> [`CONSIGNES_AGENT_IA.md`](CONSIGNES_AGENT_IA.md) (récupérer le code, créer `secrets.h`,
> flasher l'ESP8266, vérifier le serveur, tester).
>
> 🔧 **Correction en cours (port du serveur)** : voir
> [`MODIFICATIONS_A_APPLIQUER.md`](MODIFICATIONS_A_APPLIQUER.md) — l'ESP doit pointer
> sur le port **5002**, pas 5000.

![Interface de supervision](docs/interface_supervision.png)

## Fonctionnement

1. Le conducteur passe son badge sur le lecteur **RC522**.
2. L'**ESP8266** envoie le numéro du badge au **serveur** (PC) en Wi-Fi : `GET /api/entree_badge?badge=…`
3. Le serveur vérifie dans la base **SQLite** que le badge est connu et que l'abonnement est valide.
4. Il prend une photo avec la **caméra IP Heden** et lit la plaque (bibliothèque **fast-alpr**, 3 essais).
5. Si la plaque est celle enregistrée pour ce badge → réponse `OUVRIR` : la barrière monte et l'entrée est enregistrée. Sinon → `REFUSER` avec la raison (badge inconnu, abonnement expiré, aucune plaque lue, plaque différente).
6. La barrière reste ouverte au moins 3 s et **tant que le détecteur voit un véhicule** ; elle redescend 2 s après son départ, et remonte si un véhicule passe pendant la descente.
7. L'ESP envoie en continu la position de la barrière et l'état du détecteur à l'**interface web** (barrière animée, feu rouge/vert, détecteur).

```
 Badge ──► RC522 ──► ESP8266 ──(Wi-Fi, HTTP)──► Serveur Flask (PC) ◄──(Ethernet)── Caméra IP Heden
                        │                          │  base SQLite : abonnés, véhicules, historique
                     Servo + détecteur              └─► Interface web http://localhost:5000
```

## Matériel

| Élément | Modèle |
|---|---|
| Carte | ESP8266 « ideaspark 0.96" OLED v2.1 » (écran non utilisé) – carte Arduino : *NodeMCU 1.0 (ESP-12E Module)* |
| Lecteur de badge | RC522 (RFID 13,56 MHz) |
| Barrière | Servomoteur 180° (SG90 / MG90) |
| Détecteur de présence | Capteur inductif NPN 12 V (détecte le métal) + bloc d'alimentation 12 V |
| Caméra | Caméra IP Heden (CAMHEDP4IPWN), reliée en Ethernet directement au PC |
| Serveur | PC Windows avec Python 3 |
| Réseau | Partage de connexion d'un iPhone (le PC et l'ESP sont dessus) |

## Câblage de l'ESP8266

| Composant | Broche | → ESP8266 |
|---|---|---|
| RC522 | VCC | **3V** (3,3 V uniquement !) |
| RC522 | GND | G |
| RC522 | RST | D3 |
| RC522 | NSS (SDA) | D8 |
| RC522 | SCK | D5 |
| RC522 | MOSI | D7 |
| RC522 | MISO | D6 |
| Servo | marron | G |
| Servo | rouge | **VV** (5 V de l'USB) |
| Servo | orange | D1 |
| Détecteur | marron | **+12 V** du bloc |
| Détecteur | bleu | **−12 V** du bloc, **relié au G de l'ESP** (masse commune) |
| Détecteur | noir | D2 (sans résistance, `INPUT_PULLUP`) |

⚠️ Ne jamais relier le + 12 V au 5 V. Le servo ne doit pas partager le rail du détecteur, sinon il perd de la force.

> Sur certaines cartes, les broches sont écrites en numéros GPIO : D1 = G5, D2 = G4, D3 = G0, D5 = G14, D6 = G12, D7 = G13, D8 = G15.

## Contenu du dossier

```
barriere_sortie/
├── serveur/
│   ├── serveur_parking.py      serveur Flask : API, caméra, lecture de plaques, base SQLite, interface web
│   ├── requirements.txt        bibliothèques Python
│   └── lancer_serveur.bat      lancement en double-clic (installe les bibliothèques la 1re fois)
├── arduino/
│   ├── barriere_entree_camera/ VERSION ACTUELLE : badge + plaque vérifiés par le serveur
│   ├── barriere_sans_wifi/     version de secours sans Wi-Fi (liste de badges dans la carte)
│   ├── barriere_sortie_wifi/   ancienne version « sortie » (badge + plaque à la sortie)
│   └── test_servo/             test simple du servo (ouvre un peu / referme)
├── plaques/                    plaques d'immatriculation de test à imprimer (AB-123-CD, MN-012-PQ)
└── docs/                       captures de l'interface et plans de la maquette en carton
```

## Installation du serveur (PC)

1. Installer **Python 3** (cocher « Add python.exe to PATH »).
2. Dans un terminal, dans le dossier `serveur` :
   ```
   pip install -r requirements.txt
   python serveur_parking.py
   ```
   (ou double-cliquer sur `lancer_serveur.bat`)
3. Ouvrir **http://localhost:5000**.
4. Pare-feu : autoriser le port 5000, sinon l'ESP ne peut pas joindre le PC (cmd **en administrateur**) :
   ```
   netsh advfirewall firewall add rule name="Parking serveur 5000" dir=in action=allow protocol=TCP localport=5000
   ```

La base `parking.db` est créée toute seule au premier lancement, avec des abonnés d'exemple.

### Installation du serveur sur la Raspberry Pi

Le serveur tourne aussi sur la **Raspberry Pi** (`10.255.78.147`), en **mode simulation**
(la caméra Heden est branchée en Ethernet sur le PC, pas sur la Pi) :

| Réglage | Valeur sur la Pi |
|---|---|
| Port | `5002` (le `5000` est déjà utilisé par le serveur central du parking) |
| Caméra | `UTILISER_CAMERA=0` → la plaque "vue" est saisie dans le tableau de bord |
| Service | `barriere-sortie.service` (systemd, redémarrage automatique) |
| Interface | http://10.255.78.147:5002/ |

Variables d'environnement reconnues : `PORT` et `UTILISER_CAMERA` (les valeurs par défaut
restent celles du PC : port 5000 avec caméra).

Les ESP8266 doivent pointer sur `http://10.255.78.147:5002` (réglage `SERVEUR` dans `secrets.h`).

### Réglages en haut de `serveur_parking.py`

| Réglage | Rôle |
|---|---|
| `CAMERA_TYPE` | `"heden"` (caméra IP), `"webcam"` ou `"rtsp"` |
| `CAMERA_IP`, `CAMERA_PORT` | adresse de la caméra (elle est **retrouvée automatiquement** sur 192.168.137.x si elle change) |
| `CAMERA_UTILISATEUR`, `CAMERA_MOT_DE_PASSE` | identifiants de la caméra (par défaut de la Heden : admin / 0000 – à changer si besoin) |
| `UTILISER_CAMERA` | `False` = mode simulation sans caméra |
| `VERIFIER_ENTREE` | à la sortie, la plaque doit avoir été enregistrée à l'entrée |
| `CAMERA_PIVOTANTE` | `False` = caméra fixe sur l'entrée |

### Caméra

La caméra est branchée en **Ethernet directement sur le PC**. Le PC partage sa connexion Wi-Fi vers sa carte Ethernet (partage de connexion Internet Windows) : la caméra reçoit une adresse en `192.168.137.x`, et le serveur la retrouve tout seul (ports 81/80/88/8080 testés).

## Programme de l'ESP8266

1. Arduino IDE → carte **NodeMCU 1.0 (ESP-12E Module)** (paquet *esp8266 by ESP8266 Community*).
2. Bibliothèque : **MFRC522** (GithubCommunity). `Servo.h` est fourni avec la carte.
3. Ouvrir `arduino/barriere_entree_camera/barriere_entree_camera.ino`.
4. En haut du fichier, mettre le **nom exact** du Wi-Fi et **son mot de passe** (`TON_MOT_DE_PASSE`). ⚠️ Ne pas publier le vrai mot de passe sur GitHub.
5. Téléverser. Moniteur série à **115200 bauds**.

Si le nom du Wi-Fi est faux, l'ESP affiche la liste des réseaux qu'il voit. Si l'adresse du PC change sur le partage, l'ESP la retrouve tout seul.

Réglages utiles dans le code : `ANGLE_OUVERT` (100°), `DUREE_MOUVEMENT` (800 ms), `OUVERTURE_MIN` (3 s), `DELAI_APRES` (2 s).

## Interface web

| Page | Contenu |
|---|---|
| **Supervision** | barrière animée, feu (vert jusqu'à la fermeture complète), détecteur, compteurs du jour, derniers passages, véhicules présents |
| **Caméra & analyse** | vidéo en direct, plaques encadrées en vert (autorisée) ou rouge (refusée), journal |
| **Abonnés** | ajouter / modifier / supprimer un abonné (badge, plaque, nom, fin d'abonnement) |
| **Historique** | toutes les entrées et sorties, filtre par plaque |

Pages annexes : `/analyse` (réglage de l'orientation de la caméra avec les flèches), `/ancien` (ancien tableau de bord).

## API du serveur

| Route | Appelée par | Rôle |
|---|---|---|
| `GET /api/entree_badge?badge=UID` | ESP (badge) | vérifie badge + plaque → `OUVRIR;PLAQUE;nom` ou `REFUSER;PLAQUE;raison` |
| `GET /api/sortie?badge=UID` | ESP (version sortie) | décision de sortie (badge + plaque + véhicule entré) |
| `GET /api/barriere?pos=0..100&dir=-1/0/1&capteur=0/1` | ESP | état de la barrière pour l'interface |
| `GET /api/etat` | interface | état complet (barrière, caméra, statistiques, passages) |
| `GET/POST/DELETE /api/abonnes` | interface | gestion des abonnés |
| `GET /api/historique?plaque=` | interface | historique des passages |
| `GET /video` | interface | flux vidéo MJPEG avec les cadres |

## Dépannage

| Problème | Solution |
|---|---|
| Interface : « ESP hors ligne » | partage de connexion actif ? règle du pare-feu ajoutée ? appuyer sur RST de l'ESP |
| « camera introuvable » | câble Ethernet branché **directement** au PC, caméra alimentée, attendre 1 min |
| Badge refusé « aucune plaque lue » | plaque bien en face de la caméra, assez grosse dans l'image |
| Le servo faiblit | servo sur VV, détecteur sur un autre rail, masses communes |
| Le détecteur ne détecte rien | c'est un capteur inductif : il ne voit que le **métal**, à moins de 1 cm |

## Auteur

Abderrahmane Zyati – BTS CIEL 2e année.
