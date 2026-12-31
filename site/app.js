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
  function render(stage, detail) {
    const enabled = stage === 'saved';
    const paused = stage === 'paused';
    const preview = stage === 'preview';
    const weekdays = repeat === 'weekdays';
    const outcome = light === 'entry' ? 'blocked' : weekdays ? 'outside' : 'pass';
    const states = [light, preview ? outcome : stage];
    if (detail === 'why' && enabled) states.push(light === 'entry' ? 'condition' : weekdays ? 'weekday' : 'finished');
    if (detail === 'check') states.push(paused ? 'sleeping' : weekdays ? 'clear' : 'overlap');
    guide.querySelectorAll('[data-state]').forEach(el => { el.hidden = !states.includes(el.dataset.state); });
    const actions = ['reset'];
    if (enabled || paused) actions.push('check', 'remove', paused ? 'resume' : 'pause');
    else actions.push('preview');
    if (enabled) actions.push('why');
    if (preview) actions.push('save');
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
    const check = guide.querySelector('[data-state="paused"]').hidden ? 'saved' : 'paused';
    render(({save:'saved', pause:'paused', resume:'saved', why:'saved', preview:'preview', check})[step] || 'ready', step);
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
