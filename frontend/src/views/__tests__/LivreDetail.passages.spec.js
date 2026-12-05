/**
 * Fiche livre : écouter les critiques parler du livre dans chacune de ses
 * émissions (Issue #427).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import LivreDetail from '../LivreDetail.vue';
import axios from 'axios';

vi.mock('axios', () => ({ default: { get: vi.fn() } }));

const LIVRE_ID = '6afd594de81df360960133fb'; // pragma: allowlist secret

const LIVRE = {
  livre_id: LIVRE_ID,
  titre: 'Le Fondateur',
  auteur_id: 'a1',
  auteur_nom: 'Giuliano da Empoli',
  editeur: 'Gallimard',
  note_moyenne: 7.5,
  nombre_emissions: 2,
  emissions: [
    { emission_id: 'm1', episode_id: 'e1', date: '2026-11-15', nombre_avis: 4, note_moyenne: 7.5 },
    { emission_id: 'm2', episode_id: 'e2', date: '2026-10-04', nombre_avis: 1, note_moyenne: null },
  ],
};

const PASSAGE = {
  id: 'p1', titre: 'Le Fondateur', auteur: 'Giuliano da Empoli', livre_id: LIVRE_ID,
  debut_ms: 447000, fin_ms: 813000, episode_id: 'e1', date: '2026-11-15', origine: 'auto',
};

function monter() {
  return mount(LivreDetail, {
    global: {
      mocks: { $route: { params: { id: LIVRE_ID } }, $router: { back: vi.fn() } },
      stubs: {
        'router-link': { template: '<a><slot /></a>', props: ['to'] },
        Navigation: { template: '<div />' },
      },
    },
  });
}

describe('LivreDetail - écoute des Passages', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    axios.get.mockImplementation((url) => {
      if (url.includes('/api/livres/') && url.endsWith('/passages')) {
        return Promise.resolve({
          data: {
            passages: [PASSAGE],
            sans_passage: [{ episode_id: 'e2', raison: 'pas_de_segments' }],
          },
        });
      }
      if (url.includes('/api/livre/')) return Promise.resolve({ data: LIVRE });
      if (url.includes('/api/avis/by-livre/')) return Promise.resolve({ data: { avis: [] } });
      if (url.includes('/api/config/annas-archive-url')) {
        return Promise.resolve({ data: { url: 'https://fr.annas-archive.org' } });
      }
      return Promise.reject(new Error(`URL inattendue : ${url}`));
    });
  });

  it("met un rond d'écoute sur l'émission où le livre a un Passage, et dit pourquoi ailleurs", async () => {
    const fiche = monter();
    await flushPromises();

    const [avecPassage, sansPassage] = fiche.findAll('[data-test="emission-item"]');
    expect(avecPassage.find('button[aria-label="Écouter le Passage"]').exists()).toBe(true);
    expect(sansPassage.find('.passage-absent').attributes('title')).toMatch(
      /pas de transcription horodatée/,
    );
  });

  it("met un rond d'écoute par Passage quand le livre en a deux dans l'émission (#469)", async () => {
    axios.get.mockImplementation((url) => {
      if (url.endsWith('/passages')) {
        return Promise.resolve({
          data: {
            passages: [
              { ...PASSAGE, id: 'p2', debut_ms: 3213000, fin_ms: 3241000, critique: 'Michel Crépu' },
              { ...PASSAGE, critique: 'Olivia de Lamberterie' },
            ],
            sans_passage: [{ episode_id: 'e2', raison: 'pas_de_segments' }],
          },
        });
      }
      if (url.includes('/api/livre/')) return Promise.resolve({ data: LIVRE });
      if (url.includes('/api/avis/by-livre/')) return Promise.resolve({ data: { avis: [] } });
      if (url.includes('/api/config/annas-archive-url')) {
        return Promise.resolve({ data: { url: 'https://fr.annas-archive.org' } });
      }
      return Promise.reject(new Error(`URL inattendue : ${url}`));
    });
    const fiche = monter();
    await flushPromises();

    const [avecDeux] = fiche.findAll('[data-test="emission-item"]');
    expect(avecDeux.findAll('button[aria-label="Écouter le Passage"]')).toHaveLength(2);
  });

  it("met un lien de correction par émission, avec le Passage s'il est connu", async () => {
    const fiche = monter();
    await flushPromises();
    // le stub de router-link expose la cible dans la propriété `to`
    const cibles = fiche.findAllComponents('[data-test="corriger-passages"]').map((c) => c.props('to'));
    expect(cibles).toHaveLength(2);
    expect(cibles[0]).toEqual({ path: '/correction-passages', query: { episode: 'e1', passage: 'p1' } });
    expect(cibles[1]).toEqual({ path: '/correction-passages', query: { episode: 'e2' } });
  });

  it('ne propose pas « Corriger » sur une émission dont les Passages sont validés', async () => {
    const reponse = axios.get.getMockImplementation();
    axios.get.mockImplementation((url) => {
      if (url.endsWith('/passages')) {
        return Promise.resolve({
          data: {
            passages: [PASSAGE],
            sans_passage: [{ episode_id: 'e2', raison: 'pas_de_segments' }],
            episodes_valides: ['e1'],
          },
        });
      }
      return reponse(url);
    });
    const fiche = monter();
    await flushPromises();

    const [validee, autre] = fiche.findAll('[data-test="emission-item"]');
    expect(validee.find('[data-test="corriger-passages"]').exists()).toBe(false);
    expect(autre.find('[data-test="corriger-passages"]').exists()).toBe(true);
  });

  it('ne propose « Corriger » que si ni l\'émission ni le Passage ne sont validés', async () => {
    const reponse = axios.get.getMockImplementation();
    axios.get.mockImplementation((url) => {
      if (url.endsWith('/passages')) {
        return Promise.resolve({
          data: {
            // émission e1 non validée, mais son Passage est figé (vérifié)
            passages: [{ ...PASSAGE, fige: true, verifie: true }],
            sans_passage: [{ episode_id: 'e2', raison: 'non_repere' }],
            episodes_valides: [],
          },
        });
      }
      return reponse(url);
    });
    const fiche = monter();
    await flushPromises();

    const [passageValide, sansPassage] = fiche.findAll('[data-test="emission-item"]');
    expect(passageValide.find('[data-test="corriger-passages"]').exists()).toBe(false);
    expect(sansPassage.find('[data-test="corriger-passages"]').exists()).toBe(true);
  });

  it('garde la fiche quand les Passages ne se chargent pas', async () => {
    axios.get.mockImplementation((url) => {
      if (url.endsWith('/passages')) return Promise.reject(new Error('réseau'));
      if (url.includes('/api/livre/')) return Promise.resolve({ data: LIVRE });
      if (url.includes('/api/avis/by-livre/')) return Promise.resolve({ data: { avis: [] } });
      return Promise.resolve({ data: { url: 'https://fr.annas-archive.org' } });
    });

    const fiche = monter();
    await flushPromises();

    expect(fiche.findAll('[data-test="emission-item"]')).toHaveLength(2);
    expect(fiche.find('.passage-rond').exists()).toBe(false);
  });
});
