/**
 * Géométrie de la barre fixe de la transcription (Issue #472) : la piste représente toute la
 * transcription, la poignée la partie visible, les repères les Mots repères surlignés.
 */
import { describe, it, expect } from 'vitest';
import { poignee, scrollDepuis, reperesSurPiste } from '../barreTranscription';

// transcription de 4000 px vue par une fenêtre de 1000 px, sur une piste de 500 px
const vue = { scrollHeight: 4000, clientHeight: 1000, hauteurPiste: 500 };

describe('poignee', () => {
  it('occupe la part visible de la piste, à la position du défilement', () => {
    expect(poignee({ ...vue, scrollTop: 0 })).toEqual({ top: 0, hauteur: 125 });
    expect(poignee({ ...vue, scrollTop: 2000 })).toEqual({ top: 250, hauteur: 125 });
  });

  it('garde une hauteur minimale pour rester attrapable', () => {
    expect(poignee({ scrollHeight: 100000, clientHeight: 1000, hauteurPiste: 500, scrollTop: 0 }).hauteur)
      .toBe(20);
  });

  it('remplit la piste quand tout est visible', () => {
    expect(poignee({ scrollHeight: 800, clientHeight: 1000, hauteurPiste: 500, scrollTop: 0 }))
      .toEqual({ top: 0, hauteur: 500 });
  });

  it('ne sort pas de la piste en bas', () => {
    const p = poignee({ ...vue, scrollTop: 3000 });
    expect(p.top + p.hauteur).toBeLessThanOrEqual(500);
  });
});

describe('scrollDepuis', () => {
  it('centre la partie visible sur le point cliqué de la piste', () => {
    // 250 px = milieu de la piste = milieu de la transcription (2000), fenêtre centrée
    expect(scrollDepuis(250, vue)).toBe(1500);
  });

  it('reste dans la transcription', () => {
    expect(scrollDepuis(0, vue)).toBe(0);
    expect(scrollDepuis(500, vue)).toBe(3000);
  });
});

describe('reperesSurPiste', () => {
  it('place chaque repère à sa position relative dans la transcription', () => {
    expect(reperesSurPiste([0, 2000, 4000], 4000, 500)).toEqual([0, 250, 500]);
  });

  it('fusionne les repères qui se touchent', () => {
    // 3 occurrences à moins de 2 px de piste l'une de l'autre : un seul trait
    expect(reperesSurPiste([2000, 2010, 2020, 3000], 4000, 500)).toEqual([250, 375]);
  });

  it('ne place rien sans occurrence', () => {
    expect(reperesSurPiste([], 4000, 500)).toEqual([]);
  });
});
