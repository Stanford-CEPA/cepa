// Mobile menu.
(function () {
  var b = document.querySelector('.menu-toggle'), n = document.getElementById('nav');
  if (!b || !n) return;
  b.addEventListener('click', function () {
    var open = n.classList.toggle('open');
    b.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
})();

// Publications filters. Works on the server-rendered list; state is kept in
// the URL (?faculty=...&type=...&from=...&keywords=...) so links can be shared.
(function () {
  var form = document.querySelector('.pub-filters');
  if (!form) return;
  var items = Array.prototype.slice.call(document.querySelectorAll('#pub-list .pub'));
  var shown = document.getElementById('pub-shown');
  var none = document.querySelector('.pub-none');
  items.forEach(function (li) { li._text = li.textContent.toLowerCase(); });

  var params = new URLSearchParams(location.search);
  ['faculty', 'type', 'from', 'keywords'].forEach(function (k) {
    if (params.get(k) && form.elements[k]) form.elements[k].value = params.get(k);
  });

  function apply() {
    var f = form.elements.faculty.value, t = form.elements.type.value,
        y = parseInt(form.elements.from.value, 10) || 0,
        words = form.elements.keywords.value.toLowerCase().split(/\s+/).filter(Boolean);
    var count = 0;
    items.forEach(function (li) {
      var ok = (!f || (' ' + li.dataset.faculty + ' ').indexOf(' ' + f + ' ') > -1) &&
               (!t || li.dataset.type === t) &&
               (!y || (parseInt(li.dataset.year, 10) || 0) >= y) &&
               words.every(function (w) { return li._text.indexOf(w) > -1; });
      li.hidden = !ok;
      if (ok) count++;
    });
    shown.textContent = count;
    none.hidden = count > 0;
    var q = new URLSearchParams();
    ['faculty', 'type', 'from', 'keywords'].forEach(function (k) { if (form.elements[k].value) q.set(k, form.elements[k].value); });
    history.replaceState(null, '', location.pathname + (q.toString() ? '?' + q : ''));
  }
  form.addEventListener('input', apply);
  form.addEventListener('change', apply);
  form.addEventListener('submit', function (e) { e.preventDefault(); });
  apply();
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
