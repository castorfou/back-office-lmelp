/**
 * Page du plugin Calibre dans « Applis et extensions » (Issue #559).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import PluginCalibre from '../PluginCalibre.vue';
import router from '@/router';
import { applisService } from '@/services/api';

vi.mock('@/services/api', async (original) => ({
  ...(await original()),
  applisService: { versionMobile: vi.fn(), versionPluginCalibre: vi.fn() },
}));

async function monter() {
  const page = mount(PluginCalibre, {
    global: {
      stubs: { Navigation: { template: '<div />' } },
      mocks: { $router: { back: vi.fn(), push: vi.fn() } },
    },
  });
  await flushPromises();
  return page;
}

describe('PluginCalibre', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    applisService.versionPluginCalibre.mockResolvedValue({ version: '0.1.0' });
  });

  it("propose le ZIP avec l'adresse du navigateur", async () => {
    const page = await monter();

    const bouton = page.find('[data-test="installer"]');
    expect(bouton.text()).toBe('Télécharger le ZIP');
    const lien = new URL(bouton.attributes('href'), 'http://x');
    expect(lien.pathname).toBe('/api/applis/plugin-calibre/zip');
    expect(lien.searchParams.get('adresse')).toBe(window.location.origin);
    expect(page.find('[data-test="version"]').text()).toBe('Version 0.1.0');
    expect(page.find('[data-test="adresse"]').text()).toContain(window.location.origin);
  });

  it('donne les étapes avec les libellés français de Calibre', async () => {
    const etapes = (await monter()).find('[data-test="etapes"]').text();

    expect(etapes).toContain('Préférences › Avancé › Extensions');
    expect(etapes).toContain("« Charger une extension à partir d'un fichier »");
    expect(etapes).toContain("« La barre d'outils principale »");
    expect(etapes).toContain("« La barre d'outils principale quand un périphérique est connecté »");
  });

  it('dit que la version est introuvable, sans lien vers des versions qui n\'existent pas', async () => {
    applisService.versionPluginCalibre.mockRejectedValue(new Error('500'));
    const page = await monter();

    expect(page.find('[data-test="installer"]').exists()).toBe(false);
    const message = page.find('[data-test="version-introuvable"]');
    expect(message.text()).toContain("introuvable pour l'instant");
    expect(message.find('a').exists()).toBe(false);
  });

  it('a sa route et son titre', async () => {
    await router.push('/applis/plugin-calibre');

    expect(router.currentRoute.value.name).toBe('PluginCalibre');
    expect(document.title).toBe('Plugin Calibre - lmelp');
  });
});
