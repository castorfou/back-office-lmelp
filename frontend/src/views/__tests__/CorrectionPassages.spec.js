/**
 * Page « Correction des passages » (Issue #427, prototype #398/#400/#401) :
 * chaque correction part au serveur, la page affiche l'état qu'il renvoie.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import CorrectionPassages from '../CorrectionPassages.vue';
import { emissionsService, passagesService } from '@/services/api';
import { actualiser } from '@/services/correctionPassages';
import {
  EPISODE_ID, EMISSIONS, SEGMENTS, PASSAGE_A, PASSAGE_B, PASSAGE_C, LIVRE_A_PLACER,
  etatEmission, sansSegments,
} from './fixtures/correctionPassages';

vi.mock('@/services/api', () => ({
  emissionsService: { getAllEmissions: vi.fn() },
  passagesService: {
    getCorrectionEpisode: vi.fn(), getStatuts: vi.fn(),
    deplacerDebut: vi.fn(), deplacerFin: vi.fn(), supprimer: vi.fn(), restaurer: vi.fn(),
    deposer: vi.fn(), occuper: vi.fn(), remettre: vi.fn(),
    valider: vi.fn(), retirerValidation: vi.fn(), figer: vi.fn(), defiger: vi.fn(),
    lier: vi.fn(), delier: vi.fn(), rejouer: vi.fn(),
  },
}));

// pages montées, démontées après chaque test : sinon les écouteurs clavier de la frise
// restent sur window et une touche ferait avancer la poignée une fois par page
const montees = [];

async function monter(query = {}) {
  const page = mount(CorrectionPassages, {
    global: {
      mocks: { $route: { query } },
      stubs: {
        Navigation: { template: '<div />' },
        'router-link': { template: '<a class="lien-livre"><slot /></a>', props: ['to'] },
      },
    },
  });
  montees.push(page);
  await flushPromises();
  return page;
}

// émission dont chaque livre est traité (relié à sa fiche) et dont tous les Passages sont figés
const TOUS_FIGES = [PASSAGE_A, PASSAGE_B, { ...PASSAGE_C, livre_id: 'l-pc' }].map((p) => ({ ...p, fige: true }));

const carte = (page, p) => page.find(`[data-carte="${p.id}"]`);
const segment = (page, texte) => page.findAll('.seg').find((s) => s.text().includes(texte));

describe('CorrectionPassages', () => {
  afterEach(() => {
    vi.useRealTimers();
    while (montees.length) montees.pop().unmount();
  });

  beforeEach(() => {
    vi.resetAllMocks();
    HTMLMediaElement.prototype.play = vi.fn(() => Promise.resolve());
    HTMLMediaElement.prototype.pause = vi.fn();
    // jsdom ne fait pas défiler
    Element.prototype.scrollIntoView = vi.fn();
    Element.prototype.scrollTo = vi.fn();
    emissionsService.getAllEmissions.mockResolvedValue(EMISSIONS);
    passagesService.getStatuts.mockResolvedValue({ [EPISODE_ID]: 'a_verifier' });
    passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission());
  });

  it("met une pastille par émission et ouvre la première qui a des Segments", async () => {
    const page = await monter();

    const options = page.findAll('.dropdown-option').map((o) => o.text());
    expect(options.some((t) => t.startsWith('🟠'))).toBe(true);
    expect(options.some((t) => t.startsWith('🔴'))).toBe(true);
    expect(passagesService.getCorrectionEpisode).toHaveBeenCalledWith(EPISODE_ID);
    expect(page.findAll('[data-carte]')).toHaveLength(3);
    expect(page.find('audio').attributes('src')).toBe(`/api/episodes/${EPISODE_ID}/audio`);
  });

  it('ouvre l\'émission et le Passage donnés par un signalement', async () => {
    emissionsService.getAllEmissions.mockResolvedValue([
      { id: 'm0', date: '2026-11-22T09:12:40', episode_id: 'e-autre', episode: { titre: 'Autre' } },
      ...EMISSIONS,
    ]);
    passagesService.getStatuts.mockResolvedValue({ 'e-autre': 'a_verifier', [EPISODE_ID]: 'a_verifier' });

    const page = await monter({ episode: EPISODE_ID, passage: 'pb' });

    expect(passagesService.getCorrectionEpisode).toHaveBeenCalledWith(EPISODE_ID);
    expect(passagesService.getCorrectionEpisode).not.toHaveBeenCalledWith('e-autre');
    expect(carte(page, PASSAGE_B).classes()).toContain('choisi');
  });

  describe('émission ouverte par défaut (sans ?episode=)', () => {
    // de la plus récente à la plus ancienne, comme l'API
    const em = (n) => ({
      id: `m${n}`, date: `2026-11-${30 - n}T09:12:40`, episode_id: `e${n}`, episode: { titre: `E${n}` },
    });
    async function ouverte(statuts, query = {}) {
      emissionsService.getAllEmissions.mockResolvedValue([em(1), em(2), em(3), em(4)]);
      passagesService.getStatuts.mockResolvedValue(statuts);
      await monter(query);
      return passagesService.getCorrectionEpisode.mock.calls.map((c) => c[0]);
    }

    it('une bleue : elle passe avant une orange plus récente', async () => {
      expect(await ouverte({ e1: 'a_verifier', e2: 'valide', e3: 'en_cours' })).toEqual(['e3']);
    });
    it('plusieurs bleues : la plus récente', async () => {
      expect(await ouverte({ e1: 'a_verifier', e2: 'en_cours', e3: 'en_cours' })).toEqual(['e2']);
    });
    it('aucune bleue : la plus récente orange, pas une verte ni une rouge', async () => {
      expect(await ouverte({ e2: 'valide', e3: 'a_verifier', e4: 'a_verifier' })).toEqual(['e3']);
    });
    it('ni bleue ni orange : la plus récente émission', async () => {
      emissionsService.getAllEmissions.mockResolvedValue([em(1), em(2)]);
      passagesService.getStatuts.mockResolvedValue({ e2: 'valide' });
      const page = await monter();
      // e1 est rouge (sans Segments) : rien à charger, mais elle est ouverte
      expect(passagesService.getCorrectionEpisode).not.toHaveBeenCalled();
      expect(page.text()).toContain('Pas de Segments horodatés');
    });
    it('?episode= garde la priorité', async () => {
      expect(await ouverte({ e1: 'en_cours', e3: 'a_verifier' }, { episode: 'e3' })).toEqual(['e3']);
    });
  });

  it("dit qu'il n'y a rien à corriger sur une émission sans Segments", async () => {
    const page = await monter();

    await page.vm.choisir('m2');
    await flushPromises();

    expect(page.text()).toContain('Pas de Segments horodatés');
    expect(passagesService.getCorrectionEpisode).toHaveBeenCalledTimes(1);
  });

  it("pose le début d'un Passage à l'heure exacte du Segment cliqué", async () => {
    const deplace = { ...PASSAGE_B, debut_ms: 60000, origine: 'corrige' };
    passagesService.deplacerDebut.mockResolvedValue(sansSegments(etatEmission({
      passages: [{ ...PASSAGE_A, fin_ms: 60000, origine: 'corrige' }, deplace, PASSAGE_C],
    })));
    const page = await monter();

    await carte(page, PASSAGE_B).find('[title^="Placer le début"]').trigger('click');
    await segment(page, 'Arnaud ?').trigger('click');
    await flushPromises();

    expect(passagesService.deplacerDebut).toHaveBeenCalledWith('pb', 60000);
    expect(carte(page, PASSAGE_B).text()).toContain('01:00');
    expect(carte(page, PASSAGE_B).find('.badge').text()).toBe('corrigé');
    // la frontière partagée : la fin de A a suivi
    const journal = page.findAll('.journal li').map((l) => l.text());
    expect(journal.some((l) => l.includes('début de « Paradisi Gloria » : 02:00 → 01:00'))).toBe(true);
    expect(journal.some((l) => l.includes('↳ fin de « Le Fondateur » suit : 02:00 → 01:00'))).toBe(true);
    // les Segments restent affichés : les corrections ne les renvoient pas
    expect(page.findAll('.seg').length).toBeGreaterThan(5);
  });

  it('pose la fin à la fin du Segment cliqué', async () => {
    passagesService.deplacerFin.mockResolvedValue(sansSegments(etatEmission()));
    const page = await monter();

    await carte(page, PASSAGE_B).find('[title^="Placer la fin"]').trigger('click');
    await segment(page, 'Le courrier').trigger('click');
    await flushPromises();

    expect(passagesService.deplacerFin).toHaveBeenCalledWith('pb', 400000);
  });

  it('écrit dans le journal la raison d\'une correction refusée', async () => {
    passagesService.deplacerDebut.mockRejectedValue(new Error("Le début passerait avant celui de « Le Fondateur »"));
    const page = await monter();

    await carte(page, PASSAGE_B).find('[title^="Placer le début"]').trigger('click');
    await segment(page, 'Le masque').trigger('click');
    await flushPromises();

    expect(page.find('.journal').text()).toContain('refusé : Le début passerait avant');
    expect(carte(page, PASSAGE_B).find('.badge').text()).toBe('repéré auto');
  });

  it('affiche la raison d\'une correction refusée dans un bandeau, quelques secondes', async () => {
    passagesService.deplacerFin.mockRejectedValue(new Error('« Oeuvre érotique » est figé : la borne ne peut pas le chevaucher'));
    const page = await monter();
    expect(page.find('[role="alert"]').exists()).toBe(false);
    vi.useFakeTimers();

    await carte(page, PASSAGE_B).find('[title^="Placer la fin"]').trigger('click');
    await segment(page, 'Le courrier').trigger('click');
    await flushPromises();

    expect(page.find('[role="alert"]').text()).toContain('« Oeuvre érotique » est figé : la borne ne peut pas le chevaucher');
    await vi.advanceTimersByTimeAsync(10000);
    expect(page.find('[role="alert"]').exists()).toBe(false);
  });

  it('retire le bandeau dès qu\'une correction réussit', async () => {
    passagesService.deplacerFin
      .mockRejectedValueOnce(new Error('La borne ne peut pas chevaucher un Passage figé'))
      .mockResolvedValueOnce(sansSegments(etatEmission()));
    const page = await monter();
    const poserFin = async () => {
      await carte(page, PASSAGE_B).find('[title^="Placer la fin"]').trigger('click');
      await segment(page, 'Le courrier').trigger('click');
      await flushPromises();
    };

    await poserFin();
    expect(page.find('[role="alert"]').exists()).toBe(true);
    await poserFin();

    expect(page.find('[role="alert"]').exists()).toBe(false);
  });

  it("valide les Passages de l'émission et passe sa pastille en 🟢", async () => {
    passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({ passages: TOUS_FIGES }));
    passagesService.valider.mockResolvedValue(sansSegments(etatEmission({ valide: true })));
    const page = await monter();

    await page.find('[data-test="valider"]').trigger('click');
    await flushPromises();

    expect(passagesService.valider).toHaveBeenCalledWith(EPISODE_ID);
    expect(page.find('[data-test="valider"]').text()).toContain('Passages validés (annuler)');
    expect(page.findAll('.dropdown-option').some((o) => o.text().startsWith('🟢'))).toBe(true);
  });

  describe('garde de la validation', () => {
    const bouton = (page) => page.find('[data-test="valider"]');

    it('inactive le bouton tant que des Passages ne sont pas figés, et compte ceux qui le sont', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
        passages: [{ ...PASSAGE_A, fige: true }, PASSAGE_B, { ...PASSAGE_C, livre_id: 'l-pc' }],
      }));
      const page = await monter();

      expect(bouton(page).attributes('disabled')).toBeDefined();
      expect(bouton(page).text()).toContain('1 / 3 figés');
    });

    it("active le bouton quand tous les Passages sont figés", async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({ passages: TOUS_FIGES }));
      const page = await monter();

      expect(bouton(page).attributes('disabled')).toBeUndefined();
      expect(bouton(page).text()).not.toContain('figés');
    });

    it('compte chaque livre pour un Passage, et un livre lié est figé avec sa référence', async () => {
      const reference = { ...PASSAGE_A, fige: true };
      const lie = { ...PASSAGE_B, partage_avec: 'pa', debut_ms: PASSAGE_A.debut_ms, fin_ms: PASSAGE_A.fin_ms };
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({ passages: [reference, lie] }));
      const page = await monter();

      expect(bouton(page).attributes('disabled')).toBeUndefined();
      expect(page.find('.resume').text()).toContain('2 Passages');
      expect(carte(page, lie).classes()).toContain('fige');
    });

    it("garde le bouton inactif si un Passage figé n'est pas relié à un livre traité", async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
        passages: TOUS_FIGES.map((p) => (p.id === 'pc' ? { ...p, livre_id: null } : p)),
      }));
      const page = await monter();

      expect(bouton(page).attributes('disabled')).toBeDefined();
      expect(bouton(page).attributes('title')).toContain('Rouge Truite');
    });

    it("garde actif le bouton d'une émission déjà validée : on peut annuler", async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({ valide: true }));
      const page = await monter();

      expect(bouton(page).attributes('disabled')).toBeUndefined();
    });

    it("désactive le cadenas d'un Passage dont le livre n'est pas traité", async () => {
      const page = await monter();

      expect(carte(page, PASSAGE_C).find('.figer').attributes('disabled')).toBeDefined();
      expect(carte(page, PASSAGE_C).find('.figer').attributes('title')).toContain('Babelio');
      expect(carte(page, PASSAGE_A).find('.figer').attributes('disabled')).toBeUndefined();
    });
  });

  it("un Passage figé n'a plus les icônes d'écoute du début et de la fin", async () => {
    passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
      passages: [{ ...PASSAGE_A, fige: true }, PASSAGE_B, PASSAGE_C],
    }));
    const page = await monter();

    expect(carte(page, PASSAGE_A).find('[title^="Écouter le début"]').exists()).toBe(false);
    expect(carte(page, PASSAGE_A).find('[title^="Écouter la fin"]').exists()).toBe(false);
    expect(carte(page, PASSAGE_A).find('[data-test="lire-passage"]').exists()).toBe(true);
    expect(carte(page, PASSAGE_B).find('[title^="Écouter le début"]').exists()).toBe(true);
  });

  it('retire la validation au deuxième clic', async () => {
    passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({ valide: true }));
    passagesService.retirerValidation.mockResolvedValue(sansSegments(etatEmission()));
    const page = await monter();

    await page.find('[data-test="valider"]').trigger('click');
    await flushPromises();

    expect(passagesService.retirerValidation).toHaveBeenCalledWith(EPISODE_ID);
  });

  it('supprime un Passage après confirmation, puis le restaure', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    passagesService.supprimer.mockResolvedValue(sansSegments(etatEmission({
      passages: [PASSAGE_A, PASSAGE_C], supprimes: [{ id: 'pb', titre: 'Paradisi Gloria' }],
      sans_passage: [LIVRE_A_PLACER, { ...LIVRE_A_PLACER, titre: 'Paradisi Gloria', raison: 'supprime' }],
    })));
    passagesService.restaurer.mockResolvedValue(sansSegments(etatEmission()));
    const page = await monter();

    await carte(page, PASSAGE_B).find('[title^="Supprimer"]').trigger('click');
    await flushPromises();

    expect(passagesService.supprimer).toHaveBeenCalledWith('pb');
    expect(carte(page, PASSAGE_B).exists()).toBe(false);
    // un livre supprimé se restaure, il n'est pas « À placer »
    expect(page.find('.a-placer').text()).not.toContain('Paradisi Gloria');

    await page.find('.manque button').trigger('click');
    await flushPromises();

    expect(passagesService.restaurer).toHaveBeenCalledWith('pb');
    expect(carte(page, PASSAGE_B).exists()).toBe(true);
  });

  it("dépose la seconde citation d'un livre en disant de quel critique elle est (#469)", async () => {
    const citation = { ...LIVRE_A_PLACER, livre_id: 'l-vivre', critique: 'Michel Crépu' };
    const place = {
      ...PASSAGE_C, id: 'pm', titre: 'Vivre après', debut_ms: 240000, fin_ms: 540000,
      origine: 'corrige', place_main: true, livre_id: 'l-vivre', critique: 'Michel Crépu',
    };
    passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
      passages: [PASSAGE_A, PASSAGE_B, PASSAGE_C], sans_passage: [citation],
    }));
    passagesService.deposer.mockResolvedValue(sansSegments(etatEmission({
      passages: [PASSAGE_A, PASSAGE_B, place, PASSAGE_C], sans_passage: [],
    })));
    const page = await monter();

    await page.find('.puce').trigger('dragstart', { dataTransfer: { setData: vi.fn() } });
    await page.find('[data-trou-frise="trou-pb"]').trigger('drop');
    await flushPromises();

    expect(passagesService.deposer).toHaveBeenCalledWith(
      EPISODE_ID, 'Vivre après', 240000, 540000, 'Michel Crépu',
    );
  });

  it('dépose un livre « À placer » sur un trou de la frise, puis lui donne la première partie', async () => {
    const place = {
      ...PASSAGE_C, id: 'pm', titre: 'Vivre après', debut_ms: 240000, fin_ms: 540000,
      origine: 'corrige', place_main: true, livre_id: 'l-vivre',
    };
    passagesService.deposer.mockResolvedValue(sansSegments(etatEmission({
      passages: [PASSAGE_A, PASSAGE_B, place, PASSAGE_C], sans_passage: [],
    })));
    passagesService.occuper.mockResolvedValue(sansSegments(etatEmission({
      passages: [PASSAGE_A, PASSAGE_B, { ...place, fin_ms: 400000 }, PASSAGE_C], sans_passage: [],
    })));
    const page = await monter();

    await page.find('.puce').trigger('dragstart', { dataTransfer: { setData: vi.fn() } });
    await page.find('[data-trou-frise="trou-pb"]').trigger('drop');
    await flushPromises();

    expect(passagesService.deposer).toHaveBeenCalledWith(EPISODE_ID, 'Vivre après', 240000, 540000);
    expect(page.find('.a-placer').text()).toContain('Tous les livres sont placés');

    await page.findAll('.menu button').find((b) => b.text().includes('Première partie')).trigger('click');
    await flushPromises();

    expect(passagesService.occuper).toHaveBeenCalledWith('pm', 'tete');
  });

  it("dépose un livre sur une phrase d'un trou : il commence à cette phrase", async () => {
    passagesService.deposer.mockResolvedValue(sansSegments(etatEmission()));
    const page = await monter();

    await page.find('.puce').trigger('dragstart', { dataTransfer: { setData: vi.fn() } });
    await segment(page, 'Une lettre de Brest').trigger('drop');
    await flushPromises();

    expect(passagesService.deposer).toHaveBeenCalledWith(EPISODE_ID, 'Vivre après', 400000, 540000);
  });

  it('remet à placer un livre placé à la main', async () => {
    const place = { ...PASSAGE_C, id: 'pm', titre: 'Vivre après', debut_ms: 240000, fin_ms: 540000, origine: 'corrige', place_main: true };
    passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
      passages: [PASSAGE_A, PASSAGE_B, place, PASSAGE_C], sans_passage: [],
    }));
    passagesService.remettre.mockResolvedValue(sansSegments(etatEmission()));
    const page = await monter();

    await page.find('[data-bloc="pm"]').trigger('click');
    await page.findAll('.menu button').find((b) => b.text().includes('Remettre à placer')).trigger('click');
    await flushPromises();

    expect(passagesService.remettre).toHaveBeenCalledWith('pm');
    expect(page.find('.a-placer').text()).toContain('Vivre après');
  });

  it("remet à placer un Passage repéré (ordre de l'émission faux), depuis sa carte", async () => {
    passagesService.remettre.mockResolvedValue(sansSegments(etatEmission({
      passages: [PASSAGE_A, PASSAGE_C],
      sans_passage: [{ ...LIVRE_A_PLACER, titre: 'Paradisi Gloria', livre_id: 'l-pb' }],
    })));
    const page = await monter();

    await carte(page, PASSAGE_B).find('[title^="Remettre à placer"]').trigger('click');
    await flushPromises();

    expect(passagesService.remettre).toHaveBeenCalledWith('pb');
    expect(carte(page, PASSAGE_B).exists()).toBe(false);
    expect(page.find('.a-placer').text()).toContain('Paradisi Gloria');
  });

  it('glisse un Passage repéré de la frise vers « À placer », même sans livre à placer', async () => {
    passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({ sans_passage: [] }));
    passagesService.remettre.mockResolvedValue(sansSegments(etatEmission()));
    const page = await monter();
    // la zone d'atterrissage reste visible, réduite, quand rien n'est à placer
    expect(page.find('.a-placer').classes()).toContain('vide');
    expect(page.find('.a-placer').text()).toContain('glisser ici un bloc de la frise');

    await page.find('[data-bloc="pb"]').trigger('dragstart', { dataTransfer: { setData: vi.fn() } });
    // la zone « À placer » apparaît pendant le glisser
    await page.find('.a-placer').trigger('drop');
    await flushPromises();

    expect(passagesService.remettre).toHaveBeenCalledWith('pb');
  });

  describe('poignées de la frise', () => {
    const poignee = (page, id) => page.find(`[data-poignee="${id}"]`);
    const selectionner = async (page, id) => {
      await poignee(page, id).trigger('pointerdown');
      await poignee(page, id).trigger('pointerup');
    };
    const touche = async (page, key) => {
      window.dispatchEvent(new KeyboardEvent('keydown', { key }));
      await page.vm.$nextTick();
    };

    it('une poignée sur la frontière de deux Passages qui se touchent, et sur chaque bord de trou', async () => {
      const page = await monter();

      expect(poignee(page, 'f-pa').exists()).toBe(true); // Le Fondateur | Paradisi Gloria
      expect(poignee(page, 'fin-pb').exists()).toBe(true); // bord gauche du trou
      expect(poignee(page, 'd-pc').exists()).toBe(true); // bord droit du trou
    });

    it('affiche l\'indication sur la ligne des fenêtres, sans recouvrir cartes ni transcription (Issue #523)', async () => {
      const page = await monter();

      await selectionner(page, 'f-pa');

      expect(page.find('.barre-frise .bulle-poignee').exists()).toBe(true);
      await touche(page, 'Escape'); // la poignée est un état partagé entre les tests
    });

    it('← passe la frontière à la phrase précédente, Entrée l\'enregistre', async () => {
      passagesService.deplacerDebut.mockResolvedValue(sansSegments(etatEmission({
        passages: [{ ...PASSAGE_A, fin_ms: 60000 }, { ...PASSAGE_B, debut_ms: 60000 }, PASSAGE_C],
      })));
      const page = await monter();

      await selectionner(page, 'f-pa');
      await touche(page, 'ArrowLeft');
      // la frontière suit en direct, la phrase visée est surlignée
      expect(carte(page, PASSAGE_A).text()).toContain('01:00');
      expect(page.find('.seg.sous-poignee').text()).toContain('Arnaud ?');
      expect(passagesService.deplacerDebut).not.toHaveBeenCalled();

      await touche(page, 'Enter');
      await flushPromises();

      expect(passagesService.deplacerDebut).toHaveBeenCalledWith('pb', 60000);
      expect(page.find('.journal').text()).toContain('début de « Paradisi Gloria » : 02:00 → 01:00');
    });

    it('la poignée d\'un bord de trou ne déplace que sa borne, et une fin se pose aussi en fin de phrase', async () => {
      passagesService.deplacerFin.mockResolvedValue(sansSegments(etatEmission()));
      const page = await monter();

      await selectionner(page, 'fin-pb');
      await touche(page, 'ArrowRight');
      await touche(page, 'Enter');
      await flushPromises();

      expect(passagesService.deplacerFin).toHaveBeenCalledWith('pb', 400000);
    });

    it('Échap remet la borne où elle était, sans rien enregistrer', async () => {
      const page = await monter();

      await selectionner(page, 'f-pa');
      await touche(page, 'ArrowLeft');
      await touche(page, 'Escape');

      expect(carte(page, PASSAGE_A).text()).toContain('02:00');
      expect(passagesService.deplacerDebut).not.toHaveBeenCalled();
    });

    it('une correction refusée remet la borne où elle était', async () => {
      passagesService.deplacerDebut.mockRejectedValue(new Error('Une borne se pose au début ou à la fin d\'une phrase'));
      const page = await monter();

      await selectionner(page, 'f-pa');
      await touche(page, 'ArrowLeft');
      await touche(page, 'Enter');
      await flushPromises();

      expect(carte(page, PASSAGE_A).text()).toContain('02:00');
      expect(page.find('.journal').text()).toContain('refusé : Une borne se pose');
    });
  });

  it("signale un Passage de moins de 30 s et un trou de plus de 2 min", async () => {
    const page = await monter();

    expect(carte(page, PASSAGE_C).find('.court').exists()).toBe(true);
    expect(carte(page, PASSAGE_A).find('.court').exists()).toBe(false);
    expect(page.find('[data-trou-frise="trou-pb"]').classes()).toContain('long');
    expect(page.find('[data-trou="trou-pb"]').classes()).toContain('long');
  });

  it("dit dans le journal qu'une correction retire la validation", async () => {
    passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({ valide: true }));
    passagesService.deplacerFin.mockResolvedValue(sansSegments(etatEmission()));
    const page = await monter();

    await carte(page, PASSAGE_B).find('[title^="Placer la fin"]').trigger('click');
    await segment(page, 'Le courrier').trigger('click');
    await flushPromises();

    expect(page.find('.journal').text()).toContain('émission repassée en 🟠');
    expect(page.findAll('.dropdown-option').some((o) => o.text().startsWith('🟠'))).toBe(true);
  });

  it('garde la couleur de chaque Passage quand un autre est supprimé', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    passagesService.supprimer.mockResolvedValue(sansSegments(etatEmission({
      passages: [PASSAGE_A, PASSAGE_C], supprimes: [{ id: 'pb', titre: 'Paradisi Gloria' }],
    })));
    const page = await monter();
    const couleurC = carte(page, PASSAGE_C).attributes('style');

    await carte(page, PASSAGE_B).find('[title^="Supprimer"]').trigger('click');
    await flushPromises();

    expect(carte(page, PASSAGE_C).attributes('style')).toBe(couleurC);
  });

  it('marque « à valider » un titre pas encore validé, sans lien vers la fiche livre', async () => {
    const page = await monter();

    expect(carte(page, PASSAGE_C).find('.a-valider').exists()).toBe(true);
    expect(carte(page, PASSAGE_C).find('.lien-livre').exists()).toBe(false);
    expect(carte(page, PASSAGE_A).find('.lien-livre').exists()).toBe(true);
  });

  it("donne le titre en entier dans l'infobulle du titre, tronqué sur la carte (Issue #521)", async () => {
    const page = await monter();

    expect(carte(page, PASSAGE_A).find('.t').attributes('title'))
      .toBe(`${PASSAGE_A.titre}\nAmener le texte au début de ce Passage`);
    expect(carte(page, PASSAGE_C).find('.t').attributes('title'))
      .toBe(`${PASSAGE_C.titre}\nTitre du résumé, livre à valider · amener le texte au début de ce Passage`);
  });

  describe('Issue #444', () => {
    it('Précédent ouvre l\'émission plus ancienne, Suivant la plus récente', async () => {
      const page = await monter();
      const bouton = (texte) => page.findAll('.nav-episode-btn').find((b) => b.text().includes(texte));

      // m1 (15/11) est la plus récente : pas de Suivant, Précédent mène au 08/11
      expect(bouton('Suivant').attributes('disabled')).toBeDefined();
      await bouton('Précédent').trigger('click');
      await flushPromises();

      expect(page.vm.emissionId).toBe('m2');
    });

    it('met une pastille 🔵 aux émissions corrigées mais pas validées', async () => {
      passagesService.getStatuts.mockResolvedValue({ [EPISODE_ID]: 'en_cours' });
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({ statut: 'en_cours' }));
      const page = await monter();

      expect(page.findAll('.dropdown-option').some((o) => o.text().startsWith('🔵'))).toBe(true);
      expect(page.find('.form-label').text()).toContain('🔵 1 en cours');
    });

    it('une correction fait passer la pastille en 🔵', async () => {
      passagesService.deplacerFin.mockResolvedValue(sansSegments(etatEmission({ statut: 'en_cours' })));
      const page = await monter();

      await carte(page, PASSAGE_B).find('[title^="Placer la fin"]').trigger('click');
      await segment(page, 'Le courrier').trigger('click');
      await flushPromises();

      expect(page.findAll('.dropdown-option').some((o) => o.text().startsWith('🔵'))).toBe(true);
    });

    it("garde un trou avant le premier Passage et après le dernier, jusqu'à la fin de l'émission", async () => {
      passagesService.deposer.mockResolvedValue(sansSegments(etatEmission()));
      const page = await monter();

      expect(page.find('[data-trou-frise="trou-debut"]').exists()).toBe(true);
      // générique et fin d'émission : des trous normaux, jamais « un livre manque ? »
      expect(page.find('[data-trou-frise="trou-debut"]').classes()).not.toContain('long');
      expect(page.find('[data-trou-frise="trou-fin"]').exists()).toBe(true);
      await page.find('.puce').trigger('dragstart', { dataTransfer: { setData: vi.fn() } });
      await page.find('[data-trou-frise="trou-fin"]').trigger('drop');
      await flushPromises();

      expect(passagesService.deposer).toHaveBeenCalledWith(EPISODE_ID, 'Vivre après', 560000, 600000);
    });

    it("met l'auteur devant le titre, en plus discret", async () => {
      const page = await monter();

      const entete = carte(page, PASSAGE_A).find('.entete-carte');
      expect(entete.find('.auteur').text()).toBe('Auteur de Le Fondateur');
      expect(entete.text().indexOf('Auteur de')).toBeLessThan(entete.text().indexOf('Le Fondateur', 10));
    });

    it('remet à placer avec ⤴ et supprime avec ✕', async () => {
      const page = await monter();

      expect(carte(page, PASSAGE_B).find('[title^="Remettre à placer"]').text()).toBe('⤴');
      expect(carte(page, PASSAGE_B).find('[title^="Supprimer"]').text()).toBe('✕');
    });

    it('▶ joue tout le Passage et devient ⏸, qui le met en pause', async () => {
      const page = await monter();
      const bouton = () => carte(page, PASSAGE_B).find('[data-test="lire-passage"]');

      await bouton().trigger('click');
      page.find('audio').element.dispatchEvent(new Event('play'));
      await page.vm.$nextTick();

      expect(HTMLMediaElement.prototype.play).toHaveBeenCalled();
      expect(page.find('audio').element.currentTime).toBeCloseTo(120);
      expect(bouton().text()).toBe('⏸');

      await bouton().trigger('click');
      expect(HTMLMediaElement.prototype.pause).toHaveBeenCalled();
    });

    describe('figer un Passage', () => {
      const fige = { ...PASSAGE_A, fige: true, origine: 'corrige' };

      it('🔒 fige le Passage', async () => {
        passagesService.figer.mockResolvedValue(sansSegments(etatEmission({
          passages: [fige, PASSAGE_B, PASSAGE_C],
        })));
        const page = await monter();

        await carte(page, PASSAGE_A).find('[title^="Figer"]').trigger('click');
        await flushPromises();

        expect(passagesService.figer).toHaveBeenCalledWith('pa');
        expect(carte(page, PASSAGE_A).classes()).toContain('fige');
      });

      it('un Passage figé n\'a plus ni 📍, ni ⤴, ni ✕, ni poignée, ni glisser', async () => {
        passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
          passages: [fige, PASSAGE_B, PASSAGE_C],
        }));
        const page = await monter();

        const c = carte(page, PASSAGE_A);
        expect(c.find('[title^="Placer le début"]').exists()).toBe(false);
        expect(c.find('[title^="Placer la fin"]').exists()).toBe(false);
        expect(c.find('[title^="Remettre à placer"]').exists()).toBe(false);
        expect(c.find('[title^="Supprimer"]').exists()).toBe(false);
        // ni sa frontière avec B, ni son début
        expect(page.find('[data-poignee="f-pa"]').exists()).toBe(false);
        expect(page.find('[data-poignee="d-pa"]').exists()).toBe(false);
        expect(page.find('[data-bloc="pa"]').attributes('draggable')).toBe('false');
        // B reste corrigeable
        expect(page.find('[data-poignee="fin-pb"]').exists()).toBe(true);
      });

      it('à côté d\'un Passage figé, la borne du voisin libre garde sa poignée et ouvre un trou', async () => {
        passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
          passages: [fige, PASSAGE_B, PASSAGE_C],
        }));
        passagesService.deplacerDebut.mockResolvedValue(sansSegments(etatEmission({
          passages: [fige, { ...PASSAGE_B, debut_ms: 180000 }, PASSAGE_C],
        })));
        const page = await monter();

        // la frontière A|B devient le début de B seul
        const h = page.find('[data-poignee="d-pb"]');
        expect(h.exists()).toBe(true);
        expect(h.classes()).toContain('debut');
        await h.trigger('pointerdown');
        await h.trigger('pointerup');
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }));
        await page.vm.$nextTick();
        // A ne suit pas : sa fin reste à 02:00
        expect(carte(page, PASSAGE_A).text()).toContain('02:00');
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
        await flushPromises();

        expect(passagesService.deplacerDebut).toHaveBeenCalledWith('pb', 180000);
      });

      it('la poignée referme le trou jusqu\'au Passage figé, sans le dépasser', async () => {
        passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
          passages: [fige, { ...PASSAGE_B, debut_ms: 180000 }, PASSAGE_C],
        }));
        passagesService.deplacerDebut.mockResolvedValue(sansSegments(etatEmission({
          passages: [fige, PASSAGE_B, PASSAGE_C],
        })));
        const page = await monter();
        const h = page.find('[data-poignee="d-pb"]');

        await h.trigger('pointerdown');
        await h.trigger('pointerup');
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft' }));
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft' }));
        await page.vm.$nextTick();
        // collé à la fin de A (02:00), jamais par-dessus
        expect(carte(page, PASSAGE_B).text()).toContain('02:00');
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
        await flushPromises();

        expect(passagesService.deplacerDebut).toHaveBeenCalledWith('pb', 120000);
      });

      it('la fin d\'un Passage avant un trou se recolle au début du suivant', async () => {
        passagesService.deplacerFin.mockResolvedValue(sansSegments(etatEmission()));
        const page = await monter();
        const h = page.find('[data-poignee="fin-pb"]'); // trou B–C : 04:00 → 09:00

        await h.trigger('pointerdown');
        await h.trigger('pointerup');
        for (let i = 0; i < 6; i += 1) window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }));
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
        await flushPromises();

        expect(passagesService.deplacerFin).toHaveBeenCalledWith('pb', 540000);
      });

      it('un voisin libre avant un Passage figé garde la poignée de sa fin', async () => {
        passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
          passages: [PASSAGE_A, { ...PASSAGE_B, fige: true }, PASSAGE_C],
        }));
        const page = await monter();

        expect(page.find('[data-poignee="f-pa"]').exists()).toBe(false);
        expect(page.find('[data-poignee="fin-pa"]').classes()).toContain('fin');
      });

      it('🔓 le défige', async () => {
        passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
          passages: [fige, PASSAGE_B, PASSAGE_C],
        }));
        passagesService.defiger.mockResolvedValue(sansSegments(etatEmission()));
        const page = await monter();

        await carte(page, PASSAGE_A).find('[title^="Défiger"]').trigger('click');
        await flushPromises();

        expect(passagesService.defiger).toHaveBeenCalledWith('pa');
        expect(carte(page, PASSAGE_A).classes()).not.toContain('fige');
      });
    });

    it('zoome la frise sur une fenêtre de 5 min, qui défile', async () => {
      const page = await monter();

      await page.findAll('.fenetres button').find((b) => b.text() === '5 min').trigger('click');

      // émission de 10 min : la piste fait deux fois la largeur visible
      expect(page.find('.piste').attributes('style')).toContain('width: 200%');
      expect(page.find('.defilement').exists()).toBe(true);
    });
  });

  describe('Issue #435 — Passage partagé', () => {
    // « Paradisi Gloria » est présenté avec « Vivre ensemble » : un seul extrait
    const LIE = {
      ...PASSAGE_B, id: 'pl', titre: 'Vivre ensemble', titre_resume: 'Vivre ensemble',
      livre_id: 'l-pl', partage_avec: 'pb',
    };
    const avecLie = () => etatEmission({ passages: [PASSAGE_A, LIE, PASSAGE_B, PASSAGE_C] });
    const chaine = (page, p) => page.find(`[data-jonction="${p.id}"] [data-test="chaine"]`);

    it('chaque livre a sa carte, mais les contrôles et les bornes sont sur la dernière', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(avecLie());
      const page = await monter();

      expect(page.findAll('[data-carte]')).toHaveLength(4);
      const ordre = page.findAll('[data-carte]').map((c) => c.attributes('data-carte'));
      expect(ordre).toEqual(['pa', 'pl', 'pb', 'pc']);
      const lie = carte(page, LIE);
      expect(lie.text()).toContain('Vivre ensemble');
      expect(lie.find('.bornes').exists()).toBe(false);
      expect(lie.find('[data-test="lire-passage"]').exists()).toBe(false);
      const derniere = carte(page, PASSAGE_B);
      expect(derniere.find('[data-test="lire-passage"]').exists()).toBe(true);
      expect(derniere.find('.bornes').text()).toContain('02:00');
      expect(derniere.find('.bornes').text()).toContain('04:00');
    });

    it('un seul bloc de la frise porte les deux livres, un par ligne', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(avecLie());
      const page = await monter();

      expect(page.find('[data-bloc="pl"]').exists()).toBe(false);
      const lignes = page.find('[data-bloc="pb"]').findAll('.livre-bloc').map((l) => l.text());
      expect(lignes).toEqual(['Vivre ensemble', 'Paradisi Gloria']);
    });

    it('une chaîne grise entre deux Passages qui se touchent, aucune devant un trou', async () => {
      const page = await monter();

      // A finit où B commence ; un trou sépare B de C
      expect(chaine(page, PASSAGE_A).exists()).toBe(true);
      expect(chaine(page, PASSAGE_A).classes()).not.toContain('liee');
      expect(chaine(page, PASSAGE_A).find('svg').exists()).toBe(true);
      expect(page.find(`[data-jonction="${PASSAGE_B.id}"]`).exists()).toBe(false);
      expect(page.findAll('[data-jonction]')).toHaveLength(1);
    });

    it('la chaîne entre deux livres d\'un même Passage est liée', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(avecLie());
      const page = await monter();

      expect(chaine(page, LIE).classes()).toContain('liee');
      expect(chaine(page, PASSAGE_A).classes()).not.toContain('liee');
    });

    it('cliquer la chaîne grise lie le livre au suivant', async () => {
      passagesService.lier.mockResolvedValue(sansSegments(etatEmission({
        passages: [{ ...PASSAGE_A, partage_avec: 'pb', debut_ms: 13460, fin_ms: 240000 },
          { ...PASSAGE_B, debut_ms: 13460, origine: 'corrige' }, PASSAGE_C],
      })));
      const page = await monter();

      await chaine(page, PASSAGE_A).trigger('click');
      await flushPromises();

      expect(passagesService.lier).toHaveBeenCalledWith('pa');
      expect(chaine(page, { id: 'pa' }).classes()).toContain('liee');
      const journal = page.findAll('.journal li').map((l) => l.text());
      expect(journal.some((l) => l.includes('« Le Fondateur » partage le Passage de « Paradisi Gloria »'))).toBe(true);
    });

    it('cliquer la chaîne liée coupe le Passage en deux : les livres se le partagent', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(avecLie());
      passagesService.delier.mockResolvedValue(sansSegments(etatEmission({
        passages: [PASSAGE_A, { ...LIE, partage_avec: null, fin_ms: 180000, origine: 'corrige' },
          { ...PASSAGE_B, debut_ms: 180000, origine: 'corrige' }, PASSAGE_C],
      })));
      const page = await monter();

      await chaine(page, LIE).trigger('click');
      await flushPromises();

      expect(passagesService.delier).toHaveBeenCalledWith('pl');
      expect(chaine(page, LIE).classes()).not.toContain('liee');
      expect(carte(page, LIE).find('.bornes').text()).toContain('03:00');
      const journal = page.findAll('.journal li').map((l) => l.text());
      expect(journal.some((l) => l.includes('« Vivre ensemble » délié'))).toBe(true);
    });

    it('la chaîne est désactivée sur un Passage figé', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
        passages: [{ ...PASSAGE_A, fige: true }, PASSAGE_B, PASSAGE_C],
      }));
      const page = await monter();

      expect(chaine(page, PASSAGE_A).attributes('disabled')).toBeDefined();
    });

    it('⤴ sur un Passage partagé remet ses deux livres à placer', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(avecLie());
      passagesService.remettre.mockResolvedValue(sansSegments(etatEmission({
        passages: [PASSAGE_A, PASSAGE_C],
        sans_passage: [LIVRE_A_PLACER,
          { ...LIVRE_A_PLACER, titre: 'Vivre ensemble', titre_resume: 'Vivre ensemble' },
          { ...LIVRE_A_PLACER, titre: 'Paradisi Gloria', titre_resume: 'Paradisi Gloria' }],
      })));
      const page = await monter();

      await carte(page, PASSAGE_B).find('[title^="Remettre à placer"]').trigger('click');
      await flushPromises();

      expect(passagesService.remettre).toHaveBeenCalledWith('pb');
      expect(page.find('.a-placer').text()).toContain('Vivre ensemble');
      expect(page.find('.a-placer').text()).toContain('Paradisi Gloria');
      const journal = page.findAll('.journal li').map((l) => l.text());
      expect(journal.some((l) => l.includes('« Vivre ensemble + Paradisi Gloria » remis à placer'))).toBe(true);
    });

    it('un Passage partagé supprimé se restaure d\'un clic, pour tous ses livres', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
        passages: [PASSAGE_A, PASSAGE_C],
        supprimes: [
          { id: 'pl', titre: 'Vivre ensemble', titre_resume: 'Vivre ensemble', partage_avec: 'pb' },
          { id: 'pb', titre: 'Paradisi Gloria', titre_resume: 'Paradisi Gloria', partage_avec: null },
        ],
      }));
      passagesService.restaurer.mockResolvedValue(sansSegments(avecLie()));
      const page = await monter();

      const supprimes = page.findAll('[data-supprime]');
      expect(supprimes).toHaveLength(1);
      expect(supprimes[0].text()).toContain('Vivre ensemble + Paradisi Gloria');
      await supprimes[0].find('button').trigger('click');
      await flushPromises();

      expect(passagesService.restaurer).toHaveBeenCalledWith('pb');
    });
  });

  describe('Issue #451 — poignée entre les livres et la transcription', () => {
    const CLE = 'correctionPassages.largeurLivres';
    const largeur = (page) => page.find('aside').attributes('style');
    const pointeur = (type, clientX) => Object.assign(new Event(type), { clientX });

    beforeEach(() => localStorage.removeItem(CLE));

    it('glisser la poignée élargit la liste des livres et retient la largeur', async () => {
      const page = await monter();
      expect(largeur(page)).toContain('width: 345px');

      await page.find('[data-test="separateur"]').trigger('pointerdown', { clientX: 400 });
      window.dispatchEvent(pointeur('pointermove', 500));
      window.dispatchEvent(pointeur('pointerup', 500));
      await page.vm.$nextTick();

      expect(largeur(page)).toContain('width: 445px');
      expect(localStorage.getItem(CLE)).toBe('445');
    });

    it('reprend la largeur retenue et ne descend pas sous 220 px', async () => {
      localStorage.setItem(CLE, '500');
      const page = await monter();
      expect(largeur(page)).toContain('width: 500px');

      await page.find('[data-test="separateur"]').trigger('pointerdown', { clientX: 400 });
      window.dispatchEvent(pointeur('pointermove', 0));
      window.dispatchEvent(pointeur('pointerup', 0));
      await page.vm.$nextTick();

      expect(largeur(page)).toContain('width: 220px');
    });

    it('un double-clic remet la largeur d\'origine', async () => {
      localStorage.setItem(CLE, '500');
      const page = await monter();

      await page.find('[data-test="separateur"]').trigger('dblclick');

      expect(largeur(page)).toContain('width: 345px');
      expect(localStorage.getItem(CLE)).toBe('345');
    });
  });

  describe('Issue #500 — mots rectifiés de la transcription', () => {
    // whisper avait écrit « Godet » : l'API renvoie le texte rectifié et la Rectification
    const TEXTE = 'On commence avec Le Fondateur, de Laurent Gaudé.';
    const rectifiee = () => etatEmission({
      segments: SEGMENTS.map((sg, i) => (i === 2 ? [sg[0], sg[1], TEXTE] : sg)),
      passages: [{ ...PASSAGE_A, auteur: 'Laurent Gaudé' }, PASSAGE_B, PASSAGE_C],
      rectifications: [
        { segment: 2, position: TEXTE.indexOf('Gaudé'), whisper: 'Godet', rectifie: 'Gaudé' },
      ],
    });

    it('souligne le mot rectifié, avec l\'écriture de whisper en infobulle', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(rectifiee());
      const page = await monter();

      const [mot] = segment(page, 'Fondateur').findAll('.rectifie');
      expect(mot.text()).toBe('Gaudé');
      expect(mot.attributes('title')).toBe('whisper : Godet');
      expect(segment(page, 'Fondateur').text()).toContain('Le Fondateur, de Laurent Gaudé.');
    });

    it('surligne le mot rectifié comme Mot repère du Passage sélectionné', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(rectifiee());
      const page = await monter();

      await carte(page, PASSAGE_A).trigger('click');

      const mot = segment(page, 'Fondateur').find('mark.repere.rectifie');
      expect(mot.text()).toBe('Gaudé');
      expect(mot.attributes('title')).toBe('whisper : Godet');
    });

    it('ne souligne rien sans Rectification', async () => {
      const page = await monter();

      expect(page.findAll('.rectifie')).toHaveLength(0);
    });
  });

  describe('Issue #472 — Mots repères du Passage sélectionné', () => {
    // « On commence avec Le Fondateur. » : « Le Fondateur » est le titre de A, surligné en entier
    const marques = (page) => page.findAll('mark.repere').map((m) => m.text());

    it('surligne dans la transcription les Mots repères du Passage sélectionné, à sa couleur', async () => {
      const page = await monter();

      await carte(page, PASSAGE_A).trigger('click');

      expect(marques(page)).toContain('Le Fondateur');
      const couleurA = carte(page, PASSAGE_A).attributes('style');
      const couleur = couleurA.match(/#[0-9a-f]{6}/i)[0];
      expect(page.find('mark.repere').attributes('style')).toContain(couleur);
    });

    it('met une barre fixe à droite de la transcription', async () => {
      const page = await monter();

      expect(page.find('.zone-texte [data-test="barre-transcription"]').exists()).toBe(true);
    });

    it('ne surligne rien tant qu\'aucun Passage n\'est sélectionné', async () => {
      const page = await monter();

      expect(marques(page)).toEqual([]);
    });

    it('surligne les Mots repères des deux livres d\'un Passage partagé', async () => {
      const lie = {
        ...PASSAGE_B, id: 'pl', titre: 'Rouge Truite', titre_resume: 'Rouge Truite',
        livre_id: 'l-pl', partage_avec: 'pb',
      };
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
        passages: [PASSAGE_A, lie, PASSAGE_B, { ...PASSAGE_C, titre: 'Autre' }],
      }));
      const page = await monter();

      // un clic sur la carte du livre lié sélectionne le Passage qu'il partage
      await carte(page, lie).trigger('click');

      expect(marques(page)).toEqual(expect.arrayContaining(['Paradisi Gloria', 'Rouge Truite']));
      expect(marques(page)).not.toContain('Fondateur');
    });

    it('suit le titre du livre quand le Passage est rechargé (validation dans Livres et Auteurs)', async () => {
      const page = await monter();
      await carte(page, PASSAGE_A).trigger('click');
      expect(marques(page)).toContain('Le Fondateur');

      // le livre validé a un autre titre en base : le Passage rechargé le porte
      actualiser(EPISODE_ID, sansSegments(etatEmission({
        passages: [{ ...PASSAGE_A, titre: 'Le Courrier', auteur: 'Auteur inconnu' }, PASSAGE_B, PASSAGE_C],
      })));
      await flushPromises();

      expect(marques(page)).toEqual(['Le courrier']);
    });

    it('ne surligne rien pour un Passage figé, même sélectionné', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
        passages: [{ ...PASSAGE_A, fige: true }, PASSAGE_B, PASSAGE_C],
      }));
      const page = await monter();

      await carte(page, PASSAGE_A).trigger('click');

      expect(marques(page)).toEqual([]);
    });

    it('ne surligne rien dans les Segments d\'un autre Passage figé (Issue #477)', async () => {
      // « Paradisi » (Mot repère de B) est aussi prononcé dans le Passage A, figé : B n'y est pas
      const segments = SEGMENTS.map((sg) => (sg[0] === 60000 ? [sg[0], sg[1], 'Arnaud ? Paradisi, formidable.'] : sg));
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
        segments, passages: [{ ...PASSAGE_A, fige: true }, PASSAGE_B, PASSAGE_C],
      }));
      const page = await monter();

      await carte(page, PASSAGE_B).trigger('click');

      const dansA = page.findAll('.seg').filter((s) => s.text().includes('Arnaud'));
      expect(dansA).toHaveLength(1);
      expect(dansA[0].findAll('mark.repere')).toHaveLength(0);
      expect(marques(page)).toContain('Paradisi Gloria'); // dans B lui-même, il reste surligné
    });
  });

  describe('relancer l\'auto-repérage (Issue #506)', () => {
    const SUPPRIME = { id: 'px', titre: 'Aliène', titre_resume: 'Aliène', partage_avec: null };
    const etatDeDepart = () => etatEmission({
      passages: [{ ...PASSAGE_A, origine: 'corrige', fige: true }, { ...PASSAGE_B, origine: 'corrige' }, PASSAGE_C],
      supprimes: [SUPPRIME],
      sans_passage: [{ ...LIVRE_A_PLACER, a_placer: true }],
    });
    async function cliquer(reponse) {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatDeDepart());
      const confirmation = vi.spyOn(window, 'confirm').mockReturnValue(reponse);
      const page = await monter();
      await page.find(`[data-test="rejouer"]`).trigger('click');
      await flushPromises();
      const [message] = confirmation.mock.calls[0];
      confirmation.mockRestore();
      return { page, message };
    }

    it('annonce ce qui est rendu à l\'auto-repérage, puis affiche le résultat', async () => {
      passagesService.rejouer.mockResolvedValue(sansSegments(etatEmission({ sans_passage: [] })));

      const { page, message } = await cliquer(true);

      expect(message).toBe('Rejouer l\'auto-repérage ? Cela concerne\n\n1 Passage supprimé\n1 Passage remis à placer');
      expect(passagesService.rejouer).toHaveBeenCalledWith(EPISODE_ID);
      expect(page.find('[data-supprime]').exists()).toBe(false);
      expect(page.find('.journal').text()).toContain('auto-repérage rejoué');
    });

    it('accorde au pluriel et tait un compteur nul', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({
        supprimes: [SUPPRIME, { ...SUPPRIME, id: 'py' }], sans_passage: [], valide: true,
      }));
      const confirmation = vi.spyOn(window, 'confirm').mockReturnValue(false);
      const page = await monter();

      await page.find('[data-test="rejouer"]').trigger('click');
      await flushPromises();

      expect(confirmation.mock.calls[0][0]).toBe(
        'Rejouer l\'auto-repérage ? Cela concerne\n\n2 Passages supprimés\n\nLa validation de l\'émission sera retirée.',
      );
      confirmation.mockRestore();
    });

    it('la barre accorde au pluriel et tait les livres sans Passage quand il n\'y en a pas', async () => {
      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission({ sans_passage: [] }));
      const sans = await monter();
      expect(sans.find('.validation .resume').text()).toBe('3 Passages');
      montees.pop().unmount(); // l'état de l'émission ouverte est partagé entre les pages

      passagesService.getCorrectionEpisode.mockResolvedValue(etatEmission());
      const un = await monter();
      expect(un.find('.validation .resume').text()).toBe('3 Passages · 1 livre sans Passage');
    });

    it('annuler la confirmation n\'appelle pas l\'API', async () => {
      await cliquer(false);

      expect(passagesService.rejouer).not.toHaveBeenCalled();
    });

    it('une borne en cours de réglage est enregistrée avant la confirmation', async () => {
      let repondre;
      passagesService.deplacerDebut.mockReturnValue(new Promise((r) => { repondre = r; }));
      const confirmation = vi.spyOn(window, 'confirm').mockReturnValue(false);
      const page = await monter();
      const poignee = page.find('[data-poignee="f-pa"]');
      await poignee.trigger('pointerdown');
      await poignee.trigger('pointerup');
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft' }));

      // le clic sur le bouton : la frise enregistre la borne au pointerdown, avant le click
      window.dispatchEvent(new Event('pointerdown'));
      await page.find('[data-test="rejouer"]').trigger('click');
      expect(confirmation).not.toHaveBeenCalled();
      repondre(sansSegments(etatEmission()));
      await flushPromises();

      expect(confirmation).toHaveBeenCalled();
      confirmation.mockRestore();
    });
  });
});
