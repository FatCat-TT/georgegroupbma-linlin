(() => {
  const catalog = document.getElementById('site-locales');
  if (!catalog) return;

  const { text, attributes, structuredData } = JSON.parse(catalog.textContent);
  const normalize = value => value.trim().replace(/\s+/gu, ' ');
  const originals = new WeakMap();
  let englishSchema;
  const has = (dictionary, key) => Object.prototype.hasOwnProperty.call(dictionary, key);
  const localizedMeta = new Set([
    'description', 'og:title', 'og:description', 'og:site_name', 'og:locale',
    'og:image:alt', 'twitter:title', 'twitter:description'
  ]);
  const fields = ['alt', 'title', 'placeholder', 'aria-label', 'content'];
  const storageKey = 'gg-site-language';
  const sourceByTranslation = new Map([text, attributes].map(dictionary => [
    dictionary, new Map(Object.entries(dictionary).map(([source, translation]) => [translation, source]))
  ]));
  let language;

  function preferredLanguage() {
    const explicit = new URL(location.href).searchParams.get('lang');
    if (explicit === 'en' || explicit === 'zh') return explicit;
    try {
      return localStorage.getItem(storageKey) === 'zh' ? 'zh' : 'en';
    } catch {
      return 'en';
    }
  }

  function setLanguageParam(url, value) {
    url.searchParams.set('lang', value);
    return url.pathname + url.search + url.hash;
  }

  function translatedValue(owner, field, current, dictionary, copied, override) {
    const saved = originals.get(owner)?.get(field);
    // A gallery, menu or other widget may replace the source text after page load.
    let original = saved && current === saved.translated ? saved.original : current;
    if (!saved && copied && language === 'zh' && !has(dictionary, normalize(current))) {
      // A carousel can clone markup that has already been translated.
      const source = sourceByTranslation.get(dictionary).get(normalize(current));
      if (source) original = current.replace(/\S(?:[\s\S]*\S)?/u, () => source);
    }
    const key = normalize(original);
    const translation = override ?? (has(dictionary, key) ? dictionary[key] : undefined);
    if (translation === undefined) return original;
    const translated = original.replace(/\S(?:[\s\S]*\S)?/u, () => translation);
    if (!originals.has(owner)) originals.set(owner, new Map());
    originals.get(owner).set(field, { original, translated });
    return language === 'zh' ? translated : original;
  }

  function localizeText(node, copied) {
    const parent = node.parentElement;
    if (!parent || !node.data.trim() && !originals.has(node)) return;
    if (parent.closest('script, style, noscript, template, textarea, .language-options')) return;
    const value = translatedValue(node, 'text', node.data, text, copied, parent.dataset.zhText);
    if (value !== node.data) node.data = value;
  }

  function updateLink(link) {
    const raw = link.getAttribute('href');
    if (!raw || raw.startsWith('#')) return;
    if (link.closest('.language-options')) {
      const selected = link.hreflang === 'zh-CN' ? 'zh' : 'en';
      if (selected === language) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
      const target = setLanguageParam(new URL(location.href), selected);
      if (raw !== target) link.setAttribute('href', target);
    } else {
      let url;
      try { url = new URL(raw, location.href); } catch { return; }
      if (url.origin !== location.origin || !/\/(?:index(?:\.zh)?\.html)?$/.test(url.pathname)) return;
      const target = setLanguageParam(url, language);
      if (raw !== target) link.setAttribute('href', target);
    }
  }

  function localizeElement(element, copied) {
    for (const field of fields) {
      if (!element.hasAttribute(field)) continue;
      if (field === 'content' && (element.tagName !== 'META' ||
          !localizedMeta.has(element.getAttribute('property') || element.getAttribute('name')))) continue;
      const current = element.getAttribute(field);
      const value = translatedValue(element, field, current, attributes, copied);
      if (value !== current) element.setAttribute(field, value);
    }
    if (element.matches('a[href]')) updateLink(element);
    if (element.matches('.language-picker summary span[lang]')) {
      element.lang = language === 'zh' ? 'zh-CN' : 'en';
    }
    if (element.matches('.tve_share_item[data-href]')) {
      const url = new URL(element.dataset.href, location.href);
      url.searchParams.set('lang', language);
      element.dataset.href = url.href;
    }
  }

  function localizeTree(root, copied = false) {
    if (root.nodeType === Node.TEXT_NODE) return localizeText(root, copied);
    if (root.nodeType !== Node.ELEMENT_NODE) return;
    localizeElement(root, copied);
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        return node.nodeType === Node.ELEMENT_NODE && node.matches('script,style,template,noscript,textarea')
          ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
      }
    });
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (node.nodeType === Node.TEXT_NODE) localizeText(node, copied);
      else localizeElement(node, copied);
    }
  }

  const observer = new MutationObserver(records => {
    for (const record of records) {
      if (record.type === 'childList') record.addedNodes.forEach(node => localizeTree(node, true));
      else if (record.type === 'characterData') localizeText(record.target);
      else localizeElement(record.target);
    }
  });

  function render(value) {
    observer.disconnect();
    language = value;
    document.documentElement.lang = value === 'zh' ? 'zh-CN' : 'en-US';
    localizeTree(document.documentElement);
    const seo = document.querySelector('script[type="application/ld+json"]');
    if (seo && seo.textContent.trim() && structuredData) {
      if (englishSchema === undefined) englishSchema = seo.textContent;
      seo.textContent = value === 'zh' ? JSON.stringify(structuredData) : englishSchema;
    }
    observer.observe(document.documentElement, {
      subtree: true, childList: true, characterData: true, attributes: true,
      attributeFilter: fields.concat('href')
    });
  }

  function closePicker(picker) {
    picker.open = false;
    picker.querySelector('summary').focus({ preventScroll: true });
  }

  // Handle this control before the theme can defer or replay the first tap.
  window.addEventListener('click', event => {
    if (!(event.target instanceof Element) || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const control = event.target.closest('.language-picker summary, .language-options a');
    if (!control) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const picker = control.closest('details');
    if (control.tagName === 'SUMMARY') {
      picker.open = !picker.open;
      return;
    }
    const selected = control.hreflang === 'zh-CN' ? 'zh' : 'en';
    render(selected);
    try { history.replaceState(history.state, '', setLanguageParam(new URL(location.href), selected)); }
    catch { /* Embedded browsers may restrict history updates. */ }
    try { localStorage.setItem(storageKey, selected); } catch { /* Storage is optional. */ }
    closePicker(picker);
  }, true);

  document.addEventListener('click', event => {
    for (const picker of document.querySelectorAll('.language-picker[open]')) {
      if (!picker.contains(event.target)) picker.open = false;
    }
  });
  document.addEventListener('keydown', event => {
    const picker = event.target.closest('.language-picker[open]');
    if (event.key === 'Escape' && picker) closePicker(picker);
  });
  document.addEventListener('focusout', event => {
    const picker = event.target.closest('.language-picker[open]');
    if (picker && !picker.contains(event.relatedTarget)) picker.open = false;
  });

  window.addEventListener('popstate', () => render(preferredLanguage()));
  render(preferredLanguage());
  // The observer also translates body content as it is parsed, before slow embeds finish.
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => render(language), { once: true });
  }
})();
