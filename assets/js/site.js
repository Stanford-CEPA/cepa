// Mobile menu.
(function () {
  var b = document.querySelector('.menu-toggle'), n = document.getElementById('nav');
  if (!b || !n) return;
  b.addEventListener('click', function () {
    var open = n.classList.toggle('open');
    b.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
})();

// Publications: filters + pages. Every paper is in the HTML (for search
// engines and site search); the script shows the matches 24 at a time (12 rows of 2).
// State lives in the URL (?faculty=&type=&from=&keywords=&page=).
(function () {
  var form = document.querySelector('.pub-filters');
  if (!form) return;
  var PER = 24, KEYS = ['faculty', 'type', 'from', 'keywords'];
  var items = Array.prototype.slice.call(document.querySelectorAll('#pub-list .pub'));
  var count = document.getElementById('pub-count');
  var pager = document.querySelector('.pager');
  var none = document.querySelector('.pub-none');
  var list = document.getElementById('pub-list');
  items.forEach(function (li) { li._text = li.textContent.toLowerCase(); });

  var params = new URLSearchParams(location.search);
  KEYS.forEach(function (k) { if (params.get(k) && form.elements[k]) form.elements[k].value = params.get(k); });
  var page = parseInt(params.get('page'), 10) || 1;

  function matches() {
    var f = form.elements.faculty.value, t = form.elements.type.value,
        y = parseInt(form.elements.from.value, 10) || 0,
        words = form.elements.keywords.value.toLowerCase().split(/\s+/).filter(Boolean);
    return items.filter(function (li) {
      return (!f || (' ' + li.dataset.faculty + ' ').indexOf(' ' + f + ' ') > -1) &&
             (!t || li.dataset.type === t) &&
             (!y || (parseInt(li.dataset.year, 10) || 0) >= y) &&
             words.every(function (w) { return li._text.indexOf(w) > -1; });
    });
  }

  function link(n, label, cur, aria) {
    if (cur) return '<span class="pager-cur" aria-current="page">' + n + '</span>';
    return '<a href="?page=' + n + '" data-page="' + n + '"' + (aria ? ' aria-label="' + aria + '"' : '') + '>' + label + '</a>';
  }

  function render(push) {
    var hits = matches(), total = hits.length, pages = Math.max(1, Math.ceil(total / PER));
    if (page > pages) page = pages;
    var from = (page - 1) * PER, to = Math.min(from + PER, total);
    items.forEach(function (li) { li.hidden = true; });
    hits.slice(from, to).forEach(function (li) { li.hidden = false; });
    count.textContent = total ? 'Showing ' + (from + 1) + '–' + to + ' of ' + total + ' publications' : '0 publications';
    none.hidden = total > 0;

    var h = [];
    if (pages > 1) {
      if (page > 1) h.push(link(page - 1, '← Previous', false, 'Previous page'));
      var shown = {}, nums = [1, pages];
      for (var i = page - 2; i <= page + 2; i++) if (i > 0 && i <= pages) nums.push(i);
      nums.sort(function (a, b) { return a - b; });
      var last = 0;
      nums.forEach(function (n) {
        if (shown[n]) return; shown[n] = 1;
        if (n - last > 1) h.push('<span class="pager-gap">…</span>');
        h.push(link(n, n, n === page, 'Page ' + n)); last = n;
      });
      if (page < pages) h.push(link(page + 1, 'Next →', false, 'Next page'));
    }
    pager.innerHTML = h.join('');
    pager.hidden = pages < 2;

    var q = new URLSearchParams();
    KEYS.forEach(function (k) { if (form.elements[k].value) q.set(k, form.elements[k].value); });
    if (page > 1) q.set('page', page);
    var url = location.pathname + (q.toString() ? '?' + q : '');
    if (push) history.pushState(null, '', url); else history.replaceState(null, '', url);
  }

  function filtersChanged() { page = 1; render(); }
  form.addEventListener('input', filtersChanged);
  form.addEventListener('change', filtersChanged);
  form.addEventListener('submit', function (e) { e.preventDefault(); });
  pager.addEventListener('click', function (e) {
    var a = e.target.closest('a[data-page]');
    if (!a) return;
    e.preventDefault();
    page = parseInt(a.dataset.page, 10);
    render(true);
    count.scrollIntoView({ block: 'start' });
  });
  window.addEventListener('popstate', function () {
    var p = new URLSearchParams(location.search);
    KEYS.forEach(function (k) { form.elements[k].value = p.get(k) || ''; });
    page = parseInt(p.get('page'), 10) || 1;
    render();
  });
  render();
})();

// Copy citation.
document.addEventListener('click', function (e) {
  var b = e.target.closest('.copy');
  if (!b) return;
  var el = document.querySelector(b.dataset.copy);
  if (!el || !navigator.clipboard) return;
  navigator.clipboard.writeText(el.textContent.trim()).then(function () {
    var t = b.textContent; b.textContent = 'Copied'; setTimeout(function () { b.textContent = t; }, 1500);
  });
});

// Tabs: buttons switch panels; #alumni in the URL opens that tab.
document.querySelectorAll('[data-tabs]').forEach(function (box) {
  var tabs = Array.prototype.slice.call(box.querySelectorAll('[role=tab]'));
  function show(tab, focus) {
    tabs.forEach(function (t) {
      var on = t === tab;
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
    });
    if (focus) tab.focus();
  }
  tabs.forEach(function (t, i) {
    t.addEventListener('click', function () { show(t); history.replaceState(null, '', '#' + t.getAttribute('aria-controls')); });
    t.addEventListener('keydown', function (e) {
      var d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (d) { e.preventDefault(); show(tabs[(i + d + tabs.length) % tabs.length], true); }
    });
  });
  var start = tabs.filter(function (t) { return '#' + t.getAttribute('aria-controls') === location.hash; })[0] || tabs[0];
  show(start);
  box.classList.add('is-ready');
});
