// Logique de la page de supervision (JavaScript simple, sans bibliothèque).
const $ = (id) => document.getElementById(id);
let evenementCourant = null;
let plaqueCourante = null;     // plaque du dernier résultat (pour « enregistrer cette plaque »)

function contexte() {
  const f = new FormData();
  f.append("heure", $("heure").value);
  f.append("zone", $("zone").value);
  f.append("porte", $("porte").value);
  if ($("parking-plein").checked) f.append("parking_plein", "1");
  return f;
}

function texteValeur(v) { return v === true ? "vrai" : v === false ? "faux" : v; }
function fmt(x) { return (x === null || x === undefined || x === "") ? "-" : Number(x).toFixed(2); }
function echapper(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])); }

// ------------------------------------------------ État du chargement des modèles
async function suivreEtat() {
  const r = await (await fetch("/api/etat")).json();
  const e = $("etat");
  e.className = "etat " + r.etat;
  e.textContent = r.message;
  $("btn-analyser").disabled = r.etat !== "pret";
  $("btn-occupation").disabled = r.etat !== "pret";
  if (r.etat === "chargement") setTimeout(suivreEtat, 1500);
}

async function chargerDemo() {
  const fichiers = await (await fetch("/api/demo")).json();
  $("demo").innerHTML = fichiers.length
    ? fichiers.map(f => `<option>${echapper(f)}</option>`).join("")
    : "<option value=''>(aucun fichier dans data/demo)</option>";
}

// ------------------------------------------------ Envoi d'une analyse
async function envoyer(url, formulaire, bouton) {
  const libelle = bouton.textContent;
  bouton.disabled = true; bouton.textContent = "Analyse…";
  try {
    const rep = await fetch(url, { method: "POST", body: formulaire });
    const r = await rep.json();
    if (!rep.ok) throw new Error(r.erreur || "Erreur");
    afficher(r);
    chargerHistorique();
  } catch (e) {
    alert(e.message);
  } finally {
    bouton.disabled = false; bouton.textContent = libelle;
    if (url.includes("analyser")) suivreEtat();
  }
}

$("btn-analyser").onclick = () => {
  const f = contexte();
  if ($("fichier").files.length) f.append("fichier", $("fichier").files[0]);
  else f.append("demo", $("demo").value);
  envoyer("/api/analyser", f, $("btn-analyser"));
};
// (Bonus) Occupation des places : met à jour la case « Parking complet »
$("btn-occupation").onclick = async () => {
  const f = new FormData(), b = $("btn-occupation"), libelle = b.textContent;
  if ($("fichier").files.length) f.append("fichier", $("fichier").files[0]);
  else f.append("demo", $("demo").value);
  b.disabled = true; b.textContent = "Analyse…";
  try {
    const rep = await fetch("/api/occupation", { method: "POST", body: f });
    const r = await rep.json();
    if (!rep.ok) throw new Error(r.erreur || "Erreur");
    $("parking-plein").checked = r.plein;
    $("occ-resume").textContent = `${r.nb_occupees}/${r.nb_places} places occupées : ` +
      r.places.map(p => `${p.id} ${p.occupee ? "occupée" : "libre"}`).join(", ") +
      (r.plein ? ". Parking COMPLET." : ".");
    $("vide").hidden = true; $("contenu").hidden = false;
    $("bandeau").className = "bandeau d-OCCUPATION";
    $("bandeau").innerHTML = `<span>OCCUPATION : ${r.nb_libres} place(s) libre(s)</span><small>${r.nb_occupees}/${r.nb_places} occupées</small>`;
    $("image").parentElement.hidden = false;
    modeOccupation(true);
    $("image").src = r.image;
    $("operateur").hidden = true;
    $("explication").textContent = $("occ-resume").textContent +
      " Une place est occupée si le centre d'une boîte de véhicule est dans son polygone (config/places.json).";
    $("trace").innerHTML = "<tr><td colspan=7>Pas d'inférence : analyse d'occupation seule.</td></tr>";
  } catch (e) { alert(e.message); }
  finally { b.disabled = false; b.textContent = libelle; }
};

$("btn-manuel").onclick = () => {
  const f = contexte();
  f.append("plaque", $("plaque").value);
  envoyer("/api/manuel", f, $("btn-manuel"));
};
$("plaque").addEventListener("keydown", e => { if (e.key === "Enter") $("btn-manuel").click(); });
document.querySelectorAll(".exemples a").forEach(a => a.onclick = () => {
  $("plaque").value = a.dataset.p; $("btn-manuel").click();
});
$("fichier").onchange = () => { if ($("fichier").files.length) $("demo").selectedIndex = -1; };
$("demo").onchange = () => { $("fichier").value = ""; };

