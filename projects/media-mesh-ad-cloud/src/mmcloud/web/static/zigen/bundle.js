/* @ds-bundle: {"format":4,"namespace":"Zigen","components":[{"name":"Button"},{"name":"SegmentedButton"},{"name":"Link"},{"name":"Menu"},{"name":"Input"},{"name":"Select"},{"name":"ComboBox"},{"name":"DatePicker"},{"name":"TimePicker"},{"name":"ColorPicker"},{"name":"CopyField"},{"name":"StepInput"},{"name":"MultiInput"},{"name":"Checkbox"},{"name":"Radio"},{"name":"Switch"},{"name":"Slider"},{"name":"FileUploader"},{"name":"Wizard"},{"name":"FilterBar"},{"name":"FormLayout"},{"name":"Table"},{"name":"List"},{"name":"ObjectStatus"},{"name":"Counter"},{"name":"Tag"},{"name":"KpiTile"},{"name":"Timeline"},{"name":"Chart"},{"name":"WeekSchedule"},{"name":"LocationMap"},{"name":"Avatar"},{"name":"ProgressIndicator"},{"name":"MessageStrip"},{"name":"MessageToast"},{"name":"Dialog"},{"name":"Tooltip"},{"name":"Notifications"},{"name":"Skeleton"},{"name":"Comments"},{"name":"BusyIndicator"},{"name":"EmptyState"},{"name":"Shellbar"},{"name":"SideNavigation"},{"name":"Breadcrumb"},{"name":"Tabs"},{"name":"Pagination"},{"name":"Toolbar"},{"name":"Bar"},{"name":"ObjectHeader"},{"name":"DetailPanel"},{"name":"Card"},{"name":"Panel"}]} */
(function () {
  var P = {
    check: '<path d="M5 12l5 5L20 7"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    'check-circle': '<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>',
    'x-circle': '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
    alert: '<path d="M12 3L2 20h20L12 3z"/><path d="M12 10v4M12 17v.01"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/>',
    'chevron-down': '<path d="M6 9l6 6 6-6"/>',
    'chevron-left': '<path d="M15 6l-6 6 6 6"/>',
    'chevron-right': '<path d="M9 6l6 6-6 6"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
    bell: '<path d="M6 16v-5a6 6 0 0112 0v5l2 2H4l2-2z"/><path d="M10 20a2 2 0 004 0"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    minus: '<path d="M5 12h14"/>',
    filter: '<path d="M4 5h16l-6 8v6l-4-2v-4L4 5z"/>',
    refresh: '<path d="M20 12a8 8 0 11-2.34-5.66"/><path d="M20 4v5h-5"/>',
    download: '<path d="M12 4v12M7 11l5 5 5-5M5 20h14"/>',
    upload: '<path d="M12 20V8M7 13l5-5 5 5M5 4h14"/>',
    edit: '<path d="M4 20h4L19 9l-4-4L4 16v4z"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 00-1-1H5a1 1 0 00-1 1v10a1 1 0 001 1h3"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0116 0"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    more: '<path d="M5 12h.01M12 12h.01M19 12h.01"/>',
    bulb: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 00-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0012 3z"/>',
    calendar: '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M4 10h16M9 3v4M15 3v4"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    home: '<path d="M4 11l8-7 8 7"/><path d="M6 10v10h12V10"/>',
    pin: '<path d="M12 21s-6-5.5-6-11a6 6 0 0112 0c0 5.5-6 11-6 11z"/><circle cx="12" cy="10" r="2"/>',
    device: '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/>',
    layers: '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 13l9 5 9-5"/>',
    chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
    help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 015 .5c0 1.5-2.5 2-2.5 3.5M12 17v.01"/>',
    logout: '<path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h11"/>',
    file: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>'
  };

  function icon(name, opts) {
    var body = P[name];
    if (!body) return '';
    var size = opts && opts.large ? ' zg-icon--l' : '';
    return '<svg class="zg-icon' + size + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + body + '</svg>';
  }
  function all(root, sel) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function once(el, key) { if (el['_zg_' + key]) return false; el['_zg_' + key] = true; return true; }

  /* Replace every <span data-zg-icon="name"> under root with its SVG. */
  function renderIcons(root) {
    all(root, '[data-zg-icon]').forEach(function (n) {
      n.innerHTML = icon(n.getAttribute('data-zg-icon'), { large: n.hasAttribute('data-zg-large') });
      n.style.display = 'inline-flex';
    });
  }

  /* Switch: keep the 「オン／オフ」 label beside the track in sync. */
  function initSwitches(root) {
    all(root, '.zg-switch input').forEach(function (input) {
      if (!once(input, 'sw')) return;
      var state = input.closest('.zg-switch').querySelector('.zg-switch__state');
      function sync() { if (state) state.textContent = input.checked ? 'オン' : 'オフ'; }
      input.addEventListener('change', sync);
      sync();
    });
  }

  /* Tabs: role="tablist" with buttons role="tab" aria-controls -> panels role="tabpanel". */
  function initTabs(root) {
    all(root, '.zg-tabs[role="tablist"]').forEach(function (list) {
      if (!once(list, 'tabs')) return;
      var tabs = all(list, '[role="tab"]');
      function select(tab) {
        tabs.forEach(function (t) {
          var on = t === tab;
          t.setAttribute('aria-selected', on ? 'true' : 'false');
          t.tabIndex = on ? 0 : -1;
          var panel = document.getElementById(t.getAttribute('aria-controls'));
          if (panel) panel.hidden = !on;
        });
      }
      tabs.forEach(function (t) {
        t.addEventListener('click', function () { select(t); });
        t.addEventListener('keydown', function (e) {
          var k = tabs.indexOf(t);
          if (e.key === 'ArrowRight') k = (k + 1) % tabs.length; else if (e.key === 'ArrowLeft') k = (k - 1 + tabs.length) % tabs.length; else return;
          e.preventDefault(); select(tabs[k]); tabs[k].focus();
        });
      });
    });
  }

  /* Dialog: open/close a .zg-dialog element; Escape closes; focus returns to the opener. */
  var lastOpener = null;
  var Dialog = {
    open: function (el) {
      lastOpener = document.activeElement;
      el.hidden = false;
      var f = el.querySelector('[autofocus], button, input, select, textarea');
      if (f) f.focus();
      el._esc = function (e) { if (e.key === 'Escape') Dialog.close(el); };
      document.addEventListener('keydown', el._esc);
    },
    close: function (el) {
      el.hidden = true;
      document.removeEventListener('keydown', el._esc);
      if (lastOpener && lastOpener.focus) lastOpener.focus();
    }
  };

  /* Popover: a [data-zg-popover-trigger] button toggles the .zg-popover__body in the same .zg-popover. */
  function closeAllPopovers(except) {
    all(document, '.zg-popover__body').forEach(function (b) {
      if (b === except || b.hasAttribute('data-zg-static')) return;
      if (!b.hidden) { b.hidden = true; var t = b.parentNode.querySelector('[data-zg-popover-trigger]'); if (t) t.setAttribute('aria-expanded', 'false'); }
    });
  }
  function initPopovers(root) {
    all(root, '[data-zg-popover-trigger]').forEach(function (t) {
      if (!once(t, 'pop')) return;
      var body = t.closest('.zg-popover').querySelector('.zg-popover__body');
      t.setAttribute('aria-expanded', body.hidden ? 'false' : 'true');
      t.addEventListener('click', function (e) {
        e.stopPropagation();
        var open = body.hidden;
        closeAllPopovers(body);
        body.hidden = !open;
        t.setAttribute('aria-expanded', open ? 'true' : 'false');
        if (open) { var f = body.querySelector('[aria-selected="true"], button, input'); if (f) f.focus(); }
      });
    });
    if (once(document, 'popdoc')) {
      document.addEventListener('click', function (e) { if (!e.target.closest('.zg-popover')) closeAllPopovers(); });
      document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeAllPopovers(); });
    }
  }

  /* Menu: items close the menu after choosing; ArrowUp/Down move between items. */
  function initMenus(root) {
    all(root, '.zg-menu').forEach(function (menu) {
      if (!once(menu, 'menu')) return;
      var items = all(menu, '.zg-menu__item');
      items.forEach(function (it, i) {
        it.addEventListener('keydown', function (e) {
          if (e.key === 'ArrowDown') { e.preventDefault(); items[(i + 1) % items.length].focus(); }
          if (e.key === 'ArrowUp') { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
        });
        it.addEventListener('click', function () {
          var body = menu.closest('.zg-popover__body');
          if (body && !body.hasAttribute('data-zg-static')) { body.hidden = true; var t = body.parentNode.querySelector('[data-zg-popover-trigger]'); if (t) { t.setAttribute('aria-expanded', 'false'); t.focus(); } }
        });
      });
    });
  }

  /* DatePicker: .zg-date-picker holding an input (YYYY/MM/DD) and a popover with an empty .zg-calendar. */
  var DOW = ['日', '月', '火', '水', '木', '金', '土'];
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function fmt(d) { return d.getFullYear() + '/' + pad(d.getMonth() + 1) + '/' + pad(d.getDate()); }
  function parse(s) { var m = /^(\d{4})[\/-](\d{1,2})[\/-](\d{1,2})$/.exec((s || '').trim()); if (!m) return null; var d = new Date(+m[1], +m[2] - 1, +m[3]); return d.getMonth() === +m[2] - 1 ? d : null; }
  function same(a, b) { return a && b && a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate(); }
  function renderCalendar(cal, view, selected, onPick) {
    var today = new Date();
    var y = view.getFullYear(), m = view.getMonth();
    var first = new Date(y, m, 1), start = new Date(y, m, 1 - first.getDay());
    var h = '<div class="zg-calendar__header"><button type="button" class="zg-button zg-button--transparent zg-button--icon zg-button--compact" data-nav="-1" aria-label="前の月">' + icon('chevron-left') + '</button>' +
      '<span class="zg-calendar__title" aria-live="polite">' + y + '年' + (m + 1) + '月</span>' +
      '<button type="button" class="zg-button zg-button--transparent zg-button--icon zg-button--compact" data-nav="1" aria-label="次の月">' + icon('chevron-right') + '</button></div>' +
      '<div class="zg-calendar__grid" role="grid">';
    DOW.forEach(function (d) { h += '<span class="zg-calendar__dow" role="columnheader">' + d + '</span>'; });
    for (var i = 0; i < 42; i++) {
      var d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      var c = 'zg-calendar__day' + (d.getMonth() !== m ? ' zg-calendar__day--other' : '') + (d.getDay() === 0 || d.getDay() === 6 ? ' zg-calendar__day--weekend' : '') + (same(d, today) ? ' zg-calendar__day--today' : '');
      var sel = same(d, selected);
      h += '<button type="button" role="gridcell" class="' + c + '" data-date="' + fmt(d) + '" aria-selected="' + (sel ? 'true' : 'false') + '" aria-label="' + (d.getMonth() + 1) + '月' + d.getDate() + '日" tabindex="' + (sel || (!selected && same(d, today)) ? 0 : -1) + '">' + d.getDate() + '</button>';
    }
    h += '</div><div class="zg-calendar__footer"><button type="button" class="zg-button zg-button--compact" data-today>今日</button></div>';
    cal.innerHTML = h;
    cal.querySelectorAll('[data-nav]').forEach(function (b) { b.addEventListener('click', function (e) { e.stopPropagation(); renderCalendar(cal, new Date(y, m + +b.getAttribute('data-nav'), 1), selected, onPick); }); });
    cal.querySelectorAll('[data-date]').forEach(function (b) { b.addEventListener('click', function () { onPick(parse(b.getAttribute('data-date'))); }); });
    cal.querySelector('[data-today]').addEventListener('click', function () { onPick(new Date()); });
  }
  function initDatePickers(root) {
    all(root, '.zg-date-picker').forEach(function (dp) {
      if (!once(dp, 'dp')) return;
      var input = dp.querySelector('.zg-input'), cal = dp.querySelector('.zg-calendar'), body = dp.querySelector('.zg-popover__body'), trig = dp.querySelector('[data-zg-popover-trigger]');
      function draw() { var s = parse(input.value); renderCalendar(cal, s || new Date(), s, pick); }
      function pick(d) { input.value = fmt(d); input.dispatchEvent(new Event('change', { bubbles: true })); if (!body.hasAttribute('data-zg-static')) { body.hidden = true; trig.setAttribute('aria-expanded', 'false'); trig.focus(); } else draw(); }
      trig.addEventListener('click', draw);
      input.addEventListener('change', function () { var g = dp.querySelector('.zg-input-group'); var bad = input.value && !parse(input.value); g.classList.toggle('zg-input-group--error', !!bad); input.setAttribute('aria-invalid', bad ? 'true' : 'false'); });
      draw();
    });
  }

  /* StepInput: − / ＋ buttons step the number input inside, respecting min/max/step. */
  function initStepInputs(root) {
    all(root, '.zg-step-input').forEach(function (s) {
      if (!once(s, 'step')) return;
      var input = s.querySelector('input'), btns = s.querySelectorAll('.zg-step-input__button');
      function sync() { var v = +input.value, min = input.min === '' ? -Infinity : +input.min, max = input.max === '' ? Infinity : +input.max; btns[0].disabled = v <= min; btns[1].disabled = v >= max; }
      function step(dir) { var st = +(input.step || 1), v = (+input.value || 0) + dir * st, min = input.min === '' ? -Infinity : +input.min, max = input.max === '' ? Infinity : +input.max; input.value = Math.min(max, Math.max(min, Math.round(v / st) * st)); input.dispatchEvent(new Event('change', { bubbles: true })); sync(); }
      btns[0].addEventListener('click', function () { step(-1); });
      btns[1].addEventListener('click', function () { step(1); });
      input.addEventListener('input', sync);
      sync();
    });
  }

  /* SegmentedButton: exactly one item pressed. */
  function initSegmented(root) {
    all(root, '.zg-segmented').forEach(function (g) {
      if (!once(g, 'seg')) return;
      var items = all(g, '.zg-segmented__item');
      items.forEach(function (it) { it.addEventListener('click', function () { items.forEach(function (o) { o.setAttribute('aria-pressed', o === it ? 'true' : 'false'); }); }); });
    });
  }

  /* MultiInput: Enter adds a token, the token's × removes it, Backspace on an empty field removes the last. */
  function tokenHtml(text) { return '<span class="zg-token"><span>' + text.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }) + '</span><button type="button" class="zg-token__close" aria-label="' + text.replace(/"/g, '') + ' を外す">' + icon('x') + '</button></span>'; }
  function initMultiInputs(root) {
    all(root, '.zg-multi-input').forEach(function (mi) {
      if (!once(mi, 'mi')) return;
      var field = mi.querySelector('.zg-multi-input__field');
      mi.addEventListener('click', function (e) { var c = e.target.closest('.zg-token__close'); if (c) { c.closest('.zg-token').remove(); field.focus(); } else if (e.target === mi) field.focus(); });
      field.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && field.value.trim()) { e.preventDefault(); field.insertAdjacentHTML('beforebegin', tokenHtml(field.value.trim())); field.value = ''; }
        if (e.key === 'Backspace' && !field.value) { var t = mi.querySelectorAll('.zg-token'); if (t.length) t[t.length - 1].remove(); }
      });
    });
  }

  /* FileUploader: the button opens the hidden file input; the name box shows the chosen file. */
  function initFileUploaders(root) {
    all(root, '.zg-file-uploader').forEach(function (f) {
      if (!once(f, 'fu')) return;
      var input = f.querySelector('input[type="file"]'), name = f.querySelector('.zg-file-uploader__name'), btn = f.querySelector('.zg-button'), empty = name.textContent;
      btn.addEventListener('click', function () { input.click(); });
      input.addEventListener('change', function () { var n = Array.prototype.map.call(input.files, function (x) { return x.name; }).join('、'); name.textContent = n || empty; name.classList.toggle('zg-file-uploader__name--filled', !!n); });
    });
    all(root, '.zg-file-drop').forEach(function (d) {
      if (!once(d, 'drop')) return;
      ['dragenter', 'dragover'].forEach(function (ev) { d.addEventListener(ev, function (e) { e.preventDefault(); d.classList.add('zg-file-drop--active'); }); });
      ['dragleave', 'drop'].forEach(function (ev) { d.addEventListener(ev, function (e) { e.preventDefault(); d.classList.remove('zg-file-drop--active'); }); });
    });
  }

  /* Slider: mirror the value into .zg-slider__value (with data-unit). */
  function initSliders(root) {
    all(root, '.zg-slider').forEach(function (s) {
      if (!once(s, 'sl')) return;
      var input = s.querySelector('input[type="range"]'), out = s.querySelector('.zg-slider__value');
      function sync() { var min = +input.min || 0, max = input.max === '' ? 100 : +input.max; input.style.setProperty('--zg-fill', ((input.value - min) / (max - min) * 100) + '%'); if (out) out.textContent = input.value + (out.getAttribute('data-unit') || ''); }
      input.addEventListener('input', sync); sync();
    });
  }

  /* MessageToast: Zigen.toast('保存しました') shows a short message at the bottom center for 3 seconds. */
  function toast(text, opts) {
    var region = document.querySelector('.zg-toast-region:not(.zg-toast-region--inline)');
    if (!region) { region = document.createElement('div'); region.className = 'zg-toast-region zg-root'; region.setAttribute('role', 'status'); region.setAttribute('aria-live', 'polite'); document.body.appendChild(region); }
    var t = document.createElement('div');
    t.className = 'zg-toast';
    t.textContent = text;
    region.appendChild(t);
    setTimeout(function () { t.remove(); }, (opts && opts.duration) || 3000);
    return t;
  }

  /* ComboBox: typing filters the options; ↑↓ move, Enter picks, Esc closes. Options: <li class="zg-combobox__option" role="option" data-value>. */
  function initComboBoxes(root) {
    all(root, '.zg-combobox').forEach(function (cb) {
      if (!once(cb, 'cb')) return;
      var input = cb.querySelector('.zg-input'), body = cb.querySelector('.zg-popover__body'), trig = cb.querySelector('[data-zg-popover-trigger]');
      var opts = all(cb, '.zg-combobox__option'), empty = cb.querySelector('.zg-combobox__empty'), active = -1;
      opts.forEach(function (o) { o._label = o.querySelector('.zg-combobox__text') || o; o._raw = o._label.textContent; });
      function visible() { return opts.filter(function (o) { return !o.hidden; }); }
      function setActive(i) { var v = visible(); opts.forEach(function (o) { o.classList.remove('zg-combobox__option--active'); }); active = i; if (v[i]) { v[i].classList.add('zg-combobox__option--active'); v[i].scrollIntoView({ block: 'nearest' }); input.setAttribute('aria-activedescendant', v[i].id || ''); } }
      function filter() {
        var q = input.value.trim().toLowerCase(), n = 0;
        opts.forEach(function (o) {
          var hit = !q || o._raw.toLowerCase().indexOf(q) >= 0; o.hidden = !hit; if (hit) n++;
          if (hit && q) { var i = o._raw.toLowerCase().indexOf(q); o._label.innerHTML = ''; o._label.appendChild(document.createTextNode(o._raw.slice(0, i))); var m = document.createElement('mark'); m.textContent = o._raw.slice(i, i + q.length); o._label.appendChild(m); o._label.appendChild(document.createTextNode(o._raw.slice(i + q.length))); } else { o._label.textContent = o._raw; }
        });
        if (empty) empty.hidden = n > 0;
        setActive(n ? 0 : -1);
      }
      function open() { if (body.hidden && !body.hasAttribute('data-zg-static')) { closeAllPopovers(body); body.hidden = false; if (trig) trig.setAttribute('aria-expanded', 'true'); input.setAttribute('aria-expanded', 'true'); } }
      function close() { if (!body.hasAttribute('data-zg-static')) { body.hidden = true; if (trig) trig.setAttribute('aria-expanded', 'false'); input.setAttribute('aria-expanded', 'false'); } }
      function pick(o) { opts.forEach(function (x) { x.setAttribute('aria-selected', x === o ? 'true' : 'false'); }); input.value = o._raw; input.setAttribute('data-value', o.getAttribute('data-value') || o._raw); input.dispatchEvent(new Event('change', { bubbles: true })); close(); filter(); opts.forEach(function (x) { x.hidden = false; x._label.textContent = x._raw; }); if (empty) empty.hidden = true; }
      input.addEventListener('input', function () { open(); filter(); });
      input.addEventListener('focus', open);
      input.addEventListener('keydown', function (e) {
        var v = visible();
        if (e.key === 'ArrowDown') { e.preventDefault(); open(); setActive(Math.min(v.length - 1, active + 1)); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(Math.max(0, active - 1)); }
        else if (e.key === 'Enter' && v[active]) { e.preventDefault(); pick(v[active]); }
        else if (e.key === 'Escape') { close(); }
      });
      opts.forEach(function (o) { o.addEventListener('mousedown', function (e) { e.preventDefault(); pick(o); }); });
    });
  }

  /* TimePicker: .zg-time-picker with an input (HH:MM) and a popover holding an empty .zg-time (data-minute-step, default 5). */
  function initTimePickers(root) {
    all(root, '.zg-time-picker').forEach(function (tp) {
      if (!once(tp, 'tp')) return;
      var input = tp.querySelector('.zg-input'), t = tp.querySelector('.zg-time'), stepM = +(t.getAttribute('data-minute-step') || 5);
      function cur() { var m = /^(\d{1,2}):(\d{2})$/.exec(input.value.trim()); return m ? [+m[1], +m[2]] : [null, null]; }
      function col(label, max, step, sel, key) {
        var h = '<div class="zg-time__column"><span class="zg-time__label">' + label + '</span><div class="zg-time__list" role="listbox" aria-label="' + label + '">';
        for (var i = 0; i < max; i += step) h += '<button type="button" role="option" class="zg-time__item" data-' + key + '="' + i + '" aria-selected="' + (i === sel ? 'true' : 'false') + '">' + pad(i) + '</button>';
        return h + '</div></div>';
      }
      function draw() {
        var c = cur();
        t.innerHTML = col('時', 24, 1, c[0], 'h') + '<span class="zg-time__sep">:</span>' + col('分', 60, stepM, c[1], 'm');
        all(t, '.zg-time__item').forEach(function (b) {
          b.addEventListener('click', function (e) {
            e.stopPropagation();
            var c2 = cur(), h = c2[0] === null ? 9 : c2[0], m = c2[1] === null ? 0 : c2[1];
            if (b.hasAttribute('data-h')) h = +b.getAttribute('data-h'); else m = +b.getAttribute('data-m');
            input.value = pad(h) + ':' + pad(m); input.dispatchEvent(new Event('change', { bubbles: true })); draw();
          });
        });
        all(t, '[aria-selected="true"]').forEach(function (b) { b.parentNode.scrollTop = b.offsetTop - b.parentNode.clientHeight / 2 + 23; });
      }
      var trig = tp.querySelector('[data-zg-popover-trigger]'); if (trig) trig.addEventListener('click', function () { setTimeout(draw, 0); });
      input.addEventListener('change', function () { var g = tp.querySelector('.zg-input-group'), bad = input.value && cur()[0] === null; g.classList.toggle('zg-input-group--error', !!bad); input.setAttribute('aria-invalid', bad ? 'true' : 'false'); });
      draw();
    });
  }

  /* Wizard: [data-wizard-next] / [data-wizard-back] move between steps; panels are [data-wizard-panel] in step order. */
  function initWizards(root) {
    all(root, '.zg-wizard').forEach(function (w) {
      if (!once(w, 'wz')) return;
      var steps = all(w, '.zg-wizard__step'), panels = all(w, '[data-wizard-panel]'), next = w.querySelector('[data-wizard-next]'), back = w.querySelector('[data-wizard-back]');
      var idx = Math.max(0, steps.findIndex(function (s) { return s.getAttribute('aria-current') === 'step'; }));
      function go(i) {
        idx = Math.max(0, Math.min(steps.length - 1, i));
        steps.forEach(function (s, k) {
          s.classList.toggle('zg-wizard__step--done', k < idx);
          if (k === idx) s.setAttribute('aria-current', 'step'); else s.removeAttribute('aria-current');
          var ind = s.querySelector('.zg-wizard__indicator'); ind.innerHTML = k < idx ? icon('check') : String(k + 1);
        });
        panels.forEach(function (p, k) { p.hidden = k !== idx; });
        if (back) back.hidden = idx === 0;
        if (next) next.textContent = idx === steps.length - 1 ? (next.getAttribute('data-finish-label') || '完了') : '次へ';
      }
      if (next) next.addEventListener('click', function () { if (idx < steps.length - 1) go(idx + 1); });
      if (back) back.addEventListener('click', function () { go(idx - 1); });
      go(idx);
    });
  }

  /* DetailPanel: Zigen.DetailPanel.open(el) / close(el). [data-zg-detail-close] inside closes it. */
  var DetailPanel = {
    open: function (el) { el.hidden = false; el._opener = document.activeElement; var h = el.querySelector('.zg-detail__title'); if (h) { h.tabIndex = -1; h.focus(); } },
    close: function (el) { el.hidden = true; if (el._opener && el._opener.focus) el._opener.focus(); }
  };
  function initDetailPanels(root) {
    all(root, '[data-zg-detail-close]').forEach(function (b) { if (!once(b, 'dc')) return; b.addEventListener('click', function () { DetailPanel.close(b.closest('.zg-detail')); }); });
  }

  /* Chart: Zigen.chart(el, {type:'bar'|'line', title, unit, labels:[...], series:[{name, values:[...]}]}).
     Colors follow series order (chart-1..5), never rank. One y-axis. Hover tooltip + a table view are built in. */
  function niceMax(v) { if (v <= 0) return 1; var p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p; return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p; }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function chart(el, cfg) {
    var type = cfg.type || 'bar', labels = cfg.labels, series = cfg.series.slice(0, 5), unit = cfg.unit || '';
    var fmt = function (v) { return Number(v).toLocaleString('ja-JP') + unit; };
    var W = el.clientWidth || 640, H = cfg.height || 220, L = 44, R = 8, T = 8, B = 28, pw = W - L - R, ph = H - T - B;
    var max = niceMax(Math.max.apply(null, series.map(function (s) { return Math.max.apply(null, s.values); })));
    var y = function (v) { return T + ph - (v / max) * ph; }, n = labels.length, band = pw / n;
    var multi = series.length > 1;
    var h = '<div class="zg-chart__head">' + (cfg.title ? '<h3 class="zg-chart__title">' + esc(cfg.title) + '</h3>' : '') +
      (multi ? '<ul class="zg-chart__legend">' + series.map(function (s, i) { return '<li><span class="zg-chart__key' + (type === 'line' ? ' zg-chart__key--line' : '') + '" style="background:var(--chart-' + (i + 1) + ')"></span>' + esc(s.name) + '</li>'; }).join('') + '</ul>' : '') + '</div>';
    h += '<svg viewBox="0 0 ' + W + ' ' + H + '" height="' + H + '" role="img" aria-label="' + esc(cfg.title || 'グラフ') + '">';
    var nt = (max / 4) % 1 === 0 ? 4 : 5; for (var g = 0; g <= nt; g++) { var gv = max * g / nt, gy = y(gv); h += '<line class="grid" x1="' + L + '" x2="' + (W - R) + '" y1="' + gy + '" y2="' + gy + '"/><text class="axis" x="' + (L - 8) + '" y="' + (gy + 4) + '" text-anchor="end">' + Number(gv).toLocaleString('ja-JP') + '</text>'; }
    var step = Math.ceil(n / Math.max(1, Math.floor(pw / 48)));
    labels.forEach(function (lb, i) { if (i % step === 0 || i === n - 1) h += '<text class="axis" x="' + (L + band * i + band / 2) + '" y="' + (H - 8) + '" text-anchor="middle">' + esc(lb) + '</text>'; });
    if (type === 'bar') {
      var gap = 2, inner = Math.min(band * 0.7, 48 * series.length), bw = (inner - gap * (series.length - 1)) / series.length;
      labels.forEach(function (lb, i) {
        series.forEach(function (s, k) {
          var v = s.values[i], x = L + band * i + (band - inner) / 2 + k * (bw + gap), top = y(v), hgt = Math.max(0, T + ph - top), r = Math.min(4, bw / 2, hgt);
          h += '<path class="bar s' + (k + 1) + '" data-i="' + i + '" d="M' + x + ',' + (T + ph) + 'V' + (top + r) + 'Q' + x + ',' + top + ' ' + (x + r) + ',' + top + 'H' + (x + bw - r) + 'Q' + (x + bw) + ',' + top + ' ' + (x + bw) + ',' + (top + r) + 'V' + (T + ph) + 'Z"/>';
        });
      });
    } else {
      series.forEach(function (s, k) {
        h += '<path class="line s' + (k + 1) + '" d="' + s.values.map(function (v, i) { return (i ? 'L' : 'M') + (L + band * i + band / 2) + ',' + y(v); }).join('') + '"/>';
        var last = s.values.length - 1;
        h += '<circle class="dot s' + (k + 1) + '" cx="' + (L + band * last + band / 2) + '" cy="' + y(s.values[last]) + '" r="4"/>';
        if (series.length <= 4) h += '<text class="label" x="' + (L + band * last + band / 2) + '" y="' + (y(s.values[last]) - 10) + '" text-anchor="end">' + fmt(s.values[last]) + '</text>';
      });
      h += '<line class="cross" y1="' + T + '" y2="' + (T + ph) + '" x1="-10" x2="-10" visibility="hidden"/><g class="hover-dots"></g>';
    }
    labels.forEach(function (lb, i) { h += '<rect class="hit" data-i="' + i + '" x="' + (L + band * i) + '" y="' + T + '" width="' + band + '" height="' + ph + '"/>'; });
    h += '</svg><div class="zg-chart__tip" hidden></div>';
    h += '<details class="zg-chart__table"><summary>表で見る</summary><div class="zg-table-wrap"><table class="zg-table zg-table--compact"><thead><tr><th></th>' + series.map(function (s) { return '<th class="zg-table__cell--number">' + esc(s.name) + '</th>'; }).join('') + '</tr></thead><tbody>' +
      labels.map(function (lb, i) { return '<tr><td>' + esc(lb) + '</td>' + series.map(function (s) { return '<td class="zg-table__cell--number">' + fmt(s.values[i]) + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div></details>';
    el.classList.add('zg-chart'); el.innerHTML = h;
    var svg = el.querySelector('svg'), tip = el.querySelector('.zg-chart__tip'), cross = el.querySelector('.cross'), hd = el.querySelector('.hover-dots');
    function show(i, evt) {
      tip.innerHTML = '<b>' + esc(labels[i]) + '</b>' + series.map(function (s, k) { return '<span><i class="zg-chart__key" style="background:var(--chart-' + (k + 1) + ')"></i>' + esc(s.name) + '<em>' + fmt(s.values[i]) + '</em></span>'; }).join('');
      tip.hidden = false;
      var box = el.getBoundingClientRect(), cx = L + band * i + band / 2, sx = cx * (svg.getBoundingClientRect().width / W);
      var left = sx + 12; if (left + tip.offsetWidth > box.width) left = sx - tip.offsetWidth - 12;
      tip.style.left = left + 'px'; tip.style.top = (svg.offsetTop + 8) + 'px';
      if (type === 'bar') all(el, '.bar').forEach(function (b) { b.classList.toggle('dim', +b.getAttribute('data-i') !== i); });
      else { cross.setAttribute('x1', cx); cross.setAttribute('x2', cx); cross.setAttribute('visibility', 'visible'); hd.innerHTML = series.map(function (s, k) { return '<circle class="dot s' + (k + 1) + '" cx="' + cx + '" cy="' + y(s.values[i]) + '" r="4"/>'; }).join(''); }
    }
    function hide() { tip.hidden = true; all(el, '.bar').forEach(function (b) { b.classList.remove('dim'); }); if (cross) cross.setAttribute('visibility', 'hidden'); if (hd) hd.innerHTML = ''; }
    all(el, '.hit').forEach(function (r) { r.addEventListener('mouseenter', function () { show(+r.getAttribute('data-i')); }); });
    svg.addEventListener('mouseleave', hide);
    el._zgShow = show; el._zgHide = hide;
    return el;
  }
  function initCharts(root) {
    all(root, '[data-zg-chart]').forEach(function (el) { if (!once(el, 'chart')) return; try { chart(el, JSON.parse(el.getAttribute('data-zg-chart'))); } catch (e) { el.textContent = 'グラフのデータを読めませんでした'; } });
  }

  /* ColorPicker: swatches [data-color][data-name] + hex input update the preview; emits 'change' on the root with detail.color. */
  function initColorPickers(root) {
    all(root, '.zg-color-picker').forEach(function (cp) {
      if (!once(cp, 'cp')) return;
      var prev = cp.querySelector('.zg-color-picker__preview'), hex = cp.querySelector('.zg-color-picker__hex'), name = cp.querySelector('.zg-color-picker__name'), sw = all(cp, '.zg-swatch');
      function set(c, nm, from) {
        if (!/^#[0-9a-fA-F]{6}$/.test(c)) { hex.closest('.zg-input-group, .zg-input') && hex.classList.add('zg-input--error'); return; }
        hex.classList.remove('zg-input--error'); prev.style.background = c; if (from !== 'hex') hex.value = c.toUpperCase();
        var hit = null; sw.forEach(function (b) { var on = b.getAttribute('data-color').toLowerCase() === c.toLowerCase(); b.setAttribute('aria-pressed', on ? 'true' : 'false'); if (on) hit = b; });
        if (name) name.textContent = hit ? hit.getAttribute('data-name') : '任意の色';
        cp.dispatchEvent(new CustomEvent('change', { detail: { color: c.toUpperCase() } }));
      }
      sw.forEach(function (b) { b.style.background = b.getAttribute('data-color'); b.addEventListener('click', function () { set(b.getAttribute('data-color'), b.getAttribute('data-name')); }); });
      hex.addEventListener('change', function () { var v = hex.value.trim(); if (v[0] !== '#') v = '#' + v; set(v, null, 'hex'); });
      set(hex.value || sw[0].getAttribute('data-color'));
    });
  }

  /* CopyField: the button copies the input value and shows a toast. */
  function initCopyFields(root) {
    all(root, '.zg-copy-field').forEach(function (f) {
      if (!once(f, 'copy')) return;
      var input = f.querySelector('.zg-input'), btn = f.querySelector('.zg-input-group__addon');
      btn.addEventListener('click', function () {
        var done = function () { btn.innerHTML = icon('check'); btn.classList.add('zg-copy-field__done'); toast('コピーしました'); setTimeout(function () { btn.innerHTML = icon('copy'); btn.classList.remove('zg-copy-field__done'); }, 1500); };
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(input.value).then(done, function () { input.select(); }); else { input.select(); }
      });
    });
  }

  /* Map: pins are toggle buttons; pressing one un-presses the others and emits 'select' on the map with detail.id. */
  function initMaps(root) {
    all(root, '.zg-map').forEach(function (m) {
      if (!once(m, 'map')) return;
      var pins = all(m, '.zg-map__pin');
      pins.forEach(function (p) { p.addEventListener('click', function () { pins.forEach(function (o) { o.setAttribute('aria-pressed', o === p ? 'true' : 'false'); }); m.dispatchEvent(new CustomEvent('select', { detail: { id: p.getAttribute('data-id') } })); }); });
    });
  }

  /* Comments: the send button (or Ctrl+Enter) emits 'submit' on .zg-comments with detail.text; the page appends the comment after saving it. */
  function initComments(root) {
    all(root, '.zg-comments').forEach(function (c) {
      if (!once(c, 'cm')) return;
      var ta = c.querySelector('.zg-textarea'), btn = c.querySelector('.zg-comments__input .zg-button');
      function send() { var t = ta.value.trim(); if (!t) return; c.dispatchEvent(new CustomEvent('submit', { detail: { text: t } })); ta.value = ''; }
      btn.addEventListener('click', send);
      ta.addEventListener('keydown', function (e) { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send(); } });
    });
  }

  function init(root) {
    renderIcons(root); initSwitches(root); initTabs(root); initPopovers(root); initMenus(root); initDatePickers(root);
    initStepInputs(root); initSegmented(root); initMultiInputs(root); initFileUploaders(root); initSliders(root);
    initComboBoxes(root); initTimePickers(root); initWizards(root); initDetailPanels(root);
    initCharts(root); initColorPickers(root); initCopyFields(root); initMaps(root); initComments(root);
  }

  var cls = function (c) { return { className: c }; };
  window.Zigen = {
    icon: icon,
    icons: Object.keys(P),
    renderIcons: renderIcons,
    init: init,
    toast: toast,
    chart: chart,
    Button: cls('zg-button'),
    SegmentedButton: { className: 'zg-segmented', init: initSegmented },
    Link: cls('zg-link'),
    Menu: { className: 'zg-menu', init: function (r) { initPopovers(r); initMenus(r); } },
    Input: cls('zg-input'),
    Select: cls('zg-select'),
    ComboBox: { className: 'zg-combobox', init: function (r) { initPopovers(r); initComboBoxes(r); } },
    TimePicker: { className: 'zg-time-picker', init: function (r) { initPopovers(r); initTimePickers(r); } },
    Wizard: { className: 'zg-wizard', init: initWizards },
    FilterBar: cls('zg-filter-bar'),
    FormLayout: cls('zg-form'),
    ColorPicker: { className: 'zg-color-picker', init: initColorPickers },
    CopyField: { className: 'zg-copy-field', init: initCopyFields },
    Chart: { className: 'zg-chart', render: chart, init: initCharts },
    WeekSchedule: cls('zg-schedule'),
    LocationMap: { className: 'zg-map', init: initMaps },
    Notifications: cls('zg-notifications'),
    Skeleton: cls('zg-skeleton'),
    Comments: { className: 'zg-comments', init: initComments },
    Tag: cls('zg-tag'),
    KpiTile: cls('zg-kpi'),
    Timeline: cls('zg-timeline'),
    Tooltip: cls('zg-tooltip'),
    ObjectHeader: cls('zg-object-header'),
    DetailPanel: { className: 'zg-detail', open: DetailPanel.open, close: DetailPanel.close, init: initDetailPanels },
    DatePicker: { className: 'zg-date-picker', init: function (r) { initPopovers(r); initDatePickers(r); }, format: fmt, parse: parse },
    StepInput: { className: 'zg-step-input', init: initStepInputs },
    MultiInput: { className: 'zg-multi-input', init: initMultiInputs },
    Checkbox: cls('zg-checkbox'),
    Radio: cls('zg-radio'),
    Switch: { className: 'zg-switch', init: initSwitches },
    Slider: { className: 'zg-slider', init: initSliders },
    FileUploader: { className: 'zg-file-uploader', init: initFileUploaders },
    Table: cls('zg-table'),
    List: cls('zg-list'),
    ObjectStatus: cls('zg-object-status'),
    Counter: cls('zg-counter'),
    Avatar: cls('zg-avatar'),
    ProgressIndicator: cls('zg-progress'),
    MessageStrip: cls('zg-message-strip'),
    MessageToast: { className: 'zg-toast', show: toast },
    Dialog: { className: 'zg-dialog', open: Dialog.open, close: Dialog.close },
    BusyIndicator: cls('zg-busy'),
    EmptyState: cls('zg-empty'),
    Shellbar: cls('zg-shellbar'),
    SideNavigation: cls('zg-side-nav'),
    Breadcrumb: cls('zg-breadcrumb'),
    Tabs: { className: 'zg-tabs', init: initTabs },
    Pagination: cls('zg-pagination'),
    Toolbar: cls('zg-toolbar'),
    Bar: cls('zg-bar'),
    Card: cls('zg-card'),
    Panel: cls('zg-panel')
  };
})();
