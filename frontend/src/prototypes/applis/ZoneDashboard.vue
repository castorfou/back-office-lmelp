<template>
  <!-- PROTOTYPE jetable (#553) : zone du tableau de bord, selon ?variant= -->
  <section id="applis" class="functions-section">
    <h2>{{ noms[v] }}</h2>
    <div class="functions-grid" :class="{ 'functions-grid--single': v !== 'A' }">
      <template v-if="v === 'A'">
        <div v-for="o in outils" :key="o.id" class="function-card clickable" @click="ouvrir(o.id)">
          <div class="function-icon">{{ o.icone }}</div>
          <h3>{{ o.nom }}</h3>
          <p>{{ o.role }}</p>
          <div class="function-arrow">→</div>
        </div>
      </template>
      <div v-else class="function-card clickable" @click="ouvrir()">
        <div class="function-icon">🧩</div>
        <h3>Applis et extensions</h3>
        <p>Installer et régler lmelp-mobile, le relai Firefox et le plugin Calibre</p>
        <div class="function-arrow">→</div>
      </div>
    </div>
    <Bascule />
  </section>
</template>
<script>
import Bascule from './Bascule.vue';
import { NOMS_ZONE, OUTILS } from './outils';
export default {
  components: { Bascule },
  data: () => ({ outils: OUTILS, noms: NOMS_ZONE }),
  computed: { v() { return ['A', 'B', 'C'].includes(this.$route.query.variant) ? this.$route.query.variant : 'A'; } },
  methods: { ouvrir(outil) { this.$router.push({ path: '/applis', query: { variant: this.v, ...(outil ? { outil } : {}) } }); } },
};
</script>
<style scoped>
.functions-section h2 {
  font-size: 1.5rem;
  color: #333;
  text-align: center;
}
.functions-section + .functions-section {
  border-top: 2px solid #e8eaf0;
  padding-top: 1rem;
}
.functions-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 320px));
  gap: 1.5rem;
}
.functions-grid--single {
  grid-template-columns: minmax(280px, 320px);
  justify-content: start;
}
.function-card {
  background: white;
  padding: 2rem;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  text-align: center;
  position: relative;
  transition: all 0.3s ease;
}
.function-card.clickable {
  cursor: pointer;
  border: 2px solid transparent;
}
.function-card.clickable:hover {
  transform: translateY(-4px);
  box-shadow: 0 4px 16px rgba(0,0,0,0.15);
  border-color: #667eea;
}
.function-card.coming-soon {
  opacity: 0.7;
  background: #f8f9fa;
}
.function-icon {
  font-size: 3rem;
  margin-bottom: 1rem;
}
.function-icon-img {
  width: 3rem;
  height: auto;
  display: inline-block;
}
.function-card h3 {
  font-size: 1.2rem;
  margin-bottom: 1rem;
  color: #333;
}
.function-card p {
  font-size: 0.9rem;
  color: #666;
  line-height: 1.5;
  margin-bottom: 1rem;
}
.function-arrow {
  font-size: 1.5rem;
  color: #667eea;
  font-weight: bold;
}
</style>
