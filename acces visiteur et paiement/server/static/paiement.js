/* Borne de caisse — clavier tactile, consultation et encaissement d'un ticket. */

const $ = (id) => document.getElementById(id);

const etat = {
  pin: "",
  ticket: null,
  paiementEnCours: false,
  rechercheEnCours: false,
};

/* ------------------------------------------------------------------ */
/*  Formatage                                                          */
/* ------------------------------------------------------------------ */
function euro(cents) {
  return (Number(cents || 0) / 100).toFixed(2).replace(".", ",") + " €";
}

function duree(minutes) {
  const total = Math.max(0, Number(minutes) || 0);
  if (total < 60) return total + " min";
  const h = Math.floor(total / 60);
  const m = total % 60;
  return h + " h " + String(m).padStart(2, "0");
}

function heure(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function heureSeule(date) {
  return date.toLocaleTimeString("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

/* ------------------------------------------------------------------ */
/*  Messages                                                           */
/* ------------------------------------------------------------------ */
const MESSAGES = {
  CODE_INVALIDE: "Saisissez les 4 chiffres imprimés sur le ticket.",
  TICKET_INTROUVABLE: "Aucun ticket ne correspond à ce code. Vérifiez les chiffres affichés par la borne d'entrée.",
  DEJA_SORTI: "Ce ticket a déjà servi : le véhicule est sorti du parking.",
  DEJA_PAYE: "Ce ticket est déjà réglé. Présentez-vous directement à la borne de sortie.",
  BASE_INDISPONIBLE: "La base MySQL est indisponible. Prévenez le gérant.",
  RESEAU: "Serveur injoignable. Vérifiez que Flask est démarré, puis réessayez.",
};

function messageMotif(motif) {
  return MESSAGES[motif] || "Opération impossible (" + motif + ").";
}

function afficherErreur(texte) {
  const noeud = $("pin-error");
  if (!noeud) return;
  if (!texte) {
    noeud.textContent = "";
    noeud.classList.add("hidden");
    return;
  }
  noeud.textContent = texte;
  noeud.classList.remove("hidden");
}

function majLegende(texte) {
  const noeud = $("pin-caption");
  if (noeud) noeud.textContent = texte;
}

/* ------------------------------------------------------------------ */
/*  Afficheur 4 chiffres                                                */
/* ------------------------------------------------------------------ */
function majPin() {
  for (let i = 0; i < 4; i += 1) {
    const boite = $("digit-box-" + i);
    const valeur = $("digit-val-" + i);
    const chiffre = etat.pin[i] || "";

    valeur.textContent = chiffre;
    boite.classList.toggle("opacity-40", !chiffre);
    boite.classList.toggle("pin-digit-filled", Boolean(chiffre));
    boite.classList.toggle(
      "pin-digit-active",
      !chiffre && i === etat.pin.length && etat.pin.length < 4
    );
  }

  $("pin-status-label").textContent = "Saisie active (" + etat.pin.length + "/4)";
}

/* ------------------------------------------------------------------ */
/*  Justificatif                                                       */
/* ------------------------------------------------------------------ */
const BADGES = {
  en_cours: ["À RÉGLER", "bg-amber-400/15 text-amber-300"],
  paye: ["PAYÉ", "bg-secondary/15 text-secondary"],
  sorti: ["SORTI", "bg-surface-container-highest text-on-surface-variant"],
};

const ETATS = {
  en_cours: ["À RÉGLER", "text-amber-300"],
  paye: ["PAYÉ", "text-secondary"],
  sorti: ["SORTI", "text-on-surface-variant"],
};

function reinitialiserTicket() {
  etat.ticket = null;

  $("receipt-ticket-id").textContent = "#TK-—-";
  $("receipt-state").textContent = "—";
  $("receipt-state").className =
    "font-label-code text-label-code font-bold text-secondary";
  $("receipt-plate").textContent = "—";
  $("receipt-entry-time").textContent = "—";
  $("receipt-pay-time").textContent = "—";
  $("receipt-duration").textContent = "—";
  $("receipt-base-fee").textContent = "0,00 €";
  $("receipt-extra-fee").textContent = "—";
  $("receipt-tva").textContent = "—";
  $("receipt-total").textContent = "—";

  const badge = $("receipt-status-badge");
  badge.textContent = "EN ATTENTE";
  badge.className =
    "rounded-lg bg-surface-container-high px-space-sm py-space-xs font-label-code text-label-code text-on-surface-variant";

  const bouton = $("pay-button");
  bouton.disabled = true;
  $("pay-button-label").textContent = "SAISISSEZ UN TICKET";
}

function afficherTicket(ticket) {
  etat.ticket = ticket;
  afficherErreur("");

  const statut = ticket.statut || "en_cours";
  const montant = Number(ticket.montant_cents) || 0;
  const tva = Math.round((montant * 20) / 120);

  const badge = $("receipt-status-badge");
  const [badgeTexte, badgeClasse] = BADGES[statut] || [statut, "bg-surface-container-high text-on-surface-variant"];
  badge.textContent = badgeTexte;
  badge.className =
    "rounded-lg px-space-sm py-space-xs font-label-code text-label-code " + badgeClasse;

  const [etatTexte, etatClasse] = ETATS[statut] || [statut, "text-on-surface-variant"];
  $("receipt-ticket-id").textContent = "#TK-" + ticket.code;
  $("receipt-state").textContent = etatTexte;
  $("receipt-state").className =
    "font-label-code text-label-code font-bold " + etatClasse;

  $("receipt-plate").textContent = ticket.plaque || "—";
  $("receipt-entry-time").textContent = heure(ticket.entree);
  $("receipt-pay-time").textContent = ticket.paye_le ? heure(ticket.paye_le) : "—";
  $("receipt-duration").textContent = duree(ticket.duree_minutes);

  $("receipt-base-fee").textContent = "0,00 €";
  $("receipt-extra-fee").textContent = "0,00 €";
  $("receipt-tva").textContent = "—";

  if (statut === "en_cours") {
    $("receipt-extra-fee").textContent = euro(montant);
    $("receipt-tva").textContent = euro(tva);
  } else if (montant > 0) {
    $("receipt-extra-fee").textContent = euro(montant);
    $("receipt-tva").textContent = euro(tva);
  }

  $("receipt-total").textContent = euro(montant);

  const bouton = $("pay-button");
  const libelle = $("pay-button-label");

  if (statut === "en_cours") {
    bouton.disabled = false;
    libelle.textContent =
      montant === 0 ? "VALIDER LE TICKET (GRATUIT)" : "PAYER " + euro(montant);
  } else if (statut === "paye") {
    bouton.disabled = true;
    libelle.textContent = "TICKET DÉJÀ PAYÉ";
  } else {
    bouton.disabled = true;
    libelle.textContent = "TICKET CLÔTURÉ";
  }
}

/* ------------------------------------------------------------------ */
/*  Appels serveur                                                     */
/* ------------------------------------------------------------------ */
async function rechercher(code) {
  if (etat.rechercheEnCours) return;
  etat.rechercheEnCours = true;
  majLegende("Recherche du ticket…");

  try {
    const reponse = await fetch("/api/ticket/" + encodeURIComponent(code), {
      headers: { Accept: "application/json" },
    });
    const donnees = await reponse.json();

    if (donnees.ok) {
      afficherTicket(donnees.ticket);
      majLegende("Ticket trouvé — vérifiez le montant puis validez");
      return;
    }

    if (donnees.motif === "DEJA_SORTI" && donnees.ticket) {
      afficherTicket(donnees.ticket);
      afficherErreur(messageMotif("DEJA_SORTI"));
      majLegende("Ticket clôturé");
      return;
    }

    reinitialiserTicket();
    afficherErreur(messageMotif(donnees.motif || "REFUS"));
    majLegende("Saisissez votre code ticket");
  } catch (_erreur) {
    reinitialiserTicket();
    afficherErreur(messageMotif("RESEAU"));
    majLegende("Serveur injoignable");
  } finally {
    etat.rechercheEnCours = false;
  }
}

async function payer() {
  if (etat.paiementEnCours || !etat.ticket) return;
  if (etat.ticket.statut !== "en_cours") return;

  etat.paiementEnCours = true;
  afficherErreur("");

  const bouton = $("pay-button");
  const libelle = $("pay-button-label");
  bouton.disabled = true;
  libelle.textContent = "ENCAISSEMENT…";

  try {
    const reponse = await fetch("/api/paiement", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ code: etat.ticket.code }),
    });
    const donnees = await reponse.json();

    if (donnees.ok) {
      afficherTicket(donnees.ticket);
      ouvrirModal(donnees);
      majLegende("Paiement enregistré — ticket débloqué");
    } else {
      if (donnees.ticket) afficherTicket(donnees.ticket);
      afficherErreur(messageMotif(donnees.motif || "REFUS"));
      bouton.disabled = false;
    }
  } catch (_erreur) {
    afficherErreur(messageMotif("RESEAU"));
    bouton.disabled = false;
  } finally {
    etat.paiementEnCours = false;
    if (etat.ticket) afficherTicket(etat.ticket);
  }
}

