/* 数据资产视图：读 data/mas_snapshot.json，前端渲染。修复搜索报错 + 默认分页 20 条。 */
(function () {
  var SNAP = null;
  var filter = 'all';
  var showAll = false;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function money(a, b) {
    if (a == null) return '—';
    return a === b ? '$' + a : '$' + a + ' – $' + b;
  }

  function pill(text, cls) {
    return '<span class="a-pill ' + cls + '">' + esc(text) + '</span>';
  }

  function renderStats(d) {
    var c = d.counts || {};
    var au = d.audit || {};
    var cards = [
      ['DRAFT 商品总数', c.products || 0, '买家不可见'],
      ['生产 Agent', c.agents || 0, '1 写 + 4 只读'],
      ['人工审批决定', c.decisions || 0, 'approve / reject'],
      ['商品审计均分', au.avg_score != null ? au.avg_score : '—', au.audited ? au.audited + ' 个商品已审' : '无报告'],
      ['预检阻断商品', c.blocked || 0, '触发合规规则']
    ];
    document.getElementById('assetStats').innerHTML = cards.map(function (k) {
      return '<div class="stat-card"><div class="stat-v">' + esc(k[1]) +
             '</div><div class="stat-k">' + esc(k[0]) +
             '</div><div class="stat-s">' + esc(k[2]) + '</div></div>';
    }).join('');
  }

  function renderFilters(d) {
    var n = (d.products || []).length;
    var blocked = (d.products || []).filter(function (p) { return p.block_count > 0; }).length;
    var decided = (d.products || []).filter(function (p) { return p.decision; }).length;
    var defs = [
      ['all', '全部 (' + n + ')'],
      ['blocked', '预检阻断 (' + blocked + ')'],
      ['decided', '人工已审 (' + decided + ')'],
      ['clear', '预检通过 (' + (n - blocked) + ')']
    ];
    document.getElementById('assetFilters').innerHTML = defs.map(function (x) {
      return '<button type="button" class="a-chip' + (filter === x[0] ? ' active' : '') +
             '" data-f="' + x[0] + '">' + esc(x[1]) + '</button>';
    }).join('');
    document.querySelectorAll('#assetFilters .a-chip').forEach(function (b) {
      b.onclick = function () { filter = b.dataset.f; showAll = false; renderFilters(d); renderTable(d); };
    });
  }

  function passes(p) {
    if (filter === 'blocked') return p.block_count > 0;
    if (filter === 'decided') return !!p.decision;
    if (filter === 'clear') return !p.block_count;
    return true;
  }

  function renderTable(d) {
    var searchEl = document.getElementById('assetSearch');
    var q = ((searchEl && searchEl.value) || '').trim().toLowerCase();
    var allMatched = (d.products || []).filter(passes).filter(function (p) {
      if (!q) return true;
      return (p.title + ' ' + p.handle + ' ' + (p.tags || []).join(' ')).toLowerCase().indexOf(q) >= 0;
    });

    var head = '<thead><tr><th>商品标题与 Handle</th><th style="text-align:right">售价区间</th><th style="text-align:right">变体数</th><th style="text-align:right">图片数</th>' +
               '<th>机器预检</th><th>人工审批</th></tr></thead>';

    var moreWrap = document.getElementById('assetMoreWrap');
    if (!allMatched.length) {
      document.getElementById('assetTable').innerHTML = head +
        '<tbody><tr><td colspan="6" class="a-empty">没有匹配的商品记录</td></tr></tbody>';
      if (moreWrap) moreWrap.innerHTML = '';
      return;
    }

    var rows = (showAll || q) ? allMatched : allMatched.slice(0, 20);
    var body = rows.map(function (p) {
      var thumb = p.thumb
        ? '<img class="a-thumb" src="' + esc(p.thumb) + '" alt="" loading="lazy"/>'
        : '<div class="a-thumb a-thumb-empty"></div>';
      var pre = p.block_count
        ? pill('阻断 ' + p.block_count, 'bad')
        : (p.precheck_ok ? pill('通过', 'ok') : pill('未知', 'mute'));
      var dec = p.decision
        ? pill(p.decision === 'approve' ? '已批准' : '已打回', p.decision === 'approve' ? 'ok' : 'warn')
        : pill('待审', 'mute');
      var tip = (p.block_matches || []).join('、');
      return '<tr>' +
        '<td><div class="a-prod">' + thumb + '<div>' +
          '<div class="a-title">' + esc(p.title) + '</div>' +
          '<div class="a-meta">' + esc(p.vendor || '—') + ' · ' + esc(p.handle) + '</div>' +
        '</div></div></td>' +
        '<td class="a-num">' + esc(money(p.price_min, p.price_max)) + '</td>' +
        '<td class="a-num">' + esc(p.variant_count) + '</td>' +
        '<td class="a-num">' + esc(p.image_count) + '</td>' +
        '<td title="' + esc(tip) + '">' + pre + '</td>' +
        '<td>' + dec + '</td>' +
      '</tr>';
    }).join('');

    document.getElementById('assetTable').innerHTML = head + '<tbody>' + body + '</tbody>';
    if (moreWrap) {
      if (!q && allMatched.length > 20) {
        moreWrap.innerHTML = '<button type="button" class="btn ghost small" id="toggleAllAssetsBtn">' +
          (showAll ? '收起至前 20 条' : '展开全部 ' + allMatched.length + ' 个商品') + '</button>';
        document.getElementById('toggleAllAssetsBtn').onclick = function () {
          showAll = !showAll;
          renderTable(d);
        };
      } else {
        moreWrap.innerHTML = '';
      }
    }
  }

  function renderReports(d) {
    var au = d.audit;
    var cards = [];
    if (au) {
      var sev = au.by_severity || {};
      cards.push('<div class="report-card"><h4>商品结构审计报告 (inspector)</h4>' +
        '<div class="report-big">' + esc(au.avg_score) + '<span>分</span></div>' +
        '<p>已扫描 ' + esc(au.audited) + ' 个商品，耗时 ' + esc(au.duration_ms) + 'ms</p>' +
        '<div class="report-tags">' +
        Object.keys(sev).map(function (k) {
          var label = k === 'high' ? '高危' : (k === 'medium' ? '中危' : '低危');
          return pill(label + ' ' + sev[k], k === 'high' ? 'bad' : 'warn');
        }).join('') + '</div></div>');
    }
    var runs = d.history || [];
    cards.push('<div class="report-card"><h4>Agent 运行账本快照</h4>' +
      '<div class="report-big">' + runs.length + '<span>条</span></div>' +
      '<p>' + (runs.length ? '最新运行记录已同步至静态快照'
                           : '容器内 runs.jsonl 账本由 :8099 审批台实时聚合') +
      '</p></div>');
    document.getElementById('assetReports').innerHTML = cards.join('');
  }

  function renderDecisions(d) {
    var rows = (d.products || []).filter(function (p) { return p.decision; });
    if (!rows.length) {
      document.getElementById('assetDecisions').innerHTML =
        '<div class="report-card"><p>当前快照暂无人审决定记录。</p></div>';
      return;
    }
    document.getElementById('assetDecisions').innerHTML = rows.map(function (p) {
      var ok = p.decision === 'approve';
      return '<div class="report-card"><div class="dec-head">' +
        pill(ok ? '已批准' : '已打回', ok ? 'ok' : 'warn') +
        '<span class="dec-time">' + esc((p.decided_at || '').replace('T', ' ').slice(0, 16)) + '</span>' +
        '</div><h4>' + esc(p.title) + '</h4><p>' + esc(p.note || '无附加批注') + '</p></div>';
    }).join('');
  }

  function render() {
    if (!SNAP) return;
    var root = document.getElementById('view-assets');
    if (!root || root.hidden) return;
    renderStats(SNAP);
    renderFilters(SNAP);
    renderTable(SNAP);
    renderReports(SNAP);
    renderDecisions(SNAP);
    var st = document.getElementById('assetStamp');
    if (st) {
      st.textContent = '静态快照生成时间：' + (SNAP.generated_at || '未知') +
        ' · 数据源：' + (SNAP.source || 'shopifymas');
    }
  }

  var searchInput = document.getElementById('assetSearch');
  if (searchInput) {
    searchInput.addEventListener('input', function () {
      if (SNAP) renderTable(SNAP);
    });
  }

  fetch('data/mas_snapshot.json')
    .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
    .then(function (d) { SNAP = d; render(); })
    .catch(function () {
      var el = document.getElementById('assetStats');
      if (el) el.innerHTML = '<div class="stat-card"><div class="stat-s">静态数据快照未就绪（data/mas_snapshot.json）</div></div>';
    });

  window.addEventListener('hashchange', function () { setTimeout(render, 0); });
})();
