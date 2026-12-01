# La base de données du projet

## Où elle est

Un seul fichier : `base.db`, dans le dossier `parking`, à côté de `serveur.js`.
Il se crée tout seul au premier lancement. Rien à installer, rien à configurer.

C'est du **SQLite**. Node sait le faire d'origine depuis la version 22
(module `node:sqlite`), donc aucun `npm install`.

## Les 3 tables

### `places` — l'état actuel du parking (6 lignes, toujours)

| colonne | type    | ce que c'est                      |
|---------|---------|-----------------------------------|
| zone    | TEXT    | 'A' ou 'B'                        |
| numero  | INTEGER | 1, 2 ou 3                         |
| occupee | INTEGER | 0 = libre, 1 = occupée            |
| maj     | TEXT    | date du dernier changement        |

Clé primaire : (zone, numero). Il ne peut donc pas y avoir deux fois la place B2.

### `historique` — une ligne à chaque changement (elle grossit)

| colonne | type    | ce que c'est                 |
|---------|---------|------------------------------|
| id      | INTEGER | numéro auto, 1, 2, 3...      |
| date    | TEXT    | quand                        |
| zone    | TEXT    | 'A' ou 'B'                   |
| numero  | INTEGER | 1, 2 ou 3                    |
| occupee | INTEGER | 0 = est partie, 1 = arrivée  |

C'est ça que la feuille de mission appelle « historique d'occupation de la zone B ».

### `messages` — chaque message envoyé au panneau

| colonne | type    | ce que c'est            |
|---------|---------|-------------------------|
| id      | INTEGER | numéro auto             |
| date    | TEXT    | quand                   |
| texte   | TEXT    | le message              |

Le panneau affiche toujours le **dernier** (`ORDER BY id DESC LIMIT 1`).
On garde les anciens : c'est une trace, ça fait sérieux à la soutenance.

## Comment y accéder à 100 %

### Le plus simple : DB Browser for SQLite

Logiciel gratuit, à télécharger sur **sqlitebrowser.org** (version Windows 64 bits).
Tu l'installes, tu fais « Ouvrir une base de données », tu choisis
`C:\Users\SELLI\Desktop\parking\base.db`.

Tu as alors :
- onglet **Parcourir les données** : tu vois toutes les lignes, tu peux les modifier
  à la main (double-clic dans une case) ;
- onglet **Exécuter le SQL** : tu tapes tes propres requêtes ;
- bouton **Écrire les modifications** : il faut cliquer dessus pour enregistrer.

Un conseil : **ferme le serveur avant de modifier la base à la main**, sinon tu as
deux programmes qui écrivent dans le même fichier en même temps.

### Depuis le navigateur, sans rien installer

Pendant que le serveur tourne :

- http://localhost:3000/api/base — le contenu des tables et le nombre de lignes
- http://localhost:3000/api/historique?zone=B — tout l'historique de la zone B
- http://localhost:3000/api/historique?zone=B&limite=1000 — plus de lignes

## Requêtes SQL à montrer au prof

```sql
-- Les places libres de la zone B
SELECT zone, numero FROM places WHERE zone = 'B' AND occupee = 0;

-- Combien de places libres en tout
SELECT COUNT(*) AS libres FROM places WHERE occupee = 0;

-- Les 20 derniers mouvements de la zone B, du plus récent au plus ancien
SELECT date, numero, occupee FROM historique
WHERE zone = 'B' ORDER BY id DESC LIMIT 20;

-- Quelle place est la plus utilisée ?
SELECT numero, COUNT(*) AS nb_arrivees FROM historique
WHERE zone = 'B' AND occupee = 1
GROUP BY numero ORDER BY nb_arrivees DESC;

-- Tous les messages affichés sur le panneau, du plus récent au plus ancien
SELECT date, texte FROM messages ORDER BY id DESC;
```

## Repartir de zéro

Ferme le serveur, supprime `base.db`, relance : les 6 places sont recréées vides.
Garde une copie du fichier avant la soutenance, comme ça tu as un historique bien
rempli à montrer même si tu effaces tout par erreur.

## Si le prof veut MySQL / phpMyAdmin

Le SQL ci-dessus est quasiment identique en MySQL. Il faudrait juste :
- installer WAMP ou XAMPP (ça prend 10 min),
- remplacer `INTEGER PRIMARY KEY AUTOINCREMENT` par `INT AUTO_INCREMENT PRIMARY KEY`,
- utiliser le paquet `mysql2` côté Node au lieu de `node:sqlite`.

La structure des tables et la logique ne changent pas. Demande-lui s'il impose une
technologie avant de te lancer là-dedans.
