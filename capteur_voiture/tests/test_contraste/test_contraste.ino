/*
  TEST CONTRASTE - faire apparaitre le texte en 3,3 V

  Le controleur de cet ecran possede un elevateur de tension interne
  (le "booster") et un reglage de contraste par logiciel. La bibliotheque
  Seeed ne les active pas : elle suppose une alimentation en 5 V.
  Ici on les active a la main.

  Le programme balaie les valeurs de contraste de 0 a 60 et affiche
  la valeur en cours. REGARDE L ECRAN : des qu un texte devient lisible,
  note le chiffre affiche dans le moniteur serie a ce moment-la.

  CABLAGE : celui qui marche, fil rouge sur 3V3 (PAS sur VIN).
*/

#include <Wire.h>
#include "rgb_lcd.h"

rgb_lcd lcd;

// Active l elevateur de tension et regle le contraste (0 a 63)
void reglerContraste(uint8_t niveau) {
  if (niveau > 63) niveau = 63;
  lcd.command(0x38);                               // jeu d instructions normal
  delay(2);
  lcd.command(0x39);                               // jeu d instructions etendu
  delay(2);
  lcd.command(0x14);                               // oscillateur interne
  delay(2);
  lcd.command(0x70 | (niveau & 0x0F));             // contraste, 4 bits de poids faible
  delay(2);
  lcd.command(0x5C | ((niveau >> 4) & 0x03));      // booster ON + 2 bits de poids fort
  delay(2);
  lcd.command(0x6C);                               // suiveur de tension ON
  delay(250);                                      // il lui faut le temps de monter
  lcd.command(0x38);                               // retour au jeu normal
  delay(2);
  lcd.command(0x0C);                               // affichage ON, pas de curseur
  delay(2);
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n=== TEST CONTRASTE ===");
  Serial.println("Regarde l ecran. Note le chiffre quand le texte devient lisible.\n");

  lcd.begin(16, 2);
  lcd.setRGB(255, 255, 255);       // fond blanc : meilleur contraste pour lire
}

void loop() {
  for (int niveau = 0; niveau <= 60; niveau += 4) {
    reglerContraste(niveau);

    lcd.setCursor(0, 0);
    lcd.print("CONTRASTE = ");
    lcd.print(niveau);
    lcd.print("   ");
    lcd.setCursor(0, 1);
    lcd.print("ABCDEFGH 12345678");

    Serial.printf("contraste = %d\n", niveau);
    delay(1800);
  }
  Serial.println("--- fin du balayage, on recommence ---\n");
}
