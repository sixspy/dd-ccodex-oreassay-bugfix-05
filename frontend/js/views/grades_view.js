window.OAGrades = {
  props: ["refreshKey"],
  data() { return { rows: [], recon: null, err: "", loading: false, filter: "" }; },
  computed: {
    filtered() {
      const q = this.filter.trim().toLowerCase();
      if (!q) return this.rows;
      return this.rows.filter((r) => JSON.stringify(r).toLowerCase().includes(q));
    },
    leaks() { return this.rows.filter((r) => r.sample_status === "rejected" && r.cert_kind === "official" && r.status === "active"); }
  },
  watch: { refreshKey() { this.load(); } },
  async mounted() { await this.load(); },
  methods: {
    async load() {
      this.loading = true;
      try {
        this.rows = await OAApi.grades();
        this.recon = await OAApi.gradeReconcile();
        this.err = "";
      } catch (e) { this.err = e.message; }
      finally { this.loading = false; }
    },
    // 品位证页禁假绿：退样矿样名下 active 正式证一律 bad；证已废 bad；仅 sealed 样有效正式证 ok
    rowClass(row) {
      if (row.cert_kind === "voided" || row.status === "voided") return "row-bad";
      if (row.sample_status === "rejected" && row.cert_kind === "official" && row.status === "active") return "row-bad";
      if (row.cert_kind === "official" && row.status === "active" && row.sample_status === "sealed") return "row-ok";
      if (row.cert_kind === "shadow") return "row-warn";
      return "";
    },
    kindLabel(row) {
      if (row.cert_kind === "voided" || row.status === "voided") return "voided";
      return row.cert_kind;
    }
  },
  template: `
  <div class="view-grades">
    <div class="view-head">
      <h2 class="section-title">品位证台账</h2>
      <input class="filter-input" v-model="filter" placeholder="筛选关键字…" />
    </div>
    <div class="msg err" v-if="err">{{ err }}</div>
    <div class="msg err" v-if="leaks.length">
      漏证废埋雷：{{ leaks.length }} 张正式证仍挂在已退样矿样上，禁按有效交割。
    </div>
    <section class="panel" v-if="recon">
      <h3>账实对账联查</h3>
      <div class="grid-cards">
        <div class="stat"><div class="k">漏废证</div><div class="v">{{ recon.stale_official_certs }}</div></div>
        <div class="stat"><div class="k">退样缺证废</div><div class="v">{{ recon.reject_void_gaps }}</div></div>
        <div class="stat"><div class="k">双证并存</div><div class="v">{{ recon.double_official_certs }}</div></div>
        <div class="stat"><div class="k">交割挂作废证</div><div class="v">{{ recon.settle_on_voided }}</div></div>
      </div>
      <p class="foot">对账{{ recon.void_chain_ok ? "通过" : "存在差异" }} · 接口 /api/grades/reconcile</p>
    </section>
    <p class="hint" v-if="loading">加载中…</p>
    <div class="table-wrap" v-else>
      <table class="data-table">
        <thead><tr><th>code</th><th>sample_code</th><th>cert_kind</th><th>cu_grade</th><th>status</th></tr></thead>
        <tbody>
          <tr v-for="row in filtered" :key="row.id" :class="rowClass(row)">
            <td>{{ row.code }}</td><td>{{ row.sample_code }}</td><td>{{ kindLabel(row) }}</td><td>{{ row.cu_grade }}</td><td>{{ row.status }}</td>
          </tr>
        </tbody>
      </table>
      <p class="foot" v-if="!filtered.length">暂无记录。</p>
      <p class="foot">共 {{ filtered.length }} 条 · 接口 /api/grades</p>
    </div>
    <section class="panel help">
      <h3>业务提示</h3>
      <p>退样必作废正式证；作废失败整笔回滚，复检正式态零增。</p>
      <p>退样落影子复检草案，正式证零改，待作废补齐后原子升正。禁双证并存。</p>
    </section>
  </div>`
};
