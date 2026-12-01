import pymysql

conn = pymysql.connect(host='127.0.0.1', user='parking', password='parking', db='parking')
c = conn.cursor()

# Forcer la sortie des tickets payés qui bloquent
c.execute("UPDATE tickets SET statut='sorti', sortie=NOW() WHERE statut='paye'")
nb = c.rowcount
conn.commit()
print(f"✅ {nb} ticket(s) passés en 'sorti'")

# Vérification
c.execute("SELECT id, code, statut, sortie FROM tickets ORDER BY id DESC LIMIT 5")
print("\n=== Derniers tickets ===")
for r in c.fetchall():
    print(r)

# État global
c.execute("SELECT statut, COUNT(*) FROM tickets GROUP BY statut")
print("\n=== Comptage par statut ===")
for r in c.fetchall():
    print(f"  {r[0]}: {r[1]}")

conn.close()
