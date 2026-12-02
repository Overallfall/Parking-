// =====================================================
//  PARKING ZONE B - 3 places (B1, B2, B3 PMR) - capteurs HC-SR04
//  + panneau d'entrée (écran Grove LCD RGB 16x2 + 2 LED)
//  Projet SmartParking - Imprimante : Creality CR-10S (plateau 300 x 300 mm)
//  Toutes les cotes sont en millimètres.
// =====================================================

// ---------- Réglages principaux ----------
L        = 280;   // largeur totale du parking (axe X)
P        = 220;   // profondeur totale (axe Y)
ep_sol   = 4;     // épaisseur du sol

noms     = ["B1", "B2", "B3"];
largeurs = [78, 78, 100];   // B3 = place PMR, plus large
pmr      = [false, false, true];
prof_place   = 120;   // profondeur d'une place (petites voitures ~ 75 mm de long)
ligne_larg   = 2.5;   // largeur des lignes au sol
ligne_haut   = 0.8;   // relief des lignes

// Muret du fond qui porte les capteurs
mur_y     = 195;  // position du muret (face avant)
mur_ep    = 3;    // épaisseur du muret
mur_haut  = 40;   // hauteur du muret

// HC-SR04 (module standard)
hc_trou_d      = 16.8; // diamètre des "yeux" (16 mm + jeu)
hc_entraxe     = 26;   // distance entre les centres des 2 yeux
hc_z           = 16;   // hauteur du centre des yeux au-dessus du sol
hc_pcb_l       = 45.5; // largeur du circuit + jeu
hc_pcb_h       = 20.5; // hauteur du circuit + jeu
hc_recul       = 8.5;  // les yeux font ~12 mm : le circuit est ~9 mm derrière le muret

// Butée de roue : la voiture s'arrête à ~4 cm du capteur
// (le programme considère la place occupée sous 15 cm, le HC-SR04 ne mesure pas sous 2 cm)
butee_dist = 35;

// Panneau d'entrée : écran Grove LCD RGB Backlight (83 x 44 x 13 mm)
lcd_l = 84;  lcd_h = 45;  lcd_ep = 14;   // logement (avec jeu)
lcd_fen_l = 72;  lcd_fen_h = 26;         // fenêtre d'affichage
led_d = 5.3;                             // LED 5 mm des modules Grove
pan_x = 10;  pan_y = 2;  pan_l = 140;  pan_h = 80;  pan_ep = 3;

// ---------- Calculs ----------
total_places = largeurs[0] + largeurs[1] + largeurs[2];
marge_x  = (L - total_places) / 2;
place_y0 = mur_y - prof_place;   // début des places (côté allée)
function x_debut(i) = marge_x + (i == 0 ? 0 : i == 1 ? largeurs[0] : largeurs[0] + largeurs[1]);
function x_centre(i) = x_debut(i) + largeurs[i]/2;

$fn = 64;

parking();

module parking() {
    difference() {
        union() {
            cube([L, P, ep_sol]);                 // sol
            bordures();
            lignes();
            muret();
            for (i=[0:2]) butee(i);
            for (i=[0:2]) marquage(i);
            fleches();
            panneau();
        }
        // rainure pour les fils derrière le muret
        translate([marge_x, mur_y + mur_ep + 2, ep_sol - 2])
            cube([L - marge_x + 1, 10, 3]);
        // sortie des fils sur le côté droit (vers les boîtiers)
        translate([L - 6, mur_y + mur_ep + 1, ep_sol])
            cube([10, 14, 12]);
        // fenêtre écran + trous LED + textes gravés du panneau
        panneau_trous();
    }
}

module bordures() {
    h = 8; e = 3;
    translate([0, place_y0 - 10, 0]) cube([e, P - place_y0 + 10, ep_sol + h]);
    translate([L - e, place_y0 - 10, 0]) cube([e, P - place_y0 + 10, ep_sol + h]);
    translate([0, P - e, 0]) cube([L, e, ep_sol + h]);
}

module lignes() {
    for (i=[0:3]) {
        x = (i == 3 ? x_debut(2) + largeurs[2] : x_debut(i)) - ligne_larg/2;
        translate([x, place_y0, ep_sol - 0.01]) cube([ligne_larg, prof_place, ligne_haut]);
    }
    // pointillés à l'entrée des places
    for (x=[marge_x : 12 : L - marge_x - 6])
        translate([x, place_y0 - ligne_larg, ep_sol - 0.01]) cube([6, ligne_larg, ligne_haut]);
}

module muret() {
    difference() {
        union() {
            translate([marge_x - ligne_larg/2, mur_y, 0])
                cube([total_places + ligne_larg, mur_ep, ep_sol + mur_haut]);
            for (i=[0:2]) glissieres(x_centre(i));
        }
        for (i=[0:2], s=[-1, 1])
            translate([x_centre(i) + s*hc_entraxe/2, mur_y - 1, ep_sol + hc_z])
                rotate([-90, 0, 0]) cylinder(d = hc_trou_d, h = mur_ep + 2);
        // nom de la place gravé sur le muret, au-dessus des capteurs
        for (i=[0:2])
            translate([x_centre(i), mur_y + 0.6, ep_sol + 32]) rotate([90, 0, 0])
                linear_extrude(1) text(noms[i], size = 7, font = "DejaVu Sans:style=Bold",
                                       halign = "center", valign = "center");
    }
}

