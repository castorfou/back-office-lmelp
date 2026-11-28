// PROTOTYPE JETABLE (#442) — poignées sur la frise de « Correction des passages ».
// Jamais fusionné. Les poignées modifient les bornes EN MÉMOIRE seulement : rien n'est
// enregistré (rechargement = remise à zéro). Les autres actions de la page parlent
// toujours au serveur, qui ignore ce que les poignées ont fait.
//
// Question : déplacer une frontière en glissant une poignée, le texte de la transcription
// suivant le curseur, est-il assez précis et agréable pour remplacer 📍 + clic ?
import { reactive } from 'vue';
import { etat, fmt } from '../../services/correctionPassages.js';

export const poignee = reactive({
  active: null, // la poignée en cours de glisser
  t: null, // heure (s) où la borne se poserait si on lâchait maintenant
  seg: null, // index du Segment correspondant, surligné dans le texte
});

const CONTACT_S = 0.05;

/**
 * Poignées de la frise :
 * - `frontiere` entre deux Passages qui se touchent : déplace la fin de gauche ET le
 *   début de droite ;
 * - `fin` / `debut` sur le bord d'un trou (ou du début/fin de l'émission) : ne déplace que
 *   la borne de ce Passage.
 * `min`/`max` : la poignée ne fait jamais passer un Passage par-dessus son voisin.
 */
export function poignees(visibles, duree) {
  const liste = [];
  visibles.forEach((p, k) => {
    const prev = visibles[k - 1];
    const next = visibles[k + 1];
    if (!prev) liste.push({ id: `d-${p.id}`, type: 'debut', t: p.debut, droite: p, min: 0, max: p.fin });
    if (next && Math.abs(next.debut - p.fin) < CONTACT_S) {
      liste.push({ id: `f-${p.id}`, type: 'frontiere', t: p.fin, gauche: p, droite: next, min: p.debut, max: next.fin });
    } else {
      liste.push({ id: `fin-${p.id}`, type: 'fin', t: p.fin, gauche: p, min: p.debut, max: next ? next.debut : duree });
      if (next) liste.push({ id: `d-${next.id}`, type: 'debut', t: next.debut, droite: next, min: p.fin, max: next.fin });
    }
  });
  return liste;
}

/** L'heure de Segment la plus proche de `t`, dans les limites de la poignée. */
function caler(h, t) {
  const sg = etat.ep.segments;
  // un début de Passage se pose au début d'un Segment ; une fin aussi à la fin d'un Segment
  const heures = h.type === 'fin' ? sg.flatMap((x) => [x[0], x[1]]) : sg.map((x) => x[0]);
  let meilleure = null;
  for (const x of heures) {
    if (x <= h.min + CONTACT_S || x >= h.max - CONTACT_S) continue;
    if (meilleure === null || Math.abs(x - t) < Math.abs(meilleure - t)) meilleure = x;
  }
  return meilleure;
}

function poser(h, t) {
  if (h.gauche) h.gauche.fin = t;
  if (h.droite) h.droite.debut = t;
}

export function commencer(h) {
  poignee.active = { ...h, avant: { gauche: h.gauche?.fin, droite: h.droite?.debut } };
  poignee.t = h.t;
  poignee.seg = indexSegment(h.t);
}

/** Pendant le glisser : la borne suit le curseur, calée sur une phrase. */
export function suivre(tCurseur) {
  const h = poignee.active;
  if (!h) return;
  const t = caler(h, tCurseur);
  if (t === null || t === poignee.t) return;
  poignee.t = t;
  poignee.seg = indexSegment(t);
  poser(h, t);
}

export function lacher() {
  const h = poignee.active;
  if (!h) return;
  const bouge = poignee.t !== h.t;
  if (bouge) {
    for (const p of [h.gauche, h.droite].filter(Boolean)) p.origine = 'corrige';
    const quoi = h.type === 'frontiere'
      ? `frontière « ${h.gauche.titre} » | « ${h.droite.titre} »`
      : h.type === 'fin' ? `fin de « ${h.gauche.titre} »` : `début de « ${h.droite.titre} »`;
    etat.ep.journal.unshift(`${new Date().toLocaleTimeString()} — PROTOTYPE poignée : ${quoi} ${fmt(h.t)} → ${fmt(poignee.t)} (non enregistré)`);
  }
  Object.assign(poignee, { active: null, t: null, seg: null });
}

/** Échap : la borne revient où elle était. */
export function annuler() {
  const h = poignee.active;
  if (!h) return;
  if (h.gauche) h.gauche.fin = h.avant.gauche;
  if (h.droite) h.droite.debut = h.avant.droite;
  Object.assign(poignee, { active: null, t: null, seg: null });
}

/** Le Segment qui commence (ou se termine, pour une fin) à `t`. */
export function indexSegment(t) {
  const sg = etat.ep?.segments || [];
  const i = sg.findIndex((x) => Math.abs(x[0] - t) < CONTACT_S);
  if (i >= 0) return i;
  return sg.findIndex((x) => Math.abs(x[1] - t) < CONTACT_S);
}

export const texteSegment = (i) => (i != null && i >= 0 ? etat.ep.segments[i][2] : '');
