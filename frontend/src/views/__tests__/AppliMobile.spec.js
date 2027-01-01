/**
 * Page de lmelp-mobile dans « Applis et extensions » (Issue #557) : installer
 * l'APK, puis configurer l'écoute.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import AppliMobile from '../AppliMobile.vue';
import router from '@/router';
import { applisService, cleEcouteService } from '@/services/api';

vi.mock('@/services/api', async (original) => ({
  ...(await original()),
  applisService: { versionMobile: vi.fn() },
  cleEcouteService: { lire: vi.fn(), invalider: vi.fn() },
}));

// forme de GET /api/applis/lmelp-mobile
const VERSION = {
  version: '1.4.0',
  publiee_le: '2026-12-03T06:56:48Z',
  apk_url: 'https://github.com/castorfou/lmelp-mobile/releases/download/v1.4.0/lmelp-mobile-v1.4.0.apk',
};
const CLE = { cle: 'cle-de-test', creee_le: '2026-11-28T15:40:12', changements: [] };

async function monter() {
  const page = mount(AppliMobile, {
    global: {
      stubs: { Navigation: { template: '<div />' } },
      mocks: { $router: { back: vi.fn(), push: vi.fn() } },
    },
  });
  await flushPromises();
  return page;
}

describe('AppliMobile', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    applisService.versionMobile.mockResolvedValue(VERSION);
    cleEcouteService.lire.mockResolvedValue(CLE);
  });

  it("propose l'APK de la dernière version, avec sa date", async () => {
    const page = await monter();

    const bouton = page.find('[data-test="installer"]');
    expect(bouton.text()).toBe("Télécharger l'APK");
    expect(bouton.attributes('href')).toBe(VERSION.apk_url);
    expect(page.find('[data-test="version"]').text()).toBe('Version 1.4.0, publiée le 3 décembre 2026');
  });

  it("donne les étapes d'installation, puis la configuration de l'écoute", async () => {
    const page = await monter();

    expect(page.findAll('[data-test="etapes"] li').length).toBeGreaterThan(1);
    expect(page.find('[data-test="invalider"]').exists()).toBe(true);
    expect(page.find('[data-test="voir-cle"]').exists()).toBe(true);
  });

  it('reste utilisable quand la dernière version est introuvable', async () => {
    applisService.versionMobile.mockRejectedValue(new Error('503'));
    const page = await monter();

    expect(page.find('[data-test="installer"]').exists()).toBe(false);
    const message = page.find('[data-test="version-introuvable"]');
    expect(message.text()).toContain("Dernière version introuvable pour l'instant");
    expect(message.find('a').attributes('href')).toBe('https://github.com/castorfou/lmelp-mobile/releases');
    expect(page.find('[data-test="invalider"]').exists()).toBe(true);
  });

  it("n'annonce pas une version introuvable pendant le chargement", async () => {
    applisService.versionMobile.mockReturnValue(new Promise(() => {}));
    const page = await monter();

    expect(page.find('[data-test="version-introuvable"]').exists()).toBe(false);
    expect(page.find('[data-test="installer"]').exists()).toBe(false);
  });

  it("l'ancienne adresse de la configuration mobile mène à cette page", async () => {
    await router.push('/configuration-mobile');

    expect(router.currentRoute.value.path).toBe('/applis/lmelp-mobile');
    expect(document.title).toBe('lmelp-mobile - lmelp');
  });
});
