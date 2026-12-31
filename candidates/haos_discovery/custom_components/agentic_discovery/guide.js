// Native admin panel. All household text is inserted as text nodes.
class AgenticGuide extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: 'open'});
  }

  set hass(hass) {
    const changed = this.ha?.connection !== hass.connection || this.ha?.language !== hass.language;
    this.ha = hass;
    if (changed && this.isConnected) this.start();
  }

  connectedCallback() { if (this.ha) this.start(); }
  disconnectedCallback() { this.epoch = null; }

  start() {
    const zh = this.ha.language.startsWith('zh');
    this.t = (en, tw) => zh ? tw : en;
    this.epoch = {};
    this.shadowRoot.innerHTML = `<style>
      :host{display:block;height:100%;overflow:auto;background:var(--primary-background-color);
        color:var(--primary-text-color);font:16px/1.6 system-ui,sans-serif}
      main{max-width:760px;margin:auto;padding:20px 16px 90px}
      h1{font-size:26px}h2{font-size:19px;margin:0 0 8px}p{margin:8px 0 14px}
      section{background:var(--card-background-color);border:1px solid var(--divider-color);
        border-radius:18px;padding:18px;margin:16px 0;overflow-wrap:anywhere}
      button,a{display:inline-block;box-sizing:border-box;max-width:100%;border:1px solid var(--divider-color);
        background:transparent;color:inherit;font:inherit;cursor:pointer;border-radius:12px;
        padding:10px 14px;margin:4px;text-decoration:none;overflow-wrap:anywhere}
      button:hover,a:hover{border-color:var(--primary-color)}.primary{background:#126356;color:white}
      [aria-busy=true] button{opacity:.65}#message{font-weight:600;white-space:pre-line}
      fieldset{border:1px solid var(--divider-color);border-radius:12px;margin:12px 0;min-width:0}
      fieldset label{display:inline-flex;align-items:center;min-height:42px;gap:5px;margin:0 12px 0 0}
      fieldset input{width:19px;height:19px;accent-color:#126356}
      label{display:block;margin:8px 0}select,input{padding:9px;max-width:100%;font:inherit;box-sizing:border-box}
    </style><main><ha-menu-button></ha-menu-button><h1>Agentic Home</h1>
    <div id="message" role="status" tabindex="-1"></div><div id="body"></div></main>`;
    this.shadowRoot.querySelector('ha-menu-button').hass = this.ha;
    this.body = this.shadowRoot.querySelector('#body');
    this.message = this.shadowRoot.querySelector('#message');
    this.run(() => this.home());
  }

  el(parent, tag, text = '') {
    const item = document.createElement(tag);
    item.textContent = text;
    parent.append(item);
    return item;
  }

  card(title, details) {
    const box = this.el(this.body, 'section');
    this.el(box, 'h2', title);
    if (details) this.el(box, 'p', details);
    return box;
  }

  button(box, label, work, primary = false) {
    const button = this.el(box, 'button', label);
    if (primary) button.className = 'primary';
    const view = this.epoch;
    button.onclick = () => {
      if (this.epoch === view && button.isConnected) this.run(work);
    };
  }

  async run(work) {
    const epoch = this.epoch;
    if (!epoch || epoch.busy) return;
    epoch.busy = true;
    this.setAttribute('aria-busy', 'true');
    this.message.textContent = this.t('Checking…', '核對中…');
    try {
      const note = await work();
      if (this.epoch === epoch) this.message.textContent = note || '';
    } catch {
      if (this.epoch === epoch) {
        this.body.replaceChildren();
        this.message.textContent = this.t('Could not verify. Check status before retrying.', '無法核對，重試前請先檢查狀態。');
        this.back(this.body);
      }
    } finally {
      epoch.busy = false;
      if (this.epoch === epoch) {
        this.setAttribute('aria-busy', 'false');
        if (this.body.querySelector('[role=log]')) {
          this.body.querySelector('form input')?.focus({preventScroll:true});
        } else this.message.focus();
      }
    }
  }

  async wait() {
    const epoch = this.epoch;
    await new Promise(resolve => setTimeout(resolve, 200));
    if (!epoch || epoch !== this.epoch) throw Error('View changed');
  }

  async call(action, args = {}) {
    return this.native('callWS', {type: 'agentic_discovery/guide', action, ...args});
  }

  async native(method, ...args) {
    const epoch = this.epoch;
    if (!epoch || !this.isConnected) throw Error('View closed');
    const reply = await this.ha[method](...args);
    if (!epoch || epoch !== this.epoch) throw Error('View changed');
    return reply;
  }

  back(box) { this.button(box, this.t('Check status', '核對狀態'), () => this.home()); }

  async home() {
    const t = this.t;
    const data = await this.call('list');
    this.body.replaceChildren();
    const chat = this.card(t('Ask Agentic Home', '詢問 Agentic Home'),
      t('Choose a device or ask about a light here. No model account needed.', '在這裡選一台裝置，或詢問燈具狀態。免模型帳號。'));
    this.button(chat,t('Start local chat','開始本機對話'),() => this.chatView(),true);
    if (data.offer) {
      const review = this.card(t('AI request · Preview', 'AI 提議 · Preview'),
        t('Review every device. Expires after 90 seconds.', '請逐一核對裝置，提議 90 秒後失效。'));
      for (const label of data.offer.labels) this.el(review,'p',label);
      for (const [action, label] of [['reject',t('Reject','拒絕')], ['approve',t('Add listed devices','只加入以上裝置')]]) {
        this.button(review,label,async () => {
          const r = await this.call(action,{ticket:data.offer.ticket});
          await this.home();
          if (r.status === 'cancelled') return t('Cancelled.', '已取消。');
          if (r.status !== 'submitted') return t('Review expired or busy.', '提議已失效或忙碌中。');
          return t('Loaded: ', '已載入 ') + r.result.loaded + ' / ' + data.offer.labels.length + t('. Check status before retrying.', '，請先核對狀態。');
        });
      }
    }
    const list = this.card(t('Choose one device', '選擇一台裝置'),
      t('Review its label first. This will not authorize other devices.', '先核對標籤。這次選取不會授權其他裝置。'));
    if (!data.supported) this.el(list,'p',t('This Core version is read-only.', '此 Core 版本僅供讀取。'));
    else if (!data.devices.length) this.el(list,'p',t('No new devices ready. Check pairing below.', '暫無可直接加入的裝置，請查看下方配對選項。'));
    for (const device of data.devices) {
      this.button(list, device.label, () => this.review(device.id));
    }
    this.button(list, t('Search again', '重新探索'), async () => {
      const {status} = await this.call('refresh');
      await this.home();
      if (status === 'cooldown') return t('Wait 30 seconds between searches.', '兩次探索請間隔 30 秒。');
      if (status === 'offline') return t('Check Zeroconf and your network.', '請檢查 Zeroconf 和網路。');
      return t('Search requested.', '已要求探索。');
    });
    this.back(list);
    const status = this.card(t('Connection status', '連線狀態'), t(
      data.counts.loaded + ' integrations loaded · ' + data.counts.linked + ' linked devices',
      '已載入 ' + data.counts.loaded + ' 筆 · 關聯裝置 ' + data.counts.linked + ' 台'));
    this.rooms(data, status);
    this.lighting(data);
    this.diagnostics();
    if (data.supported) this.library();
    this.pairing(data.protocols);
  }

  chatView() {
    const t = this.t;
    this.body.replaceChildren();
    const box = this.card(t('Local conversation','本機對話'),t(
      'Only Agentic Home handles this conversation. Do not enter passwords or pairing codes.',
      '只由本機 Agentic Home 回覆。請勿輸入密碼或配對碼。'));
    const history = this.el(box,'div');
    history.setAttribute('role','log');
    history.style.whiteSpace = 'pre-line';
    const next = this.el(box,'div');
    const form = this.el(box,'form');
    const label = this.el(form,'label',t('Ask about a device or rule','詢問裝置或規則'));
    const input = this.el(label,'input');
    input.type = 'text';
    input.maxLength = 512;
    input.style.width = '100%';
    input.autocomplete = 'off';
    input.placeholder = t("Why didn't light.entry turn on?",'昨晚玄關燈怎麼沒亮？');
    const send = this.el(form,'button',t('Send','送出'));
    send.type = 'submit';
    this.back(box);
    let ticket;
    const ask = async text => {
      if (!text.trim() || !box.isConnected) return;
      input.value = '';
      next.replaceChildren();
      this.el(history,'p',t('You · ','你 · ') + text);
      const args = {text, language:this.ha.language};
      if (ticket) args.ticket = ticket;
      ticket = null;
      const response = await this.call('chat', args);
      if (!box.isConnected) return;
      const info = response.message || t('Review expired or unavailable. Check status first.',
        '對話已逾時或暫時無法回覆，請先核對狀態。');
      this.el(history,'p','Agentic Home · ' + info);
      while (history.children.length > 12) history.firstChild.remove();
      ticket = response.ticket;
      if (!ticket) {
        for (const plan of response.plans || []) {
          const label = t('Preview ', '試算 ') + this.label(plan.light) + ' · ' + this.scheduleLabel(plan);
          this.button(next,label,() => this.preview(plan),true);
        }
        shortcuts();
      } else {
        if (response.stage === 'choose') {
          response.choices.forEach((name,i) => this.button(next,(i+1) + ' · ' + name, () =>
            ask(t('choose ' + (i+1),'選第' + (i+1) + '台'))));
        } else {
          this.button(next,t('Approve listed devices','核准以上裝置'), () => ask(t('confirm add','確認加入')),true);
        }
        this.button(next,t('Cancel request','取消要求'), () => ask(t('cancel','取消')));
      }
      next.scrollIntoView({block:'nearest'});
    };
    const shortcuts = () => {
      this.button(next,t('Check light rules','檢查燈光規則'), () => this.health());
      this.button(next,t('Plan a light rule','安排開燈'),() => {
        next.replaceChildren();
        const lights = this.lights();
        if (!lights.length) return t('No registered light is online.', '目前沒有已登錄且在線的燈具。');
        const light = this.select(next,t('Light','燈具'),lights.map(id => [id,this.label(id)]));
        const examples = this.el(next,'div');
        const fill = () => {
          examples.replaceChildren();
          for (const text of [
            t('Turn on ' + light.value + ' at sunset daily','每天日落開' + light.value),
            t('Turn on ' + light.value + ' at 18:30 on weekdays','平日 18:30 開' + light.value),
            t('Turn on ' + light.value + ' at 6:30 pm every Monday and Friday','每週一、五晚上六點半開' + light.value),
            t('Turn on ' + light.value + ' at 09:00 tomorrow','明天 09:00 開' + light.value)
          ]) this.button(examples,text,() => { input.value = text; input.focus(); });
        };
        light.onchange = fill;
        fill();
        return t('Pick an example, adjust it and send to preview.', '選一個例句，修改後送出就能試算。');
      });
      for (const text of [t('List devices','列出裝置'),t('Scan home','掃描家裡的設備'),
        t('Refresh discovery','重新探索'),t('Verify setup','驗證設定')]) {
        this.button(next,text,() => ask(text));
      }
    };
    form.onsubmit = event => {
      event.preventDefault();
      if (form.isConnected) this.run(() => ask(input.value));
    };
    shortcuts();
  }

  diagnostics() {
    const t = this.t;
    const rules = Object.keys(this.ha.states).filter(id => id.startsWith('automation.'));
    const box = this.card(t('Why did it run?', '為什麼沒照預期執行？'),
      t('Inspect up to five events in the selected period. Check device responses separately.',
        '查看時段內最近五筆紀錄。流程結束仍需核對設備是否回應。'));
    if (!rules.length) {
      this.el(box, 'p', t('No loaded automations yet.', '尚無已載入的自動化。'));
      return;
    }
    const select = this.select(box,t('Rule','規則'),rules.map(id => [id,this.label(id)]));
    this.evidence(box,select);
  }

  evidence(box, select) {
    const t = this.t;
    const period = this.select(box,t('Time range','查詢時段'),[
      ['recent',t('Most recent','最近紀錄')],['today',t('Today','今天')],
      ['last_night',t('Last night · 18:00–06:00','昨晚 18:00 至今早 06:00')],['yesterday',t('Yesterday','昨天')]
    ]);
    const output = this.el(box, 'div');
    output.setAttribute('role','status');
    output.style.whiteSpace = 'pre-line';
    period.onchange = select.onchange = () => output.replaceChildren();
    this.button(box,t('Explain runs','查看執行原因'), async () => {
      const rule = select.value;
      const range = period.value;
      const info = await this.call('explain', {rule, period:range, language:this.ha.language});
      if (rule !== select.value || range !== period.value) return;
      output.textContent = info.message;
      if (info.id) this.el(output,'a',t('Open traces','原生執行紀錄')).href =
        '/config/automation/trace/' + encodeURIComponent(info.id);
    });
  }

  library() {
    const t = this.t;
    const managed = Object.values(this.ha.states).filter(s => s.entity_id.startsWith('automation.') &&
      /^agentic_[0-9a-f]{32}$/.test(s.attributes.id));
    if (!managed.length) return;
    const card = this.card(t('My light rules','我的燈光規則'), t(
      'Pausing or removing a rule will not change the light now.', '暫停或移除規則不會改變燈具現在的狀態。'));
    this.button(card,t('Check light rules','檢查燈光規則'), () => this.health(),true);
    for (const s of managed) {
      this.button(card, this.label(s.entity_id) + ' · ' + s.state, () => this.manage(s));
    }
  }

  async health() {
    const t = this.t;
    const {rules,supported} = await this.call('health',{language:this.ha.language});
    const issues = rules.filter(r => !['paused','ok'].includes(r.status));
    const paused = rules.filter(r => r.status === 'paused');
    const ready = rules.filter(r => r.status === 'ok');
    this.body.replaceChildren();
    const box = this.card(t('Light rule check','燈光規則健檢'), t(
      'Loaded Agentic Home rules only. Checks shared triggers on the same light and days. No changes or device calls.',
      '只檢查已載入的管家規則。重疊指同一盞燈在同一天有相同的觸發條件。不修改規則或操作裝置。'));
    this.el(box,'strong',t('Review ' + issues.length + ' · Paused ' + paused.length + ' · Passed ' + ready.length,
      '需核對 ' + issues.length + ' · 暫停 ' + paused.length + ' · 通過 ' + ready.length));
    this.button(box,t('Check again','重新檢查'), () => this.health());
    this.back(box);
    for (const row of [...issues, ...paused, ...ready]) {
      const card = this.card(this.label(row.entity), row.detail);
      if (supported && !['external','unavailable'].includes(row.status)) {
        this.button(card,t('Inspect rule','查看規則'), () => {
          const current = this.ha.states[row.entity];
          if (current?.attributes.id !== row.id) return this.health();
          return this.manage(current);
        },true);
      }
      this.el(card,'a',t('Open HA editor','開啟 HA 編輯器')).href = '/config/automation/edit/' + encodeURIComponent(row.id);
    }
  }

  async manage(state) {
    const t = this.t;
    const id = state.attributes.id;
    const path = 'config/automation/config/' + id;
    const config = await this.native('callApi', 'GET', path);
    const {plan, previous} = await this.call('decode', {before: config});
    if (!plan || config.id !== id) return t('Edited outside Agentic Home. Use the native editor.', '這條規則已由外部修改，請用原生編輯器。');
    const prior = {config, plan, entity:state.entity_id};
    this.body.replaceChildren();
    const box = this.card(this.label(plan.light), this.scheduleLabel(plan) + ' · ' + state.state);
    this.el(box, 'a', t('Open HA editor','開啟 HA 編輯器')).href = '/config/automation/edit/' + id;
    this.back(box);
    this.evidence(this.card(t('Run history','執行紀錄')), {value: state.entity_id});
    this.replay(this.card(t('Simulate saved schedule','回測已存排程'),
      t('Uses the saved schedule even if paused. This is separate from actual runs.',
        '依已存排程試算，包含暫停的規則。實際執行請查閱執行紀錄。')), {rule:state.entity_id,before:config});
    const enabled = state.state === 'on';
    const change = async operation => {
      if (operation === 'delete' && !window.confirm(t('Remove only this automation?','只移除這條自動化？'))) return;
      if (!(await this.call('list')).supported || !await this.currentRule(prior,state.state)) {
        await this.home();
        return t('Changed elsewhere. Review again.', '狀態已變更，請重新核對。');
      }
      if (operation === 'delete') {
        await this.native('callApi', 'DELETE',path);
      } else {
        await this.native('callService', 'automation', operation, {entity_id:state.entity_id});
      }
      const done = () => operation === 'delete' ? !this.findRule(id) :
        this.findRule(id)?.state === (enabled ? 'off' : 'on');
      for (let i = 0; i < 20 && !done(); i++) await this.wait();
      await this.home();
      return done() ? t('Change verified.', '變更已核對。') : t('Check Automations.', '請核對原生自動化。');
    };
    if (['on','off'].includes(state.state)) {
      this.button(box,enabled ? t('Pause','暫停') : t('Resume','繼續'), () => change(enabled ? 'turn_off' : 'turn_on'));
    }
    this.button(box,t('Remove rule','移除規則'), () => change('delete'));
    if (enabled) {
      const edit = this.card(t('Change schedule', '更改時間'),t(
        'The new rule keeps one previous version. Preview before saving.', '保留上一版本。請先試算再儲存。'));
      this.edit(edit, plan.light, prior);
      if (previous) this.button(edit,t('Preview previous version','試算上一版'), () => this.preview(previous,prior));
    }
  }

  label(id) {
    const name = this.ha.states[id]?.attributes.friendly_name;
    return name ? name + ' · ' + id : id;
  }

  area(id) {
    const entity = this.ha.entities[id];
    return entity?.area_id || this.ha.devices[entity?.device_id]?.area_id;
  }

  lights() {
    return Object.keys(this.ha.states).filter(id => id.startsWith('light.') &&
      this.ha.entities[id]?.device_id && ['on','off'].includes(this.ha.states[id].state));
  }

  lighting(data) {
    const t = this.t;
    const lights = this.lights();
    const card = this.card(t('First automation', '第一條自動化'));
    if (!data.supported || !this.ha.services.automation) {
      this.el(card, 'p', t('Requires a supported Core and enabled Automations.', '需要已驗證的 Core 與啟用的自動化整合。'));
      return;
    }
    if (!lights.length) {
      this.el(card, 'p', t('Connect a light with a device ID first. No history needed.', '先連上一盞已登錄的燈，不需要歷史資料。'));
      return;
    }
    const light = this.select(card, t('Light','燈具'), lights.map(id => [id, this.label(id)]));
    const editor = this.el(card, 'div');
    const update = () => {
      editor.replaceChildren();
      this.edit(editor, light.value);
    };
    light.onchange = update;
    update();
  }

  weekNames() {
    return this.t(['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],['週一','週二','週三','週四','週五','週六','週日']);
  }

  scheduleLabel(plan) {
    const t = this.t;
    const days = plan.on_date || (!plan.week ? t('Daily','每天') :
      [...plan.week].map(n => this.weekNames()[Number(n)-1]).join(' '));
    return days + ' · ' + (plan.when === 'sunset' ? t('Sunset','日落') : this.label(plan.when));
  }

  editDraft(plan, prior, source) {
    const t = this.t;
    this.body.replaceChildren();
    const form = this.card(t('Edit draft','修改草稿'),this.label(plan.light));
    this.button(form,t('Cancel edits','取消修改'),() => {
      this.body.replaceChildren(...source);
      return t('Changes discarded.', '已取消修改。');
    });
    this.edit(form,plan.light,prior,plan);
  }

  edit(box, light, prior = null, initial = prior?.plan) {
    const t = this.t;
    const device = initial?.device || this.ha.entities[light]?.device_id;
    const area = this.area(light);
    const sensors = area ? Object.entries(this.ha.states).filter(([id, s]) =>
      id.startsWith('binary_sensor.') && area === this.area(id) &&
      ['motion','occupancy'].includes(s.attributes.device_class) && ['off','on'].includes(s.state)) : [];
    const options = [['sunset', t('At sunset','日落')], ['clock', t('At a time','指定時間')],
      ['once', t('On one date','只做一次')], ...sensors.map(([id]) => [id, this.label(id)])];
    if (sensors.length) options.unshift(options.pop());
    const trigger = this.select(box, t('Turn on','開燈時機'), options);
    const clock = this.el(box,'input');
    clock.type = 'time';
    clock.setAttribute('aria-label', t('Local time','當地時間'));
    clock.value = '18:00';
    const day = this.el(box,'input');
    day.type = 'date';
    day.setAttribute('aria-label', t('Local date','當地日期'));
    if (initial) {
      const old = initial;
      if (old.when.includes(':')) {
        trigger.value = old.on_date ? 'once' : 'clock';
        clock.value = old.when;
        day.value = old.on_date;
      } else if (options.some(([key]) => key === old.when)) {
        trigger.value = old.when;
      } else {
        this.el(box, 'p', t('Previous sensor unavailable. Select a replacement.', '原感測器無法使用，請重新選擇。'));
        trigger.selectedIndex = -1;
      }
    }
    const days = this.el(box,'fieldset');
    this.el(days,'legend',t('Repeat on','每週重複'));
    const weekdayInputs = this.weekNames().map((name,i) => {
      const label = this.el(days,'label');
      const checkbox = this.el(label,'input');
      checkbox.type = 'checkbox';
      checkbox.value = String(i+1);
      checkbox.checked = !initial?.week || initial.week.includes(checkbox.value);
      this.el(label,'span',name);
      return checkbox;
    });
    const presets = this.el(days,'div');
    for (const [key,name] of [['1234567',t('Every day','每天')],['12345',t('Mon to Fri','週一到五')],['67',t('Weekend','週末')]]) {
      this.button(presets,name,() => { for (const c of weekdayInputs) c.checked = key.includes(c.value); });
    }
    const selected = () => weekdayInputs.filter(c=>c.checked).map(c=>c.value).join('');
    trigger.onchange = () => {
      days.hidden = trigger.value === 'once';
      clock.hidden = !['clock','once'].includes(trigger.value);
      day.hidden = trigger.value !== 'once';
    };
    trigger.onchange();
    const pattern = this.el(box,'p');
    this.button(box,t('Check 7 days of this light locally','本機分析這盞燈過去 7 天'), async () => {
      const r = await this.call('suggest',{light});
      if (!box.isConnected) return;
      pattern.replaceChildren();
      if (r.status === 'busy') return this.historyBusy();
      if (r.status === 'unavailable') return t('History unavailable. Try again later.', '目前無法讀取紀錄，請稍後再試。');
      if (r.status === 'empty') {
        pattern.textContent = t('No recorder or light. Use a preset.', '沒有紀錄器或燈具，仍可使用範本。');
        return;
      }
      pattern.textContent = t(
        'Days with recorded off-to-on changes: ' + r.days + '. The busiest 15-minute interval appeared on ' + r.matches +
        ' days. May include automations. A unique interval on 3 or more days is needed.',
        '有開燈紀錄的天數為 ' + r.days + ' 天。最常出現的 15 分鐘時段有 ' + r.matches +
        ' 天，可能包含自動化。需至少 3 天且無並列才建議時段。');
      if (r.when) this.button(pattern,t('Use suggested time ','套用建議時間 ') + r.when, () => {
        if (trigger.value !== 'once') trigger.value = 'clock';
        trigger.onchange();
        clock.value = r.when;
        return t('Time filled in. Check the selected date or days before previewing.',
          '已填入建議時間。請核對日期或星期，再按試算。');
      });
    });
    this.button(box, t('Preview only','先試算'), () => {
      if (!trigger.value || (!clock.hidden && !clock.value) || (!day.hidden && !day.value)) return t('Pick a date and time.', '請選擇日期與時間。');
      const selection = days.hidden ? '1234567' : selected();
      if (!selection) return t('Choose at least one day.', '請至少選一天。');
      return this.preview({light, device, week:selection === '1234567' ? '' : selection, when: clock.hidden ? trigger.value : clock.value, on_date: day.hidden ? '' : day.value}, prior);
    }, true);
  }

  async stored(config) {
    const path = 'config/automation/config/' + config.id;
    return this.same(await this.native('callApi','GET',path),config);
  }

  async loaded(state, config) {
    if (state?.attributes.id !== config.id) return false;
    try {
      const active = await this.native('callWS',{type:'automation/config',entity_id:state.entity_id});
      return this.same(active.config,config);
    } catch (error) {
      if (error?.code === 'not_found') return false;
      throw error;
    }
  }

  async currentRule(prior, expected) {
    const current = this.findRule(prior.config.id);
    const matches = state => state?.entity_id === prior.entity && state.state === expected;
    return matches(current) && await this.loaded(current,prior.config) &&
      await this.stored(prior.config) && matches(this.findRule(prior.config.id));
  }

  async verifySave(config) {
    // The native editor acknowledges persistence before HA reloads the automation.
    // An existing entity may still point at the previous configuration.
    if (!await this.stored(config)) return false;
    for (let i=0; i<25; i++) {
      const state = this.findRule(config.id);
      if (state?.state === 'on' && await this.loaded(state,config)) return this.stored(config);
      if (i<24) await this.wait();
    }
    return false;
  }

  historyBusy() {
    return this.t('A history check is running. Try again when it finishes.',
      '本機紀錄正在查詢中，請等候完成再試。');
  }

  replay(box, args) {
    const t = this.t;
    const reason = {
      eligible:t('Would turn on · off for at least 60 seconds','可能開燈 · 已關閉至少 60 秒'),
      already_on:t('Skip · already on','略過 · 燈已亮'),
      recent_off:t('Skip · off for less than 60 seconds','略過 · 關燈未滿 60 秒'),
      unknown:t('Unknown · no reliable light state','未知 · 缺少可信燈具狀態')
    };
    const messages = {
      busy:this.historyBusy(),
      empty:t('Recorder or history unavailable.', '記錄器或歷史資料無法使用。'),
      changed:t('Rule or devices changed. Review again.', '規則或裝置有變動，請重新核對。'),
      no_events:t('No matching event in this period.', '此時段沒有符合排程的事件。'),
      ambiguous:t('A clock change makes this period uncertain.', '此時段有時鐘調整，無法可靠試算。')
    };
    this.el(box,'p',t('Compare the selected light and trigger with local history. No actions will run.',
      '用選定的燈具與觸發條件比對本機紀錄。回測不執行動作。'));
    const controls = this.el(box,'div');
    const result = this.el(box,'div');
    result.setAttribute('role','status');
    for (const [period,label] of [['day',t('Replay 24 hours','回測 24 小時')],['week',t('Replay 7 days','回測 7 天')]]) {
      this.button(controls,label,async () => {
        const current = async () => !args.rule || await this.stored(args.before);
        const r = await current() ? await this.call('replay',{...args,period}) : {status:'changed'};
        if (r.status !== 'changed' && !await current()) r.status = 'changed';
        result.replaceChildren();
        this.el(result,'strong',label);
        if (r.status !== 'estimate') {
          this.el(result,'p',messages[r.status] || messages.empty);
          return;
        }
        this.el(result,'p',t('Estimated against recorded states only. Would turn on: ' + r.eligible +
          ', skip: ' + r.skipped + ', unknown: ' + r.unknown,
          '按記錄狀態估算，不推演後續連鎖反應。可能開燈 ' + r.eligible + ' 次、略過 ' + r.skipped + ' 次、未知 ' + r.unknown + ' 次。'));
        this.el(result,'p',t('Latest events in HA local time, up to 12','最近 12 筆事件，依 HA 當地時間顯示'));
        const list = this.el(result,'ol');
        for (const event of r.events) {
          const row = this.el(list,'li');
          this.el(row,'time',event.time.replace('T',' ')).dateTime = event.time;
          this.el(row,'div',reason[event.reason] || reason.unknown);
        }
      });
    }
  }

  async preview(plan, prior = null) {
    const t = this.t;
    const args = {light:plan.light, when:plan.when, on_date:plan.on_date, week:plan.week || ''};
    if (plan.device) args.device = plan.device;
    if (prior) args.before = prior.config;
    const draft = await this.call('preview', args);
    if (draft.status === 'duplicate') {
      const state = this.ha.states[draft.entity];
      if (state && /^agentic_[0-9a-f]{32}$/.test(state.attributes.id)) {
        if (!prior || prior.entity !== draft.entity) await this.manage(state);
        return t('Already saved. No duplicate created.', '已有相同規則，沒有重複建立。');
      }
      return t('Already saved. Check Automations.', '已有相同規則，請核對自動化。');
    }
    if (draft.status === 'changed') return t('Device changed. Choose the light again.', '裝置有變更，請重新選燈。');
    if (!draft.config) return t('Not eligible. Verify the light, date and automation setup.', '無法試算，請檢查燈具、日期與自動化設定。');
    const source = Array.from(this.body.childNodes);
    this.body.replaceChildren();
    const box = this.card(t('Simulation · no device calls','試算 · 未操作任何裝置'),
      this.scheduleLabel(plan) + ' → ' + this.label(plan.light));
    if (source.some(node => node.querySelector?.('[role=log]'))) {
      this.button(box,t('Edit draft','修改草稿'),() => this.editDraft(plan,prior,source));
    }
    if (draft.upcoming) {
      this.el(box,'strong',t('Upcoming in HA local time','接下來的時間（HA 當地時間）'));
      const list = this.el(box,'ol');
      for (const instant of draft.upcoming) this.el(list,'li',instant.replace('T',' '));
      if (!draft.upcoming.length) this.el(box,'p',plan.on_date ?
        t('No upcoming time on that date.', '該日期已無可用時段。') :
        t('No predictable event in the next 22 days.', '接下來 22 天內沒有可預測的事件。'));
      if (draft.ambiguous) this.el(box,'p',t('A clock change prevents an exact forecast for some days.',
        '部分日期受時鐘調整影響，無法準確預測。'));
    }
    this.button(box,t('Back without saving','返回，不儲存'),() => {
      this.body.replaceChildren(...source);
      return t('Draft discarded.', '已捨棄這次試算。');
    });
    this.el(box,'p',t('Example: if the light has been off for at least 60 seconds, turn it on. Otherwise skip. This never turns it off.',
      '示例事件發生時，燈已關閉至少 60 秒才開燈。已開啟或剛關燈則略過。這條規則不會關燈。'));
    const others = draft.references.filter(id => id !== prior?.entity);
    this.el(box,'p', t('Other direct references (dynamic targets may be missed): ','其他直接引用這盞燈的規則（可能漏掉動態目標） · ') +
      (others.map(id => this.label(id)).join(', ') || '—'));
    for (const id of others) {
      const row = this.el(box,'p');
      if (draft.shared.includes(id)) {
        const conflict = draft.conflicts[id];
        const days = conflict.includes('-') ? conflict : [...conflict].map(n=>this.weekNames()[Number(n)-1]).join(' ');
        this.el(row,'strong',t('Overlapping schedule. Compare before saving. ', '觸發排程重疊，儲存前請比較。') + days + ' · ');
      }
      const nativeId = this.ha.states[id]?.attributes.id;
      this.el(row,'span',id + ' · ' + (draft.activity[id] || '—') + ' ');
      if (nativeId) this.el(row,'a',t('Compare in HA','在 HA 比較')).href =
        '/config/automation/edit/' + encodeURIComponent(nativeId);
    }
    if (draft.available) {
      const alternate = {...plan,week:draft.available};
      this.button(box,t('Review remaining days · ','核對未重疊的日期 · ') + this.scheduleLabel(alternate),
        () => this.editDraft(alternate,prior,source));
    }
    this.replay(box,args);
    const details = this.el(box,'details');
    this.el(details,'summary',t('Native configuration','原生設定'));
    this.el(details,'pre',JSON.stringify(draft.config, null, 2)).style.whiteSpace = 'pre-wrap';
    this.back(box);
    if (plan.on_date && !draft.upcoming?.length) return;
    const expires = Date.now() + 90000;
    const expired = () => {
      this.body.replaceChildren(...source);
      return t('Preview expired. Review and preview again.', '試算已逾時。請核對並重新試算。');
    };
    this.button(box, t('Save and enable in HA','儲存並在 HA 啟用'), async () => {
      if (Date.now() >= expires) return expired();
      const {ticket, ...fresh} = await this.call('reserve', args);
      const release = () => this.call('release', {ticket,light:plan.light});
      if (fresh.status === 'expired') return t('Pick a future time that occurs exactly once.', '請選擇未來且不會重複或跳過的當地時間。');
      if (fresh.status === 'busy') return t('Another save is pending. Check the rule before retrying.',
        '這盞燈有另一筆儲存正在處理，請先核對現有規則。');
      if (!ticket || !this.same(draft,fresh)) {
        if (ticket) await release();
        await this.home();
        return t('Devices or rules changed. Review again.', '裝置或規則有變，請重新試算。');
      }
      const id = prior?.config.id || 'agentic_' + Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, '0')).join('');
      const path = 'config/automation/config/' + id;
      let ready = false;
      try {
        const current = !prior || await this.currentRule(prior,'on');
        if (!current) {
          await this.home();
          return t('Edited elsewhere. Nothing saved.', '設定已被修改，沒有儲存。');
        }
        if (Date.now() >= expires) return expired();
        ready = true;
      } finally {
        if (!ready) await release();
      }
      this.body.replaceChildren();
      await this.native('callApi', 'POST', path, draft.config);
      const verified = await this.verifySave({id,...draft.config});
      if (verified) await release();
      await this.home();
      return verified ? t('Saved and enabled.', '已儲存並啟用。') :
        t('Check the saved rule under Automations before retrying.', '請先在自動化中核對儲存與啟用狀態，切勿重送。');
    }, true);
  }

  findRule(id) {
    return Object.values(this.ha.states).find(s => s.entity_id.startsWith('automation.') && s.attributes.id === id);
  }

  same(a,b) {
    if (a === b) return true;
    if (!a || !b || typeof a !== 'object' || typeof b !== 'object' || Array.isArray(a) !== Array.isArray(b)) return false;
    return Object.keys(a).length === Object.keys(b).length && Object.keys(a).every(k => Object.hasOwn(b,k) && this.same(a[k],b[k]));
  }

  pairing(protocols) {
    const t = this.t;
    const box = this.card(t('Pair with Home Assistant · Preview', '使用 Home Assistant 配對 · Preview'),
      t('Keep pairing codes in the native pairing screen. Return here to check the result.',
        '只在原生配對畫面輸入配對碼。完成後回到這裡核對結果。'));
    for (const [key, title, path, ready, waiting] of [
      ['matter', 'Matter', '/config/matter/add', t('Scan the QR code in the phone app.', '在手機 App 掃描 QR 碼。'), t('Set up Matter first.', '請先設定 Matter。')],
      ['zha', 'Zigbee', '/config/zha/add', t('Start pairing, then press the device button.', '開始配對，再按下裝置配對鍵。'), t('Connect the coordinator first.', '請先接上協調器並設定 ZHA。')],
      ['bluetooth', 'Bluetooth', '/config/integrations/integration/bluetooth', t('Put the device in pairing mode.', '讓裝置進入配對模式。'), t('Check the adapter or proxy.', '請檢查藍牙介面或代理。')]
    ]) {
      const active = key === 'bluetooth' ? protocols[key].scanners : protocols[key].loaded;
      const row = this.el(box, 'div');
      this.el(row, 'a', title).href = active ? path : '/config/integrations/integration/' + key;
      this.el(row, 'span', active ? ready : waiting);
    }
    this.el(box, 'a', t('Finish manual setup', '完成手動設定')).href = '/config/integrations';
  }

  select(box, title, items) {
    const label = this.el(box, 'label', title + ' ');
    const select = this.el(label, 'select');
    select.setAttribute('aria-label', title);
    for (const [value, text] of items) this.el(select, 'option', text).value = value;
    return select;
  }

  rooms(data, box) {
    const t = this.t;
    const areas = Object.values(this.ha.areas || {});
    const devices = new Set(data.linked);
    const first = new Map();
    for (const [id, entity] of Object.entries(this.ha.entities || {})) {
      if (devices.has(entity.device_id) && this.ha.states[id] && !entity.entity_category) {
        const values = first.get(entity.device_id) || [];
        values.push(this.ha.states[id]);
        first.set(entity.device_id, values);
      }
    }
    for (const id of devices) {
      const device = this.ha.devices[id];
      if (!device) continue;
      const row = this.el(box, 'details');
      const name = device.name_by_user || device.name || device.model || id.slice(-6);
      const area = this.ha.areas[device.area_id]?.name || t('No room', '未指定房間');
      this.el(row, 'summary', name + ' · ' + area);
      const states = first.get(id) || [];
      for (const state of states.slice(0, 8)) {
        this.el(row, 'p', (state.attributes.friendly_name || state.entity_id) + ' · ' +
          state.state + ' · ' + new Date(state.last_updated).toLocaleString(this.ha.language));
      }
      if (!states.length) this.el(row, 'p', t('No state reported yet.', '尚未收到狀態。'));
      this.el(row, 'a', t('Open device', '查看裝置')).href = '/config/devices/device/' + encodeURIComponent(id);
      if (!data.supported) continue;
      const select = this.select(row, t('Room', '房間'),
        [['', t('Unassigned', '不指定')], ...areas.map(a => [a.area_id, a.name])]);
      select.value = device.area_id || '';
      this.button(row, t('Save room', '儲存房間'), async () => {
        const desired = select.value || null;
        if (!window.confirm(name + ' · ' + area + ' → ' + select.selectedOptions[0].textContent +
          t(' — Room automations may be affected. Continue?', '。可能影響房間自動化，確定變更？'))) return;
        const fresh = await this.call('list');
        if (!fresh.supported || !fresh.linked.includes(id) ||
            this.ha.devices[id]?.area_id !== device.area_id) {
          await this.home();
          return t('Device changed. Review again.', '裝置有變更，請重新核對。');
        }
        await this.native('callWS', {type:'config/device_registry/update', device_id:id, area_id:desired});
        const check = await this.native('callWS', {type:'config/device_registry/list'});
        await this.home();
        return check.some(d => d.id === id && d.area_id === desired)
          ? t('Room verified.', '已核對房間。') : t('Check the room again.', '請重新核對房間。');
      });
    }
    this.el(box,'a',t('Manage rooms','管理房間')).href = '/config/areas';
  }

  async review(ticket) {
    const t = this.t;
    const item = await this.call('review', {ticket});
    if (!item.ticket) return this.home();
    this.body.replaceChildren();
    const card = this.card(item.label, t('Only this device will be added. Verify the ID suffix and confirm within 90 seconds.',
      '只會加入這一台。請核對識別碼末六碼，90 秒內確認。'));
    this.button(card, t('Confirm add', '確認加入'), async () => {
      const outcome = await this.call('confirm', {ticket: item.ticket});
      await this.home();
      if (outcome.result?.loaded) return t('Loaded. Verify device state below.', '已載入，請核對下方裝置狀態。');
      if (outcome.status === 'stale') return t('Review expired or device changed.', '已逾時或裝置有變動。');
      return t('Not verified. Check Devices & services before retrying.', '結果待核對，請先檢查裝置與服務再重試。');
    }, true);
    this.button(card, t('Cancel', '取消'), async () => {
      await this.call('cancel');
      await this.home();
      return t('Cancelled.', '已取消。');
    });
  }
}
if (!customElements.get('agentic-home-guide')) customElements.define('agentic-home-guide', AgenticGuide);
