#!/usr/bin/env python3
"""
Script d'import et initialisation de la BASE DE DONNÉES CENTRALE du Parking.
Fonctionne sous Windows (XAMPP / MariaDB) et sous Linux (Raspberry Pi).

Usage :
  python importer_bdd_centrale.py
"""

import os
import sys

# Essai d'import de pymysql (ou mysql.connector)
try:
    import pymysql
except ImportError:
    print("Installation de pymysql requise : pip install pymysql")
    sys.exit(1)

SQL_FILE = os.path.join(os.path.dirname(__file__), "database_centrale_parking.sql")

# Configuration MySQL par défaut (XAMPP / Raspberry Pi)
MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")

def importer():
    print(f"=== Initialisation de la Base de Donnees Centrale ===")
    print(f"Hote : {MYSQL_HOST}:{MYSQL_PORT}")
    print(f"Utilisateur : {MYSQL_USER}")
    print(f"Fichier SQL : {SQL_FILE}\n")

    if not os.path.exists(SQL_FILE):
        print(f"ERREUR : Le fichier {SQL_FILE} est introuvable.")
        sys.exit(1)

    with open(SQL_FILE, "r", encoding="utf-8") as f:
        contenu_sql = f.read()

    try:
        # 1. Connexion au serveur MySQL sans spécifier de base
        conn = pymysql.connect(
            host=MYSQL_HOST,
            port=MYSQL_PORT,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            autocommit=True
        )
        print("Connexion au serveur MySQL reussie.")
    except Exception as e:
        print(f"\nERREUR DE CONNEXION MYSQL : {e}")
        print("Assurez-vous que MySQL (XAMPP ou mariadb sur Raspberry Pi) est bien demarre.")
        sys.exit(1)

    try:
        with conn.cursor() as cursor:
            # Séparation des instructions SQL
            instructions = [cmd.strip() for cmd in contenu_sql.split(";") if cmd.strip()]
            for instruction in instructions:
                # Ignorer les lignes de commentaires pures
                lignes = [l for l in instruction.split("\n") if not l.strip().startswith("--")]
                sql = "\n".join(lignes).strip()
                if sql:
                    cursor.execute(sql)
            
            print("Import du schema SQL termine avec succes.")

            # Vérification des tables créées
            cursor.execute("USE parking;")
            cursor.execute("SHOW FULL TABLES;")
            tables = cursor.fetchall()
            print(f"\n--- Tables disponibles dans la base 'parking' ({len(tables)} tables / vues) ---")
            for t in tables:
                nom_table = t[0]
                type_table = t[1]
                print(f"  [{type_table}] {nom_table}")

            # Vérification des places initialisées
            cursor.execute("SELECT COUNT(*) FROM places;")
            nb_places = cursor.fetchone()[0]
            print(f"\nPlaces de parking initialisees : {nb_places} places")

            # Vérification des abonnés
            cursor.execute("SELECT COUNT(*) FROM abonnes;")
            nb_abonnes = cursor.fetchone()[0]
            print(f"Abonnes RFID initialises : {nb_abonnes} badges")

        conn.close()
        print("\nSUCCES : La base centrale est prete pour toute l'equipe !")
    except Exception as e:
        print(f"\nERREUR lors de l'execution du SQL : {e}")
        sys.exit(1)

if __name__ == "__main__":
    importer()
