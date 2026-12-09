/* 左侧栏 + hash 路由 + 跨视图导航辅助函数。 */

(function () {
  var VIEWS = {};
  document.querySelectorAll('.view').forEach(function (v) {
    VIEWS[v.dataset.view] = v;
  });

  var LABELS = {};
  document.querySelectorAll('.sb-item').forEach(function (a) {
    LABELS[a.dataset.view] = a.textContent.trim();
  });

  var DEFAULT_VIEW = 'command';

  function currentView() {
    var h = (location.hash || '').replace(/^#\/?/, '');
    return VIEWS[h] ? h : DEFAULT_VIEW;
  }

  function render() {
    var rawHash = (location.hash || '').replace(/^#\/?/, '');
    var name = currentView();
    if (rawHash && !VIEWS[rawHash] && history.replaceState) {
      history.replaceState(null, '', '#/' + name);
    }
    Object.keys(VIEWS).forEach(function (k) {
      VIEWS[k].hidden = k !== name;
    });
    document.querySelectorAll('.sb-item').forEach(function (a) {
      var isAct = a.dataset.view === name;
      a.classList.toggle('active', isAct);
      if (isAct) {
        a.setAttribute('aria-current', 'page');
      } else {
        a.removeAttribute('aria-current');
      }
    });

    var crumb = document.getElementById('crumb');
    var a = document.querySelector('.sb-item[data-view="' + name + '"]');
    if (crumb) {
      var grp = a && a.closest('.sb-group');
      var t = grp && grp.querySelector('.sb-group-t');
      var gname = t ? t.textContent.trim() : '经营与增长';
      crumb.textContent = gname + ' / ' + (LABELS[name] || name);
    }

    document.title = (LABELS[name] || '总览') + ' · ABI 智能化独立站';
    toggleSidebar(false);
    window.scrollTo(0, 0);
  }

  window.toggleSidebar = function (force) {
    var sb = document.getElementById('sidebar');
    var sc = document.getElementById('sbScrim');
    if (!sb) return;
    var open = force === undefined ? !sb.classList.contains('open') : force;
    sb.classList.toggle('open', open);
    if (sc) sc.classList.toggle('on', open);
  };

  window.goView = function (view, after) {
    if (location.hash !== '#/' + view) {
      location.hash = '#/' + view;
    }
    render();
    if (typeof after === 'function') {
      setTimeout(after, 20);
    }
  };

  window.addEventListener('hashchange', render);
  render();

  /* 数据快照时间戳 */
  var stamp = document.getElementById('sbStamp');
  if (stamp) {
    fetch('data/mas_snapshot.json')
      .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
      .then(function (d) {
        var dt = new Date(d.generated_at || Date.now());
        var t = isNaN(dt) ? '未知' :
          dt.getFullYear() + '-' +
          String(dt.getMonth() + 1).padStart(2, '0') + '-' +
          String(dt.getDate()).padStart(2, '0') + ' ' +
          String(dt.getHours()).padStart(2, '0') + ':' +
          String(dt.getMinutes()).padStart(2, '0');
        stamp.innerHTML =
          '快照更新于 ' + t +
          '<br>DRAFT 商品 ' + (d.counts.products || 0) +
          ' 个 · 生产 Agent ' + (d.counts.agents || 0) + ' 个';
      })
      .catch(function () {
        stamp.textContent = '数据快照未加载';
      });
  }
})();

/* ---- 交互层：命令面板 / 主题 / Toast / 快捷键 / 复制 / 数字滚动 ---- */
(function () {
  var THEME_KEY = 'abi-theme';
  var root = document.documentElement;

  /* 主题：Lapis 规范同时给出亮/暗两套主色 */
  function applyTheme(t) {
    root.setAttribute('data-theme', t);
    try { localStorage.setItem(THEME_KEY, t); } catch (e) {}
    var b = document.getElementById('themeBtn');
    if (b) b.textContent = t === 'dark' ? '☀' : '☾';
  }
  window.toggleTheme = function () {
    var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    applyTheme(next);
    window.toast(next === 'dark' ? '已切换到暗色' : '已切换到亮色');
  };
  applyTheme(root.getAttribute('data-theme') === 'dark' ? 'dark' : 'light');

  /* Toast */
  window.toast = function (msg, kind) {
    var stack = document.getElementById('toastStack');
    if (!stack) return;
    var el = document.createElement('div');
    el.className = 'toast' + (kind === 'err' ? ' err' : '');
    var dot = document.createElement('span');
    dot.className = 'tick';
    var tx = document.createElement('span');
    tx.textContent = msg;
    el.appendChild(dot);
    el.appendChild(tx);
    stack.appendChild(el);
    setTimeout(function () {
      el.classList.add('out');
      setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 240);
    }, 2200);
  };

  /* 命令面板 */
  var scrim = document.getElementById('cmdkScrim');
  var input = document.getElementById('cmdkInput');
  var list = document.getElementById('cmdkList');
  var items = [];
  var sel = 0;

  function buildItems() {
    var out = [];
    document.querySelectorAll('.sb-group').forEach(function (g) {
      var gt = g.querySelector('.sb-group-t');
      var gname = gt ? gt.textContent.trim() : '';
      g.querySelectorAll('.sb-item').forEach(function (a) {
        out.push({
          group: gname,
          label: a.textContent.trim(),
          hint: '#/' + a.dataset.view,
          run: function () { window.goView(a.dataset.view); }
        });
      });
    });
    out.push({ group: '动作', label: '切换明暗主题', hint: '主题', run: window.toggleTheme });
    out.push({
      group: '动作', label: '知识库检索', hint: '检索',
      run: function () { window.goView('kb', function () { var q = document.getElementById('q'); if (q) q.focus(); }); }
    });
    out.push({
      group: '动作', label: '问答助手', hint: 'DeepSeek',
      run: function () { window.goView('chat', function () { var q = document.getElementById('cq'); if (q) q.focus(); }); }
    });
    return out;
  }

  function setSel(i) {
    sel = i;
    var btns = list.querySelectorAll('.cmdk-item');
    Array.prototype.forEach.call(btns, function (b, j) {
      b.setAttribute('aria-selected', j === i ? 'true' : 'false');
    });
    var t = btns[i];
    if (t && t.scrollIntoView) t.scrollIntoView({ block: 'nearest' });
  }

  function render(query) {
    var q = (query || '').trim().toLowerCase();
    var all = buildItems();
    items = q ? all.filter(function (it) {
      return (it.label + ' ' + it.group + ' ' + it.hint).toLowerCase().indexOf(q) >= 0;
    }) : all;
    sel = 0;
    list.innerHTML = '';
    if (!items.length) {
      var empty = document.createElement('div');
      empty.className = 'cmdk-empty';
      empty.textContent = '没有匹配项';
      list.appendChild(empty);
      return;
    }
    var lastGroup = null;
    items.forEach(function (it, i) {
      if (it.group !== lastGroup) {
        lastGroup = it.group;
        var g = document.createElement('div');
        g.className = 'cmdk-group';
        g.textContent = it.group;
        list.appendChild(g);
      }
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'cmdk-item';
      b.setAttribute('role', 'option');
      b.setAttribute('aria-selected', i === sel ? 'true' : 'false');
      var dot = document.createElement('span');
      dot.className = 'dot';
      var k = document.createElement('span');
      k.className = 'k';
      k.textContent = it.label;
      var hint = document.createElement('span');
      hint.className = 'hint';
      hint.textContent = it.hint;
      b.appendChild(dot);
      b.appendChild(k);
      b.appendChild(hint);
      b.addEventListener('click', function () { exec(i); });
      b.addEventListener('mouseenter', function () { setSel(i); });
      list.appendChild(b);
    });
  }

  function exec(i) {
    var it = items[i];
    if (!it) return;
    window.closeCmdK();
    it.run();
  }

  window.openCmdK = function () {
    if (!scrim) return;
    scrim.hidden = false;
    input.value = '';
    render('');
    setTimeout(function () { input.focus(); }, 20);
  };

  window.closeCmdK = function () {
    if (scrim) scrim.hidden = true;
  };

  if (input) {
    input.addEventListener('input', function () { render(input.value); });
    input.addEventListener('keydown', function (ev) {
      if (ev.key === 'ArrowDown') { ev.preventDefault(); setSel(Math.min(sel + 1, items.length - 1)); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); setSel(Math.max(sel - 1, 0)); }
      else if (ev.key === 'Enter') { ev.preventDefault(); exec(sel); }
      else if (ev.key === 'Escape') { ev.preventDefault(); window.closeCmdK(); }
    });
  }

  /* 全局快捷键：⌘K/Ctrl+K 面板，/ 聚焦当前视图搜索框，Esc 逐层关闭 */
  document.addEventListener('keydown', function (ev) {
    var k = ev.key;
    if ((ev.metaKey || ev.ctrlKey) && (k === 'k' || k === 'K')) {
      ev.preventDefault();
      if (scrim && scrim.hidden) window.openCmdK(); else window.closeCmdK();
      return;
    }
    if (k === 'Escape') {
      if (scrim && !scrim.hidden) { window.closeCmdK(); return; }
      var md = document.getElementById('modal');
      if (md && md.style.display === 'block') { if (window.closeM) window.closeM(); return; }
      var lb = document.getElementById('lightbox');
      if (lb && lb.style.display === 'block') { lb.style.display = 'none'; return; }
      if (window.toggleSidebar) window.toggleSidebar(false);
      return;
    }
    if (k === '/' && !ev.metaKey && !ev.ctrlKey && !ev.altKey) {
      var tag = (ev.target && ev.target.tagName) || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      var v = document.querySelector('.view:not([hidden])');
      var f = v && v.querySelector('input[type="text"], input[type="search"], input:not([type])');
      if (f) { ev.preventDefault(); f.focus(); }
    }
  });

  /* 回到顶部 */
  var toTop = document.getElementById('toTop');
  function onScroll() {
    if (toTop) toTop.classList.toggle('on', window.scrollY > 420);
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  /* 代码块复制 */
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      try {
        var ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        var ok = document.execCommand('copy');
        document.body.removeChild(ta);
        if (ok) resolve(); else reject(new Error('copy failed'));
      } catch (e) { reject(e); }
    });
  }

  function addCopyButtons() {
    document.querySelectorAll('pre.code-block').forEach(function (el) {
      if (el.dataset.copyReady) return;
      el.dataset.copyReady = '1';
      var text = el.textContent;
      el.classList.add('copy-host');
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'copy-btn';
      btn.textContent = '复制';
      btn.setAttribute('aria-label', '复制代码');
      btn.addEventListener('click', function () {
        copyText(text).then(function () { window.toast('已复制到剪贴板'); })
          .catch(function () { window.toast('复制失败，请手动选择', 'err'); });
      });
      el.appendChild(btn);
    });
  }

  /* KPI 数字滚动：只在纯数字节点上跑，结束后回写原始文本 */
  function animateNumbers() {
    var els = document.querySelectorAll('.stat b, .ops-kpi b, .stat-v');
    Array.prototype.forEach.call(els, function (el) {
      if (el.dataset.counted || !el.isConnected) return;
      var raw = (el.textContent || '').trim();
      var m = raw.match(/^([^\d]*)(\d[\d,]*)([\s\S]*)$/);
      if (!m) return;
      var target = parseInt(m[2].replace(/,/g, ''), 10);
      if (!isFinite(target) || target <= 0 || target > 999999) return;
      el.dataset.counted = '1';
      var prefix = m[1], suffix = m[3];
      var start = performance.now(), dur = 520;
      function tick(now) {
        if (!el.isConnected) return;
        var p = Math.min(1, (now - start) / dur);
        var eased = 1 - Math.pow(1 - p, 3);
        if (p < 1) {
          el.textContent = prefix + Math.round(target * eased).toLocaleString('en') + suffix;
          requestAnimationFrame(tick);
        } else {
          el.textContent = raw;
        }
      }
      requestAnimationFrame(tick);
    });
  }

  var pending = null;
  function schedule() {
    if (pending) return;
    pending = setTimeout(function () {
      pending = null;
      addCopyButtons();
      animateNumbers();
    }, 110);
  }

  var views = document.querySelector('.views');
  if (views && window.MutationObserver) {
    new MutationObserver(schedule).observe(views, { childList: true, subtree: true });
  }
  window.addEventListener('hashchange', schedule);
  schedule();
})();
