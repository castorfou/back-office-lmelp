/**
 * Validation Babelio au fil de l'eau (Issue #352) : chaque ligne du tableau
 * prend son statut dès que son livre est validé, sans attendre la fin de la
 * boucle ni le rechargement final, et sans aucune requête en plus.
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
    autoProcessVerified: vi.fn(),
    getBooksByValidationStatus: vi.fn(),
    validateSuggestion: vi.fn(),
    addManualBook: vi.fn(),
    getAllAuthors: vi.fn(),
    getAllBooks: vi.fn(),
    setValidationResults: vi.fn(),
    deleteCacheByEpisode: vi.fn(),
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

function deferred() {
  let resolve;
  const promise = new Promise((r) => { resolve = r; });
  return { promise, resolve };
}

describe('LivresAuteurs - « Traiter » sur un livre du résumé sans cache_id', () => {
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
    await router.push('/livres-auteurs');
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  async function mountWithBooks() {
    livresAuteursService.getEpisodesWithReviews.mockResolvedValue([
      { id: EPISODE_OID, titre: 'Episode test', date: '2025-06-29', review_count: 1 },
    ]);
    livresAuteursService.getLivresAuteurs.mockResolvedValue(makeBooks());
    livresAuteursService.setValidationResults.mockResolvedValue({ success: true });
    wrapper = mount(LivresAuteurs, { global: { plugins: [router] } });
    await flushPromises();
    wrapper.vm.selectedEpisodeId = EPISODE_OID;
    wrapper.vm.books = makeBooks();
    await flushPromises();
    return wrapper;
  }

  function rowOf(titre) {
    return wrapper.findAll('[data-testid="book-item"]').find((row) => row.text().includes(titre));
  }

  it('« Traiter » sur un livre sans cache_id l\'enregistre au lieu de traiter les autres', async () => {
    await mountWithBooks();
    wrapper.vm.babelioCookieState = 'active';
    const book = wrapper.vm.books[0]; // pas de cache_id : livre du résumé absent du cache
    wrapper.vm.validationStatuses.set(wrapper.vm.getBookKey(book), 'verified');
    wrapper.vm.alreadyProcessedBooks.add(wrapper.vm.getBookKey(book));
    await flushPromises();
    livresAuteursService.autoProcessVerifiedBooks.mockResolvedValue({ processed_count: 0 });

    const btn = rowOf('Le Sillon').find('[data-testid="auto-process-verified-btn"]');
    expect(btn.exists()).toBe(true);
    await btn.trigger('click');
    await flushPromises();

    // Sans cache_id, le clic ne doit pas lancer le traitement « de tous les verified » :
    // le livre est enregistré (entrée de cache + livre en base) par le backend.
    expect(livresAuteursService.setValidationResults).toHaveBeenCalledTimes(1);
    const sent = livresAuteursService.setValidationResults.mock.calls[0][0].books;
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({ titre: 'Le Sillon', validation_status: 'verified' });
  });
});
