/*
  Test du Grove Buzzer tout seul.
  Branchement : fil JAUNE -> GPIO 13   |   ROUGE -> 3V3   |   NOIR -> GND   |   BLANC -> rien

  Si tu entends 3 bips au demarrage puis un bip toutes les 2 s, c'est bon.
  Si tu n'entends rien : passe le fil rouge sur VIN (5 V) au lieu de 3V3.
*/

const int PIN_BUZZER = 13;

void bip(int frequence, int duree) {
  tone(PIN_BUZZER, frequence);   // fait vibrer le buzzer a cette frequence (en Hz)
  delay(duree);
  noTone(PIN_BUZZER);            // silence
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_BUZZER, OUTPUT);
  Serial.println("Test buzzer : 3 bips de demarrage");
  for (int i = 0; i < 3; i++) { bip(2000, 120); delay(120); }
}

void loop() {
  Serial.println("bip");
  bip(2000, 200);      // 2000 Hz pendant 200 ms
  delay(2000);
}