/* ------------------------------------------------------------------ */
/*  Modale de confirmation                                             */
/* ------------------------------------------------------------------ */
function ouvrirModal(donnees) {
  const ticket = donnees.ticket || etat.ticket || {};
  const montant = Number(donnees.montant_cents) || 0;

  $("modal-ticket-id").textContent = "#TK-" + (ticket.code || "—-");
  $("modal-amount").textContent = euro(montant);
  $("modal-message").textContent =
    montant === 0
      ? "Aucun montant à régler. Présentez-vous à la borne de sortie avec votre code."
      : "Présentez-vous à la borne de sortie et saisissez votre code.";

  const modale = $("payment-modal");
  modale.classList.remove("hidden");
  modale.classList.add("flex");
}

function closeModal() {
  const modale = $("payment-modal");
  modale.classList.add("hidden");
  modale.classList.remove("flex");
}

function nouveauTicket() {
  closeModal();
  etat.pin = "";
  reinitialiserTicket();
  afficherErreur("");
  majPin();
  majLegende("Saisissez votre code ticket");
}

/* ------------------------------------------------------------------ */
/*  Clavier tactile & clavier physique                                 */
/* ------------------------------------------------------------------ */
function appendPin(chiffre) {
  if (etat.paiementEnCours) return;
  if (!/^\d$/.test(chiffre)) return;

  afficherErreur("");

  if (etat.pin.length >= 4) {
    return;
  }

  etat.pin += chiffre;

  if (etat.ticket) {
    reinitialiserTicket();
    majLegende("Saisie en cours…");
  }

  majPin();

  if (etat.pin.length === 4) {
    rechercher(etat.pin);
  } else {
    majLegende("Encore " + (4 - etat.pin.length) + " chiffre(s)");
  }
}

