(function () {
  'use strict';

  var config = window.__HOL_CONFIG__ || {};
  var siteKey = config.siteKey || 'houseandlife';
  var landingPath = window.location.pathname || '/house-and-life';
  var reduceMotion = false;
  try {
    reduceMotion = Boolean(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  } catch (e) { /* ignore */ }
  var scrollBehavior = reduceMotion ? 'auto' : 'smooth';

  function $(id) { return document.getElementById(id); }

  function storageGet(store, key) {
    try { return window[store].getItem(key); } catch (e) { return null; }
  }
  function storageSet(store, key, value) {
    try { window[store].setItem(key, value); } catch (e) { /* ignore */ }
  }
  function randomId(prefix) {
    try {
      if (window.crypto && window.crypto.randomUUID) return prefix + '_' + window.crypto.randomUUID();
    } catch (e) { /* ignore */ }
    return prefix + '_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 10);
  }

  var visitorId = storageGet('localStorage', 'hol_visitor_id');
  var isReturning = Boolean(visitorId);
  if (!visitorId) visitorId = randomId('holv');
  storageSet('localStorage', 'hol_visitor_id', visitorId);
  storageSet('localStorage', 'hol_last_visit', new Date().toISOString());

  var sessionId = storageGet('sessionStorage', 'hol_session_id');
  if (!sessionId) sessionId = randomId('hols');
  storageSet('sessionStorage', 'hol_session_id', sessionId);

  var UTM_KEYS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content'];
  var storedUtm = {};
  try {
    var parsedStored = JSON.parse(storageGet('sessionStorage', 'hol_utm') || '{}');
    if (parsedStored && typeof parsedStored === 'object') storedUtm = parsedStored;
  } catch (e) { storedUtm = {}; }
  try {
    var query = new URLSearchParams(window.location.search);
    var found = false;
    UTM_KEYS.forEach(function (key) {
      var value = query.get(key);
      if (value) { storedUtm[key] = value.slice(0, 128); found = true; }
    });
    if (found) storageSet('sessionStorage', 'hol_utm', JSON.stringify(storedUtm));
  } catch (e) { /* ignore */ }

  function utmPayload() {
    return {
      utm_source: storedUtm.utm_source || '',
      utm_medium: storedUtm.utm_medium || '',
      utm_campaign: storedUtm.utm_campaign || '',
      utm_content: storedUtm.utm_content || ''
    };
  }

  function eventBody(type, extra, metadata) {
    var utm = utmPayload();
    var body = {
      event_type: type,
      site_key: siteKey,
      entity_type: 'landing',
      entity_id: siteKey,
      page_path: landingPath,
      session_id: sessionId,
      visitor_id: visitorId,
      utm_source: utm.utm_source || undefined,
      utm_medium: utm.utm_medium || undefined,
      utm_campaign: utm.utm_campaign || undefined,
      metadata: Object.assign({
        is_returning: isReturning,
        referrer_host: document.referrer ? (function () {
          try { return new URL(document.referrer).hostname; } catch (e) { return ''; }
        })() : 'direct'
      }, metadata || {})
    };
    Object.keys(extra || {}).forEach(function (key) { body[key] = extra[key]; });
    return body;
  }

  function sendEvent(type, extra, metadata, useBeacon) {
    if (!config.eventApi) return;
    var body = eventBody(type, extra, metadata);
    try {
      if (useBeacon && navigator.sendBeacon) {
        var blob = new Blob([JSON.stringify(body)], { type: 'application/json' });
        if (navigator.sendBeacon(config.eventApi, blob)) return;
      }
    } catch (e) { /* fall through to fetch */ }
    try {
      fetch(config.eventApi, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        keepalive: true
      }).catch(function () { /* analytics must not break page */ });
    } catch (e) { /* ignore */ }
  }

  function copyText(text, done) {
    function fallback() {
      try {
        var area = document.createElement('textarea');
        area.value = text;
        area.setAttribute('readonly', '');
        area.style.position = 'fixed';
        area.style.top = '-1000px';
        area.style.opacity = '0';
        document.body.appendChild(area);
        area.focus();
        area.select();
        try { area.setSelectionRange(0, area.value.length); } catch (err) { /* ignore */ }
        var ok = document.execCommand('copy');
        document.body.removeChild(area);
        done(Boolean(ok));
      } catch (e) {
        done(false);
      }
    }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { done(true); }, fallback);
        return;
      }
    } catch (e) { /* use fallback */ }
    fallback();
  }

  function formatInt(value) {
    var num = Number(value);
    if (!isFinite(num)) return '—';
    try { return Math.round(num).toLocaleString('vi-VN'); } catch (e) { return String(Math.round(num)); }
  }

  function formatMillion(value) {
    var num = Number(value);
    if (!isFinite(num)) return '—';
    try {
      return num.toLocaleString('vi-VN', { maximumFractionDigits: 2 });
    } catch (e) { return String(num); }
  }

  function parsePositive(id) {
    var el = $(id);
    if (!el) return NaN;
    var raw = String(el.value == null ? '' : el.value).trim();
    if (raw === '') return NaN;
    var num = Number(raw);
    if (!isFinite(num) || num <= 0) return NaN;
    return num;
  }

  /* ---------- Mobile navigation ---------- */
  function initMenu() {
    var toggle = $('mobile-menu-toggle');
    var panel = $('mobile-menu');
    if (!toggle || !panel) return;
    var textEl = toggle.querySelector('.menu-toggle-text');
    function setOpen(open) {
      panel.hidden = !open;
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      toggle.setAttribute('aria-label', open ? 'Đóng menu' : 'Mở menu');
      if (textEl) textEl.textContent = open ? 'Đóng' : 'Menu';
    }
    toggle.addEventListener('click', function () {
      setOpen(panel.hidden);
    });
    panel.addEventListener('click', function (event) {
      var target = event.target && event.target.closest ? event.target.closest('a') : null;
      if (target) setOpen(false);
    });
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && !panel.hidden) {
        setOpen(false);
        toggle.focus();
      }
    });
    window.addEventListener('resize', function () {
      if (window.innerWidth > 1060 && !panel.hidden) setOpen(false);
    });
  }

  /* ---------- Click tracking ---------- */
  function initClickTracking() {
    document.addEventListener('click', function (event) {
      var target = event.target && event.target.closest ? event.target.closest('[data-hol-event]') : null;
      if (!target) return;
      var link = target.closest ? target.closest('a') : null;
      sendEvent(target.getAttribute('data-hol-event'), {}, {
        cta_location: target.getAttribute('data-cta-location') || '',
        destination: link ? link.href : '',
        cta_label: (target.textContent || '').trim().slice(0, 120)
      }, true);
    });
  }

  /* ---------- Quick find ---------- */
  function initQuickFind() {
    var form = $('quick-find-form');
    var result = $('qf-result');
    if (!form || !result) return;
    var areaEl = $('qf-area');
    var budgetEl = $('qf-budget');
    var typeEl = $('qf-type');
    var summary = $('qf-summary');
    var msg = $('qf-msg');
    var copyBtn = $('qf-copy');

    function currentCriteria() {
      var area = areaEl ? areaEl.value : '';
      var budget = budgetEl ? budgetEl.value : '';
      var type = typeEl ? typeEl.value : '';
      return { area: area, budget: budget, type: type };
    }

    function copyLine() {
      var c = currentCriteria();
      return 'Tôi đang tìm ' + c.type + ' tại ' + c.area + ', ngân sách ' + c.budget + '. Nhờ House & Life tư vấn giúp.';
    }

    form.addEventListener('submit', function (event) {
      event.preventDefault();
      var c = currentCriteria();
      if (summary) summary.textContent = 'Tiêu chí của bạn: ' + c.type + ' · ' + c.area + ' · ' + c.budget;
      if (msg) { msg.textContent = ''; msg.classList.remove('is-error', 'is-success'); }
      result.hidden = false;
    });

    if (copyBtn) {
      copyBtn.addEventListener('click', function () {
        copyText(copyLine(), function (ok) {
          if (!msg) return;
          msg.classList.remove('is-error', 'is-success');
          if (ok) {
            msg.textContent = 'Đã sao chép tiêu chí.';
            msg.classList.add('is-success');
          } else {
            msg.textContent = 'Chưa sao chép được tự động. Bạn hãy chọn dòng tiêu chí phía trên để sao chép.';
            msg.classList.add('is-error');
          }
        });
      });
    }
  }

  /* ---------- Utilities ---------- */
  function initCalculators() {
    var tabs = Array.prototype.slice.call(document.querySelectorAll('.calc-tab'));
    var panels = Array.prototype.slice.call(document.querySelectorAll('.calc-pane'));
    if (!tabs.length) return;

    function activateTab(tab, focus) {
      tabs.forEach(function (btn) {
        var active = btn === tab;
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-selected', active ? 'true' : 'false');
        btn.setAttribute('tabindex', active ? '0' : '-1');
      });
      panels.forEach(function (panel) {
        panel.hidden = panel.id !== tab.getAttribute('aria-controls');
      });
      if (focus) tab.focus();
    }

    tabs.forEach(function (tab, index) {
      tab.addEventListener('click', function () { activateTab(tab, false); });
      tab.addEventListener('keydown', function (event) {
        var nextIndex = index;
        if (event.key === 'ArrowRight' || event.key === 'ArrowDown') nextIndex = (index + 1) % tabs.length;
        else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') nextIndex = (index - 1 + tabs.length) % tabs.length;
        else if (event.key === 'Home') nextIndex = 0;
        else if (event.key === 'End') nextIndex = tabs.length - 1;
        else return;
        event.preventDefault();
        activateTab(tabs[nextIndex], true);
      });
    });

    var logState = { loan: '', tax: '', ppm: '' };
    var logTimers = { loan: null, tax: null, ppm: null };

    function logUtilityUse(tool, payload) {
      if (!payload) return;
      var key = JSON.stringify(payload);
      if (logState[tool] === key) return;
      if (logTimers[tool]) clearTimeout(logTimers[tool]);
      logTimers[tool] = setTimeout(function () {
        logState[tool] = key;
        var url = (config.utilityApi || '/api/public/utilities') + '/' + encodeURIComponent(tool) + '/calculate';
        var utm = utmPayload();
        var body = Object.assign({
          inputs: payload,
          site_key: siteKey,
          source: siteKey,
          channel: utm.utm_medium || 'direct',
          campaign: utm.utm_campaign || 'house_and_life',
          landing_page: landingPath,
          page_path: landingPath,
          session_id: sessionId,
          visitor_id: visitorId,
          utm_source: utm.utm_source || undefined,
          utm_medium: utm.utm_medium || undefined,
          utm_campaign: utm.utm_campaign || undefined
        });
        try {
          fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
            keepalive: true
          }).catch(function () { /* analytics only */ });
        } catch (e) { /* ignore */ }
      }, 900);
    }

    function recalcLoan(shouldLog) {
      var monthlyEl = $('loan-monthly');
      var interestEl = $('loan-interest');
      var totalEl = $('loan-total');
      var guidance = $('loan-guidance');
      var amountM = parsePositive('loan-amount');
      var rate = parsePositive('loan-rate');
      var rateEl = $('loan-rate');
      var rateRaw = rateEl ? String(rateEl.value == null ? '' : rateEl.value).trim() : '';
      if (rateRaw === '') rate = NaN;
      else if (isFinite(Number(rateRaw)) && Number(rateRaw) === 0) rate = 0;
      var years = parsePositive('loan-term');
      var months = isFinite(years) ? Math.round(years * 12) : NaN;
      var valid = isFinite(amountM) && isFinite(rate) && rate >= 0 && isFinite(months) && months >= 1;
      if (!valid) {
        if (monthlyEl) monthlyEl.textContent = '—';
        if (interestEl) interestEl.textContent = '—';
        if (totalEl) totalEl.textContent = '—';
        if (guidance) guidance.hidden = false;
        return;
      }
      var principal = amountM * 1000000;
      var r = rate / 100 / 12;
      var monthlyRaw;
      if (r === 0) monthlyRaw = principal / months;
      else {
        var factor = Math.pow(1 + r, months);
        monthlyRaw = principal * r * factor / (factor - 1);
      }
      var monthly = Math.round(monthlyRaw);
      var total = Math.round(monthlyRaw * months);
      var interest = total - principal;
      if (monthlyEl) monthlyEl.textContent = formatInt(monthly) + ' đ/tháng';
      if (interestEl) interestEl.textContent = formatInt(interest) + ' đ';
      if (totalEl) totalEl.textContent = formatInt(total) + ' đ';
      if (guidance) guidance.hidden = true;
      if (shouldLog) {
        logUtilityUse('loan', {
          loan_amount: Number((amountM / 1000).toFixed(6)),
          annual_interest_rate: rate,
          term_months: months
        });
      }
    }

    function recalcTax(shouldLog) {
      var totalEl = $('tax-total');
      var feeEl = $('tax-fee');
      var pitEl = $('tax-pit');
      var guidance = $('tax-guidance');
      var priceM = parsePositive('tax-price');
      if (!isFinite(priceM)) {
        if (totalEl) totalEl.textContent = '—';
        if (feeEl) feeEl.textContent = '—';
        if (pitEl) pitEl.textContent = '—';
        if (guidance) guidance.hidden = false;
        return;
      }
      var priceVnd = priceM * 1000000;
      var fee = priceVnd * 0.005;
      var pit = priceVnd * 0.02;
      var total = fee + pit;
      if (totalEl) totalEl.textContent = formatMillion(total / 1000000) + ' triệu';
      if (feeEl) feeEl.textContent = formatInt(fee) + ' đ';
      if (pitEl) pitEl.textContent = formatInt(pit) + ' đ';
      if (guidance) guidance.hidden = true;
      if (shouldLog) {
        logUtilityUse('transfer-tax', { price: Number((priceM / 1000).toFixed(6)) });
      }
    }

    function recalcPpm(shouldLog) {
      var resultEl = $('ppm-result');
      var guidance = $('ppm-guidance');
      var priceM = parsePositive('ppm-price');
      var area = parsePositive('ppm-area');
      if (!isFinite(priceM) || !isFinite(area)) {
        if (resultEl) resultEl.textContent = '—';
        if (guidance) guidance.hidden = false;
        return;
      }
      if (resultEl) resultEl.textContent = formatMillion(priceM / area) + ' triệu/m²';
      if (guidance) guidance.hidden = true;
      if (shouldLog) {
        logUtilityUse('price-per-m2', {
          price: Number((priceM / 1000).toFixed(6)),
          area_m2: area
        });
      }
    }

    ['loan-amount', 'loan-rate', 'loan-term'].forEach(function (id) {
      var el = $(id);
      if (el) el.addEventListener('input', function () { recalcLoan(true); });
    });
    (function () {
      var el = $('tax-price');
      if (el) el.addEventListener('input', function () { recalcTax(true); });
    })();
    ['ppm-price', 'ppm-area'].forEach(function (id) {
      var el = $(id);
      if (el) el.addEventListener('input', function () { recalcPpm(true); });
    });

    recalcLoan(false);
    recalcTax(false);
    recalcPpm(false);
  }

  /* ---------- Life service signup preselect + contact ---------- */
  var NEED_OPTIONS = {
    house: [
      'Đất nền Nam Hòa Xuân',
      'Nhà phố Nam Đà Nẵng',
      'Căn hộ',
      'Ký gửi bán nhà đất',
      'Tư vấn pháp lý / vay mua nhà'
    ],
    life: [
      'V-Arena',
      'IQ Kids',
      'Nông Sản Xanh',
      'Giải trí',
      'Tiện ích sống khác'
    ]
  };
  var NEED_GROUP_LABELS = { house: 'Nhà đất', life: 'Life' };
  var SIGNUP_MAP = {
    varena: 'V-Arena',
    iqkids: 'IQ Kids',
    nongsan: 'Nông Sản Xanh',
    giaitri: 'Giải trí'
  };

  function initContact() {
    var form = $('need-form');
    var select = $('contact-need');
    if (!form || !select) return;
    var toggleBtns = Array.prototype.slice.call(document.querySelectorAll('[data-need-group]'));
    var nameEl = $('contact-name');
    var phoneEl = $('contact-phone');
    var noteEl = $('contact-note');
    var msg = $('need-form-msg');
    var compose = $('compose-result');
    var composeText = $('compose-text');
    var composeMsg = $('compose-msg');
    var composeCopy = $('compose-copy');
    var currentGroup = 'house';

    function renderOptions(group, preselect) {
      select.innerHTML = '';
      (NEED_OPTIONS[group] || NEED_OPTIONS.house).forEach(function (label) {
        var opt = document.createElement('option');
        opt.value = label;
        opt.textContent = label;
        select.appendChild(opt);
      });
      if (preselect) {
        for (var i = 0; i < select.options.length; i += 1) {
          if (select.options[i].value === preselect) {
            select.selectedIndex = i;
            break;
          }
        }
      }
    }

    function clearMessages() {
      if (msg) { msg.textContent = ''; msg.classList.remove('is-error', 'is-success'); }
      if (composeMsg) { composeMsg.textContent = ''; composeMsg.classList.remove('is-error', 'is-success'); }
    }

    function setGroup(group, preselect, keepCompose) {
      currentGroup = group === 'life' ? 'life' : 'house';
      toggleBtns.forEach(function (btn) {
        var active = btn.getAttribute('data-need-group') === currentGroup;
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
      renderOptions(currentGroup, preselect);
      clearMessages();
      if (!keepCompose && compose) compose.hidden = true;
    }

    toggleBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var group = btn.getAttribute('data-need-group') === 'life' ? 'life' : 'house';
        if (group === currentGroup) return;
        setGroup(group);
      });
    });

    function focusSignup(section, nameInput, group, preselect) {
      setGroup(group, preselect);
      if (section && section.scrollIntoView) {
        section.scrollIntoView({ behavior: scrollBehavior, block: 'start' });
      }
      if (nameInput) {
        window.setTimeout(function () {
          try { nameInput.focus({ preventScroll: true }); } catch (e) { nameInput.focus(); }
        }, reduceMotion ? 0 : 420);
      }
    }

    Array.prototype.forEach.call(document.querySelectorAll('[data-life-signup]'), function (btn) {
      btn.addEventListener('click', function () {
        var key = btn.getAttribute('data-life-signup') || '';
        var preselect = SIGNUP_MAP[key] || '';
        focusSignup($('lien-he'), nameEl, 'life', preselect);
      });
    });

    form.addEventListener('submit', function (event) {
      event.preventDefault();
      if (msg) { msg.textContent = ''; msg.classList.remove('is-error', 'is-success'); }
      var name = nameEl ? String(nameEl.value || '').trim() : '';
      var phone = phoneEl ? String(phoneEl.value || '').trim() : '';
      var note = noteEl ? String(noteEl.value || '').trim() : '';
      var need = select.value || '';
      if (!name) {
        if (msg) { msg.textContent = 'Vui lòng nhập họ tên.'; msg.classList.add('is-error'); }
        if (nameEl) nameEl.focus();
        return;
      }
      var cleaned = phone.replace(/[ .-]/g, '');
      if (!/^(?:\+?84|0)\d{8,10}$/.test(cleaned)) {
        if (msg) { msg.textContent = 'Số điện thoại/Zalo chưa đúng định dạng.'; msg.classList.add('is-error'); }
        if (phoneEl) phoneEl.focus();
        return;
      }
      var lines = [
        'Xin chào House & Life,',
        'Tôi là ' + name + ', số điện thoại/Zalo: ' + phone + '.',
        'Nhóm nhu cầu: ' + (NEED_GROUP_LABELS[currentGroup] || 'Nhà đất'),
        'Nhu cầu: ' + need
      ];
      if (note) lines.push('Mô tả thêm: ' + note);
      lines.push('Nhờ House & Life tư vấn giúp.');
      if (composeText) composeText.textContent = lines.join('\n');
      if (composeMsg) { composeMsg.textContent = ''; composeMsg.classList.remove('is-error', 'is-success'); }
      if (compose) {
        compose.hidden = false;
        if (compose.scrollIntoView) compose.scrollIntoView({ behavior: scrollBehavior, block: 'nearest' });
        window.setTimeout(function () {
          if (composeCopy) {
            try { composeCopy.focus({ preventScroll: true }); } catch (e) { composeCopy.focus(); }
          }
        }, reduceMotion ? 0 : 320);
      }
    });

    if (composeCopy) {
      composeCopy.addEventListener('click', function () {
        var text = composeText ? composeText.textContent : '';
        copyText(text, function (ok) {
          if (!composeMsg) return;
          composeMsg.classList.remove('is-error', 'is-success');
          if (ok) {
            composeMsg.textContent = 'Đã sao chép nội dung.';
            composeMsg.classList.add('is-success');
          } else {
            composeMsg.textContent = 'Chưa sao chép được tự động. Bạn hãy chọn nội dung phía trên và sao chép thủ công.';
            composeMsg.classList.add('is-error');
          }
        });
      });
    }

    setGroup('house', null, true);
  }

  /* ---------- Games ---------- */
  var STAR_SVG = '<svg viewBox="0 0 48 48" aria-hidden="true" focusable="false"><path d="M24 5l5.6 11.9 13 .9-9.8 8.6 2.9 12.7L24 32.4 12.3 39.1l2.9-12.7L5.4 17.8l13-.9L24 5Z" fill="#f2c14e" stroke="#f7d985" stroke-width="1.5" stroke-linejoin="round"/></svg>';

  var MEMORY_ITEMS = [
    {
      key: 'nha',
      label: 'Nhà',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M4 11.5 12 5l8 6.5M6.5 10.5V19h11v-8.5M10 19v-4.5h4V19" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    },
    {
      key: 'cay',
      label: 'Cây',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 4c3 2.5 5 4.7 5 7.5a5 5 0 0 1-10 0C7 8.7 9 6.5 12 4Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M12 12v8M12 16l-3-2.5M12 17.5l3-2.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>'
    },
    {
      key: 'sach',
      label: 'Sách',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M5 5.5c2.3-.6 4.6-.3 7 1 2.4-1.3 4.7-1.6 7-1v13c-2.3-.6-4.6-.3-7 1-2.4-1.3-4.7-1.6-7-1v-13Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M12 6.5v13" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>'
    },
    {
      key: 'bep',
      label: 'Bếp',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 10h12v8a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2v-8ZM8 10V7a4 4 0 0 1 8 0v3M9.5 4v1.5M14.5 4v1.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    },
    {
      key: 'vuon',
      label: 'Vườn',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 19v-9M12 13c0-2.8 1.8-5 5-5 0 3-1.8 5-5 5ZM12 15c0-2.4-1.5-4.3-4.5-4.5 0 2.7 1.6 4.5 4.5 4.5Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><path d="M5 19h14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>'
    },
    {
      key: 'den',
      label: 'Đèn',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M8.5 4h7l2 6.5h-11L8.5 4ZM12 10.5V17M8.5 18.5h7" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><path d="M12 2v.5M5 6l.8.6M19 6l-.8.6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>'
    }
  ];

  function shuffle(list) {
    var arr = list.slice();
    for (var i = arr.length - 1; i > 0; i -= 1) {
      var j = Math.floor(Math.random() * (i + 1));
      var tmp = arr[i];
      arr[i] = arr[j];
      arr[j] = tmp;
    }
    return arr;
  }

  function initMemory() {
    var grid = $('memory-grid');
    if (!grid) return;
    var flipsEl = $('memory-flips');
    var pairsEl = $('memory-pairs');
    var statusEl = $('memory-status');
    var resetBtn = $('memory-reset');
    var flips = 0;
    var pairs = 0;
    var firstCard = null;
    var lock = false;
    var gen = 0;
    var startedAt = 0;
    var playSent = false;
    var mismatchTimer = null;

    function setStatus(text) {
      if (statusEl) statusEl.textContent = text;
    }

    function renderBack(card) {
      card.textContent = 'H&L';
      card.classList.remove('is-up', 'is-wrong');
    }

    function flipUp(card, item, index, matched) {
      card.classList.add('is-up');
      if (matched) card.classList.add('is-matched');
      card.innerHTML = '<span class="memory-face">' + item.icon + '<span>' + item.label + '</span></span>';
      card.setAttribute('aria-label',
        'Thẻ ' + (index + 1) + ' — ' + item.label + (matched ? ', đã ghép' : ''));
    }

    function buildDeck() {
      gen += 1;
      if (mismatchTimer) clearTimeout(mismatchTimer);
      mismatchTimer = null;
      flips = 0;
      pairs = 0;
      firstCard = null;
      lock = false;
      startedAt = 0;
      playSent = false;
      if (flipsEl) flipsEl.textContent = '0';
      if (pairsEl) pairsEl.textContent = '0';
      var deck = shuffle(MEMORY_ITEMS.concat(MEMORY_ITEMS));
      grid.innerHTML = '';
      deck.forEach(function (item, index) {
        var card = document.createElement('button');
        card.type = 'button';
        card.className = 'memory-card';
        card.setAttribute('data-key', item.key);
        card.setAttribute('data-index', String(index));
        card.setAttribute('aria-label', 'Thẻ ' + (index + 1) + ' — đang úp');
        card.textContent = 'H&L';
        card.addEventListener('click', function () { onCardClick(card, item, index); });
        grid.appendChild(card);
      });
      setStatus('Chọn hai thẻ để bắt đầu.');
    }

    function onCardClick(card, item, index) {
      if (lock || card.classList.contains('is-matched') || card.classList.contains('is-up')) return;
      if (!playSent) {
        playSent = true;
        startedAt = Date.now();
        sendEvent('game_play', {}, { game_slug: 'memory', game_name: 'Lật thẻ trí nhớ' });
      }
      flipUp(card, item, index, false);
      flips += 1;
      if (flipsEl) flipsEl.textContent = String(flips);
      if (!firstCard) {
        firstCard = { card: card, item: item, index: index };
        setStatus('Lật thêm một thẻ để tìm cặp giống nhau.');
        return;
      }
      var second = { card: card, item: item, index: index };
      if (firstCard.item.key === second.item.key) {
        firstCard.card.classList.add('is-matched');
        second.card.classList.add('is-matched');
        firstCard.card.setAttribute('aria-label', 'Thẻ ' + (firstCard.index + 1) + ' — ' + firstCard.item.label + ', đã ghép');
        second.card.setAttribute('aria-label', 'Thẻ ' + (second.index + 1) + ' — ' + second.item.label + ', đã ghép');
        firstCard = null;
        pairs += 1;
        if (pairsEl) pairsEl.textContent = String(pairs);
        if (pairs === MEMORY_ITEMS.length) {
          setStatus('Bạn đã tìm đủ 6 cặp sau ' + flips + ' lượt lật. Chơi lại để xáo thẻ mới nhé!');
          sendEvent('game_duration', {}, {
            game_slug: 'memory',
            game_name: 'Lật thẻ trí nhớ',
            duration_seconds: Math.max(1, Math.round((Date.now() - startedAt) / 1000)),
            result: 'complete',
            flips: flips
          }, true);
        } else {
          setStatus('Đúng cặp! Còn ' + (MEMORY_ITEMS.length - pairs) + ' cặp nữa.');
        }
        return;
      }
      var a = firstCard;
      var b = second;
      firstCard = null;
      lock = true;
      a.card.classList.add('is-wrong');
      b.card.classList.add('is-wrong');
      setStatus('Chưa đúng cặp, hai thẻ sẽ úp lại.');
      var currentGen = gen;
      mismatchTimer = setTimeout(function () {
        if (currentGen !== gen) return;
        renderBack(a.card);
        renderBack(b.card);
        a.card.setAttribute('aria-label', 'Thẻ ' + (a.index + 1) + ' — đang úp');
        b.card.setAttribute('aria-label', 'Thẻ ' + (b.index + 1) + ' — đang úp');
        lock = false;
        setStatus('Thử lại nhé — chọn hai thẻ mới.');
      }, 750);
    }

    if (resetBtn) resetBtn.addEventListener('click', buildDeck);
    buildDeck();
  }

  function initStars() {
    var grid = $('stars-grid');
    if (!grid) return;
    var scoreEl = $('stars-score');
    var timeEl = $('stars-time');
    var bestEl = $('stars-best');
    var statusEl = $('stars-status');
    var startBtn = $('stars-start');
    var cells = [];
    var state = 'idle';
    var score = 0;
    var starIndex = -1;
    var startAt = 0;
    var endAt = 0;
    var moveTimer = null;
    var tickTimer = null;
    var best = 0;
    try {
      var storedBest = parseInt(storageGet('sessionStorage', 'hol_stars_best') || '0', 10);
      if (isFinite(storedBest) && storedBest > 0) best = storedBest;
    } catch (e) { best = 0; }

    function updateBestDisplay() {
      if (bestEl) bestEl.textContent = String(best);
    }

    function setCellsDisabled(disabled) {
      cells.forEach(function (cell) { cell.disabled = disabled; });
    }

    function clearStar() {
      starIndex = -1;
      cells.forEach(function (cell) {
        cell.classList.remove('has-star');
        cell.setAttribute('aria-label', 'Ô trống');
      });
    }

    function placeStar() {
      var next = Math.floor(Math.random() * cells.length);
      if (cells.length > 1) {
        while (next === starIndex) next = Math.floor(Math.random() * cells.length);
      }
      cells.forEach(function (cell) {
        cell.classList.remove('has-star');
        cell.setAttribute('aria-label', 'Ô trống');
      });
      starIndex = next;
      cells[next].classList.add('has-star');
      cells[next].setAttribute('aria-label', 'Ngôi sao — bấm ngay');
    }

    function scheduleMove() {
      if (moveTimer) clearTimeout(moveTimer);
      if (state !== 'playing') return;
      var elapsed = Math.max(0, performance.now() - startAt);
      var progress = Math.min(1, elapsed / 30000);
      var delay = Math.round(900 - 480 * progress);
      moveTimer = setTimeout(function () {
        if (state !== 'playing') return;
        placeStar();
        scheduleMove();
      }, delay);
    }

    function endGame(finished) {
      if (state !== 'playing') return;
      state = 'idle';
      if (moveTimer) clearTimeout(moveTimer);
      if (tickTimer) clearInterval(tickTimer);
      moveTimer = null;
      tickTimer = null;
      clearStar();
      setCellsDisabled(true);
      if (bestEl) bestEl.textContent = String(best);
      if (!finished) {
        if (timeEl) timeEl.textContent = '30';
        if (scoreEl) scoreEl.textContent = '0';
        if (statusEl) statusEl.textContent = 'Bấm “Bắt đầu chơi” để bắt đầu 30 giây.';
        if (startBtn) { startBtn.disabled = false; startBtn.textContent = 'Bắt đầu chơi'; }
        return;
      }
      if (timeEl) timeEl.textContent = '0';
      if (score > best) {
        best = score;
        storageSet('sessionStorage', 'hol_stars_best', String(best));
      }
      updateBestDisplay();
      if (statusEl) {
        statusEl.textContent = 'Hết giờ! Bạn bắt được ' + score + ' sao. Kỷ lục phiên này: ' + best + ' sao.';
      }
      if (startBtn) { startBtn.disabled = false; startBtn.textContent = 'Chơi lại'; }
      sendEvent('game_duration', {}, {
        game_slug: 'stars',
        game_name: 'Bắt sao 30 giây',
        duration_seconds: 30,
        result: 'complete',
        score: score
      }, true);
    }

    function startGame() {
      if (state === 'playing') return;
      state = 'playing';
      score = 0;
      if (scoreEl) scoreEl.textContent = '0';
      if (timeEl) timeEl.textContent = '30';
      if (statusEl) statusEl.textContent = 'Bấm vào ngôi sao vàng khi nó xuất hiện!';
      if (startBtn) { startBtn.disabled = true; startBtn.textContent = 'Đang chơi...'; }
      setCellsDisabled(false);
      clearStar();
      startAt = performance.now();
      endAt = startAt + 30000;
      placeStar();
      scheduleMove();
      tickTimer = setInterval(function () {
        if (state !== 'playing') return;
        var remainingMs = endAt - performance.now();
        if (remainingMs <= 0) {
          endGame(true);
          return;
        }
        if (timeEl) timeEl.textContent = String(Math.ceil(remainingMs / 1000));
      }, 100);
      sendEvent('game_play', {}, { game_slug: 'stars', game_name: 'Bắt sao 30 giây' });
    }

    grid.innerHTML = '';
    for (var i = 0; i < 9; i += 1) {
      (function (index) {
        var cell = document.createElement('button');
        cell.type = 'button';
        cell.className = 'star-cell';
        cell.disabled = true;
        cell.setAttribute('aria-label', 'Ô trống');
        cell.innerHTML = STAR_SVG;
        cell.addEventListener('click', function () {
          if (state !== 'playing') return;
          if (!cell.classList.contains('has-star')) return;
          score += 1;
          if (scoreEl) scoreEl.textContent = String(score);
          if (moveTimer) clearTimeout(moveTimer);
          placeStar();
          scheduleMove();
        });
        cells.push(cell);
        grid.appendChild(cell);
      })(i);
    }
    if (startBtn) startBtn.addEventListener('click', startGame);
    updateBestDisplay();
    return {
      stop: function () { endGame(false); }
    };
  }

  function initReflex() {
    var pad = $('reflex-pad');
    if (!pad) return;
    var textEl = $('reflex-text');
    var lastEl = $('reflex-last');
    var bestEl = $('reflex-best');
    var statusEl = $('reflex-status');
    var state = 'idle';
    var timer = null;
    var earlyTimer = null;
    var goAt = 0;
    var best = null;
    try {
      var storedBest = parseInt(storageGet('sessionStorage', 'hol_reflex_best') || '', 10);
      if (isFinite(storedBest) && storedBest > 0) best = storedBest;
    } catch (e) { best = null; }

    function updateBestDisplay() {
      if (bestEl) bestEl.textContent = best == null ? '—' : best + ' ms';
    }

    function clearTimers() {
      if (timer) clearTimeout(timer);
      if (earlyTimer) clearTimeout(earlyTimer);
      timer = null;
      earlyTimer = null;
    }

    function startWaiting() {
      clearTimers();
      state = 'waiting';
      pad.classList.remove('is-go', 'is-early');
      pad.classList.add('is-waiting');
      if (textEl) textEl.textContent = 'Chờ đèn xanh...';
      if (statusEl) statusEl.textContent = 'Đợi ô đổi sang màu xanh rồi bấm thật nhanh.';
      var delay = 1500 + Math.random() * 2500;
      timer = setTimeout(function () {
        if (state !== 'waiting') return;
        state = 'go';
        pad.classList.remove('is-waiting', 'is-early');
        pad.classList.add('is-go');
        if (textEl) textEl.textContent = 'BẤM NGAY!';
        if (statusEl) statusEl.textContent = 'Bấm ngay!';
        goAt = performance.now();
      }, delay);
    }

    function resetToIdle() {
      clearTimers();
      state = 'idle';
      pad.classList.remove('is-waiting', 'is-go', 'is-early');
      if (textEl) textEl.textContent = 'Bấm để bắt đầu';
    }

    pad.addEventListener('click', function () {
      if (state === 'idle') {
        sendEvent('game_play', {}, { game_slug: 'reflex', game_name: 'Phản xạ xanh' });
        startWaiting();
        return;
      }
      if (state === 'waiting') {
        clearTimers();
        state = 'early';
        pad.classList.remove('is-waiting', 'is-go');
        pad.classList.add('is-early');
        if (textEl) textEl.textContent = 'Bấm sớm quá!';
        if (statusEl) statusEl.textContent = 'Bấm sớm quá — đợi đèn xanh xuất hiện nhé!';
        earlyTimer = setTimeout(function () {
          if (state !== 'early') return;
          startWaiting();
        }, 900);
        return;
      }
      if (state === 'go') {
        var ms = Math.max(1, Math.round(performance.now() - goAt));
        resetToIdle();
        if (lastEl) lastEl.textContent = ms + ' ms';
        if (best == null || ms < best) {
          best = ms;
          storageSet('sessionStorage', 'hol_reflex_best', String(best));
        }
        updateBestDisplay();
        if (textEl) textEl.textContent = 'Bấm để chơi lại';
        if (statusEl) statusEl.textContent = 'Phản xạ ' + ms + ' ms. Kỷ lục phiên này: ' + best + ' ms.';
        sendEvent('game_duration', {}, {
          game_slug: 'reflex',
          game_name: 'Phản xạ xanh',
          duration_seconds: Math.max(1, Math.round(ms / 1000)),
          result_ms: ms
        }, true);
      }
    });

    updateBestDisplay();
    return {
      stop: function () {
        resetToIdle();
        if (statusEl) statusEl.textContent = 'Bấm vào ô lớn rồi chờ đèn xanh xuất hiện.';
      }
    };
  }

  function initGames() {
    var tabs = Array.prototype.slice.call(document.querySelectorAll('.game-tab'));
    if (!tabs.length) return;
    var panels = Array.prototype.slice.call(document.querySelectorAll('.game-panel'));
    initMemory();
    var stars = initStars();
    var reflex = initReflex();
    var current = 'memory';

    function leaveGame(name) {
      if (name === 'stars' && stars) stars.stop();
      if (name === 'reflex' && reflex) reflex.stop();
    }

    function activateTab(tab, focus) {
      var name = tab.getAttribute('data-game-tab') || '';
      var panelId = tab.getAttribute('aria-controls');
      if (name !== current) {
        leaveGame(current);
        current = name;
      }
      tabs.forEach(function (btn) {
        var active = btn === tab;
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-selected', active ? 'true' : 'false');
        btn.setAttribute('tabindex', active ? '0' : '-1');
      });
      panels.forEach(function (panel) {
        panel.hidden = panel.id !== panelId;
      });
      if (focus) tab.focus();
    }

    tabs.forEach(function (tab, index) {
      tab.addEventListener('click', function () { activateTab(tab, false); });
      tab.addEventListener('keydown', function (event) {
        var nextIndex = index;
        if (event.key === 'ArrowDown' || event.key === 'ArrowRight') nextIndex = (index + 1) % tabs.length;
        else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') nextIndex = (index - 1 + tabs.length) % tabs.length;
        else if (event.key === 'Home') nextIndex = 0;
        else if (event.key === 'End') nextIndex = tabs.length - 1;
        else return;
        event.preventDefault();
        activateTab(tabs[nextIndex], true);
      });
    });
  }

  function boot() {
    initMenu();
    initClickTracking();
    initQuickFind();
    initCalculators();
    initContact();
    initGames();
    sendEvent('page_view', {}, {
      is_returning: isReturning,
      returning_visit: isReturning,
      source: storedUtm.utm_source || 'direct',
      channel: storedUtm.utm_medium || storedUtm.utm_source || 'direct'
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
