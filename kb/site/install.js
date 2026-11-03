/* 安装与接入视图：从快照里的 agents 生成接入说明，支持一键复制命令。 */
(function () {
  var SNAP = null;
  var INSTALL_CMDS = [];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&gt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function tier(t) {
    var map = {
      T0: ['T0 只读巡检', 'ok', '仅读取商品与配置，零修改权限，爆炸半径为零。'],
      T1: ['T1 受控写', 'warn', '仅写入受限非核心字段。'],
      T2: ['T2 受控建草稿（不可发布）', 'warn', '强制创建 DRAFT 商品，无 update / delete / publish 工具。']
    };
    var m = map[t] || [t || '未标注', 'mute', ''];
    return '<span class="a-pill ' + m[1] + '">' + esc(m[0]) + '</span>' +
           '<span class="tier-note">' + esc(m[2]) + '</span>';
  }

  function isMcp(a) {
    return a.entry && a.entry.indexOf('listing_mcp') >= 0;
  }

  function installBlock(a) {
    if (isMcp(a)) {
      return 'claude mcp add shopify-listing -- python3 /path/to/repo/' + a.entry;
    }
    return 'python3 ' + a.entry;
  }

  function scopesText(a) {
    return (a.scopes || []).join(', ') || '—';
  }

  window.copyInstallCmd = function(idx) {
    var cmd = INSTALL_CMDS[idx] || '';
    if (navigator.clipboard && cmd) {
      navigator.clipboard.writeText(cmd);
    }
  };

  function card(a) {
    var cmd = installBlock(a);
    var cmdIdx = INSTALL_CMDS.push(cmd) - 1;
    var can = (a.can_do || []).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('');
    var cant = (a.cannot_do || []).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('');
    var tools = (a.tools || []).map(function (x) { return '<code>' + esc(x) + '</code>'; }).join(' ');
    return '<article class="install-card">' +
      '<header><div class="ic-head"><h3>' + esc(a.name) + '</h3>' + tier(a.risk_tier) + '</div>' +
      '<p class="ic-resp">' + esc(a.responsibility) + '</p></header>' +

      '<div class="ic-row"><span class="ic-k">接入命令</span>' +
        '<pre class="code-block small">' + esc(cmd) + '</pre>' +
        '<button type="button" class="btn ghost small" onclick="copyInstallCmd(' + cmdIdx + ')">复制命令</button></div>' +

      '<div class="ic-row"><span class="ic-k">Scopes</span>' +
        '<code class="ic-code">' + esc(scopesText(a)) + '</code></div>' +

      (tools ? '<div class="ic-row"><span class="ic-k">暴露工具</span><div class="ic-tools">' + tools + '</div></div>' : '') +

      '<div class="ic-cols">' +
        '<div><h4 class="ic-h ok">允许动作（Can Do）</h4><ul>' + can + '</ul></div>' +
        '<div><h4 class="ic-h bad">禁止边界（Cannot Do）</h4><ul>' + cant + '</ul></div>' +
      '</div>' +

      (a.contract_test ? '<div class="ic-row"><span class="ic-k">契约测试</span>' +
        '<code class="ic-code">python3 ' + esc(a.contract_test) + '</code></div>' : '') +
      '</article>';
  }

  function render() {
    var root = document.getElementById('view-install');
    if (!root || root.hidden || !SNAP) return;
    INSTALL_CMDS = [];
    var list = (SNAP.agents || []).filter(function (a) { return a.mode === 'runnable'; });
    document.getElementById('installList').innerHTML = list.length
      ? list.map(card).join('')
      : '<div class="report-card"><p>当前快照中没有可运行的生产 Agent。</p></div>';
  }

  fetch('data/mas_snapshot.json')
    .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
    .then(function (d) { SNAP = d; render(); })
    .catch(function () {
      var el = document.getElementById('installList');
      if (el) el.innerHTML = '<div class="report-card"><p>无法加载 data/mas_snapshot.json，请确认快照已生成。</p></div>';
    });

  window.addEventListener('hashchange', function () { setTimeout(render, 0); });
})();