// ------------------------------------------------ Affichage du résultat
// En mode « occupation », on masque les informations propres à une plaque
function modeOccupation(actif) {
  $("i-plaque").closest("table").parentElement.hidden = actif;
  document.querySelectorAll("#contenu details").forEach(d => d.hidden = actif);
  if (actif) $("contenu").querySelector(".grille").style.gridTemplateColumns = "1fr";
}
function afficher(r) {
  const ev = r.evenement, s = r.sortie, p = ev.plate || {}, v = ev.vehicle || {};
  evenementCourant = ev.event_id;
  modeOccupation(false);
  $("vide").hidden = true; $("contenu").hidden = false;

  $("bandeau").className = "bandeau d-" + s.decision;
  $("bandeau").innerHTML = `<span>${s.decision.replaceAll("_", " ")}</span><small>certitude ${fmt(s.certainty)}</small>`;

  // Saisie manuelle : pas d'image, le tableau prend toute la largeur
  $("image").parentElement.hidden = !r.image;
  $("contenu").querySelector(".grille").style.gridTemplateColumns = r.image ? "" : "1fr";
  if (r.image) $("image").src = r.image + "?t=" + Date.now();

  $("i-plaque").textContent = p.display || p.normalized || "(aucune)";
  $("i-brut").textContent = p.raw_text || "-";
  $("i-conf").textContent = ev.manual_input ? "saisie manuelle" : fmt(p.ocr_confidence);
  $("i-format").textContent = p.format_valid ? "oui" : "non";
  $("i-corr").textContent = (p.corrections_applied || []).join(", ") || "aucune";
  $("i-vehicule").textContent = ev.manual_input ? "-" :
    (v.detected ? `${v.class} (${fmt(v.detection_confidence)})` : "aucun détecté (OCR sur l'image entière)");

  $("operateur").hidden = s.decision !== "VALIDATION_OPERATEUR";
  $("op-msg").textContent = "";
  // Bouton « Valider et enregistrer » : seulement pour une plaque lisible et inconnue
  const inconnue = s.faits_initiaux.some(f => f.fait === "plaque_autorisee" && f.cf < 0);
  plaqueCourante = p.normalized;
  $("btn-enregistrer").hidden = !(p.format_valid && inconnue);

  $("explication").textContent = s.explanation;
  $("trace").innerHTML = s.trace.map(d => `
    <tr><td>${d.cycle}</td>
        <td>${d.id}<div class="desc">${echapper(d.description)}</div></td>
        <td>${d.premisses.map(x => `${echapper(x.condition)} <b>(${fmt(x.cf)})</b>`).join("<br>ET ")}</td>
        <td>${echapper(d.conclusion)}</td>
        <td>${fmt(d.cf)}</td><td>${fmt(d.cf_calcule)}</td><td><b>${fmt(d.cf_resultant)}</b></td></tr>`).join("")
    || "<tr><td colspan=7>Aucune règle déclenchée.</td></tr>";

  const faits = l => l.map(f => `${f.fait} = ${texteValeur(f.valeur)}   (CF ${f.cf})`).join("\n");
  $("faits-init").textContent = "Faits initiaux :\n\n" + faits(s.faits_initiaux);
  $("faits-fin").textContent = "Faits après saturation :\n\n" + faits(s.faits_finaux);
  $("json-entree").textContent = "Entrée (vision) :\n" + JSON.stringify(ev, null, 2);
  const sortieCourte = { event_id: s.event_id, decision: s.decision, certainty: s.certainty,
                         fired_rules: s.fired_rules, explanation: s.explanation };
  $("json-sortie").textContent = "Sortie (système expert) :\n" + JSON.stringify(sortieCourte, null, 2);
}

document.querySelectorAll("#operateur button[data-choix]").forEach(b => b.onclick = async () => {
  const f = new FormData();
  f.append("event_id", evenementCourant); f.append("choix", b.dataset.choix);
  await fetch("/api/operateur", { method: "POST", body: f });
  $("op-msg").textContent = "Enregistré : " + b.dataset.choix;
  chargerHistorique();
});

// (C) L'opérateur accepte une plaque inconnue ET l'enregistre comme autorisée
$("btn-enregistrer").onclick = async () => {
  const f = new FormData();
  f.append("event_id", evenementCourant); f.append("choix", "ACCES_ACCORDE");
  await fetch("/api/operateur", { method: "POST", body: f });
  chargerHistorique();
  await afficherVue("vue-gestion");     // attendre la liste des profils avant de pré-remplir
  formulaireVehicule(null);
  $("v-plaque").value = plaqueCourante;
  if ([...$("v-profil").options].some(o => o.value === "INVITE")) $("v-profil").value = "INVITE";
  $("v-fin").value = new Date().toISOString().slice(0, 10);       // invité : valable aujourd'hui
  majInfoProfil();
  message("v-msg", "attention", `Accès validé pour ${plaqueCourante}. Complétez le propriétaire, ` +
          "vérifiez le profil et la date, puis cliquez sur « Ajouter ».");
  $("v-proprietaire").focus();
};

