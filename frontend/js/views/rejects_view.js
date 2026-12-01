window.OARejects = {
  props: ["refreshKey"],
  data() { return { rows: [], err: "", loading: false, filter: "" }; },
  computed: {
    filtered() {
      const q = this.filter.trim().toLowerCase();
      if (!q) return this.rows;
      return this.rows.filter((r) => JSON.stringify(r).toLowerCase().includes(q));
    },
    leak() { return this.rows.filter((r) => r.active_official_left > 0); }
  },
  watch: { refreshKey() { this.load(); } },
  async mounted() { await this.load(); },
  methods: {
    async load() {
      this.loading = true;
      try { this.rows = await OAApi.rejects(); this.err = ""; }
      catch (e) { this.err = e.message; }
      finally { this.loading = false; }
    },
    // 退样页禁闪绿：绿色只给已作废并落账的退样；open 一律 warn；漏废证残留一律 bad
    rowClass(row) {
      if (row.active_official_left > 0) return "row-bad";
      if (row.status === "open") return "row-warn";
      if (row.status === "voided" || row.status === "closed") return "row-ok";
      if (row.status === "rejected") return "row-bad";
      return "";
    },
    certCell(row) {
      if (row.active_official_left > 0) return "证未废 · 账实漂移";
      return row.voided_cert_id ? `已废 #${row.voided_cert_id}` : "无正式证";
    }
  },
  template: `
  <div class="view-rejects">
    <div class="view-head">
      <h2 class="section-title">退样复检台账</h2>
      <input class="filter-input" v-model="filter" placeholder="筛选关键字…" />
    </div>
    <div class="msg err" v-if="err">{{ err }}</div>
    <div class="msg err" v-if="leak.length">
      漏证废埋雷：{{ leak.length }} 笔退样仍残留有效正式证，账实漂移，禁止按有效交割。
    </div>
    <p class="hint" v-if="loading">加载中…</p>
    <div class="table-wrap" v-else>
      <table class="data-table">
        <thead><tr><th>code</th><th>sample_code</th><th>reason</th><th>证废状态</th><th>status</th></tr></thead>
        <tbody>
          <tr v-for="row in filtered" :key="row.id" :class="rowClass(row)">
            <td>{{ row.code }}</td><td>{{ row.sample_code }}</td><td>{{ row.reason }}</td>
            <td>{{ certCell(row) }}</td><td>{{ row.status }}</td>
          </tr>
        </tbody>
      </table>
      <p class="foot" v-if="!filtered.length">暂无记录。</p>
      <p class="foot">共 {{ filtered.length }} 条 · 接口 /api/rejects</p>
    </div>
    <section class="panel help">
      <h3>业务提示</h3>
      <p>退样必同事务作废该矿样正式证；作废失败则整笔拒写回滚，复检正式态零增。</p>
      <p>退样落影子复检草案，正式证零改；待作废补齐后原子升正。禁止双证并存。</p>
    </section>
  </div>`
};
