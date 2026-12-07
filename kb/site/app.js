const K = window.KB;
const GMAP = {"00":"g-b","01":"g-b","02":"g-g","03":"g-g","04":"g-g","05":"g-i","06":"g-i","07":"g-t","08":"g-t","09":"g-t","10":"g-a","90":"g-n","91":"g-n","92":"g-n"};
const HDC = {
  "g-b":"var(--node-1-solid)",
  "g-g":"var(--node-2-solid)",
  "g-i":"var(--node-3-solid)",
  "g-t":"var(--node-4-solid)",
  "g-a":"var(--node-5-solid)",
  "g-n":"var(--node-6-solid)"
};
const STATUS_LABELS = {
  local_ready:'本地可用',live:'已上线',planned:'规划中',
  action_approval_packet_ready:'审批包就绪',approval_recorded:'已批准',
  auth_user_present:'已授权',blocked_auth_packet_ready:'授权包待批',
  external_input_tracker_ready:'外部输入就绪',fixture_routing_smoke_passed:'路由冒烟通过',
  local_pass_auth_required:'本地通过，待授权',loop_control_dashboard_ready:'总控看板就绪',
  owner_review_briefing_ready:'复核材料就绪',post_check_recorded:'写后复查已记',
  read_only_verified:'只读已验证',readonly_patrol_packet_ready:'巡检包就绪',
  resource_roadmap_ready:'资源路线就绪',response_intake_template_ready:'回复模板就绪',
  route_handoff_templates_ready:'交接模板就绪',sanitized_data_packet_ready:'脱敏数据包就绪',
  source_schema_only:'仅结构定义',stakeholder_request_pack_ready:'需求包就绪',
  test_store_only:'仅测试店',
  local_browser_saved:'本浏览器已保存',local_config_ready:'本地配置就绪',local_evidence_ready:'本地证据就绪',
  read_ready:'只读可复核',executed_test_store:'测试店记录',requires_user_input:'待用户输入',
  manual_review_required:'需人审',auth_required:'待现场授权',approval_required:'待人审批准',
  preview_ready:'预览就绪',blocked_auth:'待测试店授权',blocked_manual_auth:'需现场授权',
  blocked_auth_preflight_ready:'前置已就绪',needs_external_verification:'待外部核验',
  local_material_needs_external_verification:'本地资料，待核验',content_debt:'内容债',
  partial:'部分覆盖',ready:'已覆盖'
};

