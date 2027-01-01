<template>
  <!-- PROTOTYPE jetable (#553) : barre pour changer de variante -->
  <div class="bascule">
    <button aria-label="Variante précédente" @click="aller(-1)">←</button>
    <span>PROTOTYPE {{ v }} · {{ noms[v] }}</span>
    <button aria-label="Variante suivante" @click="aller(1)">→</button>
  </div>
</template>
<script>
const CLES = ['A', 'B', 'C'];
export default {
  data: () => ({ noms: { A: 'Une carte et une page par outil', B: 'Une seule carte, une page à onglets', C: 'Une seule carte, un tableau d\'état' } }),
  computed: { v() { return CLES.includes(this.$route.query.variant) ? this.$route.query.variant : 'A'; } },
  methods: {
    aller(pas) {
      const variant = CLES[(CLES.indexOf(this.v) + pas + 3) % 3];
      this.$router.replace({ path: this.$route.path, query: { ...this.$route.query, variant } });
    },
  },
};
</script>
<style scoped>
.bascule { position: fixed; bottom: 1rem; left: 50%; transform: translateX(-50%); z-index: 999; background: #111; color: #fff; border-radius: 99px; padding: .4rem .6rem; display: flex; gap: .8rem; align-items: center; font-size: .9rem; white-space: nowrap; }
button { background: #444; color: #fff; border: 0; border-radius: 99px; width: 2rem; height: 2rem; cursor: pointer; }
</style>
