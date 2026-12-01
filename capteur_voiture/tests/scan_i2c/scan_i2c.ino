/*
  Scanner I2C - diagnostic de l ecran Grove LCD RGB v4.0
  Televerse, puis ouvre le moniteur serie a 115200.

  Adresses attendues pour ce module :
     0x3E = l afficheur (le texte)
     0x62 = le retroeclairage RGB (version v4.0)
     0x30 = le retroeclairage RGB (version v5.0)
*/

#include <Wire.h>

const int BROCHE_A = 21;   // SDA attendu (fil blanc)
const int BROCHE_B = 22;   // SCL attendu (fil jaune)

// Lit une broche SANS tirage interne.
// Si elle reste haute, c est qu un tirage EXTERNE la maintient :
// preuve que l ecran est alimente ET relie a cette broche.
bool tirageExterne(int broche) {
  pinMode(broche, INPUT);
  delay(5);
  int hauts = 0;
  for (int k = 0; k < 20; k++) { if (digitalRead(broche)) hauts++; delay(2); }
  return hauts >= 18;
}

int scanner(int sda, int scl) {
  Wire.end();
  delay(10);
  Wire.begin(sda, scl);
  Wire.setClock(50000);            // bus lent : plus tolerant
  delay(10);
  int trouves = 0;
  for (byte adresse = 1; adresse < 127; adresse++) {
    Wire.beginTransmission(adresse);
    if (Wire.endTransmission() == 0) {
      Serial.printf("     -> trouve a 0x%02X", adresse);
      if (adresse == 0x3E) Serial.print("   <<< AFFICHEUR du Grove");
      if (adresse == 0x62) Serial.print("   <<< RETROECLAIRAGE RGB (v4.0)");
      if (adresse == 0x30) Serial.print("   <<< RETROECLAIRAGE RGB (v5.0)");
      Serial.println();
      trouves++;
    }
  }
  if (trouves == 0) Serial.println("     -> rien");
  return trouves;
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n\n=== DIAGNOSTIC ECRAN GROVE LCD RGB ===");
}

void loop() {
  Serial.println("\n--- 1. Etat des lignes (sans tirage interne) ---");
  bool a = tirageExterne(BROCHE_A);
  bool b = tirageExterne(BROCHE_B);
  Serial.printf("   GPIO 21 (SDA, fil blanc) : %s\n", a ? "HAUTE  (tirage present)" : "BASSE  (rien d accroche)");
  Serial.printf("   GPIO 22 (SCL, fil jaune) : %s\n", b ? "HAUTE  (tirage present)" : "BASSE  (rien d accroche)");

  if (!a && !b) {
    Serial.println("   => Les deux lignes sont mortes : l ecran n est pas alimente,");
    Serial.println("      ou les fils blanc et jaune ne font pas contact.");
    Serial.println("      VERIFIE EN PRIORITE : le fil ROUGE doit aller sur VIN (5 V),");
    Serial.println("      PAS sur 3V3 et PAS dans le Wago des capteurs.");
  } else if (a != b) {
    Serial.println("   => Une seule ligne repond : un des deux fils ne fait pas contact.");
  } else {
    Serial.println("   => Les deux lignes sont tirees au niveau haut : l ecran est alimente.");
  }

  Serial.println("--- 2. Scan avec SDA=21 / SCL=22 ---");
  int n1 = scanner(BROCHE_A, BROCHE_B);

  Serial.println("--- 3. Scan avec SDA=22 / SCL=21 (inverses) ---");
  int n2 = scanner(BROCHE_B, BROCHE_A);

  Serial.println("--- CONCLUSION ---");
  if (n1 > 0)      Serial.println("   CABLAGE OK. Si l ecran reste noir malgre ca, c est l alimentation 5 V.");
  else if (n2 > 0) Serial.println("   FILS INVERSES : echange le fil blanc et le fil jaune.");
  else             Serial.println("   Aucune reponse. Alimentation ou contact des fils.");

  Serial.println("\n(nouveau test dans 5 s - tu peux bouger un fil et regarder)");
  delay(5000);
}
