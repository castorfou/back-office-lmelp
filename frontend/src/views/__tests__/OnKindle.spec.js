/**
 * Tests TDD pour OnKindle.vue (Issue #216)
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { flushPromises } from '@vue/test-utils';
import { mount } from '@vue/test-utils';
import { createRouter, createMemoryHistory } from 'vue-router';
import axios from 'axios';

// Mock axios
vi.mock('axios');

// Import after mocks
import OnKindle from '../OnKindle.vue';

const mockOnKindleData = {
  total: 3,
  books: [
    {
      calibre_id: 1,
      titre: 'Le Lambeau',
      auteurs: ['Philippe Lançon'],
      calibre_rating: 10,
      calibre_read: true,
      mongo_livre_id: 'abc123',
      auteur_id: 'aut1',
      note_moyenne: 9.5,
      url_babelio: 'https://www.babelio.com/livres/Lancon-Le-Lambeau/1036944',
      ko_progress: 1.0,
      ko_status: 'complete',
      ko_date_started: '2026-08-16T22:00:00Z',
      ko_date_finished: '2026-08-23T16:24:31Z',
    },
    {
      calibre_id: 2,
      titre: 'La Serpe',
      auteurs: ['Philippe Jaenada'],
      calibre_rating: 8,
      calibre_read: false,
      mongo_livre_id: 'def456',
      auteur_id: 'aut2',
      note_moyenne: 8.0,
      url_babelio: 'https://www.babelio.com/livres/Jaenada-La-Serpe/1357073',
      ko_progress: 0.5062,
      ko_status: 'reading',
      ko_date_started: '2026-08-23T18:55:06Z',
      ko_date_finished: null,
    },
    {
      calibre_id: 3,
      titre: 'Livre Non MongoDB',
      auteurs: ['Auteur Inconnu'],
      calibre_rating: null,
      calibre_read: null,
      mongo_livre_id: null,
      auteur_id: null,
      note_moyenne: null,
      url_babelio: null,
      ko_progress: null,
      ko_status: null,
      ko_date_started: null,
      ko_date_finished: null,
    },
  ],
};

// Mock recommendations data matching live API shape
const mockRecommendationsData = [
  {
    rank: 1,
    livre_id: 'abc123', // matches mockOnKindleData books[0].mongo_livre_id (Le Lambeau)
    titre: 'Le Lambeau',
    auteur_id: 'aut1',
    auteur_nom: 'Philippe Lançon',
    score_hybride: 8.75,
    svd_predict: 9.1,
    masque_mean: 7.8,
    masque_count: 5,
  },
  {
    rank: 2,
    livre_id: 'def456', // matches mockOnKindleData books[1].mongo_livre_id (La Serpe)
    titre: 'La Serpe',
    auteur_id: 'aut2',
    auteur_nom: 'Philippe Jaenada',
    score_hybride: 7.2,
    svd_predict: 7.5,
    masque_mean: 6.6,
    masque_count: 3,
  },
  // 'Livre Non MongoDB' has mongo_livre_id: null → no match → score: null
];

describe('OnKindle.vue', () => {
  let wrapper;
  let router;

  beforeEach(() => {
    vi.resetAllMocks();

    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/onkindle', name: 'OnKindle', component: OnKindle },
        { path: '/livre/:id', name: 'LivreDetail', component: { template: '<div />' } },
        { path: '/auteur/:id', name: 'AuteurDetail', component: { template: '<div />' } },
        { path: '/', name: 'Dashboard', component: { template: '<div />' } },
      ],
    });
  });

  async function mountWithData(apiResponse = mockOnKindleData, recoResponse = []) {
    // First call: /api/calibre/onkindle
    axios.get.mockResolvedValueOnce({ data: apiResponse });
    // Second call: /api/recommendations/me
    axios.get.mockResolvedValueOnce({ data: recoResponse });

    wrapper = mount(OnKindle, {
      global: {
        plugins: [router],
      },
    });

    await router.isReady();
    await flushPromises();

    return wrapper;
  }

  describe('Bouton de lecture de Passage (Issue #464)', () => {
    const PASSAGE = {
      id: 'p1', titre: 'Le Lambeau', livre_id: 'abc123',
      debut_ms: 1000, fin_ms: 61000, episode_id: 'e1', date: '2026-11-15',
    };

    it("demande les Passages des seuls livres en base et montre le bouton quand il y en a", async () => {
      axios.post.mockResolvedValueOnce({ data: { abc123: [PASSAGE], def456: [] } });

      await mountWithData();

      expect(axios.post).toHaveBeenCalledWith('/api/livres/passages-resume', {
        livre_ids: ['abc123', 'def456'],
      });
      const ligne = (titre) => wrapper.findAll('tbody tr').find((tr) => tr.text().includes(titre));
      expect(ligne('Le Lambeau').find('button.passage-rond').exists()).toBe(true);
      // def456 : aucun Passage ; livre hors base (mongo_livre_id null) : pas de bouton
      expect(ligne('La Serpe').find('.passage-rond').exists()).toBe(false);
      expect(ligne('Livre Non MongoDB').find('.passage-rond').exists()).toBe(false);
    });
  });

  describe('Page structure', () => {
    it('renders a table with auteur, titre, note, babelio columns in that order', async () => {
      await mountWithData();

      const headers = wrapper.findAll('th');
      const headerTexts = headers.map(h => h.text());
      expect(headerTexts.some(t => t.includes('Auteur'))).toBe(true);
      expect(headerTexts.some(t => t.includes('Titre'))).toBe(true);
      expect(headerTexts.some(t => t.includes('Note'))).toBe(true);
      expect(headerTexts.some(t => t.includes('Babelio'))).toBe(true);
      // Auteur before Titre
      const auteurIdx = headerTexts.findIndex(t => t.includes('Auteur'));
      const titreIdx = headerTexts.findIndex(t => t.includes('Titre'));
      expect(auteurIdx).toBeLessThan(titreIdx);
    });

    it('shows the total number of books', async () => {
      await mountWithData();

      expect(wrapper.text()).toContain('3');
    });

    it('displays all onkindle books as table rows', async () => {
      await mountWithData();

      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      expect(rows).toHaveLength(3);
    });
  });

  describe('Author column (Emissions style)', () => {
    it('renders auteur as router-link when auteur_id is present', async () => {
      await mountWithData();

      const auteurLinks = wrapper.findAll('[data-test="auteur-link"]');
      expect(auteurLinks).toHaveLength(2);
      // Default titre-asc sort: La Serpe (aut2) before Le Lambeau (aut1)
      expect(auteurLinks[0].text()).toBe('Philippe Jaenada');
      expect(auteurLinks[0].attributes('href')).toContain('/auteur/aut2');
    });

    it('renders auteur as plain text when auteur_id is null', async () => {
      await mountWithData();

      const auteurPlain = wrapper.findAll('[data-test="auteur-plain"]');
      expect(auteurPlain).toHaveLength(1);
      expect(auteurPlain[0].text()).toBe('Auteur Inconnu');
    });
  });

  describe('Title column (Emissions style)', () => {
    it('renders titre as router-link when mongo_livre_id is present', async () => {
      await mountWithData();

      const titreLinks = wrapper.findAll('[data-test="titre-link"]');
      expect(titreLinks).toHaveLength(2);
      // Default titre-asc: La Serpe first
      expect(titreLinks[0].text()).toBe('La Serpe');
      expect(titreLinks[0].attributes('href')).toContain('/livre/def456');
    });

    it('renders titre as plain text when mongo_livre_id is null', async () => {
      await mountWithData();

      const titrePlain = wrapper.findAll('[data-test="titre-plain"]');
      expect(titrePlain).toHaveLength(1);
      expect(titrePlain[0].text()).toBe('Livre Non MongoDB');
    });
  });

  describe('Note column', () => {
    it('shows note_moyenne when available', async () => {
      await mountWithData();

      const noteElements = wrapper.findAll('[data-test="note-badge"]');
      expect(noteElements).toHaveLength(2); // 2 books have note_moyenne
    });

    it('shows empty/dash when note_moyenne is null', async () => {
      await mountWithData();

      const noteMissing = wrapper.findAll('[data-test="note-missing"]');
      expect(noteMissing).toHaveLength(1);
    });
  });

  describe('Babelio column', () => {
    it('shows babelio link when url_babelio is present', async () => {
      await mountWithData();

      const babelioLinks = wrapper.findAll('[data-test="babelio-link"]');
      expect(babelioLinks).toHaveLength(2);
      // With default titre-asc sort: La Serpe first
      expect(babelioLinks[0].attributes('href')).toBe(
        'https://www.babelio.com/livres/Jaenada-La-Serpe/1357073'
      );
    });

    it('shows nothing in babelio column when url_babelio is null', async () => {
      await mountWithData();

      const babelioMissing = wrapper.findAll('[data-test="babelio-missing"]');
      expect(babelioMissing).toHaveLength(1);
    });
  });

  describe('Error handling', () => {
    it('shows error message when API fails', async () => {
      axios.get.mockRejectedValueOnce(new Error('Network error'));

      wrapper = mount(OnKindle, {
        global: { plugins: [router] },
      });
      await router.isReady();
      await wrapper.vm.$nextTick();
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).toContain('Network error');
    });

    it('shows unavailable message when Calibre is not available (503)', async () => {
      axios.get.mockRejectedValueOnce({
        response: { status: 503, data: { error: 'Calibre non disponible' } },
      });

      wrapper = mount(OnKindle, {
        global: { plugins: [router] },
      });
      await router.isReady();
      await wrapper.vm.$nextTick();
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).toContain('Calibre');
    });
  });

  describe('Loading state', () => {
    it('shows loading state initially', async () => {
      axios.get.mockImplementation(() => new Promise(() => {})); // never resolves

      wrapper = mount(OnKindle, {
        global: { plugins: [router] },
      });
      await router.isReady();
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).toMatch(/chargement/i);
    });
  });

  describe('Column sorting', () => {
    it('headers have a clickable sort indicator', async () => {
      await mountWithData();

      // Auteur, Titre, Note are sortable (Babelio is not)
      const headers = wrapper.findAll('th[data-test]');
      expect(headers.length).toBeGreaterThanOrEqual(3);
    });

    it('default sort is score descending (highest recommendation first)', async () => {
      await mountWithData(mockOnKindleData, mockRecommendationsData);

      expect(wrapper.vm.sortKey).toBe('score');
      expect(wrapper.vm.sortDir).toBe('desc');

      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      // Descending score: Le Lambeau (8.75) > La Serpe (7.20) > Livre Non MongoDB (null)
      expect(rows[0].text()).toContain('Le Lambeau');
      expect(rows[1].text()).toContain('La Serpe');
      expect(rows[2].text()).toContain('Livre Non MongoDB');
    });

    it('when all scores are null, books sort by titre ascending (secondary sort)', async () => {
      await mountWithData(); // recoResponse=[] → all null scores

      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      // Secondary sort by titre asc: La Serpe < Le Lambeau < Livre Non MongoDB
      expect(rows[0].text()).toContain('La Serpe');
      expect(rows[2].text()).toContain('Livre Non MongoDB');
    });

    it('clicking titre header sorts by titre ascending', async () => {
      await mountWithData();

      const titreHeader = wrapper.find('th[data-test="sort-titre"]');
      await titreHeader.trigger('click');
      await wrapper.vm.$nextTick();

      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      // Ascending titre: La Serpe first
      expect(rows[0].text()).toContain('La Serpe');
    });

    it('clicking titre header twice sorts descending', async () => {
      await mountWithData();

      const titreHeader = wrapper.find('th[data-test="sort-titre"]');
      await titreHeader.trigger('click'); // first click: titre asc
      await titreHeader.trigger('click'); // second click: titre desc
      await wrapper.vm.$nextTick();

      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      // Descending: Livre Non MongoDB first
      expect(rows[0].text()).toContain('Livre Non MongoDB');
    });

    it('clicking auteur header sorts by author name', async () => {
      await mountWithData();

      const auteurHeader = wrapper.find('th[data-test="sort-auteur"]');
      await auteurHeader.trigger('click'); // ascending by auteur

      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      // Ascending auteur: Auteur Inconnu < Philippe Jaenada < Philippe Lançon
      expect(rows[0].text()).toContain('Auteur Inconnu');
    });

    it('clicking note header sorts by note descending first', async () => {
      await mountWithData();

      const noteHeader = wrapper.find('th[data-test="sort-note"]');
      await noteHeader.trigger('click'); // descending (highest first)

      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      // Descending: 9.5 first (Le Lambeau)
      expect(rows[0].text()).toContain('Le Lambeau');
    });

    it('shows sort direction indicator on active column', async () => {
      await mountWithData();

      // Click auteur sort header
      const auteurHeader = wrapper.find('th[data-test="sort-auteur"]');
      await auteurHeader.trigger('click');

      expect(auteurHeader.classes()).toContain('sort-active');
    });

    it('updates URL query params when sort changes', async () => {
      await mountWithData();

      await wrapper.vm.sortBy('auteur');
      await wrapper.vm.$nextTick();

      expect(router.currentRoute.value.query.sort).toBe('auteur');
      expect(router.currentRoute.value.query.dir).toBe('asc');
    });

    it('reads sort from URL query params on mount', async () => {
      axios.get.mockResolvedValueOnce({ data: mockOnKindleData });
      axios.get.mockResolvedValueOnce({ data: [] }); // recommendations

      await router.push({ path: '/onkindle', query: { sort: 'note', dir: 'desc' } });
      await router.isReady();

      wrapper = mount(OnKindle, { global: { plugins: [router] } });
      await flushPromises();

      expect(wrapper.vm.sortKey).toBe('note');
      expect(wrapper.vm.sortDir).toBe('desc');
    });

    it('restores sort state after page reload (URL params persist)', async () => {
      axios.get.mockResolvedValueOnce({ data: mockOnKindleData });
      axios.get.mockResolvedValueOnce({ data: [] }); // recommendations

      await router.push({ path: '/onkindle', query: { sort: 'auteur', dir: 'asc' } });
      await router.isReady();

      wrapper = mount(OnKindle, { global: { plugins: [router] } });
      await flushPromises();

      expect(wrapper.vm.sortKey).toBe('auteur');
      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      expect(rows.length).toBe(3);
      // Ascending auteur: Auteur Inconnu first
      expect(rows[0].text()).toContain('Auteur Inconnu');
    });

    it('sorts accent titles correctly — À prendre before Zola (accent-insensitive)', async () => {
      const dataWithAccent = {
        total: 2,
        books: [
          {
            calibre_id: 10,
            titre: 'Zola et son œuvre',
            auteurs: ['Yves Zola'],
            calibre_rating: null,
            calibre_read: null,
            mongo_livre_id: null,
            auteur_id: null,
            note_moyenne: null,
            url_babelio: null,
          },
          {
            calibre_id: 11,
            titre: 'À prendre ou à laisser',
            auteurs: ['Agathe Arnaud'],
            calibre_rating: null,
            calibre_read: null,
            mongo_livre_id: null,
            auteur_id: null,
            note_moyenne: null,
            url_babelio: null,
          },
        ],
      };
      await mountWithData(dataWithAccent);

      // Sort by titre asc: "À prendre" should come BEFORE "Zola"
      await wrapper.vm.sortBy('titre');
      await wrapper.vm.$nextTick();
      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      expect(rows[0].text()).toContain('À prendre ou à laisser');
      expect(rows[1].text()).toContain('Zola');
    });

    it('sorts accent authors correctly — Álvarez before Zola (accent-insensitive)', async () => {
      const dataWithAccentAuteur = {
        total: 2,
        books: [
          {
            calibre_id: 20,
            titre: 'Livre Z',
            auteurs: ['Zola Émile'],
            calibre_rating: null,
            calibre_read: null,
            mongo_livre_id: null,
            auteur_id: null,
            note_moyenne: null,
            url_babelio: null,
          },
          {
            calibre_id: 21,
            titre: 'Livre A',
            auteurs: ['Álvarez Maria'],
            calibre_rating: null,
            calibre_read: null,
            mongo_livre_id: null,
            auteur_id: null,
            note_moyenne: null,
            url_babelio: null,
          },
        ],
      };
      await mountWithData(dataWithAccentAuteur);

      // Sort by auteur ascending
      await wrapper.vm.sortBy('auteur');
      await wrapper.vm.$nextTick();

      // Álvarez should come BEFORE Zola
      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      expect(rows[0].text()).toContain('Álvarez');
      expect(rows[1].text()).toContain('Zola');
    });
  });

  describe('Recommendation score column (Issue #240)', () => {
    it('renders a sortable "Reco" column header', async () => {
      await mountWithData(mockOnKindleData, mockRecommendationsData);

      const headers = wrapper.findAll('th');
      expect(headers.some((h) => h.text().includes('Reco'))).toBe(true);
    });

    it('shows score badge when book has a recommendation score', async () => {
      await mountWithData(mockOnKindleData, mockRecommendationsData);

      const badges = wrapper.findAll('[data-test="reco-badge"]');
      expect(badges).toHaveLength(2); // Le Lambeau (abc123) and La Serpe (def456)
    });

    it('shows "-" when book has no recommendation score (no mongo_livre_id)', async () => {
      await mountWithData(mockOnKindleData, mockRecommendationsData);

      const missing = wrapper.findAll('[data-test="reco-missing"]');
      expect(missing).toHaveLength(1); // Livre Non MongoDB has mongo_livre_id: null
    });

    it('displays score value formatted to 2 decimals', async () => {
      await mountWithData(mockOnKindleData, mockRecommendationsData);

      const badges = wrapper.findAll('[data-test="reco-badge"]');
      // Le Lambeau has 8.75, La Serpe has 7.20 (default sort: score desc)
      expect(badges[0].text()).toBe('8.75');
      expect(badges[1].text()).toBe('7.20');
    });

    it('calls both /api/calibre/onkindle and /api/recommendations/me', async () => {
      await mountWithData(mockOnKindleData, mockRecommendationsData);

      expect(axios.get).toHaveBeenCalledWith('/api/calibre/onkindle');
      expect(axios.get).toHaveBeenCalledWith(
        '/api/recommendations/me',
        expect.objectContaining({ params: { top_n: 1000, min_critiques: 1 } })
      );
    });

    it('sorts by score descending when clicking Reco header once (from default score-desc)', async () => {
      await mountWithData(mockOnKindleData, mockRecommendationsData);

      const recoHeader = wrapper.find('th[data-test="sort-score"]');
      await recoHeader.trigger('click'); // score is already active → toggles to asc
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.sortDir).toBe('asc');
    });

    it('sorts by score ascending: lowest score first, null last', async () => {
      await mountWithData(mockOnKindleData, mockRecommendationsData);

      await wrapper.vm.sortBy('score'); // score-desc → score-asc
      await wrapper.vm.$nextTick();
      await wrapper.vm.sortBy('score'); // score-asc → back to score-desc... wait, need asc
      await wrapper.vm.$nextTick();

      // After two sortBy calls: desc → asc → desc. Let me set directly
      wrapper.vm.sortKey = 'score';
      wrapper.vm.sortDir = 'asc';
      await wrapper.vm.$nextTick();

      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      // Ascending score: La Serpe (7.20) < Le Lambeau (8.75), null last
      expect(rows[0].text()).toContain('La Serpe');
      expect(rows[1].text()).toContain('Le Lambeau');
      expect(rows[2].text()).toContain('Livre Non MongoDB');
    });

    it('null scores always sort to the bottom regardless of direction', async () => {
      await mountWithData(mockOnKindleData, mockRecommendationsData);

      // Sort score ascending
      wrapper.vm.sortKey = 'score';
      wrapper.vm.sortDir = 'asc';
      await wrapper.vm.$nextTick();

      const rowsAsc = wrapper.findAll('[data-test="onkindle-row"]');
      expect(rowsAsc[rowsAsc.length - 1].text()).toContain('Livre Non MongoDB');

      // Sort score descending
      wrapper.vm.sortDir = 'desc';
      await wrapper.vm.$nextTick();

      const rowsDesc = wrapper.findAll('[data-test="onkindle-row"]');
      expect(rowsDesc[rowsDesc.length - 1].text()).toContain('Livre Non MongoDB');
    });

    it('shows "-" for all books if recommendations API fails', async () => {
      axios.get.mockResolvedValueOnce({ data: mockOnKindleData });
      axios.get.mockRejectedValueOnce(new Error('SVD error'));

      wrapper = mount(OnKindle, { global: { plugins: [router] } });
      await router.isReady();
      await flushPromises();

      const missing = wrapper.findAll('[data-test="reco-missing"]');
      expect(missing).toHaveLength(3); // All books show "-"
    });

    it('table loads immediately even while recommendations are loading', async () => {
      axios.get.mockResolvedValueOnce({ data: mockOnKindleData });
      axios.get.mockImplementationOnce(() => new Promise(() => {})); // reco never resolves

      wrapper = mount(OnKindle, { global: { plugins: [router] } });
      await router.isReady();
      // Wait only for onkindle to load (flushPromises would hang due to never-resolving reco)
      // Just tick enough for onkindle to resolve
      await new Promise((r) => setTimeout(r, 0));
      await wrapper.vm.$nextTick();
      await wrapper.vm.$nextTick();

      // Table should be visible
      const rows = wrapper.findAll('[data-test="onkindle-row"]');
      expect(rows).toHaveLength(3);
    });

    it('reads sort=score from URL query on mount', async () => {
      axios.get.mockResolvedValueOnce({ data: mockOnKindleData });
      axios.get.mockResolvedValueOnce({ data: mockRecommendationsData });

      await router.push({ path: '/onkindle', query: { sort: 'score', dir: 'asc' } });
      await router.isReady();

      wrapper = mount(OnKindle, { global: { plugins: [router] } });
      await flushPromises();

      expect(wrapper.vm.sortKey).toBe('score');
      expect(wrapper.vm.sortDir).toBe('asc');
    });
  });

  describe('Lecture column (KOReader progress, Issue #273)', () => {
    it('renders a "Lecture" column header', async () => {
      await mountWithData();

      const headers = wrapper.findAll('th');
      expect(headers.some((h) => h.text().includes('Lecture'))).toBe(true);
    });

    it('shows a check icon when book is complete', async () => {
      await mountWithData();

      const badges = wrapper.findAll('[data-test="lecture-badge"][data-test-status="complete"]');
      expect(badges).toHaveLength(1);
      expect(badges[0].text()).toContain('✅');
    });

    it('shows percentage when book is in progress (reading)', async () => {
      await mountWithData();

      const badges = wrapper.findAll('[data-test="lecture-badge"][data-test-status="progress"]');
      expect(badges).toHaveLength(1);
      expect(badges[0].text()).toContain('51%');
    });

    it('shows nothing when book was never synced with KOReader', async () => {
      await mountWithData();

      const missing = wrapper.findAll('[data-test="lecture-missing"]');
      expect(missing).toHaveLength(1);
      expect(missing[0].text()).toBe('');
    });

    it('shows tooltip content with start and end dates on complete book', async () => {
      await mountWithData();

      const tooltip = wrapper.find(
        '[data-test="lecture-badge"][data-test-status="complete"] .lecture-tooltip-content'
      );
      expect(tooltip.text()).toContain('23/08/2026');
    });

    it('shows tooltip with "-" for end date when book is still reading', async () => {
      await mountWithData();

      const tooltip = wrapper.find(
        '[data-test="lecture-badge"][data-test-status="progress"] .lecture-tooltip-content'
      );
      expect(tooltip.text()).toContain('Fin : -');
    });

    it('treats on_hold status like reading (shows frozen percentage)', async () => {
      const dataWithOnHold = {
        total: 1,
        books: [
          {
            calibre_id: 30,
            titre: 'Livre en pause',
            auteurs: ['Auteur Z'],
            calibre_rating: null,
            calibre_read: null,
            mongo_livre_id: null,
            auteur_id: null,
            note_moyenne: null,
            url_babelio: null,
            ko_progress: 0.3,
            ko_status: 'on_hold',
            ko_date_started: '2026-07-01T10:00:00Z',
            ko_date_finished: null,
          },
        ],
      };
      await mountWithData(dataWithOnHold);

      const badges = wrapper.findAll('[data-test="lecture-badge"][data-test-status="progress"]');
      expect(badges).toHaveLength(1);
      expect(badges[0].text()).toContain('30%');
    });
  });

  describe('Cache refresh (Issue #249)', () => {
    it('shows a cache info message mentioning 5-minute caching', async () => {
      await mountWithData();

      expect(wrapper.text()).toMatch(/5.min/i);
    });

    it('shows a refresh button', async () => {
      await mountWithData();

      const refreshBtn = wrapper.find('[data-test="refresh-button"]');
      expect(refreshBtn.exists()).toBe(true);
    });

    it('clicking refresh button calls cache invalidate then reloads onkindle data', async () => {
      await mountWithData();

      // Setup: invalidate returns 200, then new onkindle call
      axios.post.mockResolvedValueOnce({ data: { message: 'Cache invalidated' } });
      axios.get.mockResolvedValueOnce({ data: mockOnKindleData });

      const refreshBtn = wrapper.find('[data-test="refresh-button"]');
      await refreshBtn.trigger('click');
      await flushPromises();

      expect(axios.post).toHaveBeenCalledWith('/api/calibre/cache/invalidate');
      expect(axios.get).toHaveBeenCalledWith('/api/calibre/onkindle');
    });

    it('refresh button is disabled while refreshing', async () => {
      await mountWithData();

      // Never resolve the post to keep it in "refreshing" state
      axios.post.mockImplementation(() => new Promise(() => {}));

      const refreshBtn = wrapper.find('[data-test="refresh-button"]');
      await refreshBtn.trigger('click');
      await wrapper.vm.$nextTick();

      expect(refreshBtn.attributes('disabled')).toBeDefined();
    });

    it('shows error if cache invalidation fails', async () => {
      await mountWithData();

      axios.post.mockRejectedValueOnce(new Error('Cache error'));

      const refreshBtn = wrapper.find('[data-test="refresh-button"]');
      await refreshBtn.trigger('click');
      await flushPromises();

      expect(wrapper.find('[data-test="error"]').exists()).toBe(true);
    });
  });
});