function backspacePin() {
  if (etat.paiementEnCours) return;
  if (!etat.pin) return;

  etat.pin = etat.pin.slice(0, -1);
  afficherErreur("");
  reinitialiserTicket();
  majPin();
  majLegende("Saisissez votre code ticket");
}

function validateCurrentTicket() {
  if (etat.pin.length !== 4) {
    afficherErreur("Il manque des chiffres : le code comporte 4 chiffres.");
    majLegende("Code incomplet");
    return;
  }
  rechercher(etat.pin);
}

function callIntercom() {
  afficherErreur("");
  majLegende("Aucun interphone n'est raccordé à cette maquette : adressez-vous à l'accueil.");
}

/* ------------------------------------------------------------------ */
/*  Horloge                                                            */
/* ------------------------------------------------------------------ */
function majHorloge() {
  const noeud = $("clock");
  if (noeud) noeud.textContent = heureSeule(new Date());
}

/* ------------------------------------------------------------------ */
/*  Initialisation                                                     */
/* ------------------------------------------------------------------ */
document.addEventListener("DOMContentLoaded", () => {
  majHorloge();
  setInterval(majHorloge, 1000);

  reinitialiserTicket();
  majPin();

  $("pay-button").addEventListener("click", payer);

  $("payment-modal").addEventListener("click", (evenement) => {
    if (evenement.target === $("payment-modal")) closeModal();
  });

  document.addEventListener("keydown", (evenement) => {
    if (evenement.key >= "0" && evenement.key <= "9") {
      appendPin(evenement.key);
      return;
    }
    if (evenement.key === "Backspace") {
      evenement.preventDefault();
      backspacePin();
      return;
    }
    if (evenement.key === "Enter") {
      if (!$("payment-modal").classList.contains("hidden")) {
        closeModal();
      } else {
        validateCurrentTicket();
      }
      return;
    }
    if (evenement.key === "Escape") closeModal();
  });

  // Lien direct depuis le tableau de bord : /paiement?code=4589
  const codeUrl = (new URLSearchParams(window.location.search).get("code") || "").trim();
  if (/^\d{4}$/.test(codeUrl)) {
    etat.pin = codeUrl;
    majPin();
    rechercher(codeUrl);
  }
});
