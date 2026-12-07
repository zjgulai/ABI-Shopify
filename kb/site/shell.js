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
