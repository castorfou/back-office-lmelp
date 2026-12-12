/**
 * Mots repères (Issue #472) : les mots significatifs de l'auteur et du titre d'un livre,
 * surlignés dans la transcription pour repérer le début et la fin d'un Passage.
 */
import { describe, it, expect } from 'vitest';
import { motsReperes, decouper } from '../motsReperes';

const liste = (...livres) => [...motsReperes(...livres)].sort();

describe('motsReperes', () => {
  it('garde les mots significatifs du titre et de l\'auteur, sans casse ni accents', () => {
    expect(liste({ auteur: 'Nelly Kapriélian', titre: 'Le Fondateur' }))
      .toEqual(['fondateur', 'kaprielian', 'nelly']);
  });

  it('écarte les mots vides', () => {
    expect(liste({ auteur: '', titre: 'Les Lettres de la maison au bord du lac' }))
      .toEqual(['bord', 'lac', 'lettres', 'maison']);
  });

  it('écarte les mots de moins de 3 lettres, initiales comprises', () => {
    expect(liste({ auteur: 'Patrick J. Rogers', titre: 'Ma vie' }))
      .toEqual(['patrick', 'rogers', 'vie']);
  });

  it('garde les nombres', () => {
    expect(liste({ auteur: '', titre: '1984' })).toEqual(['1984']);
  });

  it('coupe aux apostrophes et aux tirets', () => {
    expect(liste({ auteur: 'Jean d’Ormesson', titre: 'L\'ami retrouvé' }))
      .toEqual(['ami', 'jean', 'ormesson', 'retrouve']);
    expect(liste({ auteur: 'Marie-Claire Blais', titre: '' }))
      .toEqual(['blais', 'claire', 'marie']);
  });

  it('replie les ligatures', () => {
    expect(liste({ auteur: '', titre: 'L\'Œuvre au noir' })).toEqual(['noir', 'oeuvre']);
  });

  it('réunit les mots de plusieurs livres (Passage partagé)', () => {
    expect(liste({ auteur: 'Alice Zeniter', titre: 'Comme un empire' }, { auteur: '', titre: 'Rouge Truite' }))
      .toEqual(['alice', 'comme', 'empire', 'rouge', 'truite', 'zeniter']);
  });

  it('tolère un auteur ou un titre absent', () => {
    expect(liste({ auteur: null, titre: undefined })).toEqual([]);
    expect(liste()).toEqual([]);
  });
});

describe('decouper', () => {
  const mots = motsReperes({ auteur: 'Nelly Kapriélian', titre: 'Le Fondateur' });

  it('ne coupe rien quand aucun mot ne correspond', () => {
    expect(decouper('Arnaud ? Un livre formidable.', mots))
      .toEqual([{ texte: 'Arnaud ? Un livre formidable.', repere: false }]);
  });

  it('isole chaque occurrence, casse et accents ignorés', () => {
    expect(decouper('On commence avec le FONDATEUR. Nelly Kaprielian dit', mots)).toEqual([
      { texte: 'On commence avec ', repere: false },
      { texte: 'le FONDATEUR', repere: true },
      { texte: '. ', repere: false },
      { texte: 'Nelly Kaprielian', repere: true },
      { texte: ' dit', repere: false },
    ]);
  });

  describe('expressions d\'un seul tenant', () => {
    const livre = { auteur: 'Yasmina Liassine', titre: 'L\'Oiseau des Français' };
    const m = motsReperes(livre);

    it('surligne le nom de l\'auteur, espace compris', () => {
      expect(decouper('signé Yasmina Liassine, qui est', m)).toEqual([
        { texte: 'signé ', repere: false },
        { texte: 'Yasmina Liassine', repere: true },
        { texte: ', qui est', repere: false },
      ]);
    });

    it('surligne le titre en entier, apostrophe, mots vides et espaces compris', () => {
      expect(decouper('Son livre s\'intitule L\'oiseau des Français.', m)).toEqual([
        { texte: 'Son livre s\'intitule ', repere: false },
        { texte: 'L\'oiseau des Français', repere: true },
        { texte: '.', repere: false },
      ]);
    });

    it('ne surligne que le Mot repère quand le reste de l\'expression manque', () => {
      expect(decouper('comme l\'autrice Yasmina Eliassine, des Français', m)).toEqual([
        { texte: 'comme l\'autrice ', repere: false },
        { texte: 'Yasmina', repere: true },
        { texte: ' Eliassine, des ', repere: false },
        { texte: 'Français', repere: true },
      ]);
    });

    it('surligne un titre court en entier même s\'il n\'a qu\'un seul Mot repère', () => {
      // « Cet » est un mot vide et « là » a moins de 3 lettres : « été » est le seul Mot repère
      const court = motsReperes({ auteur: 'Véronique Olmi', titre: 'Cet été-là' });
      expect(decouper('Cet été-là, le huitième roman de Véronique Olmich', court)).toEqual([
        { texte: 'Cet été-là', repere: true },
        { texte: ', le huitième roman de ', repere: false },
        { texte: 'Véronique', repere: true },
        { texte: ' Olmich', repere: false },
      ]);
    });

    it('ne surligne pas la seule partie d\'un titre court qui ne porte pas de Mot repère', () => {
      const court = motsReperes({ auteur: 'Véronique Olmi', titre: 'Cet été-là' });
      expect(decouper('là, cet homme', court).some((x) => x.repere)).toBe(false);
    });

    it('ne réunit pas deux mots séparés par une ponctuation', () => {
      expect(decouper('Yasmina, Liassine', m).filter((x) => x.repere).map((x) => x.texte))
        .toEqual(['Yasmina', 'Liassine']);
    });

    it('garde à part un mot rectifié au milieu d\'une expression', () => {
      const texte = 'avec Yasmina Liassine ici';
      const morceaux = decouper(texte, m, [{ position: texte.indexOf('Liassine'), whisper: 'Liasine' }]);
      expect(morceaux.map((x) => x.texte).join('')).toBe(texte);
      expect(morceaux).toEqual([
        { texte: 'avec ', repere: false },
        { texte: 'Yasmina ', repere: true },
        { texte: 'Liassine', repere: true, whisper: 'Liasine' },
        { texte: ' ici', repere: false },
      ]);
    });
  });

  it('ne surligne que des mots entiers', () => {
    const m = motsReperes({ auteur: '', titre: 'Fond' });
    expect(decouper('Le Fondateur fond', m)).toEqual([
      { texte: 'Le Fondateur ', repere: false },
      { texte: 'fond', repere: true },
    ]);
  });

  it('retrouve un mot accentué dans le texte quand le titre n\'a pas d\'accent', () => {
    const m = motsReperes({ auteur: '', titre: 'Retrouve' });
    expect(decouper('l\'ami retrouvé', m)).toEqual([
      { texte: 'l\'ami ', repere: false },
      { texte: 'retrouvé', repere: true },
    ]);
  });

  it('ne fait rien sans Mot repère', () => {
    expect(decouper('Texte', new Set())).toEqual([{ texte: 'Texte', repere: false }]);
  });
});
