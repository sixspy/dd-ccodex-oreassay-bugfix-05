window.OAHistory = {
  props: ["refreshKey"],
  data() { return { timeline: null, chain: null, err: "", tab: "changes", focus: "" }; },
  computed: {
    changes() { return (this.timeline && this.timeline.changes) || []; },
    audits() { return (this.timeline && this.timeline.audits) || []; },
    voidEvents() {
      // 沿革页专列证废链：grade.void / reject.open 同窗核对
      return this.audits.filter((a) => a.action === "grade.void" || a.action === "reject.open");
    },
    chainEvents() { return (this.chain && this.chain.events) || []; },
    filteredChanges() { return this.filterRows(this.changes); },
    filteredAudits() { return this.filterRows(this.audits); }
  },
  watch: { refreshKey() { this.load(); } },
  async mounted() { await this.load(); },
  methods: {
    async load() {
      try {
        this.timeline = await OAApi.timeline();
        this.chain = await OAApi.voidChain();
        this.err = "";
      } catch (e) { this.err = e.message; }
    },
    filterRows(rows) {
      if (!this.focus) return rows;
      return rows.filter((r) => JSON.stringify(r).toLowerCase().includes(this.focus.toLowerCase()));
    },
    fmtTs(ts) { if (!ts) return "—"; return new Date(ts * 1000).toLocaleString("zh-CN"); },
    chainRowClass(e) { return e.leaked || !e.paired ? "row-bad" : "row-ok"; },
    pairLabel(e) {
      if (e.leaked) return "漏证废";
      if (!e.paired) return "异窗";
      return e.voided_cert_id ? `同窗成对 #${e.voided_cert_id}` : "无证可废";
    },
    lagText(e) { return e.lag_sec === null ? "—" : `${Math.round(e.lag_sec)}s`; },
    rowClass(row) {
      if (row.action === "grade.void" || row.action === "reject.open") return "row-warn";
      return "";
    }
  },
  template: `
  <div class="view-history">
    <h2 class="section-title">变更与审计时间线</h2>
    <div class="msg err" v-if="err">{{ err }}</div>
    <div class="msg err" v-if="chain && chain.gaps">
      漏证废埋雷：{{ chain.gaps }} 笔退样与 grade.void 未同窗成对，证废修链未闭合。
    </div>
    <div class="view-head">
      <div class="tabs" v-if="timeline">
        <button type="button" :class="{'active': tab==='changes'}" @click="tab='changes'">字段变更</button>
        <button type="button" :class="{'active': tab==='audits'}" @click="tab='audits'">审计动作</button>
        <button type="button" :class="{'active': tab==='void'}" @click="tab='void'">证废修链</button>
      </div>
      <input class="filter-input" v-model="focus" placeholder="筛证号 / 退样号…" />
    </div>
    <table class="data-table" v-show="timeline && tab==='changes'">
      <thead><tr><th>实体</th><th>字段</th><th>旧值</th><th>新值</th><th>操作者</th><th>时间</th></tr></thead>
      <tbody>
        <tr v-for="row in filteredChanges" :key="'c'+row.id">
          <td>{{ row.entity_type }}/{{ row.entity_id }}</td>
          <td>{{ row.field_name }}</td>
          <td>{{ row.old_value }}</td>
          <td>{{ row.new_value }}</td>
          <td>{{ row.actor }}</td>
          <td>{{ fmtTs(row.created_at) }}</td>
        </tr>
      </tbody>
    </table>
    <table class="data-table" v-show="timeline && tab==='audits'">
      <thead><tr><th>操作者</th><th>动作</th><th>目标</th><th>说明</th><th>时间</th></tr></thead>
      <tbody>
        <tr v-for="row in filteredAudits" :key="'a'+row.id" :class="rowClass(row)">
          <td>{{ row.actor }}</td>
          <td>{{ row.action }}</td>
          <td>{{ row.target }}</td>
          <td>{{ row.detail }}</td>
          <td>{{ fmtTs(row.created_at) }}</td>
        </tr>
      </tbody>
    </table>
    <table class="data-table" v-show="timeline && tab==='void'">
      <thead><tr><th>退样号</th><th>矿样</th><th>证废</th><th>同窗</th><th>残active</th><th>时间差</th></tr></thead>
      <tbody>
        <tr v-for="e in chainEvents" :key="e.reject_code" :class="chainRowClass(e)">
          <td>{{ e.reject_code }}</td>
          <td>{{ e.sample_code }} · {{ e.sample_status }}</td>
          <td>{{ e.voided_cert_id ? '#' + e.voided_cert_id : '—' }}</td>
          <td>{{ pairLabel(e) }}</td>
          <td>{{ e.active_official_left }}</td>
          <td>{{ lagText(e) }}</td>
        </tr>
      </tbody>
      <caption class="foot" v-if="!chainEvents.length">暂无证废链事件。</caption>
    </table>
    <section class="panel help" v-if="timeline">
      <h3>账实对账口径</h3>
      <p>退样 open 与 grade.void 须同窗成对出现；只见 reject.open 不见 grade.void 即漏证废。</p>
      <p>交割回滚须联查证废留痕，禁粘求值句、禁旁路齐绿。</p>
    </section>
  </div>`
};
