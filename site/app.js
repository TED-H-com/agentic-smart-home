(function () {
  var root = document.documentElement;
  function language(lang) {
    root.dataset.lang = lang;
    root.lang = lang === 'zh' ? 'zh-Hant' : 'en';
    document.title = root.getAttribute('data-title-' + lang);
    document.querySelector('meta[name="description"]').content = root.getAttribute('data-desc-' + lang);
    document.querySelectorAll('[data-language]').forEach(function (button) { button.setAttribute('aria-pressed', String(button.dataset.language === lang)); });
  }
  language(root.dataset.lang);
  document.querySelectorAll('[data-language]').forEach(function (button) {
    button.addEventListener('click', function () {
      language(button.dataset.language);
      try { localStorage.setItem('tedh-project-lang', button.dataset.language); } catch (_) {}
      var url = new URL(location.href); url.searchParams.set('lang', button.dataset.language === 'zh' ? 'zh-TW' : 'en');
      history.replaceState(null, '', url);
    });
  });
  document.querySelectorAll('[data-screen]').forEach(function (button) {
    button.addEventListener('click', function () {
      document.querySelectorAll('[data-screen]').forEach(function (item) { item.setAttribute('aria-pressed', String(item === button)); });
      document.querySelectorAll('[data-panel]').forEach(function (panel) { panel.hidden = panel.dataset.panel !== button.dataset.screen; });
    });
  });
  var menu = document.querySelector('.menu');
  if (menu) menu.addEventListener('click', function () {
    var open = menu.getAttribute('aria-expanded') !== 'true';
    menu.setAttribute('aria-expanded', String(open)); document.querySelector('.links').classList.toggle('open', open);
  });
})();

document.querySelectorAll('[data-example]').forEach(function (button) {
  button.addEventListener('click', function () {
    document.querySelectorAll('[data-example]').forEach(function (choice) {
      choice.setAttribute('aria-pressed', String(choice === button));
    });
    document.querySelectorAll('[data-result]').forEach(function (result) {
      result.hidden = result.dataset.result !== button.dataset.example;
    });
  });
});

(function () {
  const guide = document.querySelector('#guide');
  if (!guide) return;
  let light = 'entry';
  let repeat = 'daily';
  let current = 'ready';
  function localized(parent, zh, en) {
    for (const [lang, value] of [['zh',zh],['en',en]]) {
      const node = document.createElement('span');
      node.className = 'lang-' + lang;
      node.lang = lang === 'zh' ? 'zh-Hant' : 'en';
      node.textContent = value;
      parent.append(node);
    }
  }
  function replay() {
    const days = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
    const reasons = [
      ['會開燈','Would turn on'], ['略過，燈已亮','Skip, already on'],
      ['略過，剛關燈','Skip, just switched off'], ['缺少紀錄','Unknown state']
    ];
    const sample = light === 'entry' ? [0,1,3,0,0,1,2] : [1,0,0,3,2,0,0];
    const events = guide.querySelector('[data-events]');
    const summary = guide.querySelector('[data-totals]');
    events.replaceChildren();
    summary.replaceChildren();
    const counts = [0,0,0,0];
    for (let i=6; i>=0; i--) {
      const weekend = i === 0 || i === 6;
      if ((repeat === 'weekdays' && weekend) || (repeat === 'weekend' && !weekend)) continue;
      const reason = sample[i];
      counts[reason]++;
      const event = document.createElement('li');
      event.dataset.reason = String(reason);
      localized(event,'週' + '日一二三四五六'[i] + ' · ' + reasons[reason][0], days[i] + ' · ' + reasons[reason][1]);
      events.append(event);
    }
    const skipped = counts[1] + counts[2];
    localized(summary,'開燈 ' + counts[0] + ' 次，略過 ' + skipped + ' 次，未知 ' + counts[3] + ' 次',
      'Would turn on ' + counts[0] + ' · Skip ' + skipped + ' · Unknown ' + counts[3]);
  }
  function render(stage, detail) {
    current = stage;
    const enabled = stage === 'saved';
    const paused = stage === 'paused';
    const preview = stage === 'preview';
    const weekdays = repeat === 'weekdays';
    const outcome = light === 'entry' ? 'blocked' : weekdays ? 'outside' : 'pass';
    const states = [light, preview ? outcome : stage];
    if (detail === 'why' && enabled) states.push(light === 'entry' ? 'condition' : weekdays ? 'weekday' : 'finished');
    if (detail === 'replay') {
      replay();
      states.push('history');
    }
    if (preview && repeat === 'daily') states.push('conflict');
    if (detail === 'check') states.push(paused ? 'sleeping' : weekdays ? 'clear' : 'overlap');
    guide.querySelectorAll('[data-state]').forEach(el => { el.hidden = !states.includes(el.dataset.state); });
    const actions = ['reset'];
    if (enabled || paused) actions.push('check', 'remove', paused ? 'resume' : 'pause');
    else actions.push('preview');
    if (enabled) actions.push('why');
    if (preview) actions.push('save');
    if (preview || enabled || paused) actions.push('replay');
    if (preview && repeat === 'daily') actions.push('narrow');
    guide.querySelectorAll('[data-step]').forEach(el => {
      const action = el.dataset.step;
      if (['entry','study','daily','weekdays','weekend'].includes(action)) {
        el.setAttribute('aria-pressed', String(action === light || action === repeat));
        el.disabled = enabled || paused;
      } else el.hidden = !actions.includes(action);
    });
  }
  guide.addEventListener('click', event => {
    const button = event.target.closest('button[data-step]');
    if (!button || button.hidden || button.disabled) return;
    const step = button.dataset.step;
    if (step === 'reset' || step === 'entry') light = 'entry';
    if (step === 'study') light = 'study';
    if (step === 'reset') repeat = 'daily';
    if (['daily','weekdays','weekend'].includes(step)) repeat = step;
    if (step === 'narrow') repeat = 'weekdays';
    render(({save:'saved', pause:'paused', resume:'saved', why:'saved', preview:'preview',
      check:current, replay:current, narrow:'preview'})[step] || 'ready', step);
    if (button.hidden) guide.querySelector('.system:last-child button:not([hidden])')?.focus();
  });
  render('ready');
})();

(function () {
  const chat = document.querySelector('[data-result="chat"]');
  if (!chat) return;
  const review = chat.querySelector('[data-chat-review]');
  const choices = chat.querySelectorAll('[data-printer]');
  function show(choice, result) {
    choices.forEach(el => el.setAttribute('aria-pressed', String(el === choice)));
    review.hidden = !choice || Boolean(result);
    chat.querySelectorAll('[data-chat-result]').forEach(el => { el.hidden = el.dataset.chatResult !== result; });
  }
  choices.forEach(choice => choice.addEventListener('click', () => show(choice)));
  chat.querySelectorAll('[data-chat]').forEach(button => button.addEventListener('click', () => {
    const selected = chat.querySelector('[data-printer][aria-pressed="true"]');
    if (selected && !review.hidden) show(button.dataset.chat === 'approve' ? selected : null, button.dataset.chat);
  }));
  document.querySelectorAll('[data-example]').forEach(el => el.addEventListener('click', () => show(null)));
})();
