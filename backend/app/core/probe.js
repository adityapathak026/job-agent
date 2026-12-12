/* Probe a live application form/modal for submit-safety evidence.
 *
 * Reports FACTS ONLY — it never decides. preflight.py adjudicates, so the rule
 * "is this safe to submit" lives in one auditable, unit-tested place.
 *
 * Résumé evidence comes in three shapes: a file input holding a File, a selected
 * résumé card naming a previously-uploaded PDF, or plain text naming the file. All
 * three are reported separately; the adjudicator weighs them.
 *
 * Run with Playwright: page.evaluate(PROBE_JS) — returns an object, not a string.
 */
(() => {
  const root =
    document.querySelector('.artdeco-modal, div[role=dialog], [class*=modal][class*=apply]') ||
    document.querySelector('form[action*="apply"], form#application-form, form[data-qa], form') ||
    document.body;

  const txt = (root.innerText || '').replace(/\s+/g, ' ');
  const vis = (el) => {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };

  const clean = (s) => (s || '').trim().replace(/\s+/g, ' ').slice(0, 160);
  const labelFor = (el) => {
    const aria = el.getAttribute('aria-label');
    if (aria) return clean(aria);
    const lb = el.getAttribute('aria-labelledby');
    if (lb) {
      const t = lb.split(/\s+/).map((id) => (document.getElementById(id) || {}).innerText || '').join(' ');
      if (t.trim()) return clean(t);
    }
    if (el.id) {
      const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (l && l.innerText.trim()) return clean(l.innerText);
    }
    const wrap = el.closest('label');
    if (wrap && wrap.innerText.trim()) return clean(wrap.innerText);
    if (el.placeholder) return clean(el.placeholder);
    const grp = el.closest('fieldset, [role=group], [role=radiogroup], div');
    if (grp) {
      const legend = grp.querySelector('legend, label, [class*=label], [class*=question]');
      if (legend && legend.innerText.trim()) return clean(legend.innerText);
      if (grp.innerText.trim()) return clean(grp.innerText);
    }
    return '';
  };

  // For a radio/checkbox, the question is on an ancestor (legend / question title), not on
  // the option's own <label>. Walk up and take the first heading-like child whose text is
  // not one of the option labels.
  const groupLabel = (el, optionLabels) => {
    let node = el.parentElement;
    for (let i = 0; i < 6 && node && node !== root; i++) {
      const cand = [...node.children].find((ch) =>
        /^(LEGEND|LABEL|H1|H2|H3|H4|H5|P|SPAN|DIV)$/.test(ch.tagName) &&
        !ch.querySelector('input,select,textarea') &&
        (ch.innerText || '').trim() &&
        !optionLabels.includes((ch.innerText || '').trim()));
      if (cand) return clean(cand.innerText);
      const lb = node.getAttribute && node.getAttribute('aria-labelledby');
      if (lb) {
        const t = lb.split(/\s+/).map((id) => (document.getElementById(id) || {}).innerText || '').join(' ');
        if (t.trim()) return clean(t);
      }
      node = node.parentElement;
    }
    return '';
  };

  const controls = [...root.querySelectorAll('input,select,textarea,[role=combobox],[contenteditable=true]')]
    .filter((el) => vis(el) && !['hidden', 'submit', 'button', 'image', 'reset'].includes(el.type));

  const fields = controls
    .filter((el) => el.type !== 'file')
    .map((el, idx) => {
      const tag = el.tagName.toLowerCase();
      const type = el.type || el.getAttribute('role') || tag;
      const isChoice = type === 'radio' || type === 'checkbox';
      let filled;
      if (isChoice) {
        filled =
          !!root.querySelector(`input[name="${CSS.escape(el.name || '~none~')}"]:checked`) || el.checked;
      } else if (tag === 'select') {
        filled = !!(el.value && el.value !== '' && !/^(select|choose|--)/i.test(el.options[el.selectedIndex]?.text || ''));
      } else if (el.getAttribute('contenteditable') === 'true') {
        filled = !!(el.innerText || '').trim();
      } else {
        filled = !!(el.value || '').trim();
      }
      const options =
        tag === 'select'
          ? [...el.options].map((o) => o.text.trim()).filter(Boolean).slice(0, 40)
          : isChoice
            ? [...root.querySelectorAll(`input[name="${CSS.escape(el.name || '~none~')}"]`)]
                .map((o) => labelFor(o)).filter(Boolean).slice(0, 40)
            : [];
      let label = labelFor(el);
      if (isChoice) label = groupLabel(el, options) || label;
      return {
        idx,
        tag,
        type,
        name: el.name || '',
        id: el.id || '',
        label,
        options,
        required:
          el.required ||
          el.getAttribute('aria-required') === 'true' ||
          /\*/.test(label) ||
          /\brequired\b/i.test(label),
        filled,
        valueLen: ((el.value || el.innerText || '') + '').length,
      };
    });

  // Collapse radio/checkbox groups so a 4-option group isn't 4 "unfilled" rows.
  const seen = new Set();
  const dedup = fields.filter((f) => {
    if (!['radio', 'checkbox'].includes(f.type) || !f.name) return true;
    if (seen.has(f.name)) return false;
    seen.add(f.name);
    return true;
  });

  const fileInputs = [...root.querySelectorAll('input[type=file]')].map((el) => ({
    name: el.name || '',
    id: el.id || '',
    accept: el.getAttribute('accept') || '',
    label: labelFor(el),
    fileCount: el.files ? el.files.length : 0,
    fileName: el.files && el.files[0] ? el.files[0].name : '',
    visible: vis(el),
  }));

  const fileNameInText = txt.match(/[\w \-().]+\.(pdf|docx?|rtf)\b/i);
  const selectedResumeCard = [...root.querySelectorAll('[class*=resume],[class*=Resume],[class*=cv-],[data-qa*=resume]')]
    .some((c) => vis(c) && (c.querySelector('input:checked') || /\bselected\b/i.test(c.className) || c.getAttribute('aria-checked') === 'true'));

  const btn = (re) =>
    [...root.querySelectorAll('button,[role=button],input[type=submit],a[class*=btn]')]
      .filter(vis)
      .map((b) => (b.innerText || b.value || b.getAttribute('aria-label') || '').trim())
      .filter((t) => re.test(t));

  const progress = (txt.match(/(\d{1,3})%/) || [])[1];
  const iframes = [...document.querySelectorAll('iframe')].filter(vis).map((f) => f.src || '').slice(0, 5);

  return {
    url: location.href,
    inModal: !!document.querySelector('.artdeco-modal, div[role=dialog]'),
    progress: progress ? Number(progress) : null,
    heading: ((root.querySelector('h1,h2,h3') || {}).innerText || '').trim().slice(0, 120),
    fields: dedup,
    requiredUnfilled: dedup.filter((f) => f.required && !f.filled),
    fileInputs,
    resumeEvidence: {
      fileInputWithFile: fileInputs.some((f) => f.fileCount > 0),
      fileNameInText: fileNameInText ? fileNameInText[0] : '',
      selectedResumeCard,
      hasFileInput: fileInputs.length > 0,
    },
    buttons: {
      submit: btn(/^(submit|submit application|apply now|send application|apply|complete application)$/i),
      review: btn(/^review/i),
      next: btn(/^(next|continue|save and continue)/i),
    },
    dangerHits: [
      'aadhaar', 'aadhar', 'pan number', 'pan card', 'bank account', 'ifsc', 'password',
      'registration fee', 'processing fee', 'payment', 'pay now', 'credit card', 'debit card',
      'upi', 'cvv', 'passport number', 'social security', 'ssn', 'date of birth',
    ].filter((k) => new RegExp(k.replace(/ /g, '\\s*'), 'i').test(txt)),
    captcha:
      /i'm not a robot|verify you are human|complete the security check/i.test(txt) ||
      [...document.querySelectorAll('iframe[src*="recaptcha/api2/anchor"], iframe[src*="recaptcha/enterprise/anchor"]')]
        .some((f) => vis(f) && !/size=invisible/.test(f.src)) ||
      [...document.querySelectorAll('iframe[src*="hcaptcha.com"], iframe[src*="challenges.cloudflare.com"]')]
        .some((f) => vis(f) && f.getBoundingClientRect().width > 100) ||
      [...document.querySelectorAll('.g-recaptcha:not([data-size=invisible]), .h-captcha')].some(vis),
    iframes,
    textSample: txt.slice(0, 1500),
  };
})()