// Deux poteaux à fente de chaque côté du circuit HC-SR04 :
// on glisse le module par le haut, ses yeux passent dans les trous du muret.
module glissieres(cx) {
    for (s=[-1, 1]) {
        x_in = cx + s*(hc_pcb_l/2 - 1.5);
        x0   = s < 0 ? x_in - 6 : x_in;
        translate([0, mur_y + mur_ep, ep_sol])
        difference() {
            translate([x0, 4, 0]) cube([6, hc_recul + 1, hc_z + hc_pcb_h/2 + 3]);
            translate([s < 0 ? x_in - 2.5 : x_in - 0.01, hc_recul, hc_z - hc_pcb_h/2])
                cube([2.51, 2, 50]);
        }
    }
}

module butee(i) {
    translate([x_centre(i) - 25, mur_y - butee_dist - 4, ep_sol - 0.01])
        hull() { cube([50, 4, 0.1]); translate([0, 1, 0]) cube([50, 2, 4]); }
}

module marquage(i) {
    translate([x_centre(i), place_y0 + 22, ep_sol - 0.01]) linear_extrude(ligne_haut)
        text(noms[i], size = 15, font = "DejaVu Sans:style=Bold", halign = "center", valign = "center");
    if (pmr[i]) {
        translate([x_centre(i), place_y0 + 47, ep_sol - 0.01]) linear_extrude(ligne_haut)
            text("PMR", size = 8, font = "DejaVu Sans:style=Bold", halign = "center", valign = "center");
        // cadre autour du marquage PMR
        translate([x_centre(i), place_y0 + 35, ep_sol - 0.01]) linear_extrude(ligne_haut)
            difference() { square([70, 46], center = true); square([66, 42], center = true); }
    }
}

module fleches() {
    y = place_y0 - 35;
    for (x=[175, 235])
        translate([x, y, ep_sol - 0.01]) linear_extrude(ligne_haut)
            polygon([[-15,-3],[5,-3],[5,-8],[16,0],[5,8],[5,3],[-15,3]]);
}

// ---------- Panneau d'entrée ----------
pan_cx = pan_x + pan_l/2;
lcd_cz = ep_sol + 40;            // hauteur du centre de l'écran
led_dx = 55;                     // LED à gauche et à droite de l'écran

module panneau() {
    // plaque avant
    translate([pan_x, pan_y, 0]) cube([pan_l, pan_ep, ep_sol + pan_h]);
    // logement de l'écran derrière la plaque : 2 rails + petite tablette
    yb = pan_y + pan_ep - 0.01;
    for (s=[-1, 1]) {
        x0 = s < 0 ? pan_cx - lcd_l/2 - 3 : pan_cx + lcd_l/2;
        translate([x0, yb, 0]) cube([3, lcd_ep + 2, lcd_cz + lcd_h/2]);
        // petit rebord arrière qui retient l'écran
        translate([s < 0 ? x0 + 2.99 : x0 - 3.99, yb + lcd_ep, lcd_cz - lcd_h/2])
            cube([4, 2, lcd_h]);
    }
    translate([pan_cx - lcd_l/2 - 0.01, yb, 0]) cube([lcd_l + 0.02, lcd_ep + 2, lcd_cz - lcd_h/2]);
    // jambes de renfort aux extrémités
    for (x=[pan_x, pan_x + pan_l - 3])
        translate([x + 0.01, yb, 0]) hull() {
            cube([2.98, 15, ep_sol + 0.1]);
            cube([2.98, 0.1, ep_sol + pan_h - 10]);
        }
    // titre en relief
    translate([pan_cx, pan_y + 0.01, ep_sol + 70]) rotate([90, 0, 0])
        linear_extrude(0.8) text("ZONE B", size = 9, font = "DejaVu Sans:style=Bold",
                                 halign = "center", valign = "center");
}

module panneau_trous() {
    // fenêtre de l'écran
    translate([pan_cx - lcd_fen_l/2, pan_y - 1, lcd_cz - lcd_fen_h/2])
        cube([lcd_fen_l, pan_ep + 2, lcd_fen_h]);
    // trous des 2 LED vertes + textes gravés
    for (s=[-1, 1]) {
        translate([pan_cx + s*led_dx, pan_y - 1, lcd_cz])
            rotate([-90, 0, 0]) cylinder(d = led_d, h = pan_ep + 2);
        translate([pan_cx + s*led_dx, pan_y + 0.6, lcd_cz - 12]) rotate([90, 0, 0])
            linear_extrude(1) text(s < 0 ? "LIBRE" : "COMPLET", size = 3.6,
                                   font = "DejaVu Sans:style=Bold", halign = "center", valign = "center");
    }
}
