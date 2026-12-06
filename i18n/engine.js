/* ALTB i18n engine — DOM'dagi barcha matnni (va placeholder/title/aria-label) tarjima qiladi.
   Inglizcha matn manba hisoblanadi; tilni almashtirganda asl matn aynan tiklanadi.
   Dinamik qo'shilgan/o'zgargan matnlar MutationObserver orqali ham tarjima qilinadi. */
(function () {
  "use strict";
  var KEY = "altb_lang";
  var DICT = window.ALTB_DICT || {};
  var KEEP = new Set(window.ALTB_KEEP || []);
  var PATTERNS = (window.ALTB_PATTERNS || []).map(function (p) { return [new RegExp(p[0]), p[1]]; });
  var SKIP = { SCRIPT: 1, STYLE: 1, CODE: 1, PRE: 1, TEXTAREA: 1, NOSCRIPT: 1, SVG: 1 };
  var ATTRS = ["placeholder", "title", "aria-label", "alt"];
  var lang = "en";
  var textState = new WeakMap(), attrState = new WeakMap();
  var missing = new Set();

  var REV = Object.create(null);                       // o'zbekcha -> inglizcha (kod tarjima qilingan matnni saqlab, qayta qo'ysa)
  Object.keys(DICT).forEach(function (en) { var uz = DICT[en]; if (!(uz in REV)) REV[uz] = en; });

  function norm(s) { return s.replace(/\s+/g, " ").trim(); }
  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }

  function lookup(en) {
    var k = norm(en);
    if (!k) return null;
    if (has(DICT, k)) return DICT[k];
    for (var i = 0; i < PATTERNS.length; i++) {
      var m = k.match(PATTERNS[i][0]);
      if (m) return k.replace(PATTERNS[i][0], PATTERNS[i][1]);
    }
    return null;
  }

  function translateKeepingSpace(en) {                  // chekkadagi bo'shliqlarni saqlaydi
    var uz = lookup(en);
    if (uz == null) return null;
    return en.match(/^\s*/)[0] + uz + en.match(/\s*$/)[0];
  }

  function original(cur) {                              // joriy qiymat allaqachon tarjima bo'lsa, inglizchasini topamiz
    var back = REV[norm(cur)];
    return back ? cur.match(/^\s*/)[0] + back + cur.match(/\s*$/)[0] : cur;
  }

  // Tarjima qilinmagan matnlar hisoboti (audit uchun). Trafik ma'lumotiga o'xshash qatorlar
  // (metod, davomiylik, yo'l, URL, header nomi, MIME turi, bosh harflar) interfeys matni emas.
  function dataLike(k) {
    return /^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)$/.test(k) || /^\d+\s?ms$/.test(k) ||
           /^[A-Z]{2}$/.test(k) || /^[a-z0-9.\-_\/:+;=*,()%?&#@]+$/.test(k);
  }
  function note(en) {
    var k = norm(en);
    if (lang === "uz" && /[A-Za-z]{2}/.test(k) && !KEEP.has(k) && !dataLike(k)) missing.add(k);
  }

  function skipped(el) { return !el || (el.closest && el.closest("[data-no-i18n]")); }

  function applyText(node) {
    var parent = node.parentNode;
    if (!parent || (parent.nodeType === 1 && (SKIP[parent.tagName.toUpperCase()] || skipped(parent)))) return;
    var cur = node.nodeValue, st = textState.get(node);
    if (!st || (cur !== st.en && cur !== st.applied)) { st = { en: original(cur), applied: cur }; textState.set(node, st); }
    var target = st.en;
    if (lang === "uz") { var t = translateKeepingSpace(st.en); if (t != null) target = t; else note(st.en); }
    if (cur !== target) node.nodeValue = target;
    st.applied = target;
  }

  function applyAttrs(el) {
    if (skipped(el)) return;
    var map = attrState.get(el);
    for (var i = 0; i < ATTRS.length; i++) {
      var a = ATTRS[i];
      if (!el.hasAttribute(a)) continue;
      var cur = el.getAttribute(a), st = map && map[a];
      if (!st || (cur !== st.en && cur !== st.applied)) {
        map = map || {}; st = map[a] = { en: original(cur), applied: cur }; attrState.set(el, map);
      }
      var target = st.en;
      if (lang === "uz") { var t = translateKeepingSpace(st.en); if (t != null) target = t; else note(st.en); }
      if (cur !== target) el.setAttribute(a, target);
      st.applied = target;
    }
  }

  function walk(root) {
    if (root.nodeType === 3) { applyText(root); return; }
    if (root.nodeType === 1) { if (SKIP[root.tagName.toUpperCase()]) return; applyAttrs(root); }
    if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
    var tw = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) { return n.nodeType === 1 && SKIP[n.tagName.toUpperCase()] ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT; }
    });
    var n;
    while ((n = tw.nextNode())) { if (n.nodeType === 3) applyText(n); else applyAttrs(n); }
  }

  function paintToggles() {
    document.querySelectorAll("[data-lang-toggle]").forEach(function (b) {
      b.textContent = lang === "uz" ? "\uD83C\uDF10 EN" : "\uD83C\uDF10 UZ";
      b.setAttribute("aria-label", lang === "uz" ? "Switch to English" : "O'zbek tiliga o'tish");
    });
    document.querySelectorAll("[data-lang-select]").forEach(function (s) { s.value = lang; });
  }

  function setLang(next) {
    lang = next === "uz" ? "uz" : "en";
    try { localStorage.setItem(KEY, lang); } catch (e) {}
    document.documentElement.setAttribute("lang", lang);
    walk(document.documentElement);
    paintToggles();
    document.dispatchEvent(new CustomEvent("altb-lang", { detail: lang }));
  }

  function initialLang() {
    var saved = null;
    try { saved = localStorage.getItem(KEY); } catch (e) {}
    if (saved === "uz" || saved === "en") return saved;
    return (navigator.language || "").toLowerCase().indexOf("uz") === 0 ? "uz" : "en";
  }

  var observer = new MutationObserver(function (muts) {
    if (lang !== "uz") return;                          // inglizcha foydalanuvchi uchun hech qanday yuk yo'q
    muts.forEach(function (m) {
      if (m.type === "characterData") applyText(m.target);
      else if (m.type === "attributes") applyAttrs(m.target);
      else m.addedNodes.forEach(walk);
    });
  });

  function start() {
    observer.observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
    document.addEventListener("click", function (e) {
      var t = e.target.closest && e.target.closest("[data-lang-toggle]");
      if (t) setLang(lang === "uz" ? "en" : "uz");
    });
    document.addEventListener("change", function (e) {
      if (e.target.matches && e.target.matches("[data-lang-select]")) setLang(e.target.value);
    });
    var first = initialLang();
    if (first === "uz") setLang("uz"); else { document.documentElement.setAttribute("lang", "en"); paintToggles(); }
  }

  window.ALTB_I18N = {
    setLang: setLang,
    get lang() { return lang; },
    t: function (en) { var s = String(en); if (lang !== "uz") return s; var t = translateKeepingSpace(s); return t == null ? s : t; },
    untranslated: function () { return Array.from(missing); }
  };

  var nativeAlert = window.alert;
  window.alert = function (m) { return nativeAlert.call(window, window.ALTB_I18N.t(m)); };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
