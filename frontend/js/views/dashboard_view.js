window.OADashboard = {
  props: ["refreshKey"],
  data() { return { d: null, err: "" }; },
  watch: { refreshKey() { this.load(); } },
  async mounted() { await this.load(); },
  methods: {
    async load() {
      try { this.d = await OAApi.dashboard(); this.err = ""; }
      catch (e) { this.err = e.message; }
    },
    reconClass(key, val) {
      if (!val) return "row-ok";
      return "row-bad";
    }
  },
  template: `
  <div class="view-dashboard">
    <h2 class="section-title">化验交割总览</h2>
    <div class="msg err" v-if="err">{{ err }}</div>
    <div class="msg err" v-if="d && d.void_reconcile && !d.void_reconcile.void_chain_ok">
      漏证废埋雷：账实对账未通过（漏废证 {{ d.void_reconcile.stale_official_certs }} ·
      退样缺证废 {{ d.void_reconcile.reject_void_gaps }} ·
      双证并存 {{ d.void_reconcile.double_official_certs }} ·
      交割挂作废证 {{ d.void_reconcile.settle_on_voided }}）。
    </div>
    <div class="grid-cards" v-if="d">
      <div class="stat" v-for="(v,k) in statMap" :key="k"><div class="k">{{ k }}</div><div class="v">{{ v }}</div></div>
    </div>
    <div class="panel" v-if="d && d.void_reconcile">
      <h3>证废修链对账（账实联查）</h3>
      <div class="grid-cards">
        <div class="stat"><div class="k">漏废证</div><div class="v">{{ d.void_reconcile.stale_official_certs }}</div></div>
        <div class="stat"><div class="k">退样缺证废</div><div class="v">{{ d.void_reconcile.reject_void_gaps }}</div></div>
        <div class="stat"><div class="k">双证并存</div><div class="v">{{ d.void_reconcile.double_official_certs }}</div></div>
        <div class="stat"><div class="k">交割挂作废证</div><div class="v">{{ d.void_reconcile.settle_on_voided }}</div></div>
      </div>
      <p class="foot">对账{{ d.void_reconcile.void_chain_ok ? "通过 · 证废修链闭合" : "存在差异 · 禁按有效交割" }}</p>
    </div>
    <div class="panel" v-if="d">
      <h3>业务骨架</h3>
      <p>{{ d.skeleton }}</p>
      <h3>H3 备择写路径</h3>
      <ul><li v-for="(h,i) in d.h3_candidates" :key="i">{{ h }}</li></ul>
      <h3>矿批状态分布</h3>
      <div class="grid-cards">
        <div class="stat" v-for="(v,k) in d.lots_by_status" :key="k">
          <div class="k">{{ k }}</div><div class="v">{{ v }}</div>
        </div>
      </div>
    </div>
  </div>`,
  computed: {
    statMap() {
      if (!this.d) return {};
      const d = this.d;
      return {
        "矿山": d.mines,
        "矿批": d.ore_lots,
        "已封样": d.samples_sealed,
        "待封样": d.samples_draft,
        "有效正式证": d.official_grade_certs,
        "扣湿锁定": d.moisture_locked,
        "交割回写": d.settle_posted,
        "发运放行": d.ship_released,
        "在检批次": d.assay_running,
        "开放退样": d.open_rejects,
        "化验台": d.lab_benches,
      };
    },
  },
};
