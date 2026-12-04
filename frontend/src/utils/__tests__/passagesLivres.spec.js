import { describe, it, expect, vi, beforeEach } from 'vitest';
import axios from 'axios';
import { passagesLivresMixin } from '../passagesLivres.js';

vi.mock('axios');

const P1 = { id: 'p1', livre_id: 'l1', date: '2026-11-15' };

function page() {
  const data = passagesLivresMixin.data();
  return {
    ...data,
    chargerPassagesLivres: passagesLivresMixin.methods.chargerPassagesLivres,
    passagesDe: passagesLivresMixin.methods.passagesDe,
  };
}

describe('passagesLivresMixin (Issue #464)', () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("charge les Passages de tous les livres d'une page en un seul appel", async () => {
    axios.post.mockResolvedValueOnce({ data: { l1: [P1], l2: [] } });
    const vm = page();

    await vm.chargerPassagesLivres(['l1', 'l2']);

    expect(axios.post).toHaveBeenCalledTimes(1);
    expect(axios.post).toHaveBeenCalledWith('/api/livres/passages-resume', {
      livre_ids: ['l1', 'l2'],
    });
    expect(vm.passagesDe('l1')).toEqual([P1]);
    expect(vm.passagesDe('l2')).toEqual([]);
  });

  it("ignore les livres hors base (id absent) et n'appelle rien sans livre", async () => {
    const vm = page();

    await vm.chargerPassagesLivres([null, undefined, '']);

    expect(axios.post).not.toHaveBeenCalled();
    expect(vm.passagesDe(null)).toEqual([]);
  });

  it('garde les Passages déjà chargés quand une page suivante arrive', async () => {
    axios.post
      .mockResolvedValueOnce({ data: { l1: [P1] } })
      .mockResolvedValueOnce({ data: { l3: [] } });
    const vm = page();

    await vm.chargerPassagesLivres(['l1']);
    await vm.chargerPassagesLivres(['l3']);

    expect(vm.passagesDe('l1')).toEqual([P1]);
  });

  it('découpe les très longues listes pour respecter la limite du serveur', async () => {
    axios.post.mockResolvedValue({ data: {} });
    const ids = Array.from({ length: 2300 }, (_, i) => `l${i}`);

    await page().chargerPassagesLivres(ids);

    expect(axios.post).toHaveBeenCalledTimes(3);
    expect(axios.post.mock.calls[0][1].livre_ids).toHaveLength(1000);
  });

  it('ne casse pas la page quand le chargement échoue (pas de bouton)', async () => {
    axios.post.mockRejectedValueOnce(new Error('réseau'));
    const vm = page();

    await expect(vm.chargerPassagesLivres(['l1'])).resolves.toBeUndefined();
    expect(vm.passagesDe('l1')).toEqual([]);
  });
});
