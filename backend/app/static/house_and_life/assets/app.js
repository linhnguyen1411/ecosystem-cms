(function () {
  'use strict';

  var config = window.__HOL_CONFIG__ || {};
  var siteKey = config.siteKey || 'houseandlife';
  var landingPath = window.location.pathname || '/house-and-life';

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

  function formatNumber(value, digits) {
    var num = Number(value);
    if (!isFinite(num)) return '—';
    try {
      return num.toLocaleString('vi-VN', { maximumFractionDigits: digits == null ? 0 : digits });
    } catch (e) {
      return String(num);
    }
  }

  function formatDate(value) {
    if (!value) return '';
    var date = new Date(value);
    if (isNaN(date.getTime())) return '';
    var dd = String(date.getDate()).padStart(2, '0');
    var mm = String(date.getMonth() + 1).padStart(2, '0');
    return dd + '/' + mm + '/' + date.getFullYear();
  }

  /* ---------- Mobile navigation ---------- */
  function initMenu() {
    var toggle = document.getElementById('mobile-menu-toggle');
    var panel = document.getElementById('mobile-menu');
    if (!toggle || !panel) return;
    function setOpen(open) {
      panel.hidden = !open;
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      toggle.textContent = open ? 'Đóng' : 'Menu';
      toggle.setAttribute('aria-label', open ? 'Đóng menu' : 'Mở menu');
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
      if (window.innerWidth > 1020 && !panel.hidden) setOpen(false);
    });
  }

  /* ---------- Click tracking + service preselect ---------- */
  function initClickTracking() {
    document.addEventListener('click', function (event) {
      var target = event.target && event.target.closest ? event.target.closest('[data-hol-event]') : null;
      if (target) {
        var link = target.closest ? target.closest('a') : null;
        sendEvent(target.getAttribute('data-hol-event'), {}, {
          cta_location: target.getAttribute('data-cta-location') || '',
          destination: link ? link.href : '',
          cta_label: (target.textContent || '').trim().slice(0, 120)
        }, true);
      }
      var selector = event.target && event.target.closest ? event.target.closest('[data-service-select]') : null;
      if (selector) {
        var select = document.getElementById('life-service');
        if (select) {
          select.value = selector.getAttribute('data-service-select') || '';
        }
      }
    });
  }

  /* ---------- Utilities ---------- */
  function buildResultText(tool, data) {
    var result = (data && data.result) || {};
    if (tool === 'loan') {
      return 'Khoản trả hằng tháng ước tính: ' + formatNumber(result.monthly_payment_vnd) + ' đ/tháng\n' +
        'Tổng lãi ước tính: ' + formatNumber(result.total_interest_vnd) + ' đ\n' +
        'Tổng phải trả: ' + formatNumber(result.total_payment_vnd) + ' đ\n' +
        'Kết quả chỉ để tham khảo theo giả định hiển thị bên dưới.';
    }
    if (tool === 'transfer-tax') {
      return 'Tổng thuế phí sang tên ước tính: ' + formatNumber(result.total_fees_vnd) + ' đ (' + formatNumber(result.total_fees_million, 2) + ' triệu)\n' +
        'Lệ phí trước bạ: ' + formatNumber(result.transfer_registration_fee_vnd) + ' đ · Thuế TNCN: ' + formatNumber(result.personal_income_tax_vnd) + ' đ\n' +
        'Phí công chứng: ' + formatNumber(result.notary_fee_vnd) + ' đ · Lệ phí đăng ký đất đai: ' + formatNumber(result.land_registration_fee_vnd) + ' đ\n' +
        'Kết quả chỉ để tham khảo theo giả định hiển thị bên dưới.';
    }
    if (tool === 'price-per-m2') {
      return 'Giá mỗi m² ước tính: ' + formatNumber(result.price_per_m2_vnd) + ' đ/m² (' + formatNumber(result.price_per_m2_million, 2) + ' triệu/m²)';
    }
    return data && data.notes ? String(data.notes) : 'Đã tính xong. Kết quả chỉ để tham khảo.';
  }

  function initTools() {
    var forms = document.querySelectorAll('.tool-form[data-tool]');
    forms.forEach(function (form) {
      var tool = form.getAttribute('data-tool');
      var button = form.querySelector('button[type="submit"]');
      var msg = document.querySelector('.form-msg[data-result-for="' + tool + '"]');
      var next = document.querySelector('.tool-next[data-next-for="' + tool + '"]');
      form.addEventListener('submit', function (event) {
        event.preventDefault();
        if (msg) {
          msg.textContent = 'Đang tính...';
          msg.classList.remove('is-error', 'is-success');
        }
        if (next) next.hidden = true;
        if (button) button.disabled = true;
        var inputs = {};
        Array.prototype.forEach.call(form.elements, function (el) {
          if (!el.name) return;
          var value = el.value;
          if (value === '' || value == null) return;
          var num = Number(value);
          inputs[el.name] = isFinite(num) && String(value).trim() !== '' ? num : value;
        });
        var utm = utmPayload();
        var payload = Object.assign({
          inputs: inputs,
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
        var url = (config.utilityApi || '/api/public/utilities') + '/' + encodeURIComponent(tool) + '/calculate';
        fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        }).then(function (res) {
          return res.json().then(function (data) { return { ok: res.ok, data: data }; });
        }).then(function (out) {
          if (!out.ok || out.data.status !== 'success') {
            throw new Error((out.data && out.data.message) || 'Không tính được. Vui lòng kiểm tra lại thông tin.');
          }
          if (msg) {
            msg.textContent = buildResultText(tool, out.data.data);
            msg.classList.add('is-success');
          }
          if (next) next.hidden = false;
        }).catch(function (err) {
          if (msg) {
            msg.textContent = (err && err.message) ? err.message : 'Không tính được. Vui lòng thử lại.';
            msg.classList.add('is-error');
          }
        }).finally(function () {
          if (button) button.disabled = false;
        });
      });
    });
  }

  /* ---------- Forms ---------- */
  function initForms() {
    var forms = document.querySelectorAll('form.lead-form[data-form]');
    forms.forEach(function (form) {
      var kind = form.getAttribute('data-form');
      var startedAt = Date.now();
      var button = form.querySelector('button[type="submit"]');
      var msg = form.querySelector('.form-msg');
      form.addEventListener('submit', function (event) {
        event.preventDefault();
        var data = new FormData(form);
        var utm = utmPayload();
        var payload = {
          website: String(data.get('website') || ''),
          elapsed_ms: Date.now() - startedAt,
          source: siteKey,
          page_path: landingPath,
          utm_source: utm.utm_source || '',
          utm_medium: utm.utm_medium || '',
          utm_campaign: utm.utm_campaign || '',
          consent: form.querySelector('[name="consent"]') ? form.querySelector('[name="consent"]').checked : false
        };
        if (kind === 'house') {
          payload.area = String(data.get('area') || '');
          payload.budget = String(data.get('budget') || '');
          payload.property_type = String(data.get('property_type') || '');
          payload.phone = String(data.get('phone') || '');
          payload.note = String(data.get('note') || '');
        } else {
          payload.service_key = String(data.get('service_key') || '');
          payload.contact_channel = String(data.get('contact_channel') || '');
          payload.contact_value = String(data.get('contact_value') || '');
          payload.source_channel = kind;
        }
        var endpoint = kind === 'house' ? config.houseLeadApi : config.lifeRegistrationApi;
        if (!endpoint) {
          if (msg) {
            msg.textContent = 'Biểu mẫu chưa được cấu hình. Vui lòng thử lại sau.';
            msg.className = 'form-msg is-error';
          }
          return;
        }
        if (msg) {
          msg.textContent = 'Đang gửi...';
          msg.className = 'form-msg';
        }
        if (button) button.disabled = true;
        fetch(endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        }).then(function (res) {
          return res.json().then(function (json) { return { ok: res.ok, json: json }; });
        }).then(function (out) {
          if (!out.ok || out.json.status !== 'success') {
            throw new Error((out.json && out.json.message) || 'Gửi chưa thành công. Vui lòng thử lại.');
          }
          if (msg) {
            msg.textContent = out.json.message || 'Đã ghi nhận thông tin.';
            msg.className = 'form-msg is-success';
          }
          form.reset();
          startedAt = Date.now();
        }).catch(function (err) {
          if (msg) {
            msg.textContent = (err && err.message) ? err.message : 'Gửi chưa thành công. Vui lòng thử lại.';
            msg.className = 'form-msg is-error';
          }
        }).finally(function () {
          if (button) button.disabled = false;
        });
      });
    });
  }

  /* ---------- Deals ---------- */
  function money(vnd) {
    var num = Number(vnd);
    if (!isFinite(num)) return '—';
    try { return num.toLocaleString('vi-VN') + 'đ'; } catch (e) { return String(num) + 'đ'; }
  }

  function safeImageUrl(value) {
    var url = String(value || '').trim();
    if (/^https?:\/\//i.test(url) || url.charAt(0) === '/') return url;
    return '';
  }

  function renderDeals(root, payload) {
    if (!root) return;
    while (root.firstChild) root.removeChild(root.firstChild);
    var items = payload && Array.isArray(payload.items) ? payload.items : [];
    if (!items.length) {
      root.className = 'deal-empty';
      var note = document.createElement('p');
      note.textContent = (payload && payload.empty_state && payload.empty_state.message) ||
        'Chưa có deal đồ nhà ở thật nào từ nguồn affiliate. Khối này chỉ hiển thị khi có sản phẩm thật còn hạn.';
      root.appendChild(note);
      return;
    }
    root.className = 'deal-grid';
    var base = payload.disclosure || '';
    items.forEach(function (item) {
      var card = document.createElement('a');
      card.className = 'deal-card';
      card.href = item.click_url || '#';
      if (item.click_url) {
        try {
          var jump = new URL(item.click_url, window.location.origin);
          var utm = utmPayload();
          var additions = {
            landing_page: 'house-and-life',
            page_path: landingPath,
            session_id: sessionId,
            utm_source: utm.utm_source,
            utm_medium: utm.utm_medium,
            utm_campaign: utm.utm_campaign,
            utm_content: utm.utm_content
          };
          Object.keys(additions).forEach(function (key) {
            if (additions[key] && !jump.searchParams.get(key)) jump.searchParams.set(key, additions[key]);
          });
          card.href = jump.pathname + jump.search;
        } catch (e) { /* keep original click_url */ }
      }
      card.target = '_blank';
      card.rel = item.rel || 'sponsored nofollow noopener';
      card.setAttribute('data-cta-location', 'deal_card');
      card.setAttribute('data-deal-id', item.id || '');
      var image = safeImageUrl(item.image);
      if (image) {
        var img = document.createElement('img');
        img.src = image;
        img.alt = item.name || 'Sản phẩm đồ nhà ở';
        img.width = 72;
        img.height = 72;
        img.loading = 'lazy';
        card.appendChild(img);
      }
      var body = document.createElement('span');
      body.className = 'deal-body';
      var name = document.createElement('strong');
      name.textContent = item.name || '';
      body.appendChild(name);
      var price = document.createElement('span');
      price.className = 'deal-price';
      price.textContent = money(item.current_price);
      if (item.original_price && item.current_price != null && Number(item.original_price) > Number(item.current_price)) {
        var old = document.createElement('s');
        old.textContent = ' ' + money(item.original_price);
        old.style.fontWeight = '400';
        price.appendChild(old);
      }
      body.appendChild(price);
      var metaParts = [];
      if (item.shop_name) metaParts.push(String(item.shop_name));
      var sync = formatDate(item.sync_time || item.updated_at);
      if (sync) metaParts.push('Cập nhật: ' + sync);
      var promo = formatDate(item.promo_expires_at);
      if (promo) metaParts.push('Ưu đãi đến: ' + promo);
      if (metaParts.length) {
        var meta = document.createElement('span');
        meta.className = 'meta';
        meta.textContent = metaParts.join(' · ');
        body.appendChild(meta);
      }
      var aff = document.createElement('span');
      aff.className = 'affiliate-note';
      aff.textContent = item.affiliate_disclosure || 'Có thể nhận hoa hồng (affiliate)';
      body.appendChild(aff);
      card.appendChild(body);
      root.appendChild(card);
    });
    if (base) {
      var disclosure = document.createElement('p');
      disclosure.className = 'meta';
      disclosure.style.gridColumn = '1 / -1';
      disclosure.textContent = base;
      root.appendChild(disclosure);
    }
  }

  function initDeals() {
    var section = document.getElementById('deal-do-nha-moi');
    var root = document.getElementById('hol-deals');
    if (!config.showDealBlock) {
      if (section) section.hidden = true;
      return;
    }
    if (root && config.dealInitial) renderDeals(root, config.dealInitial);
    if (root && config.dealApi) {
      fetch(config.dealApi, { cache: 'no-store' })
        .then(function (res) { if (!res.ok) throw new Error('HTTP ' + res.status); return res.json(); })
        .then(function (data) {
          if (data && Array.isArray(data.items)) renderDeals(root, data);
        })
        .catch(function () { /* keep SSR initial state */ });
    }
  }

  /* ---------- Game floor (lazy iframe, sandboxed) ---------- */
  function initGames() {
    var modal = document.getElementById('game-modal');
    var wrap = document.getElementById('game-frame-wrap');
    var titleEl = document.getElementById('game-modal-title');
    if (!modal || !wrap) return;
    var active = null;
    var lastTrigger = null;
    var exitBtn = modal.querySelector('.game-modal-head [data-game-close]');

    function flushDuration(reason) {
      if (!active || active.startedAt == null) return;
      var seconds = Math.max(1, Math.round((Date.now() - active.startedAt) / 1000));
      sendEvent('game_duration', {}, {
        game_slug: active.slug,
        game_name: active.name,
        duration_seconds: seconds,
        exit_reason: reason
      }, true);
    }

    function closeGame(reason) {
      if (!active && modal.hidden) return;
      flushDuration(reason || 'close');
      var frame = wrap.querySelector('iframe');
      if (frame) {
        try { frame.src = 'about:blank'; } catch (e) { /* ignore */ }
        frame.remove();
      }
      while (wrap.firstChild) wrap.removeChild(wrap.firstChild);
      var loading = document.createElement('p');
      loading.className = 'meta';
      loading.textContent = 'Đang tải game...';
      wrap.appendChild(loading);
      modal.hidden = true;
      active = null;
      document.body.style.overflow = '';
      if (lastTrigger && lastTrigger.focus) lastTrigger.focus();
    }

    document.addEventListener('click', function (event) {
      var trigger = event.target && event.target.closest ? event.target.closest('[data-play-game]') : null;
      if (!trigger) return;
      var src = trigger.getAttribute('data-play-game');
      if (!src) return;
      lastTrigger = trigger;
      active = {
        slug: trigger.getAttribute('data-game-slug') || '',
        name: trigger.getAttribute('data-game-name') || '',
        startedAt: Date.now()
      };
      if (titleEl) titleEl.textContent = active.name || 'Game giải trí';
      while (wrap.firstChild) wrap.removeChild(wrap.firstChild);
      var iframe = document.createElement('iframe');
      iframe.setAttribute('sandbox', 'allow-scripts');
      iframe.setAttribute('referrerpolicy', 'no-referrer');
      iframe.setAttribute('loading', 'lazy');
      iframe.setAttribute('title', active.name ? 'Game ' + active.name : 'Game giải trí');
      iframe.src = src;
      wrap.appendChild(iframe);
      modal.hidden = false;
      document.body.style.overflow = 'hidden';
      if (exitBtn) exitBtn.focus();
      sendEvent('game_play', {}, {
        game_slug: active.slug,
        game_name: active.name,
        placement: 'game_floor'
      });
    });

    modal.addEventListener('click', function (event) {
      if (event.target && event.target.closest && event.target.closest('[data-game-close]')) {
        closeGame('close');
      }
    });
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && !modal.hidden) closeGame('escape');
    });
    document.addEventListener('visibilitychange', function () {
      if (!active) return;
      if (document.visibilityState === 'hidden') {
        flushDuration('hidden');
        active.startedAt = null;
      } else if (active.startedAt == null) {
        active.startedAt = Date.now();
      }
    });
    window.addEventListener('pagehide', function () {
      if (active) flushDuration('pagehide');
    });
  }

  function initYear() {
    var el = document.getElementById('hol-year');
    if (el) el.textContent = String(new Date().getFullYear());
  }

  function boot() {
    initYear();
    initMenu();
    initClickTracking();
    initTools();
    initForms();
    initDeals();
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
