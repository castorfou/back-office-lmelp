/**
 * Tests pour le composant CalibreEcarts.vue (Issues #199, #511)
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount } from '@vue/test-utils';
import { createRouter, createMemoryHistory } from 'vue-router';
import axios from 'axios';

// Mock axios
vi.mock('axios');

// Import after mocks
import CalibreEcarts from '../CalibreEcarts.vue';

const ecartAuteur = (calibre_id, calibre_title, calibre_authors, mongodb_author, mongo_livre_id) => ({
  cle: `auteur|${calibre_id}|${mongo_livre_id}|${calibre_authors.join(' ; ')} >> ${mongodb_author}`,
  type: 'auteur',
  calibre_id,
  mongo_livre_id,
  calibre_title,
  author: mongodb_author,
  match_type: 'exact',
  calibre_authors,
  mongodb_author,
});

const mockEcartsData = {
  auteurs: [
    ecartAuteur(42, 'Tropique de la violence', ['Appanah| Nathacha'], 'Nathacha Appanah', 'abc'),
    ecartAuteur(88, 'Vernon Subutex', ['Despentes| Virginie'], 'Virginie Despentes', 'def'),
  ],
  titres: [
    {
      cle: 'titre|100|ghi_title|Chanson douce - Prix Goncourt 2016 >> Chanson douce',
      type: 'titre',
      calibre_id: 100,
      calibre_title: 'Chanson douce - Prix Goncourt 2016',
      mongodb_title: 'Chanson douce',
      author: 'Leila Slimani',
      mongo_livre_id: 'ghi_title',
      match_type: 'containment',
    },
  ],
  tags: [
    {
      calibre_id: 55,
      calibre_title: 'La seule histoire',
      current_tags: ['roman'],
      mongo_livre_id: 'ghi',
      author: 'Julian Barnes',
      ecarts: [
        { cle: 'tag_manquant|55|ghi|lmelp_240922', type: 'tag_manquant', tag: 'lmelp_240922' },
      ],
      tags_manquants: ['lmelp_240922'],
      all_tags_to_copy: ['lmelp_240922'],
    },
    {
      calibre_id: 66,
      calibre_title: 'Le lambeau',
      current_tags: ['roman', 'temoignage'],
      mongo_livre_id: 'jkl',
      author: 'Philippe Lancon',
      ecarts: [
        { cle: 'tag_manquant|66|jkl|lmelp_230315', type: 'tag_manquant', tag: 'lmelp_230315' },
        { cle: 'tag_manquant|66|jkl|lmelp_michel_crement', type: 'tag_manquant', tag: 'lmelp_michel_crement' },
      ],
      tags_manquants: ['lmelp_230315', 'lmelp_michel_crement'],
      all_tags_to_copy: ['lmelp_230315', 'lmelp_michel_crement'],
    },
  ],
  statistics: {
    total_matches: 45,
    total_auteurs: 2,
    total_titres: 1,
    total_tags_manquants: 3,
    total_ecarts: 6,
  },
};

const emptyEcartsData = {
  auteurs: [],
  titres: [],
  tags: [],
  statistics: {
    total_matches: 10,
    total_auteurs: 0,
    total_titres: 0,
    total_tags_manquants: 0,
    total_ecarts: 0,
  },
};

// Forme réelle de GET /api/calibre/status
const calibreStatus = {
  available: true,
  library_path: '/calibre',
  total_books: 1200,
  metadata_updated_at: '2026-11-07T14:00:30Z',
  latest_book_change: { title: 'Hamnet', last_modified: '2026-11-07T14:01:08Z' },
};

describe('CalibreEcarts.vue', () => {
  let wrapper;
  let router;

  beforeEach(() => {
    vi.resetAllMocks();

    // Mock scrollIntoView (not available in jsdom)
    Element.prototype.scrollIntoView = vi.fn();

    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/calibre-ecarts', name: 'CalibreEcarts', component: CalibreEcarts },
        { path: '/', name: 'Dashboard', component: { template: '<div />' } },
        { path: '/livre/:id', name: 'LivreDetail', component: { template: '<div />' } },
      ],
    });
  });

  function mockGets(ecartsData, statusResult = { data: calibreStatus }) {
    axios.get.mockImplementation((url) => {
      if (url === '/api/calibre/ecarts') return Promise.resolve({ data: ecartsData });
      if (url === '/api/calibre/status') {
        return statusResult instanceof Error
          ? Promise.reject(statusResult)
          : Promise.resolve(statusResult);
      }
      return Promise.reject(new Error(`URL inattendue ${url}`));
    });
  }

  async function mountComponent(responseData = mockEcartsData) {
    mockGets(responseData);

    await router.push('/calibre-ecarts');
    await router.isReady();

    wrapper = mount(CalibreEcarts, {
      global: {
        plugins: [router],
      },
    });

    // Wait for mounted() to complete
    await wrapper.vm.$nextTick();
    // Wait for the axios promise to resolve
    await new Promise(r => setTimeout(r, 10));
    await wrapper.vm.$nextTick();
  }

  describe('Loading state', () => {
    it('renders loading state initially', async () => {
      // Use a promise that never resolves to keep loading state
      axios.get.mockReturnValue(new Promise(() => {}));

      await router.push('/calibre-ecarts');
      await router.isReady();

      wrapper = mount(CalibreEcarts, {
        global: {
          plugins: [router],
        },
      });

      expect(wrapper.find('[data-test="loading"]').exists()).toBe(true);
      expect(wrapper.find('[data-test="content"]').exists()).toBe(false);
      expect(wrapper.find('[data-test="error"]').exists()).toBe(false);
    });
  });

  describe('Content display', () => {
    it('renders corrections data after loading', async () => {
      await mountComponent();

      expect(wrapper.find('[data-test="loading"]').exists()).toBe(false);
      expect(wrapper.find('[data-test="content"]').exists()).toBe(true);
      expect(wrapper.find('[data-test="error"]').exists()).toBe(false);

      // Verify API was called with correct URL
      expect(axios.get).toHaveBeenCalledWith('/api/calibre/ecarts');
    });

    it('renders empty state when no corrections', async () => {
      await mountComponent(emptyEcartsData);

      expect(wrapper.find('[data-test="content"]').exists()).toBe(true);

      // All sections should show empty messages
      expect(wrapper.text()).toContain('Aucun écart d\'auteur');
      expect(wrapper.text()).toContain('Aucune diff');
      expect(wrapper.text()).toContain('Tous les livres ont un tag lmelp_');
    });

    it('displays total matches count in header', async () => {
      await mountComponent();

      const totalMatches = wrapper.find('[data-test="total-matches"]');
      expect(totalMatches.exists()).toBe(true);
      expect(totalMatches.text()).toContain('45');
    });
  });

  describe('Fraîcheur Calibre', () => {
    it('shows the age of the served Calibre copy at the top of the page', async () => {
      await mountComponent();

      expect(axios.get).toHaveBeenCalledWith('/api/calibre/status');
      const freshness = wrapper.find('[data-test="calibre-freshness"]');
      expect(freshness.exists()).toBe(true);
      expect(wrapper.find('[data-test="calibre-sync-age"]').text()).toContain('mise à jour');
    });

    it('flags a copy older than one hour as stale', async () => {
      await mountComponent();

      expect(wrapper.find('[data-test="calibre-sync-age"]').classes()).toContain('stale');
    });

    it('does not block the page when the Calibre status is unavailable', async () => {
      mockGets(mockEcartsData, new Error('Network error'));
      await router.push('/calibre-ecarts');
      await router.isReady();
      wrapper = mount(CalibreEcarts, { global: { plugins: [router] } });
      await new Promise(r => setTimeout(r, 10));
      await wrapper.vm.$nextTick();

      expect(wrapper.find('[data-test="content"]').exists()).toBe(true);
      expect(wrapper.find('[data-test="calibre-freshness"]').exists()).toBe(false);
    });
  });

  describe('Error state', () => {
    it('renders error state on API failure', async () => {
      axios.get.mockRejectedValue(new Error('Network error'));

      await router.push('/calibre-ecarts');
      await router.isReady();

      wrapper = mount(CalibreEcarts, {
        global: {
          plugins: [router],
        },
      });

      await wrapper.vm.$nextTick();
      await new Promise(r => setTimeout(r, 10));
      await wrapper.vm.$nextTick();

      expect(wrapper.find('[data-test="error"]').exists()).toBe(true);
      expect(wrapper.find('[data-test="content"]').exists()).toBe(false);
      expect(wrapper.find('[data-test="loading"]').exists()).toBe(false);
    });
  });

  describe('Author ecarts section', () => {
    it('displays author corrections count', async () => {
      await mountComponent();

      const count = wrapper.find('[data-test="authors-count"]');
      expect(count.exists()).toBe(true);
      expect(count.text()).toBe('2');
    });

    it('displays author correction rows', async () => {
      await mountComponent();

      const rows = wrapper.findAll('[data-test="author-row"]');
      expect(rows.length).toBe(2);
      expect(rows[0].text()).toContain('Tropique de la violence');
      expect(rows[0].text()).toContain('Nathacha Appanah');
    });

    it('has copy button for each author row', async () => {
      await mountComponent();

      const copyButtons = wrapper.findAll('[data-test="copy-author-btn"]');
      expect(copyButtons.length).toBe(2);
    });

    it('has clickable links to livre detail page', async () => {
      await mountComponent();

      const links = wrapper.findAll('[data-test="author-livre-link"]');
      expect(links.length).toBe(2);
      expect(links[0].attributes('href')).toBe('/livre/abc');
    });

    it('invalidates cache when copy button is clicked', async () => {
      // Mock clipboard API
      Object.assign(navigator, {
        clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
      });
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });

      await mountComponent();

      await wrapper.vm.copyToClipboard('Nathacha Appanah');
      await wrapper.vm.$nextTick();

      expect(axios.post).toHaveBeenCalledWith('/api/calibre/cache/invalidate');
    });
  });

  describe('Title ecarts section', () => {
    it('displays title corrections count', async () => {
      await mountComponent();

      const count = wrapper.find('[data-test="titles-count"]');
      expect(count.exists()).toBe(true);
      expect(count.text()).toBe('1');
    });

    it('displays title correction rows', async () => {
      await mountComponent();

      const rows = wrapper.findAll('[data-test="title-row"]');
      expect(rows.length).toBe(1);
      expect(rows[0].text()).toContain('Chanson douce - Prix Goncourt 2016');
      expect(rows[0].text()).toContain('Chanson douce');
      expect(rows[0].text()).toContain('Leila Slimani');
    });

    it('has copy button for each title row', async () => {
      await mountComponent();

      const copyButtons = wrapper.findAll('[data-test="copy-title-btn"]');
      expect(copyButtons.length).toBe(1);
    });

    it('has clickable links to livre detail page for mongodb titles', async () => {
      await mountComponent();

      const links = wrapper.findAll('[data-test="title-livre-link"]');
      expect(links.length).toBe(1);
      expect(links[0].attributes('href')).toBe('/livre/ghi_title');
      expect(links[0].text()).toBe('Chanson douce');
    });

    it('invalidates cache when title copy button is clicked', async () => {
      Object.assign(navigator, {
        clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
      });
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });

      await mountComponent();

      await wrapper.vm.copyToClipboard('Chanson douce');
      await wrapper.vm.$nextTick();

      expect(navigator.clipboard.writeText).toHaveBeenCalledWith('Chanson douce');
      expect(axios.post).toHaveBeenCalledWith('/api/calibre/cache/invalidate');
    });
  });

  describe('Nettoyage du minuteur de copie', () => {
    it('clears the feedback timer when unmounted', async () => {
      Object.assign(navigator, {
        clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
      });
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });
      const clearSpy = vi.spyOn(globalThis, 'clearTimeout');

      await mountComponent();
      await wrapper.vm.copyToClipboard('Chanson douce');
      const timer = wrapper.vm.copyTimer;
      expect(timer).toBeTruthy();

      wrapper.unmount();

      expect(clearSpy).toHaveBeenCalledWith(timer);
      clearSpy.mockRestore();
    });
  });

  describe('Missing tags section', () => {
    it('displays missing tags count', async () => {
      await mountComponent();

      const count = wrapper.find('[data-test="tags-count"]');
      expect(count.exists()).toBe(true);
      expect(count.text()).toBe('2');
    });

    it('displays missing tag rows with expected lmelp tags', async () => {
      await mountComponent();

      const rows = wrapper.findAll('[data-test="tag-row"]');
      expect(rows.length).toBe(2);
      expect(rows[0].text()).toContain('La seule histoire');
      expect(rows[0].text()).toContain('lmelp_240922');
      expect(rows[0].text()).toContain('Julian Barnes');

      // Second row has multiple missing tags
      expect(rows[1].text()).toContain('lmelp_230315');
      expect(rows[1].text()).toContain('lmelp_michel_crement');
    });

    it('has copy button for each tag row', async () => {
      await mountComponent();

      const copyButtons = wrapper.findAll('[data-test="copy-tags-btn"]');
      expect(copyButtons.length).toBe(2);
    });

    it('copy button copies all tags for Calibre', async () => {
      Object.assign(navigator, {
        clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
      });
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });

      await mountComponent();

      // Click first tag row copy button
      const copyButtons = wrapper.findAll('[data-test="copy-tags-btn"]');
      await copyButtons[0].trigger('click');
      await wrapper.vm.$nextTick();

      expect(navigator.clipboard.writeText).toHaveBeenCalledWith('lmelp_240922');
      expect(axios.post).toHaveBeenCalledWith('/api/calibre/cache/invalidate');
    });

    it('has clickable links to livre detail page', async () => {
      await mountComponent();

      const links = wrapper.findAll('[data-test="tag-livre-link"]');
      expect(links.length).toBe(2);
      expect(links[0].attributes('href')).toBe('/livre/ghi');
    });
  });

  describe('Extra tags (tags en trop)', () => {
    const dataWithExtra = {
      ...mockEcartsData,
      tags: [
        {
          calibre_id: 77,
          calibre_title: 'Chanson douce',
          current_tags: ['guillaume', 'lmelp_220101', 'lmelp_230315'],
          mongo_livre_id: 'mno',
          author: 'Leila Slimani',
          ecarts: [
            { cle: 'tag_manquant|77|mno|lmelp_160313', type: 'tag_manquant', tag: 'lmelp_160313' },
            { cle: 'tag_en_trop|77|mno|lmelp_230315', type: 'tag_en_trop', tag: 'lmelp_230315' },
          ],
          tags_manquants: ['lmelp_160313'],
          tags_en_trop: ['lmelp_230315'],
          all_tags_to_copy: ['guillaume', 'lmelp_220101', 'lmelp_160313'],
          tags_a_remplacer: ['guillaume', 'lmelp_220101', 'lmelp_160313'],
        },
        {
          calibre_id: 78,
          calibre_title: 'Le lambeau',
          current_tags: ['lmelp_x'],
          mongo_livre_id: 'pqr',
          author: 'Philippe Lancon',
          ecarts: [{ cle: 'tag_en_trop|78|pqr|lmelp_x', type: 'tag_en_trop', tag: 'lmelp_x' }],
          tags_manquants: [],
          tags_en_trop: ['lmelp_x'],
          all_tags_to_copy: ['lmelp_y'],
          tags_a_remplacer: ['roman', 'lu'],
        },
      ],
      statistics: { ...mockEcartsData.statistics, total_tags_manquants: 1, total_tags_en_trop: 2 },
    };

    it('shows extra tags on the same row as missing tags, distinguished', async () => {
      await mountComponent(dataWithExtra);

      const rows = wrapper.findAll('[data-test="tag-row"]');
      expect(rows.length).toBe(2);
      expect(rows[0].findAll('[data-test="missing-tag"]').map(t => t.text())).toEqual([expect.stringContaining('lmelp_160313')]);
      const extra = rows[0].findAll('[data-test="extra-tag"]');
      expect(extra.map(t => t.text())).toEqual([expect.stringContaining('lmelp_230315')]);
      expect(extra[0].classes()).toContain('tag-chip-extra');
      expect(extra[0].classes()).not.toContain('tag-chip-missing');
    });

    it('copies the full replacement list (without the extra tags) when a book has extra tags', async () => {
      Object.assign(navigator, {
        clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
      });
      await mountComponent(dataWithExtra);

      const rows = wrapper.findAll('[data-test="tag-row"]');
      // Livre avec tags en trop mais rien à ajouter : on peut quand même copier la liste complète
      await rows[1].find('[data-test="copy-tags-btn"]').trigger('click');
      expect(navigator.clipboard.writeText).toHaveBeenLastCalledWith('roman, lu');

      await rows[0].find('[data-test="copy-tags-btn"]').trigger('click');
      const copied = navigator.clipboard.writeText.mock.calls[1][0];
      expect(copied).toBe('guillaume, lmelp_220101, lmelp_160313');
      expect(copied).not.toContain('lmelp_230315');
      expect(rows[0].find('[data-test="copy-tags-btn"]').text()).toContain('liste complète');
    });

    it('keeps the additive copy when a book has no extra tag', async () => {
      Object.assign(navigator, {
        clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
      });
      await mountComponent();

      const btn = wrapper.find('[data-test="copy-tags-btn"]');
      expect(btn.text()).toContain('à ajouter');
    });

    it('counts extra tags in the statistics', async () => {
      await mountComponent(dataWithExtra);

      expect(wrapper.find('[data-test="stat-extra-tags"]').text()).toBe('2');
    });
  });

  describe('Statistics section', () => {
    it('displays statistics grid', async () => {
      await mountComponent();

      const grid = wrapper.find('[data-test="statistics-grid"]');
      expect(grid.exists()).toBe(true);
    });

    it('displays correct statistics values', async () => {
      await mountComponent();

      expect(wrapper.find('[data-test="stat-total-matches"]').text()).toBe('45');
      expect(wrapper.find('[data-test="stat-auteurs"]').text()).toBe('2');
      expect(wrapper.find('[data-test="stat-titres"]').text()).toBe('1');
      expect(wrapper.find('[data-test="stat-missing-tags"]').text()).toBe('3');
    });
  });

  describe('Collapsible sections', () => {
    it('toggles section visibility on header click', async () => {
      await mountComponent();

      // Authors section is open by default
      expect(wrapper.findAll('[data-test="author-row"]').length).toBe(2);

      // Click header to collapse
      await wrapper.find('[data-test="section-authors-header"]').trigger('click');
      await wrapper.vm.$nextTick();

      // Rows should be hidden
      expect(wrapper.findAll('[data-test="author-row"]').length).toBe(0);

      // Click again to expand
      await wrapper.find('[data-test="section-authors-header"]').trigger('click');
      await wrapper.vm.$nextTick();

      // Rows should be visible again
      expect(wrapper.findAll('[data-test="author-row"]').length).toBe(2);
    });
  });

  describe('Statistics navigation', () => {
    it('clicking stat card opens collapsed section', async () => {
      await mountComponent();

      // Collapse authors section first
      await wrapper.find('[data-test="section-authors-header"]').trigger('click');
      await wrapper.vm.$nextTick();
      expect(wrapper.findAll('[data-test="author-row"]').length).toBe(0);

      // Click the authors stat card
      await wrapper.find('[data-test="stat-authors-link"]').trigger('click');
      await wrapper.vm.$nextTick();

      // Section should now be open
      expect(wrapper.findAll('[data-test="author-row"]').length).toBe(2);
    });

    it('has clickable stat cards for authors, titles, and tags', async () => {
      await mountComponent();

      expect(wrapper.find('[data-test="stat-authors-link"]').exists()).toBe(true);
      expect(wrapper.find('[data-test="stat-titles-link"]').exists()).toBe(true);
      expect(wrapper.find('[data-test="stat-tags-link"]').exists()).toBe(true);
    });
  });

  describe('Écarts ignorés (Issue #514)', () => {
    const ecartIgnore = {
      cle: 'tag_manquant|55|ghi|lmelp_160313',
      type: 'tag_manquant',
      calibre_id: 55,
      calibre_title: 'La seule histoire',
      mongo_livre_id: 'ghi',
      tag: 'lmelp_160313',
      libelle: 'Tag manquant : lmelp_160313',
      ignore_le: '2026-12-13T08:00:00',
    };

    it('offers Ignorer on author rows, title rows and each tag', async () => {
      await mountComponent();

      // 2 auteurs + 1 titre
      expect(wrapper.findAll('[data-test="ignore-btn"]').length).toBe(3);
      // 3 tags manquants au total
      expect(wrapper.findAll('[data-test="ignore-tag-btn"]').length).toBe(3);
    });

    it('ignoring one tag posts its own key only, then reloads', async () => {
      await mountComponent();
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });
      axios.get.mockClear();

      const boutons = wrapper.findAll('[data-test="ignore-tag-btn"]');
      await boutons[2].trigger('click');
      await new Promise(r => setTimeout(r, 10));

      expect(axios.post).toHaveBeenCalledWith('/api/calibre/ecarts/ignorer', {
        cle: 'tag_manquant|66|jkl|lmelp_michel_crement',
      });
      expect(axios.get).toHaveBeenCalledWith('/api/calibre/ecarts');
    });

    it('ignoring an author gap posts the gap key', async () => {
      await mountComponent();
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });

      await wrapper.findAll('[data-test="ignore-btn"]')[0].trigger('click');
      await new Promise(r => setTimeout(r, 10));

      expect(axios.post).toHaveBeenCalledWith('/api/calibre/ecarts/ignorer', {
        cle: mockEcartsData.auteurs[0].cle,
      });
    });

    it('shows a saving banner and freezes the page while an ignore is being saved', async () => {
      await mountComponent();
      let finish;
      axios.post.mockReturnValueOnce(new Promise(r => { finish = r; }));

      await wrapper.findAll('[data-test="ignore-btn"]')[0].trigger('click');
      await wrapper.vm.$nextTick();

      expect(wrapper.find('[data-test="geste-en-cours"]').exists()).toBe(true);
      expect(wrapper.find('[data-test="content"]').classes()).toContain('geste-en-cours');

      finish({ data: { status: 'ok' } });
      await new Promise(r => setTimeout(r, 10));

      expect(wrapper.find('[data-test="geste-en-cours"]').exists()).toBe(false);
    });

    it('lists applicable ignored gaps in a collapsed section', async () => {
      await mountComponent({
        ...mockEcartsData,
        ignores: [ecartIgnore],
      });

      expect(wrapper.find('[data-test="ignored-count"]').text()).toBe('1');
      expect(wrapper.findAll('[data-test="ignored-row"]').length).toBe(0);

      await wrapper.find('[data-test="section-ignored-header"]').trigger('click');

      const rows = wrapper.findAll('[data-test="ignored-row"]');
      expect(rows.length).toBe(1);
      expect(rows[0].find('[data-test="ignored-label"]').text()).toBe(
        'Tag manquant : lmelp_160313'
      );
    });

    it('Ne plus ignorer posts the key and reloads', async () => {
      await mountComponent({ ...mockEcartsData, ignores: [ecartIgnore] });
      await wrapper.find('[data-test="section-ignored-header"]').trigger('click');
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });
      axios.get.mockClear();

      await wrapper.find('[data-test="un-ignore-btn"]').trigger('click');
      await new Promise(r => setTimeout(r, 10));

      expect(axios.post).toHaveBeenCalledWith('/api/calibre/ecarts/ne-plus-ignorer', {
        cle: ecartIgnore.cle,
      });
      expect(axios.get).toHaveBeenCalledWith('/api/calibre/ecarts');
    });

    it('shows an empty message when nothing is ignored', async () => {
      await mountComponent();
      await wrapper.find('[data-test="section-ignored-header"]').trigger('click');

      expect(wrapper.find('[data-test="ignored-count"]').text()).toBe('0');
      expect(wrapper.text()).toContain('Aucun écart ignoré.');
    });
  });

  describe('Incohérences Calibre (#516)', () => {
    const incoherence = {
      cle: 'incoherence|77||lu_sans_babelio',
      type: 'incoherence',
      regle: 'lu_sans_babelio',
      regle_libelle: 'lu sans tag babelio',
      calibre_id: 77,
      mongo_livre_id: null,
      calibre_title: 'Hamnet',
      calibre_authors: ["O'Farrell| Maggie"],
      current_tags: ['guillaume', 'lu'],
    };
    const donnees = {
      ...mockEcartsData,
      incoherences: [incoherence],
      statistics: { ...mockEcartsData.statistics, total_incoherences: 1, total_ecarts: 7 },
    };

    it('lists each incoherence with its rule, in its own section', async () => {
      await mountComponent(donnees);

      expect(wrapper.find('[data-test="incoherences-count"]').text()).toBe('1');
      const lignes = wrapper.findAll('[data-test="incoherence-row"]');
      expect(lignes.length).toBe(1);
      expect(lignes[0].text()).toContain('Hamnet');
      expect(lignes[0].find('[data-test="incoherence-regle"]').text()).toBe(
        'lu sans tag babelio'
      );
      expect(wrapper.find('[data-test="stat-incoherences"]').text()).toBe('1');
    });

    it('shows an empty message when the API sends no incoherence', async () => {
      await mountComponent();

      expect(wrapper.find('[data-test="incoherences-count"]').text()).toBe('0');
      expect(wrapper.text()).toContain('Aucune incohérence.');
    });

    it('ignoring an incoherence posts its key, then reloads', async () => {
      await mountComponent(donnees);
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });
      axios.get.mockClear();

      await wrapper.find('[data-test="ignore-incoherence-btn"]').trigger('click');
      await new Promise(r => setTimeout(r, 10));

      expect(axios.post).toHaveBeenCalledWith('/api/calibre/ecarts/ignorer', {
        cle: incoherence.cle,
      });
      expect(axios.get).toHaveBeenCalledWith('/api/calibre/ecarts');
    });

    it('an ignored incoherence appears in the ignored list and can come back', async () => {
      await mountComponent({
        ...mockEcartsData,
        incoherences: [],
        ignores: [{ ...incoherence, libelle: 'Incohérence : lu sans tag babelio' }],
      });
      await wrapper.find('[data-test="section-ignored-header"]').trigger('click');

      expect(wrapper.find('[data-test="ignored-label"]').text()).toBe(
        'Incohérence : lu sans tag babelio'
      );
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });
      await wrapper.find('[data-test="un-ignore-btn"]').trigger('click');
      expect(axios.post).toHaveBeenCalledWith('/api/calibre/ecarts/ne-plus-ignorer', {
        cle: incoherence.cle,
      });
    });
  });

  describe('Associations refusées (#513)', () => {
    const refus = {
      calibre_id: 1,
      calibre_title: "L'amie prodigieuse",
      calibre_authors: ['Ferrante| Elena'],
      mongo_livre_id: '65f000000000000000000002',
      mongo_titre: "L'amie prodigieuse, tome 2 : Le nouveau nom",
      mongo_auteur: 'Elena Ferrante',
      refuse_le: '2026-12-13T08:00:00',
    };

    it('offers a refuse button on every author, title and tag row', async () => {
      await mountComponent();

      expect(wrapper.findAll('[data-test="refuse-author-btn"]').length).toBe(2);
      expect(wrapper.findAll('[data-test="refuse-title-btn"]').length).toBe(1);
      expect(wrapper.findAll('[data-test="refuse-tags-btn"]').length).toBe(2);
    });

    it('posts the pair then reloads the ecarts', async () => {
      await mountComponent();
      axios.post.mockResolvedValueOnce({ data: { status: 'ok' } });

      await wrapper.find('[data-test="refuse-tags-btn"]').trigger('click');
      await new Promise(r => setTimeout(r, 10));

      expect(axios.post).toHaveBeenCalledWith('/api/calibre/associations-refusees', {
        calibre_id: 55,
        mongo_livre_id: 'ghi',
      });
      const ecartsCalls = axios.get.mock.calls.filter(([u]) => u === '/api/calibre/ecarts');
      expect(ecartsCalls.length).toBe(2);
    });

    it('lists refusals in a collapsed section and cancels one', async () => {
      await mountComponent({ ...mockEcartsData, associations_refusees: [refus] });

      expect(wrapper.find('[data-test="refused-count"]').text()).toBe('1');
      expect(wrapper.findAll('[data-test="refused-row"]').length).toBe(0);

      await wrapper.find('[data-test="section-refused-header"]').trigger('click');
      const rows = wrapper.findAll('[data-test="refused-row"]');
      expect(rows.length).toBe(1);
      expect(rows[0].text()).toContain("L'amie prodigieuse");
      expect(rows[0].text()).toContain('Le nouveau nom');

      axios.delete.mockResolvedValueOnce({ data: { status: 'ok' } });
      await wrapper.find('[data-test="cancel-refusal-btn"]').trigger('click');
      await new Promise(r => setTimeout(r, 10));

      expect(axios.delete).toHaveBeenCalledWith('/api/calibre/associations-refusees', {
        params: { calibre_id: 1, mongo_livre_id: '65f000000000000000000002' },
      });
    });

    it('shows an empty refused count when the API sends none', async () => {
      await mountComponent();
      expect(wrapper.find('[data-test="refused-count"]').text()).toBe('0');
    });
  });
});
