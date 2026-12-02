// =====================================================
//  PARKING 3 PLACES - capteurs HC-SR04
//  Imprimante : Creality CR-10S (plateau 300 x 300 mm)
//  Toutes les cotes sont en millimètres.
// =====================================================

// ---------- Réglages principaux ----------
L        = 280;   // largeur totale du parking (axe X)
P        = 220;   // profondeur totale (axe Y)
ep_sol   = 4;     // épaisseur du sol

nb_places    = 3;
larg_place   = 82;    // largeur d'une place (petites voitures ~ 35 mm de large)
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

// Butée de roue (évite que la voiture tape le capteur, HC-SR04 mini = 2 cm)
butee_dist = 35;  // distance entre butée et muret

marge_x = (L - nb_places*larg_place) / 2;
place_y0 = mur_y - prof_place;   // début des places (côté allée)

$fn = 64;

// ---------- Pièce complète ----------
parking();

module parking() {
    difference() {
        union() {
            // sol
            cube([L, P, ep_sol]);
            // bordures latérales et arrière
            bordures();
            // lignes de séparation des places
            lignes();
            // muret capteurs
            muret();
            // butées de roue
            for (i=[0:nb_places-1]) butee(i);
            // numéros des places
            for (i=[0:nb_places-1]) numero(i);
            // flèches de circulation dans l'allée
            fleches();
        }
        // passage de câbles derrière le muret (rainure dans le sol)
        translate([marge_x, mur_y + mur_ep + 2, ep_sol - 2])
            cube([L - marge_x + 1, 10, 3]);
        // trou de sortie des câbles sur le côté droit (vers le boîtier)
        translate([L - 6, mur_y + mur_ep + 1, ep_sol])
            cube([10, 14, 12]);
    }
}

module bordures() {
    h = 8; e = 3;
    // gauche
    translate([0, place_y0 - 10, 0]) cube([e, P - place_y0 + 10, ep_sol + h]);
    // droite (avec ouverture câbles gérée dans difference)
    translate([L - e, place_y0 - 10, 0]) cube([e, P - place_y0 + 10, ep_sol + h]);
    // arrière
    translate([0, P - e, 0]) cube([L, e, ep_sol + h]);
}

module lignes() {
    for (i=[0:nb_places]) {
        x = marge_x + i*larg_place - ligne_larg/2;
        translate([x, place_y0, ep_sol - 0.01])
            cube([ligne_larg, prof_place, ligne_haut]);
    }
    // ligne d'entrée des places (pointillés)
    for (x=[marge_x : 12 : L - marge_x - 6])
        translate([x, place_y0 - ligne_larg, ep_sol - 0.01])
            cube([6, ligne_larg, ligne_haut]);
}

module muret() {
    difference() {
        union() {
            translate([marge_x - ligne_larg/2, mur_y, 0])
                cube([nb_places*larg_place + ligne_larg, mur_ep, ep_sol + mur_haut]);
            // glissières derrière chaque capteur pour tenir le circuit
            for (i=[0:nb_places-1]) glissieres(i);
        }
        // trous des capteurs
        for (i=[0:nb_places-1]) {
            cx = marge_x + (i + 0.5)*larg_place;
            for (s=[-1, 1])
                translate([cx + s*hc_entraxe/2, mur_y - 1, ep_sol + hc_z])
                    rotate([-90, 0, 0]) cylinder(d = hc_trou_d, h = mur_ep + 2);
        }
    }
}

// Deux poteaux avec une fente de chaque côté du circuit HC-SR04 :
// on glisse le module par le haut, ses yeux passent dans les trous du muret.
// Les yeux font ~12 mm de long -> le circuit est ~9 mm derrière le muret.
hc_recul = 8.5;   // distance face arrière du muret -> face avant du circuit
module glissieres(i) {
    cx = marge_x + (i + 0.5)*larg_place;
    for (s=[-1, 1]) {
        x_in = cx + s*(hc_pcb_l/2 - 1.5);          // face intérieure du poteau
        x0   = s < 0 ? x_in - 6 : x_in;
        translate([0, mur_y + mur_ep, ep_sol])
        difference() {
            translate([x0, 4, 0]) cube([6, hc_recul + 2 + 3 - 4, hc_z + hc_pcb_h/2 + 3]);
            // fente pour le bord du circuit (2 mm d'épaisseur)
            translate([s < 0 ? x_in - 2.5 : x_in - 0.01, hc_recul, hc_z - hc_pcb_h/2])
                cube([2.51, 2, 50]);
        }
    }
}

module butee(i) {
    cx = marge_x + (i + 0.5)*larg_place;
    translate([cx - 25, mur_y - butee_dist - 4, ep_sol - 0.01])
        hull() {
            cube([50, 4, 0.1]);
            translate([0, 1, 0]) cube([50, 2, 4]);
        }
}

module numero(i) {
    cx = marge_x + (i + 0.5)*larg_place;
    translate([cx, place_y0 + 25, ep_sol - 0.01])
        linear_extrude(ligne_haut)
            text(str(i + 1), size = 18, font = "DejaVu Sans:style=Bold",
                 halign = "center", valign = "center");
}

module fleches() {
    y = place_y0 - 35;
    for (x=[50, 140, 230])
        translate([x, y, ep_sol - 0.01])
            linear_extrude(ligne_haut)
                polygon([[-15,-3],[5,-3],[5,-8],[16,0],[5,8],[5,3],[-15,3]]);
}
