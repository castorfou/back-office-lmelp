/**
 * Page Émissions : retirer de l'épisode les livres que le résumé ne cite pas
 * (Issue #508).
 */

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createRouter, createMemoryHistory } from 'vue-router';
import Emissions from '../../src/views/Emissions.vue';
import { emissionsService, avisService } from '../../src/services/api';

vi.mock('../../src/services/api', () => ({
  emissionsService: {
    getAllEmissions: vi.fn(),
    getEmissionByDate: vi.fn(),
    getEmissionDetails: vi.fn(),
  },
  avisService: {
    mergeDuplicateBooks: vi.fn(),
    getAvisByEmission: vi.fn(),
    extractAvis: vi.fn(),
    ecarterLivre: vi.fn(),
    retablirLivre: vi.fn(),
    retirerLivresOrphelins: vi.fn(),
  },
}));

vi.mock('marked', () => ({
  marked: vi.fn((text) => text),
}));

const MONTAIGNE = {
  livre_oid: '6b1d5c6d437feed2e7e74988', // pragma: allowlist secret
  titre: 'Journal de voyage en Italie',
  auteur: 'Michel de Montaigne',
};

describe('Emissions - Retirer les livres orphelins (Issue #508)', () => {
  const emission = {
    id: 'emission-1',
    date: '2023-12-24T10:00:00',
    badge_status: 'count_mismatch',
  };

  const statsAvecOrphelin = {
    livres_summary: 10,
    livres_mongo: 11,
    livres_mongo_non_cites: [MONTAIGNE],
    livres_summary_sans_match: [],
    match_phase1: 10,
    match_phase2: 0,
    match_phase3: 0,
    match_phase4: 0,
    unmatched: 0,
  };

  const createWrapper = async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', component: { template: '<div>Home</div>' } },
        { path: '/emissions', component: Emissions },
        { path: '/livre/:id', component: { template: '<div>Livre</div>' } },
      ],
    });
    await router.push('/emissions');
    await router.isReady();
    const wrapper = mount(Emissions, {
      global: { plugins: [router], stubs: { AvisTable: true } },
    });
    await flushPromises();
    return wrapper;
  };

  const selectEmission = async (wrapper) => {
    wrapper.vm.emissions = [emission];
    wrapper.vm.selectedEmissionId = emission.id;
    wrapper.vm.selectedEmissionDetails = { emission: { id: emission.id }, episode: {}, books: [] };
    wrapper.vm.avisMatchingStats = statsAvecOrphelin;
    await wrapper.vm.$nextTick();
  };

  beforeEach(() => {
    vi.resetAllMocks();
    emissionsService.getAllEmissions.mockResolvedValue([]);
  });

  it('retire les livres orphelins après confirmation, puis recharge les avis', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    const wrapper = await createWrapper();
    await selectEmission(wrapper);
    avisService.retirerLivresOrphelins.mockResolvedValueOnce({ livres_supprimes: 1, ignores: 0 });
    avisService.getAvisByEmission.mockResolvedValueOnce({
      avis: [],
      matching_stats: { ...statsAvecOrphelin, livres_mongo: 10, livres_mongo_non_cites: [] },
      livres_ecartes: [],
    });

    const button = wrapper.find('[data-testid="retirer-livres-orphelins"]');
    expect(button.exists()).toBe(true);
    expect(button.text()).toContain("Retirer ces livres de l'épisode");
    await button.trigger('click');
    await flushPromises();

    expect(confirmSpy).toHaveBeenCalledTimes(1);
    expect(avisService.retirerLivresOrphelins).toHaveBeenCalledWith('emission-1', [MONTAIGNE.livre_oid]);
    expect(wrapper.vm.avisMatchingStats.livres_mongo_non_cites).toEqual([]);
    expect(wrapper.find('[data-testid="retirer-livres-orphelins"]').exists()).toBe(false);
  });

  it('ne retire rien si la confirmation est refusée', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(false);
    const wrapper = await createWrapper();
    await selectEmission(wrapper);

    await wrapper.find('[data-testid="retirer-livres-orphelins"]').trigger('click');
    await flushPromises();

    expect(avisService.retirerLivresOrphelins).not.toHaveBeenCalled();
    expect(wrapper.vm.avisMatchingStats.livres_mongo_non_cites).toEqual([MONTAIGNE]);
  });
});
