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

/** Les Mots repères (normalisés) de un ou plusieurs livres `{ auteur, titre }`. */
export function motsReperes(...livres) {
  const mots = new Set();
  for (const livre of livres) {
    for (const texte of [livre?.auteur, livre?.titre]) {
      for (const [brut] of String(texte ?? '').matchAll(MOT)) {
        const mot = normaliser(brut);
        if (estRepere(mot)) mots.add(mot);
      }
    }
  }
  return mots;
}

/**
 * Découpe un texte en morceaux `{ texte, repere }` : les mots entiers qui sont des Mots repères
 * ressortent à part, le reste est gardé tel quel. Les morceaux mis bout à bout redonnent le texte.
 */
export function decouper(texte, mots) {
  if (!mots?.size) return [{ texte, repere: false }];
  const morceaux = [];
  let debut = 0;
  const pousser = (fin, repere) => {
    if (fin > debut) morceaux.push({ texte: texte.slice(debut, fin), repere });
  };
  for (const m of texte.matchAll(MOT)) {
    if (!mots.has(normaliser(m[0]))) continue;
    pousser(m.index, false);
    debut = m.index;
    pousser(m.index + m[0].length, true);
    debut = m.index + m[0].length;
  }
  pousser(texte.length, false);
  return morceaux.length ? morceaux : [{ texte, repere: false }];
}