const EMOJI_RE = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}\u{200D}]/gu;
function stripEmoji(s) {
  return String(s == null ? '' : s).replace(EMOJI_RE, '');
}
function esc(s) {
  return stripEmoji(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
function statusPill(s) {
  s = stripEmoji(s || '').trim();
  if (!s) return '<span class="status-note">—</span>';
  if (STATUS_LABELS[s]) return `<span class="status-pill ${esc(s)}">${esc(STATUS_LABELS[s])}</span>`;
  if (/^[a-z][a-z0-9_]*$/.test(s)) return `<span class="status-pill" title="${esc(s)}">待确认</span>`;
  return `<span class="status-note">${esc(s)}</span>`;
}
function listItems(items) {
  return (items || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>—</li>';
}
function navigateTo(view, after) {
  if (window.goView) {
    window.goView(view, after);
  } else {
    location.hash = '#/' + view;
    if (typeof after === 'function') setTimeout(after, 30);
  }
}

const readinessByNum = Object.fromEntries((K.nodeReadiness || []).map(x => [x.num, x]));

// ---- 01. 总览 (#/command) ----
document.getElementById('commandSub').textContent = stripEmoji(K.commandCenter.subtitle);
document.getElementById('stats').innerHTML = (K.commandCenter.kpis || []).map(k =>
  `<div class="stat"><b>${esc(k.value)}</b><span>${esc(k.label)}</span></div>`
).join('');

// 核心门禁只展示 4 条关键状态，其余 15 条在 #/readiness 查看
const coreSnapLabels = new Set(['本地知识库', 'RAG / KG / Site', 'DeepSeek 问答', 'T7 测试店写入']);
const coreSnaps = (K.commandCenter.snapshots || []).filter(s => coreSnapLabels.has(s.label)).slice(0, 4);
document.getElementById('snapshotGrid').innerHTML = coreSnaps.map(s =>
  `<div class="snap-row"><div class="snap-main"><b>${esc(s.label)}</b><span>${esc(s.detail)}</span></div>${statusPill(s.status)}</div>`
).join('');
document.getElementById('guardrails').innerHTML = (K.commandCenter.guardrails || []).map(x => `<span>${esc(x)}</span>`).join('');

const liveAgentCnt = (K.agentWorkflows || []).filter(a => a.status === 'live').length;
document.getElementById('opsboard').innerHTML = [
  [K.repoPlaybooks.length, '官方工程路线'],
  [K.growthPlaybooks.length, '全域增长打法'],
  [liveAgentCnt + ' / ' + K.agentWorkflows.length, '已上线 / 总 Agent'],
  [K.riskGates.length, '强制人审风控闸']
].map(k => `<div class="ops-kpi"><b>${esc(k[0])}</b><span>${esc(k[1])}</span></div>`).join('');

document.getElementById('lanes').innerHTML = [
  ['工程选型与仓库', 'Theme / Hydrogen / App / UI Extension / MCP 的适用场景和最小验收。', '#/repos'],
  ['全域增长打法', 'SEO、广告、社区、红人、联盟和大促的渠道角色与归因指标。', '#/growth'],
  ['MAS 智能体名册', 'Listing 受控写 Agent 与 4 个 T0 只读巡检 Agent 的分工边界。', '#/agents'],
  ['风控与人审闸', '店铺写入、Admin API、Checkout、社区和素材授权的强制人审链。', '#/risk'],
  ['信息源与覆盖矩阵', '10 大信息源 × 14 流程节点的覆盖状态与关键结论台账。', '#/evidence'],
  ['可执行 Skill 工具包', '7 个内置领域 Skill，连接检索、建站、Listing、CRO、履约与 UCP。', '#/toolkit']
].map(x => `<a class="lane" href="${x[2]}"><b>${esc(x[0])}</b><p>${esc(x[1])}</p></a>`).join('');

// ---- 04. 流程与架构 (#/flow) ----
window.switchFlowTab = function(paneId, btn) {
  document.querySelectorAll('#flowTabs .seg-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  ['nodes', 'panorama-all', 'arch', 'steps'].forEach(id => {
    const el = document.getElementById('flowPane-' + id);
    if (el) el.hidden = (id !== paneId);
  });
};

document.getElementById('steps').innerHTML = K.steps.map(s =>
  `<div class="step"><div class="n">${esc(s[0])}</div><h3>${esc(s[1])}</h3><p>${esc(s[2])}</p></div>`
).join('');

let activeNodeIdx = 0;
function renderNodesGrid() {
  document.getElementById('nodes').innerHTML = K.nodes.map((n, i) => {
    const r = readinessByNum[n.num] || {};
    const act = i === activeNodeIdx ? ' is-active' : '';
    return `<div class="node ${GMAP[n.num] || 'g-n'}${act}" tabindex="0" role="button" aria-pressed="${i === activeNodeIdx}" onclick="showNode(${i})" onkeydown="if(event.key==='Enter'||event.key===' ')showNode(${i})"><div class="num">${esc(n.num)}</div><div class="nm">${esc(n.name)}</div><span class="mini-status">${esc(STATUS_LABELS[r.status] || r.status || '—')}</span></div>`;
  }).join('');
}

window.showNode = function(i, scroll) {
  activeNodeIdx = i;
  renderNodesGrid();
  const n = K.nodes[i];
  if (!n) return;
  const g = GMAP[n.num] || 'g-n';
  const ts = K.toolsel[n.num];
  const r = readinessByNum[n.num] || {};
  let h = `<div class="hd" style="background:${HDC[g]}"><div class="num">${esc(n.num)}</div><div><div style="font-size:var(--fs-lg);font-weight:600">${esc(n.name)}</div><div style="font-size:var(--fs-xs);opacity:.9">${esc(n.summary)}</div></div></div><div class="bd">`;
  h += `<h3>节点核心目标</h3><p style="font-size:var(--fs-sm);color:var(--text);max-width:44em">${esc(n.goal) || '—'}</p>`;
  if (r.status) {
    h += `<h3>就绪状态</h3><p>${statusPill(r.status)} <span style="font-size:var(--fs-xs);color:var(--text-subtle);margin-left:6px">${esc(r.reason)}</span></p>`;
  }
  if (n.subtopics && n.subtopics.length) {
    h += `<h3>核心子主题</h3><div class="chips">${n.subtopics.map(s => `<span class="chip">${esc(s)}</span>`).join('')}</div>`;
  }
  if (ts) {
    h += `<h3>AI 工具选型矩阵</h3><div class="tsel">
      <div class="c"><div class="k">原生 / 自建首选</div><div class="v">${esc(ts.native)}</div></div>
      <div class="c"><div class="k">专用外部工具</div><div class="v">${esc(ts.external)}</div></div>
      <div class="c"><div class="k">Accio Work 角色</div><div class="v">${esc(ts.accio)}</div></div>
      <div class="c"><div class="k">落地建议</div><div class="v">${esc(ts.tip)}</div></div></div>`;
  }
  if (n.sources && n.sources.length) {
    h += `<h3>支撑信息源</h3><div class="srcpills">${n.sources.map(s => `<span>${esc(s)}</span>`).join('')}</div>`;
  }
  if (n.docs && n.docs.length) {
    h += `<h3>本节点专题文档 (${n.docs.length} 篇，点击阅读)</h3><div class="chips">` +
      n.docs.map((dd, j) => `<button type="button" class="chip doc-link" onclick="openDoc(${i},${j})">${esc(dd.title)}</button>`).join('') +
      `</div>`;
  }
  h += `<div style="margin-top:var(--s4)"><button type="button" class="btn ghost small" onclick="openMD(${i})">阅读本节点完整 README →</button></div></div>`;
  const d = document.getElementById('detail');
  d.innerHTML = h;
  d.style.display = 'block';
  if (scroll) d.scrollIntoView({behavior:'smooth', block:'nearest'});
};
renderNodesGrid();
showNode(0, false);

window.jumpToNode = function(numStr) {
  const cleanNum = String(numStr || '').slice(0, 2);
  const idx = K.nodes.findIndex(n => n.num === cleanNum);
  navigateTo('flow', () => {
    switchFlowTab('nodes', document.querySelector('#flowTabs .seg-btn'));
    if (idx >= 0) showNode(idx, true);
  });
};

// ---- 02. 经营路径 (#/journeys) ----
const journeyStages = ['全部', 'P0', 'P1', 'P2'];
let activeJourneyStage = '全部';
let activeJourneyId = (K.journeys && K.journeys[0] && K.journeys[0].id) || '';
document.getElementById('journeyFilters').innerHTML = journeyStages.map(s =>
  `<button type="button" class="filter-chip ${s === '全部' ? 'active' : ''}" onclick="setJourneyStage('${s}',this)">${s}</button>`
).join('');

window.setJourneyStage = function(stage, el) {
  activeJourneyStage = stage;
  document.querySelectorAll('#journeyFilters .filter-chip').forEach(b => b.classList.remove('active'));
  el.classList.add('active');
  const rows = (K.journeys || []).filter(j => activeJourneyStage === '全部' || j.stage === activeJourneyStage);
  if (rows.length && !rows.some(r => r.id === activeJourneyId)) {
    activeJourneyId = rows[0].id;
  }
  renderJourneys();
};

function renderJourneys() {
  const rows = (K.journeys || []).filter(j => activeJourneyStage === '全部' || j.stage === activeJourneyStage);
  document.getElementById('journeyGrid').innerHTML = rows.map(j => {
    const act = j.id === activeJourneyId ? ' is-active' : '';
    return `<div class="journey-card${act}" tabindex="0" role="button" aria-selected="${j.id === activeJourneyId}" onclick="showJourney('${j.id}')" onkeydown="if(event.key==='Enter'||event.key===' ')showJourney('${j.id}')">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">${statusPill(j.readiness)}<span style="font-size:var(--fs-xs);color:var(--text-subtle);font-weight:600">${esc(j.stage)} · 复杂度${esc(j.complexity)}</span></div>
      <h3>${esc(j.title)}</h3>
      <p>适用角色：${esc(j.audience)}</p>
      <div class="node-tags">${(j.nodes || []).map(n => `<span>节点 ${esc(n)}</span>`).join('')}</div>
    </div>`;
  }).join('');
  renderJourneyDetail(activeJourneyId);
}

window.showJourney = function(id) {
  activeJourneyId = id;
  renderJourneys();
};

function renderJourneyDetail(id) {
  const j = (K.journeys || []).find(x => x.id === id);
  const el = document.getElementById('journeyDetail');
  if (!j || !el) return;
  el.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
      <div><h3>${esc(j.title)}</h3><p style="font-size:var(--fs-xs);color:var(--text-subtle);margin-top:4px">${statusPill(j.readiness)} · 适用：${esc(j.audience)} · 阶段：${esc(j.stage)}</p></div>
      <button type="button" class="btn small" onclick="askQuery('${esc(j.ask)}','chat')">向问答助手咨询此路径 →</button>
    </div>
    <div class="detail-grid">
      <div class="detail-box"><b>输入准备资料</b><ul>${listItems(j.inputs)}</ul></div>
      <div class="detail-box"><b>预期交付产出</b><ul>${listItems(j.outputs)}</ul></div>
      <div class="detail-box"><b>推荐执行 SOP</b><ul>${listItems(j.sops)}</ul></div>
      <div class="detail-box"><b>强制风险闸口</b><ul>${listItems(j.riskGates)}</ul></div>
    </div>`;
}
renderJourneys();

// ---- 03. 技术选型 (#/tech) ----
let activeTechFilter = 'all';
let activeTechId = (K.technicalRoutes && K.technicalRoutes[0] && K.technicalRoutes[0].id) || 'theme';
function renderTechFilters() {
  const items = [{id:'all', label:'全部路线 (' + (K.technicalRoutes || []).length + ')'}].concat(
    (K.technicalRoutes || []).map(r => ({id:r.id, label:r.label}))
  );
  document.getElementById('techFilters').innerHTML = items.map(x =>
    `<button type="button" class="filter-chip ${activeTechFilter === x.id ? 'active' : ''}" onclick="setTechFilter('${esc(x.id)}')">${esc(x.label)}</button>`
  ).join('');
}
window.setTechFilter = function(id) {
  activeTechFilter = id;
  if (id !== 'all') activeTechId = id;
  renderTechFilters();
  renderTech();
};
function renderTech() {
  const rows = (K.technicalRoutes || []).filter(r => activeTechFilter === 'all' || r.id === activeTechFilter);
  if (rows.length && !rows.some(r => r.id === activeTechId)) activeTechId = rows[0].id;
  document.getElementById('techGrid').innerHTML = rows.map(r => {
    const act = r.id === activeTechId ? ' is-active' : '';
    return `<div class="tech-card${act}" tabindex="0" role="button" aria-selected="${r.id === activeTechId}" onclick="showTech('${r.id}')" onkeydown="if(event.key==='Enter'||event.key===' ')showTech('${r.id}')">
      ${statusPill(r.readiness)}
      <h3>${esc(r.label)}</h3>
      <p>${esc(r.bestFor)}</p>
      <div class="node-tags">${(r.nodes || []).map(n => `<span>节点 ${esc(n)}</span>`).join('')}</div>
    </div>`;
  }).join('');
  const cur = (K.technicalRoutes || []).find(x => x.id === activeTechId);
  if (cur) {
    document.getElementById('techDetail').innerHTML = `<h3>${esc(cur.label)}</h3>
      <p style="font-size:var(--fs-sm);color:var(--text-subtle);margin-top:6px">${esc(cur.decisionHint)}</p>
      <div class="detail-grid">
        <div class="detail-box"><b>官方参考仓库 / 能力</b><ul>${listItems(cur.repoRefs)}</ul></div>
        <div class="detail-box"><b>核心工程交付物</b><ul>${listItems(cur.outputs)}</ul></div>
        <div class="detail-box"><b>强制风控与验收门禁</b><ul>${listItems(cur.riskGates)}</ul></div>
        <div class="detail-box"><b>关联业务节点</b><ul>${listItems(cur.nodes)}</ul></div>
      </div>`;
  }
}
window.showTech = function(id) {
  activeTechId = id;
  renderTech();
};
renderTechFilters();
renderTech();

// ---- 05. 能力地图 (#/caps) ----
document.getElementById('capgrid').innerHTML = `<thead><tr><th style="width:260px">Shopify 原生 AI / 协议能力</th><th>支撑的业务流程节点（点击节点可跳转查阅）</th></tr></thead><tbody>` +
  Object.entries(K.caps || {}).map(([c, st]) => {
    const links = (st || []).map(x => {
      const m = x.match(/^(\d{2})/);
      const num = m ? m[1] : '00';
      return `<button type="button" class="chip doc-link" onclick="jumpToNode('${num}')">${esc(x)}</button>`;
    }).join(' ') || '—';
    return `<tr><td><b>${esc(c)}</b></td><td><div class="chips">${links}</div></td></tr>`;
  }).join('') + `</tbody>`;

// ---- 跨视图检索与提问路由 ----
function coverClass(v) {
  v = stripEmoji(v || '');
  if (/已覆盖|已注入|ok/i.test(v)) return 'cover-ok';
  if (/部分|partial/i.test(v)) return 'cover-mid';
  return 'cover-none';
}
function shortList(a, n) {
  return (a || []).slice(0, n).map(x => esc(x)).join('、') || '—';
}
window.doSearchWith = function(q) {
  navigateTo('kb', () => {
    const inp = document.getElementById('q');
    if (inp) {
      inp.value = q;
      doSearch();
    }
  });
};
window.askQuery = function(q, target) {
  if (target === 'chat') {
    navigateTo('chat', () => {
      const inp = document.getElementById('cq');
      if (inp) {
        inp.value = q;
        inp.focus();
      }
    });
    return;
  }
  window.doSearchWith(q);
};

// ---- 08. 工程仓库 (#/repos) ----
document.getElementById('repoGrid').innerHTML = K.repoPlaybooks.map(p =>
  `<div class="repo-card"><span class="kind">${esc(p.kind)}</span><h3>${esc(p.title)}</h3><p>${esc(p.fit)}</p><p><b>交付:</b> ${esc(p.output)}</p><p><b>边界:</b> ${esc(p.boundary)}</p><ul>${p.records.map(r => `<li><a href="${esc(r.url)}" target="_blank" rel="noreferrer"><b>${esc(r.repo)}</b></a> · <span class="head">${esc((r.head || 'snapshot').slice(0, 8))}</span> · ${r.files || 0} 文件<br/>顶层目录：${shortList(r.topDirs, 3)}</li>`).join('')}</ul></div>`
).join('');

// ---- 07. 增长作战 (#/growth) ----
document.getElementById('growthGrid').innerHTML = K.growthPlaybooks.map(p =>
  `<div class="play">
    <div class="play-hd"><h3>${esc(p.channel)}</h3><span class="tag">${esc(p.stage)}</span></div>
    <dl>
      <dt>核心动作</dt><dd>${esc(p.action)}</dd>
      <dt>标准产出</dt><dd>${esc(p.output)}</dd>
      <dt>承接闭环</dt><dd>${esc(p.handoff)}</dd>
      <dt>复盘指标</dt><dd>${esc((p.metrics || []).join(' / ') || '—')}</dd>
      <dt>复盘节奏</dt><dd>${esc(p.cadence || '—')}</dd>
    </dl>
    <div class="risk"><b>风控边界：</b>${esc(p.risk)}</div>
  </div>`
).join('');

// ---- 17. Agent 名册 (#/agents) ----
(function() {
  const all = K.agentWorkflows || [];
  const live = all.filter(a => a.status === 'live');
  const planned = all.filter(a => a.status !== 'live');
  const el = document.getElementById('liveCount');
  const ep = document.getElementById('plannedCount');
  if (el) el.textContent = live.length;
  if (ep) ep.textContent = planned.length;

  const liveHtml = `<div class="agent-live-grid">` + live.map(a => {
    const tools = (a.tools || []).length ? `<dt>MCP 工具</dt><dd>${a.tools.map(x => `<code>${esc(x)}</code>`).join(' ')}</dd>` : '';
    const scopes = (a.scopes || []).length ? `<dt>权限范围</dt><dd>${a.scopes.map(x => `<code>${esc(x)}</code>`).join(' ')}</dd>` : '';
    const cannot = (a.cannot_do || []).length ? `<dt>禁止边界</dt><dd>${a.cannot_do.slice(0, 3).map(x => esc(x)).join('；')}${a.cannot_do.length > 3 ? '（共 ' + a.cannot_do.length + ' 条）' : ''}</dd>` : '';
    return `<div class="agent">
      <div class="agent-hd"><h3>${esc(a.agent)}</h3><div><span class="agent-badge live">已上线 · ${esc(a.risk_tier || 'T0')}</span></div></div>
      <dl>
        <dt>岗位职责</dt><dd>${esc(a.taskTemplate || '—')}</dd>
        <dt>输入数据</dt><dd>${esc(a.input)}</dd>
        <dt>标准产出</dt><dd><code>${esc(a.output)}</code></dd>
        ${tools}${scopes}
        <dt>人审门禁</dt><dd>${esc(a.review)}</dd>
        ${cannot}
      </dl>
      <div class="node-tags">${(a.nodes || []).map(n => `<span>节点 ${esc(n)}</span>`).join('')}</div>
    </div>`;
  }).join('') + `</div>`;

  const plannedHtml = planned.length ? `<h3 class="sub-h">远期规划 Agent（尚未实现，仅定义业务边界）</h3>
    <div class="table-wrap"><table class="clean-table">
      <thead><tr><th>规划 Agent</th><th>状态</th><th>职责模板</th><th>预期输入 / 产出</th><th>人审门禁</th><th>关联节点</th></tr></thead>
      <tbody>${planned.map(a => `<tr>
        <td><b>${esc(a.agent)}</b></td>
        <td><span class="agent-badge planned">规划中</span></td>
        <td>${esc(a.taskTemplate)}</td>
        <td><span style="font-size:var(--fs-xs);color:var(--text-subtle)">入：${esc(a.input)}<br/>出：${esc(a.output)}</span></td>
        <td>${esc(a.review)}</td>
        <td><div class="node-tags" style="margin:0">${(a.nodes || []).map(n => `<span>${esc(n)}</span>`).join('')}</div></td>
      </tr>`).join('')}</tbody>
    </table></div>` : '';

  document.getElementById('agentGrid').innerHTML = liveHtml + plannedHtml;
})();

// ---- 09. 风控闸 (#/risk) ----
document.getElementById('gateGrid').innerHTML = K.riskGates.map(g =>
  `<div class="gate-card">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px"><h3>${esc(g.gate)}</h3>${statusPill(g.status)}</div>
    <p><b>触发动作：</b>${esc(g.trigger)}</p>
    <div class="gate-chain">${esc(g.review)}</div>
    <p><b>规范来源：</b>${esc(g.source)}</p>
  </div>`
).join('');

// ---- 06. SOP 库 (#/sop) ----
let activeSopFilter = 'all';
function sopTone(v) {
  if (v === 'local_ready') return 'ready';
  if (v && v.includes('blocked')) return 'blocked';
  return 'verify';
}
function renderSopFilters() {
  const defs = [
    ['all', '全部 SOP (' + (K.sopPlaybooks || []).length + ')'],
    ['ready', '本地就绪'],
    ['blocked', '待测试店授权'],
    ['verify', '待外部核验 / 模板就绪']
  ];
  document.getElementById('sopFilters').innerHTML = defs.map(d =>
    `<button type="button" class="filter-chip ${activeSopFilter === d[0] ? 'active' : ''}" onclick="setSopFilter('${d[0]}')">${esc(d[1])}</button>`
  ).join('');
}
window.setSopFilter = function(f) {
  activeSopFilter = f;
  renderSopFilters();
  renderSops();
};
window.renderSops = function() {
  const q = (document.getElementById('sopSearch')?.value || '').trim().toLowerCase();
  const rows = (K.sopPlaybooks || []).filter(s => {
    if (activeSopFilter !== 'all' && sopTone(s.verification) !== activeSopFilter) return false;
    if (!q) return true;
    return (s.title + ' ' + s.scenario + ' ' + (s.nodes || []).join(' ')).toLowerCase().includes(q);
  });
  document.getElementById('sopGrid').innerHTML = rows.length ? rows.map(s =>
    `<div class="sop-row">
      <div>${statusPill(s.verification)}<h3>${esc(s.title)}</h3></div>
      <div><p>${esc(s.scenario)}</p><p style="margin-top:3px"><b>交付物：</b>${esc((s.outputs || []).join(' / '))}</p></div>
      <div class="node-tags" style="margin:0">${(s.nodes || []).map(n => `<span>节点 ${esc(n)}</span>`).join('')}</div>
      <div style="display:flex;gap:6px">
        <button type="button" class="btn ghost small" onclick="doSearchWith('${esc(s.title)}')">检索</button>
        <button type="button" class="btn ghost small" onclick="askQuery('${esc(s.title + ' 怎么执行?')}','chat')">提问</button>
      </div>
    </div>`
  ).join('') : `<div style="padding:var(--s5);text-align:center;color:var(--text-subtle)">未找到匹配的 SOP</div>`;
};
renderSopFilters();
renderSops();

// ---- 11. 执行准备度 (#/readiness) ----
(function() {
  const items = K.executionReadiness || [];
  const needAuth = items.filter(r => /requires|blocked|needs/.test(r.status));
  const readyPack = items.filter(r => !/requires|blocked|needs/.test(r.status));
  const renderTable = list => `<div class="table-wrap"><table class="clean-table">
    <thead><tr><th style="width:220px">能力项</th><th style="width:140px">当前状态</th><th>状态说明与前置条件</th><th style="width:240px">Runbook 路径</th></tr></thead>
    <tbody>${list.map(r => `<tr>
      <td><b>${esc(r.label)}</b></td>
      <td>${statusPill(r.status)}</td>
      <td><div>${esc(r.detail)}</div><div style="font-size:var(--fs-xs);color:var(--text-subtle);margin-top:4px"><b>前置要求：</b>${esc((r.requires || []).join(' · ') || '—')}</div></td>
      <td><code style="font-size:var(--fs-xs);color:var(--accent-text)">${esc(r.runbook)}</code></td>
    </tr>`).join('')}</tbody>
  </table></div>`;

  document.getElementById('readyGrid').innerHTML =
    `<div class="forbid-banner"><b>全局安全红线（所有准备度项统一适用）：</b>严禁将 API Key 或 Shopify Token 写入 Git / 前端静态文件；严禁在无人工单次审批前执行任何真实店铺写入、广告预算变更或外发动作。</div>` +
    `<h3 class="sub-h" style="margin-top:0">待外部输入 / 待现场授权（${needAuth.length} 项）</h3>` +
    renderTable(needAuth) +
    `<details class="ready-details" open><summary>已完成本地准备包 / 台账就绪（${readyPack.length} 项）</summary><div style="padding:0 var(--s4) var(--s4)">${renderTable(readyPack)}</div></details>`;
})();

// ---- 12. 证据台账 (#/evidence) ----
document.getElementById('sourceTable').innerHTML = `<thead><tr><th style="width:48px">#</th><th style="width:240px">信息源</th><th style="width:88px">类型</th><th>萃取状态</th><th style="width:220px">知识库落点</th></tr></thead><tbody>` +
  K.sourceRegistry.map(s => `<tr><td>${esc(s.id)}</td><td><b>${esc(s.name)}</b></td><td>${esc(s.type)}</td><td>${esc(s.status)}</td><td>${esc(s.landing)}</td></tr>`).join('') + `</tbody>`;

document.getElementById('coverageTable').innerHTML = `<thead><tr><th>流程节点</th>${K.coverageMatrix.headers.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>` +
  K.coverageMatrix.rows.map(r => `<tr><td><b>${esc(r.node)}</b></td>${r.values.map(v => `<td><span class="cov-pill ${coverClass(v)}">${esc(v)}</span></td>`).join('')}</tr>`).join('') + `</tbody>`;

let activeEvGroup = 'all';
function evGroup(status) {
  if (status === 'local_ready') return 'ready';
  if (/blocked|requires/.test(status)) return 'auth';
  if (/needs_external/.test(status)) return 'external';
  return 'packet';
}
function renderEvidenceFilters() {
  const groups = [
    ['all', '全部结论 (' + (K.evidenceItems || []).length + ')'],
    ['ready', '本地已就绪'],
    ['packet', '执行包与台账就绪'],
    ['auth', '待授权 / 待输入'],
    ['external', '待外部核验']
  ];
  document.getElementById('evidenceFilters').innerHTML = groups.map(g =>
    `<button type="button" class="filter-chip ${activeEvGroup === g[0] ? 'active' : ''}" onclick="setEvidenceGroup('${g[0]}')">${esc(g[1])}</button>`
  ).join('');
}
window.setEvidenceGroup = function(g) {
  activeEvGroup = g;
  renderEvidenceFilters();
  renderEvidence();
};
function renderEvidence() {
  const rows = (K.evidenceItems || []).filter(e => activeEvGroup === 'all' || evGroup(e.status) === activeEvGroup);
  document.getElementById('evidenceGrid').innerHTML = `<thead><tr><th style="width:150px">验证状态</th><th>关键结论主张</th><th style="width:260px">证据来源</th><th style="width:160px">关联节点</th></tr></thead><tbody>` +
    (rows.length ? rows.map(e => `<tr>
      <td>${statusPill(e.status)}</td>
      <td><b>${esc(e.claim)}</b></td>
      <td><code style="font-size:var(--fs-xs);color:var(--text-subtle)">${esc(e.source)}</code></td>
      <td><div class="node-tags" style="margin:0">${(e.nodes || []).map(n => `<span>${esc(n)}</span>`).join('')}</div></td>
    </tr>`).join('') : `<tr><td colspan="4" style="text-align:center;color:var(--text-subtle)">当前筛选无记录</td></tr>`) + `</tbody>`;
}
renderEvidenceFilters();
renderEvidence();

// ---- 13. Skill 工具包 (#/toolkit) ----
document.getElementById('toolGrid').innerHTML = K.skillCatalog.map((s, idx) =>
  `<div class="tool-card">
    <div class="tool-card-hd"><h3>${esc(s.name)}</h3><button type="button" class="chip doc-link" onclick="jumpToNode('${esc(s.node)}')">节点 ${esc(s.node)} →</button></div>
    <p>${esc(s.description)}</p>
    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:auto;padding-top:8px;border-top:1px solid var(--border-subtle)">
      <span class="file">kb/${esc(s.file)}</span>
      <button type="button" class="btn ghost small" onclick="navigator.clipboard&&navigator.clipboard.writeText('kb/${esc(s.file)}')">复制路径</button>
    </div>
  </div>`
).join('');

// ---- 16. 路线图 (#/road) ----
document.getElementById('roadmap').innerHTML = K.roadmap.map(p =>
  `<div class="ph"><span class="w">${esc(p.when)}</span><h3>${esc(p.phase)}</h3><ul>${p.items.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`
).join('');
document.getElementById('debtGrid').innerHTML = (K.contentDebt || []).length
  ? `<div class="grid road">` + (K.contentDebt || []).map(d => `<div class="ph">${statusPill(d.status)}<h3>${esc(d.node)}</h3><p>${esc(d.reason)}</p><ul>${listItems(d.recommendedDocs)}</ul></div>`).join('') + `</div>`
  : `<div class="forbid-banner" style="margin-bottom:0"><b>P1 内容债已清零：</b>04（内容与素材）、08（订单履约）、09（客户与会员）均已补齐专题 SOP 并纳入 RAG 检索索引。</div>`;
document.getElementById('nextplan').innerHTML = K.nextplan.map(p =>
  `<div class="npc"><b>${esc(p.t)}</b><p>${esc(p.d)}</p></div>`
).join('');

// ---- 14 & 15. 检索与问答预设（精简至 6 个高频词与 4 个核心问题） ----
const topSearchPresets = (K.queryPresets || []).slice(0, 6);
const topChatPresets = (K.queryPresets || []).slice(0, 4);
document.getElementById('searchPresets').innerHTML = topSearchPresets.map(p =>
  `<button type="button" onclick="askQuery('${esc(p.query)}','search')">${esc(p.label)}</button>`
).join('');
document.getElementById('chatPresets').innerHTML = topChatPresets.map(p =>
  `<button type="button" onclick="askQuery('${esc(p.query)}','chat')">${esc(p.label)}</button>`
).join('');

// ---- Markdown 弹窗渲染与键盘 Esc 支持 ----
function md(t) {
  let s = esc(t);
  const rows = [];
  s = s.split('\n').map(l => {
    const m = l.match(/^\|(.+)\|\s*$/);
    if (m) { rows.push(m[1].split('|')); return '\u0001ROW'; }
    return l;
  }).join('\n');
  s = s.replace(/^###\s+(.*)$/gm, '<h3>$1</h3>')
       .replace(/^##\s+(.*)$/gm, '<h2>$1</h2>')
       .replace(/^#\s+(.*)$/gm, '<h2>$1</h2>');
  s = s.replace(/^&gt;\s?(.*)$/gm, '<blockquote>$1</blockquote>');
  s = s.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
  s = s.replace(/\[\[([^\]]+)\]\]/g, '<b>$1</b>').replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>');
  s = s.replace(/^[-‧•]\s+(.*)$/gm, '<li>$1</li>').replace(/(<li>[\s\S]*?<\/li>)/g, m => '<ul>' + m + '</ul>');
  let ri = 0;
  s = s.replace(/\u0001ROW/g, () => {
    const c = rows[ri++];
    if (c.every(x => /^[\s:\-]+$/.test(x))) return '';
    return '<tr>' + c.map(x => '<td>' + x.trim() + '</td>').join('') + '</tr>';
  });
  s = s.replace(/(<tr>[\s\S]*?<\/tr>)/g, m => '<table>' + m + '</table>');
  s = s.split(/\n{2,}/).map(b => /^\s*<(h2|h3|ul|table|blockquote)/.test(b) ? b : ('<p>' + b.replace(/\n/g, '<br/>') + '</p>')).join('');
  return s;
}
window.openMD = function(i) {
  const m = document.getElementById('modal');
  const b = document.getElementById('mbody');
  if (!m || !b) return;
  b.innerHTML = md(K.nodes[i].md);
  m.style.display = 'block';
};
window.openDoc = function(i, j) {
  const m = document.getElementById('modal');
  const b = document.getElementById('mbody');
  if (!m || !b) return;
  b.innerHTML = md(K.nodes[i].docs[j].md);
  m.style.display = 'block';
};
window.closeM = function() {
  const m = document.getElementById('modal');
  if (m) m.style.display = 'none';
};
window.lb = function(src) {
  const l = document.getElementById('lightbox');
  const img = document.getElementById('lbimg');
  if (!l || !img) return;
  img.src = src;
  l.style.display = 'block';
};
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    closeM();
    const l = document.getElementById('lightbox');
    if (l) l.style.display = 'none';
  }
});

// ---- 10. T7 配置与授权中心 (#/config) ----
const CONFIG = K.configurationCenter || {};
const CFG_KEY = CONFIG.storageKey || 'abi.shopify.config.v1';
const EVIDENCE_KEY = CFG_KEY + '.evidence';
const CHECKLIST_KEY = CFG_KEY + '.checklist';
let CONFIG_COPY = [];
let activeConfigTab = 'cmd';

function loadJson(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key) || JSON.stringify(fallback)); }
  catch (e) { return fallback; }
}
function loadShopifyConfig() { return loadJson(CFG_KEY, {}); }
function loadChecklistState() { return loadJson(CHECKLIST_KEY, {}); }
function loadEvidenceRows() { return loadJson(EVIDENCE_KEY, []); }
function validShopifyDomain(s) { return /^[a-z0-9][a-z0-9-]*\.myshopify\.com$/.test((s || '').trim().toLowerCase()); }
function containsSecretLikeText(s) {
  return /(shpat_[A-Za-z0-9]{20,}|shpua_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|password\s*[:=]|token\s*[:=]|-----BEGIN [A-Z ]*PRIVATE KEY-----)/i.test(s || '');
}
function safeConfig(cfg) {
  return {
    storeDomain: cfg.storeDomain || '', approvalOwner: cfg.approvalOwner || '', mutationTarget: cfg.mutationTarget || '',
    plannedChange: cfg.plannedChange || '', rollbackPlan: cfg.rollbackPlan || '',
    confirmDevStore: !!cfg.confirmDevStore, confirmNoSecrets: !!cfg.confirmNoSecrets, confirmManualLogin: !!cfg.confirmManualLogin, savedAt: cfg.savedAt || ''
  };
}
function authorizationPacket() {
  return {
    generatedAt: new Date().toISOString(),
    boundary: 'local browser packet only; no Shopify login/read/write by this page',
    config: safeConfig(loadShopifyConfig()),
    checklist: loadChecklistState(),
    evidence: loadEvidenceRows().slice(0, 20),
    commands: CONFIG.commandTemplates || {},
    approvals: CONFIG.approvalTemplates || {}
  };
}
window.saveShopifyConfig = function() {
  const storeDomain = document.getElementById('shopifyStoreDomain').value.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/$/, '');
  if (storeDomain && !validShopifyDomain(storeDomain)) { bubble('a', '测试店域名格式应为 name.myshopify.com。'); return; }
  const cfg = {
    storeDomain,
    approvalOwner: document.getElementById('approvalOwner').value.trim(),
    mutationTarget: document.getElementById('mutationTarget').value.trim(),
    plannedChange: document.getElementById('plannedChange').value.trim(),
    rollbackPlan: document.getElementById('rollbackPlan').value.trim(),
    confirmDevStore: document.getElementById('confirmDevStore').checked,
    confirmNoSecrets: document.getElementById('confirmNoSecrets').checked,
    confirmManualLogin: document.getElementById('confirmManualLogin').checked,
    savedAt: new Date().toISOString()
  };
  localStorage.setItem(CFG_KEY, JSON.stringify(cfg));
  renderConfigCenter();
};
window.clearShopifyConfig = function() {
  localStorage.removeItem(CFG_KEY);
  ['shopifyStoreDomain','approvalOwner','mutationTarget','plannedChange','rollbackPlan'].forEach(id => document.getElementById(id).value = '');
  ['confirmDevStore','confirmNoSecrets','confirmManualLogin'].forEach(id => document.getElementById(id).checked = false);
  renderConfigCenter();
};
function fillTemplate(t, cfg) {
  return (t || '')
    .replaceAll('{store_domain}', cfg.storeDomain || 'your-dev-store.myshopify.com')
    .replaceAll('{target}', cfg.mutationTarget || '{target}')
    .replaceAll('{planned_change}', cfg.plannedChange || '{planned_change}')
    .replaceAll('{rollback_plan}', cfg.rollbackPlan || '{rollback_plan}');
}
function commandBlock(label, text) {
  const idx = CONFIG_COPY.push(text) - 1;
  return `<div class="cmd-item"><div class="cmd-head"><b>${esc(label)}</b><button type="button" class="btn ghost small" onclick="copyConfigText(${idx})">复制</button></div><div class="command-box">${esc(text)}</div></div>`;
}
window.copyConfigText = function(idx) {
  const text = CONFIG_COPY[idx] || '';
  if (navigator.clipboard && text) {
    navigator.clipboard.writeText(text);
  }
};
window.switchConfigTab = function(tab, btn) {
  activeConfigTab = tab;
  document.querySelectorAll('#configOutTabs .seg-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  renderConfigOutputs();
};
window.renderConfigOutputs = function() {
  const cfg = loadShopifyConfig();
  const tpl = CONFIG.commandTemplates || {};
  const approvals = CONFIG.approvalTemplates || {};
  CONFIG_COPY = [];
  let html = '';
  if (activeConfigTab === 'cmd') {
    html = [
      commandBlock('本地只读 preflight 检查', fillTemplate(tpl.preflight, cfg)),
      commandBlock('安装本地 Shopify AI 知识库插件', tpl.marketplacePlugin || 'claude plugin install ./kb/marketplace/plugins/shopify-ai-kb'),
      commandBlock('接入 Shopify Dev MCP', tpl.devMcp || 'claude mcp add shopify-dev-mcp -- npx -y @shopify/dev-mcp@latest'),
      commandBlock('Shopify CLI 现场登录', tpl.authLogin || 'shopify auth login'),
      commandBlock('只读连接核对', tpl.readOnlyCheck || 'shopify auth whoami')
    ].join('');
  } else if (activeConfigTab === 'approval') {
    html = [
      commandBlock('1. 只读连接审批文本', fillTemplate(approvals.readOnly, cfg)),
      commandBlock('2. Mutation Preview 审批文本', fillTemplate(approvals.preview, cfg)),
      commandBlock('3. 低风险写入单次审批文本', fillTemplate(approvals.controlledWrite, cfg)),
      commandBlock('4. 写后复查 / 回滚审批文本', fillTemplate(approvals.rollback, cfg))
    ].join('');
  } else {
    html = commandBlock('完整本地授权包 JSON', JSON.stringify(authorizationPacket(), null, 2));
  }
  const el = document.getElementById('configOutputs');
  if (el) el.innerHTML = html;
};

function evidenceText(rows) { return rows.map(r => [r.action, r.status, r.note].join(' ')).join(' ').toLowerCase(); }
function hasEvidence(rows, needles) { const t = evidenceText(rows); return needles.some(n => t.includes(n)); }
function computeAuthState() {
  const cfg = loadShopifyConfig(), checks = loadChecklistState(), rows = loadEvidenceRows();
  return {
    cfg, checks, rows,
    localReady: validShopifyDomain(cfg.storeDomain) && cfg.confirmDevStore && cfg.confirmNoSecrets && cfg.confirmManualLogin,
    preflight: checks['preflight-run'] || hasEvidence(rows, ['preflight', 'local_pass_auth_required']),
    auth: checks['auth-user-present'] || hasEvidence(rows, ['auth_whoami', 'whoami', 'auth_user_present']),
    read: checks['readonly-recorded'] || hasEvidence(rows, ['read_only', 'read_only_verified', '只读']),
    preview: checks['preview-ready'] || hasEvidence(rows, ['mutation_preview', 'preview_ready', 'preview']),
    approval: checks['approval-text'] || hasEvidence(rows, ['approval', 'approval_recorded', '审批']),
    executed: hasEvidence(rows, ['execute', 'executed_test_store', '测试店执行']),
    rollback: checks['rollback-plan'] || hasEvidence(rows, ['rollback', 'post_check_recorded', '回滚', '复查'])
  };
}
function renderAuthStages() {
  const s = computeAuthState();
  const ready = {'local-config':s.localReady, preflight:s.preflight, 'manual-auth':s.auth, 'read-only':s.read, 'preview-approval':s.preview && s.approval, 'post-check':s.executed || s.rollback};
  document.getElementById('authStageGrid').innerHTML = (CONFIG.stageFlow || []).map(x => {
    const ok = !!ready[x.id];
    const status = ok ? (x.readyStatus || 'local_ready') : x.status;
    return `<div class="step-node">${statusPill(status)}<h3>${esc(x.label)}</h3><p>${esc(x.detail)}</p></div>`;
  }).join('');
}
function renderConfigSummary() {
  const cfg = loadShopifyConfig();
  const state = computeAuthState();
  const statuses = (CONFIG.statuses || []).map(x => ({...x}));
  const keyItem = statuses.find(x => x.id === 'deepseek-key');
  if (keyItem && localStorage.getItem('dskey')) {
    keyItem.status = 'local_browser_saved';
    keyItem.detail = '已保存在当前浏览器';
  }
  const domainItem = statuses.find(x => x.id === 'shopify-store-domain');
  if (domainItem && validShopifyDomain(cfg.storeDomain)) {
    domainItem.status = state.localReady ? 'local_config_ready' : 'local_ready';
    domainItem.detail = cfg.storeDomain;
  }
  const preflightItem = statuses.find(x => x.id === 't7-preflight');
  if (preflightItem && state.preflight) {
    preflightItem.status = 'local_evidence_ready';
    preflightItem.detail = '已记录 preflight 证据';
  }
  document.getElementById('configSummary').innerHTML = statuses.map(s =>
    `<div class="strip-item"><div class="k">${esc(s.label)}</div><div class="v">${statusPill(s.status)}</div><div class="d">${esc(s.detail)}</div></div>`
  ).join('');
}
function renderChecklist() {
  const checks = loadChecklistState();
  document.getElementById('authChecklist').innerHTML = (CONFIG.checklist || []).map(x =>
    `<div class="flat-row"><label><input type="checkbox" ${checks[x.id] ? 'checked' : ''} onchange="toggleChecklist('${esc(x.id)}',this.checked)"/> ${esc(x.label)}</label><p>${esc(x.detail)}</p></div>`
  ).join('');
}
window.toggleChecklist = function(id, checked) {
  const checks = loadChecklistState();
  checks[id] = !!checked;
  localStorage.setItem(CHECKLIST_KEY, JSON.stringify(checks));
  renderConfigCenter();
};
function renderOperationRunbooks() {
  document.getElementById('operationRunbooks').innerHTML = (CONFIG.operationPlaybooks || []).map(x =>
    `<div class="flat-row"><div style="display:flex;align-items:center;justify-content:space-between"><b>${esc(x.title)}</b>${statusPill(x.status)}</div><p>步骤：${esc((x.steps || []).join(' → '))}</p><p>边界：${esc(x.boundary)}</p></div>`
  ).join('');
}
function renderEvidenceActionOptions() {
  const select = document.getElementById('evidenceAction');
  if (!select) return;
  const current = select.value;
  select.innerHTML = (CONFIG.evidenceActions || []).map(x => `<option value="${esc(x.id)}">${esc(x.label)}</option>`).join('');
  if (current) select.value = current;
  select.onchange = syncEvidenceStatus;
  syncEvidenceStatus();
}
function syncEvidenceStatus() {
  const actionId = document.getElementById('evidenceAction')?.value;
  const action = (CONFIG.evidenceActions || []).find(x => x.id === actionId);
  const status = document.getElementById('evidenceStatus');
  if (action && status && !status.value.trim()) status.value = action.status || 'local_note';
}
function renderConfigEvidence() {
  const rows = loadEvidenceRows();
  const body = rows.length
    ? rows.map(r => `<tr><td>${esc((r.time || '').slice(0, 19).replace('T', ' '))}</td><td>${esc(r.storeDomain || '—')}</td><td>${esc(r.actionLabel || r.action)}</td><td>${statusPill(r.status)}</td><td>${esc(r.note)}</td></tr>`).join('')
    : `<tr><td colspan="5" style="text-align:center;color:var(--text-subtle);padding:var(--s4)">尚无本地证据记录。在本机运行 preflight 后可在此追加第一条证据摘要。</td></tr>`;
  document.getElementById('configEvidenceLog').innerHTML =
    `<thead><tr><th>时间</th><th>目标测试店</th><th>动作类型</th><th>状态</th><th>证据摘要</th></tr></thead><tbody>${body}</tbody>`;
}
window.addConfigEvidence = function() {
  const cfg = loadShopifyConfig();
  const actionId = document.getElementById('evidenceAction').value;
  const action = (CONFIG.evidenceActions || []).find(x => x.id === actionId) || {};
  const status = document.getElementById('evidenceStatus').value.trim() || action.status || 'local_note';
  const note = document.getElementById('evidenceNote').value.trim();
  if (!note || containsSecretLikeText(note)) return;
  const rows = loadEvidenceRows();
  rows.unshift({
    time: new Date().toISOString(),
    storeDomain: cfg.storeDomain || '',
    action: actionId || 'manual_evidence_note',
    actionLabel: action.label || actionId || 'manual_evidence_note',
    status,
    boundary: action.boundary || 'local-only',
    note
  });
  localStorage.setItem(EVIDENCE_KEY, JSON.stringify(rows.slice(0, 20)));
  document.getElementById('evidenceNote').value = '';
  document.getElementById('evidenceStatus').value = '';
  syncEvidenceStatus();
  renderConfigCenter();
};
window.exportConfigEvidence = function() {
  const packet = JSON.stringify(authorizationPacket(), null, 2);
  const blob = new Blob([packet], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'abi-t7-authorization-evidence.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 500);
};
window.copyAuthorizationPacket = function() {
  const packet = JSON.stringify(authorizationPacket(), null, 2);
  if (navigator.clipboard) navigator.clipboard.writeText(packet);
};
window.clearConfigEvidence = function() {
  localStorage.removeItem(EVIDENCE_KEY);
  renderConfigCenter();
};
function renderConfigCenter() {
  const cfg = loadShopifyConfig();
  if (document.getElementById('shopifyStoreDomain')) {
    document.getElementById('shopifyStoreDomain').value = cfg.storeDomain || '';
    document.getElementById('approvalOwner').value = cfg.approvalOwner || '';
    document.getElementById('mutationTarget').value = cfg.mutationTarget || '';
    document.getElementById('plannedChange').value = cfg.plannedChange || '';
    document.getElementById('rollbackPlan').value = cfg.rollbackPlan || '';
    document.getElementById('confirmDevStore').checked = !!cfg.confirmDevStore;
    document.getElementById('confirmNoSecrets').checked = !!cfg.confirmNoSecrets;
    document.getElementById('confirmManualLogin').checked = !!cfg.confirmManualLogin;
  }
  renderEvidenceActionOptions();
  renderConfigSummary();
  renderAuthStages();
  renderChecklist();
  renderOperationRunbooks();
  renderConfigOutputs();
  renderConfigEvidence();
}
renderConfigCenter();

// ---- 发布状态栏 ----
function fmt(v, fallback) { return String((v === undefined || v === null || v === '') ? (fallback || '—') : v); }
function shortHash(v) { v = fmt(v, ''); return v ? v.slice(0, 12) : '—'; }
function renderDeployStatus(data, mode) {
  const runtime = data.runtime || {};
  const rstatus = runtime.retriever_status || {};
  const manifest = rstatus.manifest || {};
  const runtimeChunks = rstatus.chunks_loaded || rstatus.chunks || manifest.chunks || K.stats.chunks;
  const ragModel = manifest.model || rstatus.model || runtime.model;
  const release = data.release || mode || 'local-preview';
  const rows = [
    {k:'线上版本 Release', v:release, d:data.deployed_at || '本地静态预览'},
    {k:'Git Commit', v:shortHash(data.local_commit), d:'remote ' + shortHash(data.remote_branch_sha)},
    {k:'静态资产校验', v:'index ' + shortHash(data.index_sha256), d:'kb_data ' + shortHash(data.kb_data_sha256)},
    {k:'RAG 检索索引', v:fmt(runtimeChunks) + ' 知识块', d:'model=' + fmt(ragModel, 'browser-lsa')},
    {k:'运行安全边界', v:data.ok ? '只读隔离正常' : '本地静态态', d:'server_key_set=' + fmt(runtime.server_key_set, false)}
  ];
  const el = document.getElementById('deployStatusGrid');
  if (el) {
    el.innerHTML = rows.map(x =>
      `<div class="strip-item"><div class="k">${esc(x.k)}</div><div class="v">${esc(x.v)}</div><div class="d">${esc(x.d)}</div></div>`
    ).join('');
  }
}
const STATIC_PREVIEW = (['127.0.0.1', 'localhost'].includes(location.hostname) && location.port && location.port !== '8000') || location.protocol === 'file:';
function loadDeployStatus() {
  if (STATIC_PREVIEW) {
    renderDeployStatus({ok:true, status_file:false, release:'local-static-preview', runtime:{retriever:false, model:'browser-lsa', server_key_set:false}}, 'static preview');
    return;
  }
  fetch('/api/deploy-status')
    .then(r => r.ok ? r.json() : Promise.reject())
    .then(data => renderDeployStatus(data, 'backend'))
    .catch(() => renderDeployStatus({ok:false, status_file:false, release:'status-unavailable', runtime:{retriever:false, model:'browser-lsa', server_key_set:false}}, 'unavailable'));
}

// ---- 14. 知识库检索 (#/kb) ----
function toks(s) {
  s = (s || '').toLowerCase();
  let o = (s.match(/[a-z0-9]+/g) || []);
  const h = s.match(/[\u4e00-\u9fff]/g) || [];
  o = o.concat(h);
  for (let i = 0; i < h.length - 1; i++) o.push(h[i] + h[i + 1]);
  return o;
}
const DF = {};
K.chunks.forEach(c => {
  const seen = new Set(toks(c.text + ' ' + c.doc));
  seen.forEach(t => DF[t] = (DF[t] || 0) + 1);
});
const N = K.chunks.length;
const kbEl = document.getElementById('kbChunkCount');
if (kbEl) kbEl.textContent = '检索 ' + N.toLocaleString('en') + ' 个知识块';
function retrieve(q, k) {
  const qt = {};
  toks(q).forEach(t => qt[t] = (qt[t] || 0) + 1);
  return K.chunks.map(c => {
    const ct = {};
    toks(c.text + ' ' + c.doc + ' ' + c.sec).forEach(t => ct[t] = (ct[t] || 0) + 1);
    let sc = 0;
    for (const t in qt) {
      if (ct[t]) sc += qt[t] * Math.log(1 + N / (DF[t] || 1)) * Math.min(ct[t], 3);
    }
    return {c, sc};
  }).filter(x => x.sc > 0).sort((a, b) => b.sc - a.sc).slice(0, k);
}
window.doSearch = function() {
  const q = document.getElementById('q').value.trim();
  const sres = document.getElementById('sres');
  if (!q) {
    sres.innerHTML = `<div class="res" style="color:var(--text-subtle)">请输入关键词或点击上方快捷标签检索知识库。</div>`;
    return;
  }
  const r = retrieve(q, 8);
  sres.innerHTML = r.length
    ? r.map(({c}) => `<div class="res"><div class="m">${esc(c.doc)} › ${esc(c.sec)} · 来源 ${(c.src || []).join('/') || '—'}</div><div class="tt">${esc(c.sec)}</div><div class="sn">${esc(c.text.replace(/\n/g, ' ').slice(0, 190))}…</div></div>`).join('')
    : '<div class="res">未找到匹配的知识块，请尝试换用节点名称或英文术语。</div>';
};
doSearch();

// ---- 15. DeepSeek 问答助手 (#/chat) ----
let BACKEND = false;
if (STATIC_PREVIEW) {
  setNote();
} else {
  fetch('/api/health').then(r => r.ok ? r.json() : Promise.reject()).then(() => { BACKEND = true; setNote(); }).catch(() => setNote());
}
loadDeployStatus();

function setNote() {
  const n = document.getElementById('cnote');
  if (!n) return;
  n.textContent = BACKEND ? '状态：已连接后端检索代理' : '状态：浏览器本地检索直连模式';
}
function pageKey() { return document.getElementById('dskey').value.trim() || localStorage.getItem('dskey') || ''; }
window.saveKey = function() {
  const key = document.getElementById('dskey').value.trim();
  if (!key) { bubble('a', '请先在顶部输入框填入 DeepSeek API Key。'); return; }
  if (document.getElementById('rememberKey').checked) {
    localStorage.setItem('dskey', key);
    bubble('a', 'API Key 已保存在当前浏览器 localStorage。');
  } else {
    localStorage.removeItem('dskey');
    bubble('a', 'API Key 仅用于当前会话，未写入 localStorage。');
  }
  renderConfigSummary();
};
window.clearKey = function() {
  localStorage.removeItem('dskey');
  document.getElementById('dskey').value = '';
  document.getElementById('rememberKey').checked = false;
  renderConfigSummary();
  bubble('a', '已清除本浏览器保存的 API Key。');
};
const savedKey = localStorage.getItem('dskey');
if (savedKey) {
  document.getElementById('dskey').value = savedKey;
  document.getElementById('rememberKey').checked = true;
}
function bubble(role, txt, cites) {
  const l = document.getElementById('chatlog');
  if (!l) return null;
  const d = document.createElement('div');
  d.className = 'msg ' + role;
  d.textContent = stripEmoji(txt);
  if (cites) {
    const c = document.createElement('div');
    c.className = 'cite';
    c.textContent = '引用来源：' + stripEmoji(cites);
    d.appendChild(c);
  }
  l.appendChild(d);
  l.scrollTop = l.scrollHeight;
  return d;
}
window.send = async function() {
  const inp = document.getElementById('cq');
  const btn = document.getElementById('sendBtn');
  const q = inp.value.trim();
  if (!q) return;
  inp.value = '';
  bubble('u', q);
  const ctx = retrieve(q, 6);
  const citeTxt = ctx.map(({c}) => c.doc + ' › ' + c.sec).slice(0, 4).join(' / ');
  const sys = "你是 Shopify 独立站 AI 经营知识库的问答助手。只依据【知识库片段】回答，用中文，简洁专业；严禁使用任何 emoji 表情符号；无法回答时说明并建议查看相关节点。回答末尾不要编造来源。";
  const ctxText = ctx.map(({c}, i) => `[片段${i + 1}] (${c.doc}›${c.sec})\n${c.text}`).join('\n\n');
  const messages = [{role:'system', content:sys}, {role:'user', content:`【知识库片段】\n${ctxText}\n\n【问题】${q}`}];
  const wait = bubble('a', '正在检索知识库并生成回答…');
  if (btn) btn.disabled = true;
  try {
    let answer;
    const key = pageKey();
    if (!key) {
      wait.textContent = '请先在上方 API Key 栏填入 DeepSeek API Key。';
      return;
    }
    if (BACKEND) {
      const r = await fetch('/api/chat', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({question:q, messages, api_key:key})});
      const j = await r.json();
      answer = j.answer || j.error;
    } else {
      const r = await fetch('https://api.deepseek.com/chat/completions', {
        method:'POST',
        headers:{'Content-Type':'application/json', 'Authorization':'Bearer ' + key},
        body:JSON.stringify({model:'deepseek-chat', messages, temperature:0.3})
      });
      const j = await r.json();
      answer = (j.choices && j.choices[0].message.content) || (j.error && j.error.message) || '调用失败';
    }
    wait.textContent = stripEmoji(answer);
    const c = document.createElement('div');
    c.className = 'cite';
    c.textContent = '引用来源：' + stripEmoji(citeTxt || '—');
    wait.appendChild(c);
  } catch (e) {
    wait.textContent = '调用失败：' + stripEmoji(String(e));
  } finally {
    if (btn) btn.disabled = false;
  }
};
bubble('a', '请先在上方填入 DeepSeek API Key，随后输入问题或点击下方快捷问题发起检索问答。');
