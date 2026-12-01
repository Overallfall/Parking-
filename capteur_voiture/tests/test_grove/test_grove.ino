/*
  Test des 3 modules Grove : buzzer + 2 LED vertes.
  Branchement : JAUNE = la broche ci-dessous | ROUGE = rail 3V3 | NOIR = rail GND | BLANC = rien

  Au demarrage : 2 bips, puis les LED clignotent chacune leur tour.
  Si une LED ne s'allume pas, tourne la petite vis orange (R2) sur le module : c'est
  le reglage de luminosite, il peut etre a fond dans le mauvais sens.
*/

const int PIN_BUZZER = 13;
const int PIN_LED1   = 33;
const int PIN_LED2   = 4;

void bip(int frequence, int duree) {
  tone(PIN_BUZZER, frequence);
  delay(duree);
  noTone(PIN_BUZZER);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_LED1, OUTPUT);
  pinMode(PIN_LED2, OUTPUT);
  Serial.println("Test Grove : 2 bips");
  bip(2000, 150); delay(150); bip(2600, 150);
}

void loop() {
  Serial.println("LED 1");
  digitalWrite(PIN_LED1, HIGH); delay(800); digitalWrite(PIN_LED1, LOW);

  Serial.println("LED 2");
  digitalWrite(PIN_LED2, HIGH); delay(800); digitalWrite(PIN_LED2, LOW);

  Serial.println("bip");
  bip(2000, 200);
  delay(1000);
}
