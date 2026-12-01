/*
  TEST ECRAN SEUL - Grove LCD RGB
  Rien d autre : pas de WiFi, pas de capteur, pas de serveur.
  Le but est de savoir si l ecran repond, point.

  Le retroeclairage change de couleur toutes les 2 secondes :
  ROUGE -> VERT -> BLEU -> BLANC. Impossible de rater le changement.
  Si les couleurs defilent, la liaison I2C fonctionne.
*/

#include <Wire.h>
#include "rgb_lcd.h"

rgb_lcd lcd;

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n=== TEST ECRAN SEUL ===");

  Wire.begin(21, 22);          // SDA = 21 (fil blanc), SCL = 22 (fil jaune)

  // L ecran repond-il a son adresse ?
  Wire.beginTransmission(0x3E);
  bool afficheurOK = (Wire.endTransmission() == 0);
  Wire.beginTransmission(0x62);
  bool rgbOK = (Wire.endTransmission() == 0);
  Serial.printf("Afficheur 0x3E : %s\n", afficheurOK ? "REPOND" : "muet");
  Serial.printf("Retroeclairage 0x62 : %s\n", rgbOK ? "REPOND" : "muet");
  if (!afficheurOK && !rgbOK) {
    Serial.println(">> L ecran ne repond pas du tout.");
    Serial.println(">> Essaie le fil ROUGE sur 3V3 au lieu de VIN, puis reteleverse.");
  }

  lcd.begin(16, 2);
  lcd.setRGB(255, 255, 255);
  lcd.setCursor(0, 0);
  lcd.print("TEST ECRAN");
  lcd.setCursor(0, 1);
  lcd.print("Grove LCD RGB");
}

void loop() {
  const char* noms[]   = {"ROUGE", "VERT", "BLEU", "BLANC"};
  const int couleurs[][3] = {{255,0,0}, {0,255,0}, {0,0,255}, {255,255,255}};

  for (int i = 0; i < 4; i++) {
    lcd.setRGB(couleurs[i][0], couleurs[i][1], couleurs[i][2]);
    lcd.setCursor(0, 1);
    lcd.print("                ");          // efface la ligne
    lcd.setCursor(0, 1);
    lcd.print(noms[i]);
    Serial.printf("couleur -> %s\n", noms[i]);
    delay(2000);
  }
}
