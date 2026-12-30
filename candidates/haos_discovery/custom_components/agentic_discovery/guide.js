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
    button.onclick = () => this.run(work);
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
        this.message.focus();
      }
    }
  }

  async call(action, args = {}) {
    const epoch = this.epoch;
    const reply = await this.ha.callWS({type: 'agentic_discovery/guide', action, ...args});
    if (!epoch || epoch !== this.epoch) throw Error('View changed');
    return reply;
  }

  back(box) { this.button(box, this.t('Check status', '核對狀態'), () => this.home()); }

  async home() {
    const t = this.t;
    const data = await this.call('list');
    this.body.replaceChildren();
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
    this.card(t('Connection status', '連線狀態'), t(
      data.counts.loaded + ' integrations loaded · ' + data.counts.linked + ' linked devices',
      '已載入 ' + data.counts.loaded + ' 筆 · 關聯裝置 ' + data.counts.linked + ' 台'));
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
