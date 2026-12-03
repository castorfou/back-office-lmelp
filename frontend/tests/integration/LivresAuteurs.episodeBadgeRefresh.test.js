/**
 * Pastille de l'épisode à jour après traitement (Issue #449) : quand une action
 * change l'état de l'épisode (validation Babelio, traitement automatique,
 * livre écarté), la liste des épisodes est relue pour que la pastille du
 * sélecteur suive, sans recharger la page.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createRouter, createWebHistory } from 'vue-router';
import LivresAuteurs from '../../src/views/LivresAuteurs.vue';
import { livresAuteursService } from '../../src/services/api.js';
import BiblioValidationService from '../../src/services/BiblioValidationService.js';
import axios from 'axios';

vi.mock('axios');

vi.mock('../../src/services/api.js', () => ({
  livresAuteursService: {
    getLivresAuteurs: vi.fn(),
    getEpisodesWithReviews: vi.fn(),
    getCollectionsStatistics: vi.fn(),
    autoProcessVerifiedBooks: vi.fn(),
    getBooksByValidationStatus: vi.fn(),
    validateSuggestion: vi.fn(),
    setValidationResults: vi.fn(),
    deleteCacheByEpisode: vi.fn(),
    ecarterLivreEpisode: vi.fn(),
  },
  episodeService: {
    getAllEpisodes: vi.fn(),
    getEpisodeById: vi.fn(),
    updateEpisodeDescription: vi.fn(),
    updateEpisodeTitle: vi.fn(),
  },
  statisticsService: {
    getStatistics: vi.fn(),
  },
  babelioService: {
    verifyAuthor: vi.fn(),
    verifyBook: vi.fn(),
    verifyPublisher: vi.fn(),
  },
  fuzzySearchService: {
    searchEpisode: vi.fn(),
  },
}));

const EPISODE_OID = '6865f995a1418e3d7c63d076'; // pragma: allowlist secret
const AVIS_ID = '6865f9a0a1418e3d7c63d077'; // pragma: allowlist secret

// Forme renvoyée par GET /api/episodes-with-reviews
const episode = (overrides) => ({
  id: EPISODE_OID,
  titre: 'Episode test',
  date: '2013-09-29T00:00:00',
  avis_critique_id: AVIS_ID,
  has_cached_books: false,
  has_incomplete_books: false,
  ...overrides,
});

const makeBooks = () => [
  {
    episode_oid: EPISODE_OID,
    auteur: 'Valérie Manteau',
    titre: 'Le Sillon',
    editeur: 'Le Tripode',
    programme: true,
  },
  {
    episode_oid: EPISODE_OID,
    auteur: 'Emmanuel Carrère',
    titre: 'Yoga',
    editeur: 'POL',
    programme: true,
  },
];

describe('LivresAuteurs - pastille de l\'épisode après traitement (Issue #449)', () => {
  let wrapper;
  let router;

  beforeEach(async () => {
    vi.resetAllMocks();
    axios.get.mockImplementation((url) => {
      if (url.startsWith('/api/babelio/status')) {
        return Promise.resolve({
          data: { cookie_active: true, cookie_age_sec: 10, cookie_max_age_sec: 300, cookie_expired: false },
        });
      }
      return Promise.resolve({ data: {} });
    });
    axios.post.mockImplementation((url) => {
      if (url === '/api/babelio/probe') {
        return Promise.resolve({ data: { reachable: true, circuit_open: false, circuit_reason: null } });
      }
      return Promise.resolve({ data: {} });
    });
    sessionStorage.clear();
    BiblioValidationService._extractedBooksCache?.clear();

    router = createRouter({
      history: createWebHistory(),
      routes: [
        { path: '/', component: { template: '<div>Dashboard</div>' } },
        { path: '/livres-auteurs', component: LivresAuteurs },
      ],
    });
    await router.push(`/livres-auteurs?episode=${EPISODE_OID}`);
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  async function mountGreyEpisode() {
    livresAuteursService.getEpisodesWithReviews.mockResolvedValue([episode()]);
    livresAuteursService.getLivresAuteurs.mockResolvedValue(makeBooks());
    livresAuteursService.autoProcessVerifiedBooks.mockResolvedValue({ processed_count: 0 });
    livresAuteursService.setValidationResults.mockResolvedValue({ success: true });
    wrapper = mount(LivresAuteurs, { global: { plugins: [router] } });
    await flushPromises();
    wrapper.vm.selectedEpisodeId = EPISODE_OID;
    wrapper.vm.babelioCookieState = 'active';
    await flushPromises();
  }

  const shownEpisode = () => wrapper.find('.dropdown-input').text();

  it('passe au vert quand « Valider avec Babelio » traite tous les livres', async () => {
    await mountGreyEpisode();
    expect(shownEpisode()).toContain('⚪');

    vi.spyOn(BiblioValidationService, 'validateBiblio').mockResolvedValue({
      status: 'verified', data: { original: {}, source: 'babelio' },
    });
    // Le backend a passé les deux livres vérifiés directement en base
    livresAuteursService.getLivresAuteurs.mockResolvedValue([
      { ...makeBooks()[0], status: 'mongo', cache_id: 'c1' },
      { ...makeBooks()[1], status: 'mongo', cache_id: 'c2' },
    ]);
    livresAuteursService.getEpisodesWithReviews.mockResolvedValue([
      episode({ has_cached_books: true }),
    ]);

    await wrapper.vm.validateWithBabelio();
    await flushPromises();

    expect(shownEpisode()).toContain('🟢');
  });

  it('relit les épisodes après le traitement automatique d\'un livre vérifié', async () => {
    await mountGreyEpisode();
    livresAuteursService.getEpisodesWithReviews.mockClear();
    livresAuteursService.autoProcessVerifiedBooks.mockResolvedValue({ processed_count: 1 });

    await wrapper.vm.autoProcessVerified({ cache_id: 'c1' });
    await flushPromises();

    expect(livresAuteursService.getEpisodesWithReviews).toHaveBeenCalled();
  });

  it('relit les épisodes après avoir écarté un livre', async () => {
    await mountGreyEpisode();
    livresAuteursService.getEpisodesWithReviews.mockClear();
    livresAuteursService.ecarterLivreEpisode.mockResolvedValue({});
    wrapper.vm.bookToDelete = makeBooks()[0];

    await wrapper.vm.deleteCacheEntry();
    await flushPromises();

    expect(livresAuteursService.getEpisodesWithReviews).toHaveBeenCalled();
  });

  it('garde le sélecteur affiché pendant la relecture des épisodes', async () => {
    await mountGreyEpisode();
    let resolveEpisodes;
    livresAuteursService.getEpisodesWithReviews.mockReturnValue(
      new Promise((r) => { resolveEpisodes = r; })
    );

    const run = wrapper.vm.refreshEpisodeBadges();
    await flushPromises();
    expect(wrapper.vm.episodesLoading).toBe(false);
    expect(wrapper.find('.dropdown-input').exists()).toBe(true);

    resolveEpisodes([episode({ has_cached_books: true })]);
    await run;
    await flushPromises();
    expect(shownEpisode()).toContain('🟢');
  });
});