// ------------------------------------------------ Onglets
async function afficherVue(id) {
  document.querySelectorAll(".onglet").forEach(o => o.classList.toggle("actif", o.dataset.vue === id));
  $("vue-supervision").hidden = id !== "vue-supervision";
  $("vue-gestion").hidden = id !== "vue-gestion";
  if (id === "vue-gestion") await chargerReferentiel();
}
document.querySelectorAll(".onglet").forEach(o => o.onclick = () => afficherVue(o.dataset.vue));

// ------------------------------------------------ Gestion des véhicules autorisés et de l'alerte
let referentiel = { profils: {}, vehicules: [], alerte: [] };
let plaqueEnModification = null;   // null = mode ajout

function message(id, type, texte) {
  $(id).className = "msg-" + type; $(id).textContent = texte;
}

async function appeler(url, donnees) {
  const f = new FormData();
  Object.entries(donnees || {}).forEach(([k, v]) => f.append(k, v));
  const rep = await fetch(url, { method: "POST", body: f });
  const r = await rep.json();
  if (!rep.ok) throw new Error(r.erreur || "Erreur");
  return r;
}

function majInfoProfil() {
  const p = referentiel.profils[$("v-profil").value];
  $("v-profil-info").textContent = p ? `Horaires ${p.horaires[0]}h-${p.horaires[1]}h, zones ${p.zones.join(", ")}` : "";
}
$("v-profil").onchange = majInfoProfil;

async function chargerReferentiel(surligner) {
  referentiel = await (await fetch("/api/referentiel")).json();
  const choix = $("v-profil").value;
  $("v-profil").innerHTML = Object.keys(referentiel.profils).map(p => `<option>${p}</option>`).join("");
  if (choix) $("v-profil").value = choix;
  majInfoProfil();

  $("nb-vehicules").textContent = referentiel.vehicules.length;
  $("liste-vehicules").innerHTML = referentiel.vehicules.map(v => {
    const p = referentiel.profils[v.profil] || { horaires: ["?", "?"], zones: [] };
    const validite = v.valide_jusqu_au ? (v.expiree ? `<span class="pastille" style="background:#d62828">expirée le ${v.valide_jusqu_au}</span>`
                                                    : `jusqu'au ${v.valide_jusqu_au}`) : "permanente";
    return `<tr class="${v.expiree ? "expiree" : ""} ${v.plaque === surligner ? "surligne" : ""}">
      <td><b>${echapper(v.plaque)}</b></td><td>${echapper(v.proprietaire)}</td><td>${echapper(v.profil)}</td>
      <td>${p.horaires[0]}h-${p.horaires[1]}h · ${p.zones.join(", ")}</td><td>${validite}</td>
      <td>${echapper(v.ajoute_le || "-")}</td>
      <td><button class="petit" data-modifier="${echapper(v.plaque)}">Modifier</button>
          <button class="petit rouge" data-supprimer="${echapper(v.plaque)}">Supprimer</button></td></tr>`;
  }).join("") || "<tr><td colspan=7>Aucun véhicule autorisé.</td></tr>";

  $("nb-alerte").textContent = referentiel.alerte.length;
  $("liste-alerte").innerHTML = referentiel.alerte.map(v => `
    <tr class="${v.plaque === surligner ? "surligne" : ""}"><td><b>${echapper(v.plaque)}</b></td>
      <td>${echapper(v.motif)}</td><td>${echapper(v.ajoute_le || "-")}</td>
      <td><button class="petit" data-retirer="${echapper(v.plaque)}">Retirer</button></td></tr>`).join("")
    || "<tr><td colspan=4>Liste d'alerte vide.</td></tr>";

  document.querySelectorAll("[data-modifier]").forEach(b => b.onclick = () =>
    formulaireVehicule(referentiel.vehicules.find(v => v.plaque === b.dataset.modifier)));
  document.querySelectorAll("[data-supprimer]").forEach(b => b.onclick = async () => {
    if (!confirm(`Supprimer ${b.dataset.supprimer} des véhicules autorisés ?`)) return;
    try { await appeler(`/api/vehicules/${encodeURIComponent(b.dataset.supprimer)}/supprimer`);
          message("v-msg", "ok", `${b.dataset.supprimer} supprimée.`); chargerReferentiel(); }
    catch (e) { message("v-msg", "erreur", e.message); }
  });
  document.querySelectorAll("[data-retirer]").forEach(b => b.onclick = async () => {
    if (!confirm(`Retirer ${b.dataset.retirer} de la liste d'alerte ?`)) return;
    try { await appeler(`/api/alerte/${encodeURIComponent(b.dataset.retirer)}/supprimer`);
          message("a-msg", "ok", `${b.dataset.retirer} retirée de la liste d'alerte.`); chargerReferentiel(); }
    catch (e) { message("a-msg", "erreur", e.message); }
  });
}

