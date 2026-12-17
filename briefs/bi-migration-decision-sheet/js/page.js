/* BI Migration Decision Sheet landing page.
   Needs gsap, ScrollTrigger and ScrollSmoother (js/vendor). The form, tabs and sheet preview work without them. */
(function () {
  'use strict';

  var CONFIG = {
    // Submissions go to the HubSpot form "BI Migration Decision Sheet" (portal 2836830) through the Forms API.
    // The form tag carries data-hs-do-not-collect so HubSpot's Collected forms does not count it a second time.
    // HubSpot's own thank-you message and redirect settings do not apply; this page shows its own thank-you state.
    hubspot: { host: 'https://api-na2.hsforms.com', portalId: '2836830', formId: 'a0b33d10-eedf-4614-9578-bfc6e49ff878' }
  };

  var doc = document, root = doc.documentElement;
  var $ = function (s, c) { return (c || doc).querySelector(s); };
  var $$ = function (s, c) { return Array.prototype.slice.call((c || doc).querySelectorAll(s)); };
  var reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  var gsap = window.gsap, ST = window.ScrollTrigger, SS = window.ScrollSmoother;
  var motion = !!(gsap && ST) && !reduce;
  var smoother = null;

  window.__pageReady = true;
  if (!motion) root.classList.remove('js');

  /* ---------- Form ---------- */
  var form = $('#bi-migration-decision-sheet'), card = $('#form-card');
  var live = !!CONFIG.hubspot.formId;
  // Submissions reach HubSpot through Collected forms, so the preview note stays hidden.

  function isValid(input) {
    var v = input.value.trim();
    return input.type === 'email' ? /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v) : v.length > 0;
  }
  function setErr(input, on) {
    $('#' + input.id + '-err').hidden = !on;
    input.setAttribute('aria-invalid', on ? 'true' : 'false');
    input.closest('.field').classList.toggle('has-err', on);
    return on;
  }
  $$('input', form).forEach(function (input) {
    input.addEventListener('input', function () {
      if (input.getAttribute('aria-invalid') === 'true' && isValid(input)) setErr(input, false);
    });
  });

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var inputs = $$('input', form);
    var bad = inputs.filter(function (i) { return setErr(i, !isValid(i)); });
    if (bad.length) {
      bad[0].focus();
      if (motion) gsap.fromTo(bad.map(function (i) { return i.closest('.field'); }), { x: -10 }, { x: 0, duration: 0.6, ease: 'elastic.out(1, 0.35)' });
      return;
    }
    var btn = $('button[type=submit]', form);
    btn.classList.add('is-sending'); btn.disabled = true; $('#form-err').hidden = true;
    send(inputs).then(showThanks).catch(function () {
      btn.classList.remove('is-sending'); btn.disabled = false; $('#form-err').hidden = false;
    });
  });

  function send(inputs) {
    if (!live) return new Promise(function (ok) { setTimeout(ok, 600); });
    var hs = CONFIG.hubspot;
    var hutk = (doc.cookie.match(/(?:^|; )hubspotutk=([^;]+)/) || [])[1];
    // pageUri carries the campaign's UTM tags, which is how HubSpot attributes the lead to its source.
    var context = { pageUri: location.href, pageName: doc.title };
    if (hutk) context.hutk = hutk;
    return fetch(hs.host + '/submissions/v3/integration/submit/' + hs.portalId + '/' + hs.formId, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        fields: inputs.map(function (i) { return { name: i.name, value: i.value.trim() }; }),
        context: context
      })
    }).then(function (r) { if (!r.ok) throw new Error('HubSpot ' + r.status); });
  }

  function showThanks() {
    var a = $('#state-form'), b = $('#state-thanks');
    function swap() {
      a.hidden = true; b.hidden = false;
      $('#thanks-title').focus({ preventScroll: true });
      confetti();
      if (ST) ST.refresh();
    }
    if (!motion) return swap();
    gsap.to(a, {
      autoAlpha: 0, y: -16, duration: 0.35, ease: 'power2.in',
      onComplete: function () {
        swap();
        gsap.from(b.children, { opacity: 0, y: 24, duration: 0.6, stagger: 0.08, ease: 'power3.out', clearProps: 'all' });
      }
    });
  }

  // One pixel-art confetti burst (pixelfx, MIT). Loaded only after a successful send.
  function confetti() {
    var cv = $('#form-fx');
    if (!motion || !cv) return;
    Promise.all([import('./vendor/pixelfx/core/index.js'), import('./vendor/pixelfx/fx/ui/confetti.js')]).then(function (m) {
      var px = m[0], mod = m[1], W = mod.meta.size[0], H = mod.meta.size[1];
      var frame = px.createFrame(W, H);
      cv.width = W; cv.height = H;
      var ctx = cv.getContext('2d'), img = ctx.createImageData(W, H);
      var fx = px.createFx(mod, {
        x: mod.meta.origin[0], y: mod.meta.origin[1],
        palette: ['#dd4b78', '#fbb148', '#ffe08a', '#92bc42', '#25bec6', '#217bc0', '#ffffff']
      });
      var last = performance.now();
      (function tick(now) {
        fx.update(Math.min(0.05, (now - last) / 1000)); last = now;
        px.clearFrame(frame); fx.draw(frame); px.composite(frame, img.data, null);
        ctx.putImageData(img, 0, 0);
        if (fx.done()) ctx.clearRect(0, 0, W, H); else requestAnimationFrame(tick);
      })(last);
    }).catch(function () { /* the burst is optional */ });
  }

  /* ---------- Popup form: the header and closing buttons open the hero form in a dialog ---------- */
  var modal = $('#form-modal'), panel = $('#modal-panel');
  function focusForm() { ($('#state-form').hidden ? $('#thanks-title') : $('#firstname')).focus({ preventScroll: true }); }
  $$('[data-open-form]').forEach(function (a) {
    a.addEventListener('click', function (e) {
      e.preventDefault();
      if (!modal.showModal) { card.scrollIntoView({ block: 'center' }); return focusForm(); }   // very old browsers: go to the form instead
      card.style.minHeight = card.offsetHeight + 'px';                                          // hold the hero's layout while its form is away
      $$('#form-card > *').forEach(function (n) { panel.appendChild(n); });
      modal.showModal();
      if (smoother) smoother.paused(true); else root.classList.add('modal-open');
      focusForm();
    });
  });
  modal.addEventListener('close', function () {
    $$('#modal-panel > :not(.modal-close)').forEach(function (n) { card.appendChild(n); });
    card.style.minHeight = '';
    if (smoother) smoother.paused(false); else root.classList.remove('modal-open');
    if (ST) ST.refresh();
  });
  modal.addEventListener('click', function (e) { if (e.target === modal) modal.close(); });     // a click on the backdrop
  $('#modal-close').addEventListener('click', function () { modal.close(); });

  /* ---------- Decision tabs ---------- */
  var tabs = $$('.d-tabs [role=tab]');
  var playDecision = function () {};
  function selectTab(tab, focus) {
    tabs.forEach(function (t) {
      var on = t === tab, panel = $('#' + t.getAttribute('aria-controls'));
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      t.tabIndex = on ? 0 : -1;
      panel.hidden = !on;
      if (on && motion) gsap.fromTo(panel, { autoAlpha: 0, y: 14 }, { autoAlpha: 1, y: 0, duration: 0.5 });
    });
    if (focus) tab.focus();
    playDecision(tab.dataset.decision);
  }
  tabs.forEach(function (t, i) {
    t.addEventListener('click', function () { selectTab(t); });
    t.addEventListener('keydown', function (e) {
      var n = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
      if (n === undefined) return;
      e.preventDefault();
      selectTab(tabs[(n + tabs.length) % tabs.length], true);
    });
  });

  /* ---------- Sheet preview ---------- */
  var track = $('.sheet-track'), view = $('.sheet-view'), points = $$('.points li');
  var hlCell = { 1: '.c-q', 2: '.c-dec', 3: '.c-sign', 4: '.c-cut' };
  function setPoint(n) {
    points.forEach(function (p) { p.classList.toggle('is-on', +p.dataset.point === n); });
    track.dataset.hl = n;
    var cell = $('.sheet-row--head ' + hlCell[n], track);
    var max = Math.max(0, track.offsetWidth - view.clientWidth);
    var want = n === 1 ? cell.offsetLeft - 24 : cell.offsetLeft - (view.clientWidth - cell.offsetWidth) / 2;
    var x = -Math.min(max, Math.max(0, want));
    if (motion) gsap.to(track, { x: x, duration: 0.9, ease: 'power3.out', overwrite: true });
    else track.style.transform = 'translateX(' + x + 'px)';
  }
  points.forEach(function (p) {
    ['pointerenter', 'focus', 'click'].forEach(function (ev) {
      p.addEventListener(ev, function () { setPoint(+p.dataset.point); });
    });
  });
  setPoint(1);

  /* ---------- Customer logos ---------- */
  var logoTrack = $('.logos-track');
  if (motion && logoTrack) {
    $$('li', logoTrack).forEach(function (li) {
      var copy = li.cloneNode(true);
      copy.setAttribute('aria-hidden', 'true');
      logoTrack.appendChild(copy);
    });
    logoTrack.classList.add('is-loop');
  }

  if (!motion) return;

  /* =====================================================================
     Motion. ScrollTriggers are created in page order, top to bottom.
     ===================================================================== */
  gsap.registerPlugin(ST);
  if (SS) gsap.registerPlugin(SS);
  gsap.defaults({ ease: 'power3.out', duration: 0.9 });

  if (SS) smoother = SS.create({ wrapper: '#smooth-wrapper', content: '#smooth-content', smooth: 1.1, effects: true });

  function splitWords(el) {
    var words = [];
    (function walk(node) {
      Array.prototype.slice.call(node.childNodes).forEach(function (n) {
        if (n.nodeType === 1) return walk(n);
        if (n.nodeType !== 3) return;
        var frag = doc.createDocumentFragment();
        n.textContent.split(/(\s+)/).forEach(function (part) {
          if (!part) return;
          if (/^\s+$/.test(part)) return frag.appendChild(doc.createTextNode(' '));
          var s = doc.createElement('span');
          s.className = 'w'; s.textContent = part;
          frag.appendChild(s); words.push(s);
        });
        node.replaceChild(frag, n);
      });
    })(el);
    return words;
  }

  /* 1. Hero: one load sequence. The header button appears once the form has scrolled away. */
  (function hero() {
    gsap.timeline({ delay: 0.1 })
      .fromTo('.hero [data-enter]', { y: 24, opacity: 0 }, { y: 0, opacity: 1, duration: 0.8, stagger: 0.1 })
      .from('.hero-decor .rt', { y: 30, opacity: 0, duration: 0.9, stagger: 0.1 }, 0.3)
      .add(function () { $('.hero h1').classList.add('is-in'); }, 0.5);   // the underline draws in
    ST.create({
      trigger: card, start: 'bottom 90px', end: 'max',
      onToggle: function (self) { $('.top').classList.toggle('show-cta', self.isActive); }
    });
  })();

  /* 2. Usage: both pictures loop while they are on screen */
  (function usage() {
    var inView = function (el) { return { trigger: el, start: 'top 90%', end: 'bottom 5%', toggleActions: 'play pause resume pause' }; };
    // A year of opens, month by month: almost nothing, then a spike at each quarter end.
    var bars = $$('.viz--quarter i');
    var height = function (i, el) { return el.classList.contains('peak') ? 1 : (i + 1) % 3 ? 0.07 : 0.6; };
    gsap.timeline({ repeat: -1, repeatDelay: 0.4, scrollTrigger: inView('.viz--quarter') })
      .fromTo(bars, { scaleY: 0.07, opacity: 0.35 }, { scaleY: height, opacity: 1, duration: 0.5, ease: 'back.out(1.6)', stagger: 0.2 })
      .to(bars, { scaleY: 0.07, opacity: 0.35, duration: 0.5, ease: 'power2.inOut', stagger: 0.02 }, '+=2.4');
    // Two teams' reports slide together and turn out to be the same report.
    gsap.timeline({ repeat: -1, repeatDelay: 1.2, scrollTrigger: inView('.viz--twin') })
      .to('.twin--b', { x: -74, y: -22, duration: 1.2, ease: 'power3.inOut' }, 0.8)
      .to('.twin--a', { borderColor: '#dd4b78', duration: 0.3 }, '-=0.25')
      .to('.twin', { scale: 1.05, duration: 0.25, yoyo: true, repeat: 1, ease: 'power1.inOut' }, '<')
      .to('.twin--b', { x: 0, y: 0, duration: 1, ease: 'power3.inOut' }, '+=1.6')
      .to('.twin--a', { borderColor: 'rgba(255, 255, 255, 0.16)', duration: 0.3 }, '<');
    // The statement lights up word by word as it scrolls past.
    gsap.fromTo(splitWords($('.statement')), { opacity: 0.2 }, { opacity: 1, stagger: 0.1, ease: 'none', scrollTrigger: { trigger: '.statement', start: 'top 82%', end: 'bottom 45%', scrub: 0.4 } });
  })();

  /* 3. Five questions: a pinned scene on large screens, a single play-through on small ones */
  (function questions() {
    var sec = $('.q'), field = $('.q-field'), items = $$('.q-item'), lanes = $$('.q-lanes span');
    var LANES = ['move', 'merge', 'stay', 'retire', 'wait'];
    var COLOR = { move: '#217bc0', merge: '#25bec6', stay: '#92bc42', retire: '#dd4b78', wait: '#fbb148' };
    var plan = ['move', 'move', 'move', 'merge', 'merge', 'stay', 'stay', 'retire', 'retire', 'retire', 'wait', 'wait'];
    var startSlot = [7, 0, 12, 3, 9, 14, 5, 1, 10, 6, 13, 4];             // where each report sits before review
    var usage = [0.9, 0.72, 0.55, 0.6, 0.62, 0.35, 0.8, 0.05, 0.1, 0.03, 0.4, 0.3];
    var COL = 110.87, ROW = 109.58;                                       // one column or row, as a % of a tile

    var tiles = plan.map(function () {
      var t = doc.createElement('div');
      t.className = 'q-tile';
      t.innerHTML = '<div class="t-top"><i class="t-own"></i><i class="t-ok"></i></div><div class="t-bars"><i></i><i></i><i></i></div><div class="t-use"><i></i></div>';
      field.appendChild(t);
      return t;
    });
    var seen = {};
    var lanePos = plan.map(function (lane) {
      seen[lane] = (seen[lane] || 0) + 1;
      return { x: LANES.indexOf(lane) * COL, y: (seen[lane] - 1) * ROW };
    });
    var slotPos = startSlot.map(function (s) { return { x: (s % 5) * COL, y: Math.floor(s / 5) * ROW }; });
    var part = function (sel) { return tiles.map(function (t) { return $(sel, t); }); };
    var pair = [tiles[3], tiles[4]], retired = tiles.filter(function (t, i) { return plan[i] === 'retire'; });
    var approved = tiles.filter(function (t, i) { return plan[i] !== 'wait'; }).map(function (t) { return $('.t-ok', t); });

    gsap.set(part('.t-ok'), { scale: 0 });
    var tl = gsap.timeline({ paused: true, defaults: { ease: 'power2.inOut', duration: 0.8 } });
    // 1. Who owns this report? The scattered reports line up and each gets an owner.
    tl.fromTo(tiles,
        { xPercent: function (i) { return slotPos[i].x + (i % 3 - 1) * 7; }, yPercent: function (i) { return slotPos[i].y + (i % 2 ? 6 : -6); }, rotation: function (i) { return (i % 2 ? 1 : -1) * (4 + i % 4 * 2); } },
        { xPercent: function (i) { return slotPos[i].x; }, yPercent: function (i) { return slotPos[i].y; }, rotation: 0, stagger: 0.03 }, 0)
      .fromTo(part('.t-own'), { scale: 0 }, { scale: 1, duration: 0.4, ease: 'back.out(2.4)', stagger: 0.03 }, 0.3)
    // 2. Who uses it? Usage fills in. Some reports are barely opened.
      .fromTo(part('.t-use i'), { scaleX: 0 }, { scaleX: function (i) { return usage[i]; }, stagger: 0.03 }, 1)
    // 3. Does another report serve the same purpose? Two overlapping reports find each other.
      .to(pair[1], { xPercent: slotPos[3].x + 34, yPercent: slotPos[3].y + 30 }, 2)
      .to(pair, { boxShadow: '0 0 0 3px ' + COLOR.merge, duration: 0.5 }, 2.2)
    // 4. Move, merge, stay, retire or wait for review? Every report goes to its decision.
      .to(tiles, { xPercent: function (i) { return lanePos[i].x; }, yPercent: function (i) { return lanePos[i].y; }, borderColor: function (i) { return COLOR[plan[i]]; }, stagger: 0.035, duration: 0.85 }, 3)
      .to(pair, { boxShadow: '0 0 0 0px ' + COLOR.merge, duration: 0.4 }, 3)
      .to(retired, { opacity: 0.45, duration: 0.5 }, 3.5)
    // 5. Who approves, and who checks after cutover? Sign-offs land.
      .to(approved, { scale: 1, duration: 0.4, ease: 'back.out(2.6)', stagger: 0.05 }, 4.15)
      .set({}, {}, 5);
    tiles.forEach(function (t, i) { tl.to($$('.t-bars i', t), { backgroundColor: COLOR[plan[i]], duration: 0.5 }, 3.25 + i * 0.03); });

    function sync() {
      var p = tl.progress(), idx = Math.min(4, Math.floor(p * 5 + 0.0001));
      items.forEach(function (it, i) { it.classList.toggle('is-on', i === idx); it.classList.toggle('is-done', i < idx); });
      lanes.forEach(function (l) { l.classList.toggle('is-on', p >= 0.66); });
    }
    sec.classList.add('q--scrub');
    tl.eventCallback('onUpdate', sync);
    sync();

    var mm = gsap.matchMedia();
    mm.add('(min-width: 901px) and (min-height: 700px)', function () {
      ST.create({ trigger: '.q-pin', start: 'top top', end: '+=2400', pin: true, scrub: 0.6, anticipatePin: 1, animation: tl });
    });
    mm.add('(max-width: 900px), (max-height: 699px)', function () {
      var run = gsap.to(tl, { progress: 1, duration: 8, ease: 'none', paused: true });
      ST.create({ trigger: '.q-stage', start: 'top 72%', once: true, onEnter: function () { run.play(); } });
    });
  })();

  /* What each decision means: the report tile acts out the selected decision */
  (function decisions() {
    var stage = $('.d-stage'), A = $('.d-tile--a'), B = $('.d-tile--b');
    var cur = $('.d-zone--cur'), nw = $('.d-zone--new'), hold = $('.d-hold'), tl;
    var NEW = 263.6, HOLD = 131.8;   // distance to the new platform and to the review spot, as a % of the tile
    playDecision = function (d) {
      if (tl) tl.kill();
      [cur, nw, hold].forEach(function (z) { z.classList.remove('is-on'); });
      stage.dataset.decision = d;
      gsap.set([A, B], { clearProps: 'all' });
      gsap.set(B, { autoAlpha: 0 });
      tl = gsap.timeline({ defaults: { duration: 0.8, ease: 'power3.inOut' } });
      tl.fromTo(A, { scale: 0.5, autoAlpha: 0 }, { scale: 1, autoAlpha: 1, duration: 0.45, ease: 'back.out(1.8)' });
      if (d === 'move') {
        tl.to(A, { xPercent: NEW }).add(function () { nw.classList.add('is-on'); }, '-=0.25');
      } else if (d === 'merge') {
        tl.fromTo(B, { xPercent: 34, yPercent: 30, autoAlpha: 0 }, { autoAlpha: 1, duration: 0.35 })
          .to(B, { xPercent: 0, yPercent: 0, duration: 0.6 }, '+=0.25')
          .to(B, { autoAlpha: 0, duration: 0.2 })
          .fromTo(A, { scale: 1.14 }, { scale: 1, duration: 0.5, ease: 'back.out(2)' }, '<')
          .to(A, { xPercent: NEW })
          .add(function () { nw.classList.add('is-on'); }, '-=0.25');
      } else if (d === 'stay') {
        tl.to(A, { xPercent: 48, duration: 0.35, ease: 'power2.out' })
          .to(A, { xPercent: 0, duration: 0.9, ease: 'elastic.out(1, 0.45)' })
          .add(function () { cur.classList.add('is-on'); }, '-=0.7');
      } else if (d === 'retire') {
        tl.to(A, { filter: 'grayscale(1)', duration: 0.35 })
          .to(A, { yPercent: 70, rotation: 10, scale: 0.8, autoAlpha: 0, duration: 0.8, ease: 'power2.in' });
      } else {
        tl.to(A, { xPercent: HOLD })
          .add(function () { hold.classList.add('is-on'); }, '-=0.3')
          .to(A, { yPercent: -7, duration: 1.3, ease: 'sine.inOut', yoyo: true, repeat: -1 });
      }
    };
    ST.create({ trigger: stage, start: 'top 78%', once: true, onEnter: function () { playDecision('move'); } });
  })();

  /* 4. The Excel file: each point lights its column as it scrolls past */
  (function file() {
    points.forEach(function (p) {
      var n = +p.dataset.point;
      ST.create({ trigger: p, start: 'top 62%', end: 'bottom 62%', onEnter: function () { setPoint(n); }, onEnterBack: function () { setPoint(n); } });
    });
  })();

  /* 6. Atlas: the six BI tools wire into the inventory */
  (function atlas() {
    var svg = $('.atlas-svg'), wires = $$('.wires path', svg);
    wires.forEach(function (w) { w.setAttribute('pathLength', '1'); });
    gsap.timeline({ scrollTrigger: { trigger: svg, start: 'top 78%', once: true } })
      .from($$('.tools g', svg), { opacity: 0, duration: 0.5, stagger: 0.08 })
      .fromTo(wires, { strokeDasharray: 1, strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: 1.1, stagger: 0.08, ease: 'power2.inOut' }, 0.2)
      .from($$('.arc', svg), { strokeDasharray: '0 100', duration: 0.9, stagger: 0.08 }, 0.7)
      .from([$('.hub-core', svg), $('.hub-label', svg), $('.pulses', svg)], { opacity: 0, duration: 0.6, stagger: 0.1 }, 0.9);
  })();

  if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(function () { ST.refresh(); });
  addEventListener('load', function () { ST.refresh(); });
})();
