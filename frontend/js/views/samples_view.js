window.OASamples = {
  props: ["refreshKey"],
  data() { return { rows: [], err: "", loading: false, filter: "" }; },
  computed: {
    filtered() {
      const q = this.filter.trim().toLowerCase();
      if (!q) return this.rows;
      return this.rows.filter((r) => JSON.stringify(r).toLowerCase().includes(q));
    },
    rejected() { return this.rows.filter((r) => r.status === "rejected"); }
  },
  watch: { refreshKey() { this.load(); } },
  async mounted() { await this.load(); },
  methods: {
    async load() {
      this.loading = true;
      try { this.rows = await OAApi.samples(); this.err = ""; }
      catch (e) { this.err = e.message; }
      finally { this.loading = false; }
    },
    // 封样页禁闪绿：退样样一律 bad；封样冻结(sealed)才 ok；草稿 warn
    rowClass(row) {
      if (row.status === "rejected") return "row-bad";
      if (row.status === "sealed") return "row-ok";
      if (row.status === "draft") return "row-warn";
      return "";
    },
    statusLabel(row) {
      if (row.status === "rejected") return "已退样 · 证须废";
      if (row.status === "sealed") return "封样冻结";
      return row.status;
    }
  },
  template: `
  <div class="view-samples">
    <div class="view-head">
      <h2 class="section-title">封样台账</h2>
      <input class="filter-input" v-model="filter" placeholder="筛选关键字…" />
    </div>
    <div class="msg err" v-if="err">{{ err }}</div>
    <div class="msg err" v-if="rejected.length">已退样 {{ rejected.length }} 样：其正式证须作废，漏废即账实漂移。</div>
    <p class="hint" v-if="loading">加载中…</p>
    <div class="table-wrap" v-else>
      <table class="data-table">
        <thead><tr><th>code</th><th>lot_code</th><th>status</th><th>weight_kg</th><th>sealed_at</th></tr></thead>
        <tbody>
          <tr v-for="row in filtered" :key="row.id" :class="rowClass(row)">
            <td>{{ row.code }}</td><td>{{ row.lot_code }}</td><td>{{ statusLabel(row) }}</td><td>{{ row.weight_kg }}</td><td>{{ row.sealed_at }}</td>
          </tr>
        </tbody>
      </table>
      <p class="foot" v-if="!filtered.length">暂无记录。</p>
      <p class="foot">共 {{ filtered.length }} 条 · 接口 /api/samples</p>
    </div>
    <section class="panel help">
      <h3>业务提示</h3>
      <p>未封样则正式品位证与交割吨位零增；封样冻结后方可出证。</p>
      <p>退样矿样一律不得再出正式证，且其已有正式证须同事务作废。</p>
    </section>
  </div>`
};
