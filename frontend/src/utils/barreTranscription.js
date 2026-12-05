/**
 * Géométrie de la barre fixe de la transcription (Issue #472).
 *
 * La piste représente toute la transcription : la poignée est la partie visible, les
 * repères sont les Mots repères surlignés (comme la règle de défilement de VS Code).
 * Tout est en pixels, sur la hauteur de la piste.
 */

export const HAUTEUR_MIN_POIGNEE = 20;
// Deux repères plus proches que cela (en px de piste) ne font qu'un trait
export const ECART_MIN_REPERES = 2;

const borner = (v, min, max) => Math.min(max, Math.max(min, v));

/** Position et hauteur de la poignée pour le défilement courant. */
export function poignee({ scrollTop, scrollHeight, clientHeight, hauteurPiste }) {
  if (!scrollHeight || scrollHeight <= clientHeight) return { top: 0, hauteur: hauteurPiste };
  const hauteur = Math.min(
    hauteurPiste,
    Math.max(HAUTEUR_MIN_POIGNEE, (clientHeight / scrollHeight) * hauteurPiste),
  );
  const top = borner((scrollTop / scrollHeight) * hauteurPiste, 0, hauteurPiste - hauteur);
  return { top, hauteur };
}

/** Défilement qui centre la partie visible sur le point `y` de la piste (clic sur la piste). */
export function scrollDepuis(y, { scrollHeight, clientHeight, hauteurPiste }) {
  if (!hauteurPiste) return 0;
  const centre = (y / hauteurPiste) * scrollHeight;
  return Math.round(borner(centre - clientHeight / 2, 0, Math.max(0, scrollHeight - clientHeight)));
}

/**
 * Positions des repères sur la piste, à partir de la position (en px) de chaque occurrence
 * dans la transcription ; les occurrences voisines fusionnent en un seul trait.
 */
export function reperesSurPiste(positions, scrollHeight, hauteurPiste) {
  if (!scrollHeight) return [];
  const sur = [...positions].sort((a, b) => a - b).map((p) => (p / scrollHeight) * hauteurPiste);
  const traits = [];
  let precedent = null;
  for (const y of sur) {
    if (precedent === null || y - precedent >= ECART_MIN_REPERES) traits.push(Math.round(y));
    precedent = y;
  }
  return traits;
}
