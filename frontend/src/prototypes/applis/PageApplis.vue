<template>
  <!-- PROTOTYPE jetable (#553) : /applis?variant=A|B|C&outil=mobile|relai|calibre -->
  <div>
    <Navigation :pageTitle="v === 'A' ? outil.nom : 'Applis et extensions'" />
    <main class="page">
      <section v-if="v === 'A'" class="card bloc">
        <h1>{{ outil.icone }} {{ outil.nom }}</h1>
        <p class="role">{{ outil.role }}</p>
        <p><Etat :etat="etat(outil)" /></p>
        <Guide :key="outil.id" :outil="outil" />
      </section>

      <template v-else-if="v === 'B'">
        <div class="onglets" role="tablist">
          <button v-for="o in outils" :key="o.id" role="tab" :aria-selected="o.id === outil.id" :class="{ actif: o.id === outil.id }" @click="choisir(o.id)">{{ o.icone }} {{ o.nom }}</button>
        </div>
        <section class="card bloc">
          <p class="role">{{ outil.role }}</p>
          <p><Etat :etat="etat(outil)" /></p>
          <Guide :key="outil.id" :outil="outil" />
        </section>
      </template>

      <section v-else class="card bloc">
        <details v-for="o in outils" :key="o.id" class="rang" :open="o.id === $route.query.outil">
          <summary>
            <span class="icone">{{ o.icone }}</span>
            <span class="nom"><strong>{{ o.nom }}</strong><small>{{ o.role }}</small></span>
            <Etat :etat="etat(o)" />
            <span class="v">v{{ o.version }}</span>
          </summary>
          <Guide :outil="o" />
        </details>
      </section>
    </main>
    <Bascule />
  </div>
</template>
<script>
import { h } from 'vue';
import Navigation from '../../components/Navigation.vue';
import Bascule from './Bascule.vue';
import Guide from './Guide.vue';
import { OUTILS, etatRelai } from './outils';
const Etat = (p) => h('span', { class: ['etat', p.etat?.ton] }, p.etat ? `● ${p.etat.texte}` : '…');
Etat.props = ['etat'];
export default {
  components: { Navigation, Bascule, Guide, Etat },
  data: () => ({ outils: OUTILS, relai: null }),
  computed: {
    v() { return ['A', 'B', 'C'].includes(this.$route.query.variant) ? this.$route.query.variant : 'A'; },
    outil() { return OUTILS.find((o) => o.id === this.$route.query.outil) || OUTILS[0]; },
  },
  async mounted() { this.relai = await etatRelai(); },
  methods: {
    etat(o) { return o.id === 'relai' ? this.relai : o.etat; },
    choisir(outil) { this.$router.replace({ path: '/applis', query: { ...this.$route.query, outil } }); },
  },
};
</script>
<style scoped>
.page { max-width: 960px; margin: 2rem auto 5rem; padding: 0 1rem; }
.bloc { padding: 2rem; }
h1 { margin: 0 0 .3rem; font-size: 1.6rem; }
.role { color: #666; margin: 0 0 .5rem; }
.onglets { display: flex; gap: .3rem; flex-wrap: wrap; }
.onglets button { border: 0; background: #e9ecef; padding: .8rem 1.2rem; border-radius: 8px 8px 0 0; font-size: 1rem; cursor: pointer; color: #333; }
.onglets .actif { background: #fff; font-weight: 600; box-shadow: inset 0 3px #667eea; }
.rang { border-bottom: 1px solid #e5e5e5; padding: 1rem 0; } .rang:last-child { border: 0; }
.rang > .guide { padding: 1.2rem 0 0 3.2rem; }
summary { display: flex; align-items: center; gap: 1rem; cursor: pointer; flex-wrap: wrap; }
.icone { font-size: 1.8rem; width: 2.2rem; } .nom { flex: 1 1 260px; } small { display: block; color: #666; }
.v { color: #666; font-size: .9rem; }
:deep(.etat), .etat { font-size: .9rem; color: #666; } .etat.ok { color: #198754; } .etat.alerte { color: #b45309; }
@media (max-width: 600px) { .rang > .guide { padding-left: 0; } .bloc { padding: 1.2rem; } }
</style>
