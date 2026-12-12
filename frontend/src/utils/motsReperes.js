/**
 * Mots repères d'un livre (Issue #472) : les mots significatifs de son auteur et de son titre,
 * que les animateurs répètent en début et en fin de Passage. On les surligne dans la
 * transcription pour repérer ces bornes plus vite.
 *
 * Un mot repère est un mot entier, sans mot vide français ni mot de moins de 3 lettres
 * (initiales comprises) ; les nombres restent. La comparaison ignore la casse, les accents,
 * les ligatures et les apostrophes typographiques (`removeAccents`).
 */
import { removeAccents } from './textUtils.js';

export const LONGUEUR_MIN = 3;

// Lettres ou chiffres : une apostrophe ou un tiret coupe (« l'ami » -> l, ami).
const MOT = /[\p{L}\p{N}]+/gu;

// Mots vides français de trois lettres et plus (les plus courts sont déjà écartés par la longueur).
const MOTS_VIDES = new Set([
  'les', 'des', 'aux', 'une', 'son', 'ses', 'mon', 'mes', 'ton', 'tes', 'ces', 'cet', 'cette',
  'dans', 'sur', 'sous', 'pour', 'par', 'avec', 'sans', 'chez', 'vers', 'entre', 'contre',
  'est', 'sont', 'qui', 'que', 'quoi', 'dont', 'mais', 'ou', 'donc', 'car', 'ni', 'pas',
  'plus', 'moins', 'tout', 'tous', 'toute', 'toutes', 'elle', 'elles', 'ils', 'nous', 'vous',
  'leur', 'leurs', 'notre', 'nos', 'votre', 'vos',
].map((m) => removeAccents(m).toLowerCase()));

const normaliser = (mot) => removeAccents(mot).toLowerCase();

const estRepere = (mot) => mot.length >= LONGUEUR_MIN && !MOTS_VIDES.has(mot);

// Entre deux mots d'une même expression : espaces, apostrophes, tirets, rien d'autre.
const LIEN = /^[\s'’-]+$/;

/**
 * Les Mots repères (normalisés) de un ou plusieurs livres `{ auteur, titre }`.
 *
 * Le Set porte aussi `expressions` : le nom de l'auteur et le titre de chaque livre, mot à mot
 * (mots vides et mots courts compris, normalisés), pour surligner d'un seul tenant une
 * expression retrouvée dans la transcription.
 */
export function motsReperes(...livres) {
  const mots = new Set();
  const expressions = [];
  for (const livre of livres) {
    for (const texte of [livre?.auteur, livre?.titre]) {
      const expression = [];
      for (const [brut] of String(texte ?? '').matchAll(MOT)) {
        const mot = normaliser(brut);
        expression.push(mot);
        if (estRepere(mot)) mots.add(mot);
      }
      if (expression.length > 1) expressions.push(expression);
    }
  }
  mots.expressions = expressions;
  return mots;
}

/**
 * La plus longue suite de mots de `mots` (à partir du mot `i`) qui reprend, mot pour mot et
 * séparés seulement par des espaces ou des apostrophes, une partie d'une expression.
 * Elle ne compte que si elle contient au moins deux Mots repères : un mot vide ou une initiale
 * seuls à côté d'un seul Mot repère ne font pas partie de l'expression. Seule exception :
 * l'expression retrouvée en entier compte dès un Mot repère (« Cet été-là » n'en a qu'un).
 */
function suiteDExpression(mots, i, expressions, texte) {
  let meilleure = 0;
  for (const expression of expressions) {
    for (let debut = 0; debut < expression.length; debut += 1) {
      if (expression[debut] !== mots[i].norme) continue;
      let k = 1;
      while (
        i + k < mots.length && debut + k < expression.length
        && expression[debut + k] === mots[i + k].norme
        && LIEN.test(texte.slice(mots[i + k - 1].fin, mots[i + k].debut))
      ) k += 1;
      const reperes = mots.slice(i, i + k).filter((m) => m.repere).length;
      const enEntier = debut === 0 && k === expression.length;
      if ((reperes >= 2 || (enEntier && reperes >= 1)) && k > meilleure) meilleure = k;
    }
  }
  return meilleure;
}

/**
 * Découpe un texte en morceaux `{ texte, repere, whisper }` : les Mots repères et les mots
 * rectifiés ressortent à part, le reste est gardé tel quel. Les morceaux mis bout à bout redonnent
 * le texte.
 *
 * Une expression de l'auteur ou du titre retrouvée en entier (deux Mots repères au moins) ressort
 * d'un seul tenant, espaces et apostrophes compris, mots vides compris (« L'oiseau des Français »).
 *
 * `rectifications` : les mots rectifiés du texte, `{ position, whisper }`, position
 * du mot dans le texte ; un mot rectifié porte l'écriture de whisper (`whisper`) et reste un
 * morceau à part, même au milieu d'une expression.
 */
export function decouper(texte, mots, rectifications = []) {
  const whisperA = new Map(rectifications.map((r) => [r.position, r.whisper]));
  if (!mots?.size && !whisperA.size) return [{ texte, repere: false }];
  const expressions = mots?.expressions ?? [];
  const lesMots = [...texte.matchAll(MOT)].map((m) => {
    const norme = normaliser(m[0]);
    return {
      debut: m.index, fin: m.index + m[0].length, norme,
      repere: !!mots?.has(norme), whisper: whisperA.get(m.index),
    };
  });
  const morceaux = [];
  let debut = 0;
  const pousser = (fin, repere, whisper) => {
    if (fin <= debut) return;
    const morceau = { texte: texte.slice(debut, fin), repere };
    if (whisper) morceau.whisper = whisper;
    morceaux.push(morceau);
    debut = fin;
  };
  for (let i = 0; i < lesMots.length;) {
    const taille = expressions.length ? suiteDExpression(lesMots, i, expressions, texte) : 0;
    if (taille > 1) {
      // groupes : les mots rectifiés seuls, les autres mots réunis
      const groupes = [];
      for (const mot of lesMots.slice(i, i + taille)) {
        const dernier = groupes[groupes.length - 1];
        if (!mot.whisper && dernier && !dernier.whisper) dernier.fin = mot.fin;
        else groupes.push({ debut: mot.debut, fin: mot.fin, whisper: mot.whisper });
      }
      pousser(groupes[0].debut, false);
      groupes.forEach((groupe, g) => {
        const suivant = groupes[g + 1];
        // l'espace entre deux groupes va au groupe non rectifié (au précédent si les deux le sont)
        const fin = !suivant || (groupe.whisper && !suivant.whisper) ? groupe.fin : suivant.debut;
        pousser(fin, true, groupe.whisper);
      });
      i += taille;
      continue;
    }
    const mot = lesMots[i];
    i += 1;
    if (!mot.repere && !mot.whisper) continue;
    pousser(mot.debut, false);
    pousser(mot.fin, mot.repere, mot.whisper);
  }
  pousser(texte.length, false);
  return morceaux.length ? morceaux : [{ texte, repere: false }];
}
