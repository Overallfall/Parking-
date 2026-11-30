# Guide de la Base de Données Centrale Unique (Option A)

> **Projet BTS CIEL — Parking Intelligent**
> Ce document explique le fonctionnement et le déploiement de la **base de données unique `parking`** qui regroupe toutes les missions de l'équipe.

---

## 1. Pourquoi une base de données unique ?

Auparavant, chaque mission avait sa propre base fragmentée :
* Mission 7 (Visiteurs & Paiement) : MySQL `parking` (table `tickets`)
* Mission 4 (Zone B & Panneau) : SQLite `base.db` (tables `places`, `historique`, `messages`)
* Mission Environnement (Station Air) : MySQL `station_air` (tables `mesures`, `alertes`)
* Mission Abonnés : Base RFID séparée

**Avec l'Option A (Base Unique) :**
Tout est désormais réuni dans une seule et même base **MySQL / MariaDB** nommée **`parking`**.
Le serveur Raspberry Pi (ou XAMPP en phase de dev) héberge cette base centrale.

---

## 2. Structure complète des tables

| Mission | Table | Description |
|---|---|---|
| **Mission 7 (Visiteurs & Caisse)** | `tickets` | Codes à 4 chiffres, heures d'entrée/paiement/sortie, montants, suppléments |
| | `evenements` | Journal d'audit de toutes les actions (entrées, paiements, sorties) |
| | `borne_etat` | Signal de vie en temps réel (heartbeat, IP, RSSI) de la borne ESP32 |
| **Mission 4 (Zone B & Panneau)** | `places` | État en temps réel des 6 places (`A1` à `B3`) : 0 = libre, 1 = occupée |
| | `historique_places` | Historique de chaque stationnement (statistiques et soutenance) |
| | `messages_panneau` | Messages affichés sur l'écran du panneau d'accueil |
| **Station Qualité de l'Air** | `mesures_air` | Relevés périodiques des capteurs (gaz, température, humidité) |
| | `alertes_air` | Historique des alertes en cas de dépassement de seuil |
| **Abonnés RFID** | `abonnes` | Identifiants UID des badges RFID, usagers, véhicules |
| | `acces_abonnes` | Journal des franchissements de barrière des abonnés |

> [!TIP]
> **Compatibilité totale :** Des vues SQL (`historique`, `messages`, `mesures`, `alertes`) ont été ajoutées pour que les anciens codes qui utilisaient ces noms continuent de fonctionner directement sans aucune modification !

---

## 3. Comment installer ou mettre à jour la base ?

### Méthode 1 : En 1 clic avec le script Python (Recommandé)
Ouvre un terminal à la racine du projet et tape :
```bash
python importer_bdd_centrale.py
```
*(ou sous Windows avec le venv : `& "acces visiteur et paiement\server\.venv\Scripts\python.exe" importer_bdd_centrale.py`)*

### Méthode 2 : Directement dans phpMyAdmin
1. Ouvre **phpMyAdmin** (`http://localhost/phpmyadmin`).
2. Clique sur l'onglet **Importer** tout en haut.
3. Choisis le fichier **`database_centrale_parking.sql`** situé à la racine du projet.
4. Clique sur **Exécuter** tout en bas.

### Méthode 3 : Sur la Raspberry Pi (Linux)
Sur la Raspberry Pi en salle de TP, une seule commande suffit :
```bash
mysql -u root -p < database_centrale_parking.sql
```

---

## 4. Comment chaque équipier se connecte à la base ?

Toute l'équipe se connecte désormais au même serveur (l'IP du PC en dev, ou l'IP de la Raspberry Pi) :

* **Python (Flask)** : Se connecte avec PyMySQL sur la base `parking`.
* **PHP (`station_air`)** : Dans `config.php`, mettre `DB_NAME = 'parking'` (les tables `mesures_air` et `alertes_air` y sont déjà prêtes).
* **Node.js (`serveur.js`)** : Peut utiliser `mysql2` pour pointer sur la base `parking` plutôt que le fichier local `base.db`.
* **ESP32 (C++)** : Envoie ses requêtes HTTP JSON aux serveurs qui lisent et écrivent dans cette base unique.
