/**
 * Bouton de lecture de Passage sur la page Auteur (Issue #464)
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createRouter, createMemoryHistory } from 'vue-router';
import axios from 'axios';

vi.mock('axios');

import AuteurDetail from '../AuteurDetail.vue';

const AUTEUR = {
  auteur_id: 'aut1',
  nom: 'Philippe Lançon',
  nombre_oeuvres: 2,
  url_babelio: null,
  livres: [
    { livre_id: 'l1', titre: 'Le Lambeau', editeur: 'Gallimard', note_moyenne: 9.5, emissions: [] },
    { livre_id: 'l2', titre: 'Les Islamistes', editeur: 'Gallimard', note_moyenne: null, emissions: [] },
  ],
};
const PASSAGE = {
  id: 'p1', titre: 'Le Lambeau', livre_id: 'l1',
  debut_ms: 1000, fin_ms: 61000, episode_id: 'e1', date: '2026-11-15',
};

describe('AuteurDetail.vue — bouton de lecture de Passage (Issue #464)', () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it('montre un bouton pour chaque livre qui a un Passage, chargés en un seul appel', async () => {
    axios.get.mockResolvedValueOnce({ data: AUTEUR });
    axios.post.mockResolvedValueOnce({ data: { l1: [PASSAGE], l2: [] } });
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/auteur/:id', component: AuteurDetail },
        { path: '/livre/:id', component: { template: '<div />' } },
        { path: '/emissions/:date', component: { template: '<div />' } },
      ],
    });
    await router.push('/auteur/aut1');
    await router.isReady();

    const wrapper = mount(AuteurDetail, {
      global: { plugins: [router], stubs: { Navigation: true } },
    });
    await flushPromises();

    expect(axios.post).toHaveBeenCalledTimes(1);
    expect(axios.post).toHaveBeenCalledWith('/api/livres/passages-resume', {
      livre_ids: ['l1', 'l2'],
    });
    const livres = wrapper.findAll('[data-test="book-item"]');
    expect(livres[0].find('button.passage-rond').exists()).toBe(true);
    expect(livres[1].find('.passage-rond').exists()).toBe(false);
  });
});