// Formulaire en mode ajout (fiche = null) ou modification
function formulaireVehicule(fiche) {
  plaqueEnModification = fiche ? fiche.plaque : null;
  $("titre-form-vehicule").textContent = fiche ? `Modifier le véhicule ${fiche.plaque}` : "Ajouter un véhicule autorisé";
  $("v-plaque").value = fiche ? fiche.plaque : "";
  $("v-plaque").disabled = !!fiche;           // la plaque ne se modifie pas : supprimer puis ajouter
  $("v-proprietaire").value = fiche ? fiche.proprietaire : "";
  if (fiche) $("v-profil").value = fiche.profil;
  $("v-fin").value = fiche ? (fiche.valide_jusqu_au || "") : "";
  $("btn-v-enregistrer").textContent = fiche ? "Enregistrer les modifications" : "Ajouter";
  $("btn-v-annuler").hidden = !fiche;
  $("v-msg").textContent = "";
  majInfoProfil();
}
$("btn-v-annuler").onclick = () => formulaireVehicule(null);

$("btn-v-enregistrer").onclick = async () => {
  const donnees = { plaque: $("v-plaque").value, proprietaire: $("v-proprietaire").value,
                    profil: $("v-profil").value, valide_jusqu_au: $("v-fin").value };
  try {
    const r = plaqueEnModification
      ? await appeler(`/api/vehicules/${encodeURIComponent(plaqueEnModification)}/modifier`, donnees)
      : await appeler("/api/vehicules", donnees);
    formulaireVehicule(null);
    if (r.avertissements.length) message("v-msg", "attention", r.avertissements.join(" "));
    else message("v-msg", "ok", `${r.plaque} enregistrée. Elle sera reconnue dès le prochain passage.`);
    chargerReferentiel(r.plaque);
  } catch (e) { message("v-msg", "erreur", e.message); }
};

$("btn-a-ajouter").onclick = async () => {
  try {
    const r = await appeler("/api/alerte", { plaque: $("a-plaque").value, motif: $("a-motif").value });
    $("a-plaque").value = ""; $("a-motif").value = "";
    if (r.avertissements.length) message("a-msg", "attention", r.avertissements.join(" "));
    else message("a-msg", "ok", `${r.plaque} ajoutée à la liste d'alerte.`);
    chargerReferentiel(r.plaque);
  } catch (e) { message("a-msg", "erreur", e.message); }
};

$("btn-restaurer").onclick = async () => {
  if (!confirm("Remettre les véhicules autorisés et la liste d'alerte de démonstration ? Les ajouts seront perdus.")) return;
  await appeler("/api/referentiel/restaurer");
  formulaireVehicule(null);
  message("v-msg", "ok", "Données de démonstration restaurées.");
  chargerReferentiel();
};

// ------------------------------------------------ Historique
const COULEURS = { ACCES_ACCORDE: "#2a9d4b", ACCES_REFUSE: "#d62828", VALIDATION_OPERATEUR: "#e9890b",
                   ALERTE: "#8e1aa8", AUCUNE_ACTION: "#7a8494" };
const pastille = d => d ? `<span class="pastille" style="background:${COULEURS[d] || "#999"}">${d}</span>` : "";

async function chargerHistorique() {
  const lignes = await (await fetch("/api/historique")).json();
  $("historique").innerHTML = lignes.map(l => `
    <tr><td>${echapper(l.horodatage.replace("T", " "))}</td><td><b>${echapper(l.plaque) || "-"}</b></td>
        <td>${echapper(l.source)}</td><td>${l.saisie_manuelle === "oui" ? "manuel" : fmt(l.confiance_ocr)}</td>
        <td>${echapper(l.heure)}h</td><td>${pastille(l.decision)}</td><td>${fmt(l.certitude)}</td>
        <td>${echapper(l.regles)}</td><td>${pastille(l.decision_operateur)}</td></tr>`).join("")
    || "<tr><td colspan=9>Aucun passage enregistré.</td></tr>";
}

suivreEtat(); chargerDemo(); chargerHistorique();
