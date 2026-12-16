const select = id => document.getElementById(id);
const form = select('watch-form');
const topic = select('topic');
const refresh = select('refresh');
const status = select('feed-status');
const feedMeta = select('feed-meta');
const feedDetails = select('feed-details');
const feedDetailsBody = select('feed-details-body');
const stories = select('stories');
const channels = select('channels');
const watchTitle = select('watch-title');
const presetList = select('watch-presets');
const savedList = select('saved-list');
const saveWatch = select('save-watch');
const saveStatus = select('watch-save-status');
const languageButtons = [...document.querySelectorAll('[data-lang]')];

const LOCALES = {
  en: {
    locale: 'en-US', documentLanguage: 'en', zone: 'America/New_York', zoneLabel: 'ET',
    presets: ['AI & technology', 'AI chips', 'Cloud & software', 'Cybersecurity', 'EV & mobility'],
    title: 'AI & Technology Market Brief',
    intro: 'Follow market news for US-listed companies and tech sectors. Start with the facts worth checking.',
    lab: 'Model experiment', navigation: 'Brief navigation', languageSwitch: 'Language and coverage',
    topicLabel: 'Watch a sector, company, or ticker', placeholder: 'e.g. AI chips, NVDA, Tesla',
    refresh: 'Refresh brief', shortcuts: 'Sector shortcuts', savedWatches: 'Saved watches',
    saveWatch: 'Save watch', removeWatch: 'Remove saved watch', saved: 'Watch saved.', removed: 'Saved watch removed.',
    limit: 'Save up to 8 watches per language.', storageUnavailable: 'This browser could not save your watch.',
    briefStatus: 'Brief status', coverage: 'Coverage', news: 'Selected market events', sources: 'View sources and ranking',
    note: 'Headlines and publisher-feed descriptions are leads to verify, not proof of company impact or investment advice.',
    changes: {new: 'New to brief', update: 'New development', seen: 'Previously collected'},
    sourceStates: {ok: 'Responding', empty: 'No candidates returned', failed: 'Connection failed', stale: 'May be out of date'},
    unknownState: 'Status unknown', results: count => count + ' returned', latest: 'Latest report',
    connected: 'Connected', unresponsive: 'No response', rankingNote: 'Ranking note', attempt: 'Refresh attempted',
    timingUnknown: 'Time not recorded', cached: 'Cached snapshot, not live', asOf: time => 'As of ' + time,
    fetched: time => 'Fetched ' + time, partial: 'Some sources did not refresh',
    rules: 'Rules ranking', bge: 'Chinese BGE ranking',
    candidateCount: (count, cached) => (cached ? 'This snapshot' : 'This refresh') +
      ' retrieved ' + count + ' candidates published in the prior 24 hours (before filtering).',
    risk: 'Risk or constraint', untitled: 'Untitled event', event: 'Event date', datePublished: 'Publication date',
    reported: 'Reported', sourceLink: 'Check source', reportLink: 'Read report', tab: ' (new tab)',
    evidence: 'Evidence', linkedEvidence: 'A source is linked', headlineEvidence: 'Headline lead; not independently verified',
    feedExcerpt: 'Publisher feed excerpt',
    stage: 'Stage', why: 'Why check it', next: 'What to verify next', other: 'Other reporting',
    priority: 'Priority reads', background: 'Earlier context',
    noCandidates: 'Sources responded, but returned no candidates in the watch window.',
    noEvents: 'No recent events met the priority-read criteria for this watch.',
    noBrief: 'No brief to display. Refresh later or try a different watch.',
    refreshFailed: 'Refresh failed; showing the last brief', lastResult: 'These results are from an earlier refresh of this watch.',
    noConnection: 'Could not connect to news sources.', failure: 'The brief could not refresh.', invalidTopic: 'Enter a valid sector, company, or ticker.',
    loadingSources: 'Checking news sources for this watch.', loading: 'Fetching recent news…',
    updating: time => 'Refreshing; showing the last brief (' + time + ')',
  },
  zh: {
    locale: 'zh-CN', documentLanguage: 'zh-CN', zone: 'Asia/Shanghai', zoneLabel: '北京',
    presets: ['中国 AI', 'AIoT'],
    presetLabels: {'中国 AI':'全部 AI', AIoT:'AIoT / 海康'},
    title: '中国 AI 市场简报',
    intro: '先看可能改变业务判断的事件，再追溯证据。',
    lab: '模型实验', navigation: '简报导航', languageSwitch: '语言和市场范围',
    topicLabel: '关注板块或公司', placeholder: '例如 AIoT、海康威视、机器视觉',
    refresh: '刷新简报', shortcuts: '快速切换观察范围', savedWatches: '已保存的关注主题',
    saveWatch: '保存关注', removeWatch: '移除已保存关注', saved: '已保存关注。', removed: '已移除保存的关注。',
    limit: '每种语言最多保存 8 个关注主题。', storageUnavailable: '当前浏览器无法保存关注。',
    briefStatus: '简报状态', coverage: '观察范围', news: '新闻和影响说明', sources: '查看数据来源与排序',
    note: '标题线索用于决定先查什么，不等于已证实的公司影响。风险信号不是对个人投资观点的反证。',
    changes: {new: '新收录', update: '有新进展', seen: '本机曾收录'},
    sourceStates: {ok: '已响应', empty: '未返回候选', failed: '连接失败', stale: '内容可能滞后'},
    unknownState: '状态未明', results: count => '返回 ' + count + ' 条', latest: '最近报道',
    connected: '已连接', unresponsive: '未返回', rankingNote: '排序说明', attempt: '本次刷新尝试',
    timingUnknown: '时间未标注', cached: '显示上次快照，可能过时', asOf: time => '内容截至' + time,
    fetched: time => time + ' 获取', partial: '部分来源未刷新', rules: '规则排序（未使用 BGE）', bge: '中文 BGE 排序',
    candidateCount: (count, cached) => (cached ? '该快照' : '本次') + '统计：抓取前 24 小时读取 ' + count + ' 条候选资讯（筛选前）。',
    risk: '风险与约束', untitled: '未命名事件', event: '事件', datePublished: '发布日期',
    reported: '报道', sourceLink: '查看核对来源', reportLink: '查看报道', tab: '（新标签页）',
    evidence: '证据', linkedEvidence: '有核对来源', headlineEvidence: '标题线索，待核对',
    stage: '阶段', why: '为什么值得核对', next: '下一步核对', other: '其他报道',
    priority: '优先阅读', background: '较早背景',
    noCandidates: '新闻来源已响应，但这份简报没有收到观察期内的候选。',
    noEvents: '这份简报未筛到值得优先阅读的近期事件。',
    noBrief: '没有可显示的简报。可以稍后刷新，或尝试另一个主题。',
    refreshFailed: '本次刷新未成功 · 暂显示上次简报', lastResult: '下方保留同一主题的上次结果，不是本次更新。',
    noConnection: '本次无法连接新闻来源。', failure: '暂时无法刷新简报。', invalidTopic: '请输入有效的板块或公司名称。',
    loadingSources: '正在读取这个主题的新闻来源。', loading: '正在获取近期新闻…',
    updating: time => '正在刷新 · 暂显示上次简报（' + time + '）',
  },
};

const formatters = Object.fromEntries(Object.entries(LOCALES).map(([key, loc]) => {
  const day = {year:'numeric', month:key === 'en' ? 'short' : 'numeric', day:'numeric'};
  return [key, {
    day: new Intl.DateTimeFormat(loc.locale, {...day, timeZone:loc.zone}),
    calendar: new Intl.DateTimeFormat(loc.locale, {...day, timeZone:'UTC'}),
    time: new Intl.DateTimeFormat(loc.locale, {...day, hour:'numeric', minute:'2-digit', timeZone:loc.zone}),
  }];
}));
const aiNames = new Set(['ai', '中国ai', '国内ai', '中国 ai', '国内 ai', '人工智能', '中国 ai / aiot']);
const aiotNames = new Set(['aiot', '国内aiot', '国内 aiot', '海康', '海康威视', '海康相关', '002415', '智能物联', '国内 aiot / 海康威视']);
const LANGUAGE_KEY = 'portfolio-brief-language';
const topicStorage = value => 'portfolio-brief-topic-' + value;
const watchesStorage = value => 'portfolio-brief-watches-' + value;
const WATCH_LIMIT = 8;
let pending;
let visible;
let activeKey;
const initialParams = new URLSearchParams(window.location.search);
const explicitLanguage = initialParams.get('lang');
let language = ['en', 'zh'].includes(explicitLanguage) ? explicitLanguage :
  getStored(LANGUAGE_KEY) === 'zh' ? 'zh' : 'en';
let saved = [];
const t = () => LOCALES[language];
const colon = () => language === 'zh' ? '：' : ': ';
const withCount = (label, count) => language === 'zh' ? label + '（' + count + '）' : label + ' (' + count + ')';

function getStored(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function setStored(key, value) {
  try { localStorage.setItem(key, value); return true; } catch { return false; }
}

function topicKey(value) {
  const key = value.normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim();
  if (language === 'zh' && aiNames.has(key)) return '中国 ai / aiot';
  if (language === 'zh' && aiotNames.has(key)) return '国内 aiot / 海康威视';
  return key;
}

function dateText(value, {dayOnly = false, calendarDate = false} = {}) {
  if (!value) return '';
  const day = typeof value === 'string' && /^(\d{4}-\d{2}-\d{2})(?:$|T)/.exec(value)?.[1];
  const useCalendar = day && (calendarDate || day === value);
  const date = new Date(useCalendar ? day + 'T00:00:00Z' : value);
  if (Number.isNaN(date.valueOf())) return '';
  const fmt = formatters[language];
  return (useCalendar ? fmt.calendar : dayOnly ? fmt.day : fmt.time).format(date);
}

function timestamp(value) {
  const date = dateText(value);
  if (!date) return '';
  return language === 'zh' ? '北京时间 ' + date : date + ' ' + t().zoneLabel;
}

function element(tag, label = '', className = '') {
  const node = document.createElement(tag);
  node.textContent = label;
  node.className = className;
  return node;
}

function link(label, url, accessibleLabel = label) {
  if (typeof url !== 'string' || !url.trim()) return null;
  try {
    const href = new URL(url);
    if (!['https:', 'http:'].includes(href.protocol) || href.username || href.password) return null;
    const anchor = element('a', label);
    anchor.href = href.href;
    anchor.target = '_blank';
    anchor.rel = 'noopener noreferrer';
    anchor.setAttribute('aria-label', accessibleLabel + t().tab);
    return anchor;
  } catch {
    return null;
  }
}

function cardField(label, value) {
  const paragraph = element('p', '', 'story-field');
  paragraph.append(element('strong', label + colon()), document.createTextNode(value));
  return paragraph;
}

function showItem(item) {
  const loc = t();
  const card = element('article', '', 'panel story');
  if (item.relation === '海康直接相关' || item.relation === 'Direct company signal') card.classList.add('direct');
  const isRisk = item.section === 'challenge' || item.challenge === true;
  if (isRisk) card.classList.add('risk');
  const title = item.title || loc.untitled;
  const meta = element('div', '', 'story-meta');
  for (const [label, className] of [
    [isRisk ? loc.risk : '', 'story-badge risk-badge'],
    [item.relation, 'story-badge relation-badge'],
    [loc.changes[item.change], 'story-badge change-badge'],
    [item.event, ''],
    [item.thesis, ''],
  ]) {
    if (label) meta.append(element('span', label, className));
  }
  const dateOnly = item.published_precision === 'date';
  const reported = dateOnly ? dateText(item.published, {calendarDate: true}) : timestamp(item.published);
  const eventDate = dateText(item.event_date, {calendarDate: true}) || item.event_date;
  const dates = element('div', '', 'story-meta story-dates');
  if (eventDate) dates.append(element('span', loc.event + ' ' + eventDate));
  if (reported) dates.append(element('span', (dateOnly ? loc.datePublished : loc.reported) + ' ' + reported));
  if (item.source) dates.append(element('span', item.source));
  card.append(meta, element('h3', title), dates);

  const verified = link(loc.sourceLink, item.verification_url, loc.sourceLink + colon() + title);
  const report = link(loc.reportLink, item.url, loc.reportLink + colon() + title);
  const evidence = item.evidence_status || (verified ? loc.linkedEvidence : loc.headlineEvidence);
  card.append(cardField(loc.evidence, evidence));
  if (language === 'en' && item.match_basis === 'summary' &&
      typeof item.evidence_excerpt === 'string' && item.evidence_excerpt.trim()) {
    card.append(cardField(loc.feedExcerpt, item.evidence_excerpt.trim().slice(0, 240)));
  }
  if (item.event_stage) card.append(cardField(loc.stage, item.event_stage));
  if (item.impact && item.impact !== item.next_check) card.append(cardField(loc.why, item.impact));
  if (item.next_check) card.append(cardField(loc.next, item.next_check));
  if (verified || report) {
    const sourceLinks = element('div', '', 'story-links');
    if (verified) sourceLinks.append(verified);
    if (report) sourceLinks.append(report);
    card.append(sourceLinks);
  }

  const otherLinks = [];
  const seen = new Set([report?.href, verified?.href]);
  for (const other of Array.isArray(item.also_reported) ? item.also_reported : []) {
    const label = [other.source, other.title].filter(Boolean).join(' · ') || loc.other;
    const anchor = link(label, other.url);
    if (!anchor || seen.has(anchor.href)) continue;
    seen.add(anchor.href);
    const row = element('li');
    row.append(anchor);
    otherLinks.push(row);
  }
  if (otherLinks.length) {
    const details = element('details', '', 'other-reports');
    const list = element('ul');
    list.append(...otherLinks);
    details.append(element('summary', withCount(loc.other, otherLinks.length)), list);
    card.append(details);
  }
  return card;
}

function setStatus(label, state) {
  status.textContent = label;
  status.dataset.state = state;
}

function showChannels(brief) {
  const values = Array.isArray(brief?.channels) ? brief.channels : [];
  channels.replaceChildren(...values.map(value => element('li', value)));
  channels.hidden = !values.length;
}

function showFeedDetails(brief, {attemptOnly = false} = {}) {
  const loc = t();
  const rows = [];
  const health = Array.isArray(brief?.source_health) ? brief.source_health : [];
  if (health.length) {
    const list = element('ul');
    for (const source of health) {
      const details = [loc.sourceStates[source.state] || loc.unknownState];
      if (Number.isInteger(source.count) && source.state !== 'failed') details.push(loc.results(source.count));
      const latest = dateText(source.latest, {dayOnly: true});
      if (latest) details.push(loc.latest + ' ' + latest);
      list.append(element('li', source.name + colon() + details.join(' · ')));
    }
    rows.push(list);
  } else {
    const delimiter = language === 'zh' ? '、' : ', ';
    if (brief?.sources?.length && !attemptOnly) rows.push(element('p', loc.connected + colon() + brief.sources.join(delimiter)));
    if (brief?.unavailable?.length) rows.push(element('p', loc.unresponsive + colon() + brief.unavailable.join(delimiter)));
  }
  if (brief?.ranker_note && !attemptOnly) rows.push(element('p', loc.rankingNote + colon() + brief.ranker_note));
  if (brief?.cached || attemptOnly) {
    const attempt = timestamp(brief?.refresh_attempt_at);
    if (attempt) rows.push(element('p', loc.attempt + colon() + attempt));
  }
  feedDetailsBody.replaceChildren(...rows);
  feedDetails.hidden = !rows.length;
}

function showMeta(value) {
  feedMeta.textContent = value;
  feedMeta.hidden = !value;
}

function snapshotTime(brief) {
  return timestamp(brief.fetched_at || brief.cached_at) || t().timingUnknown;
}

function showBrief(brief, {keepBackgroundOpen = false} = {}) {
  const loc = t();
  const summary = [];
  const health = Array.isArray(brief.source_health) ? brief.source_health : [];
  const partial = brief.status === 'partial' || health.some(source => ['failed', 'stale'].includes(source.state));
  if (brief.cached) summary.push(loc.cached, loc.asOf(snapshotTime(brief)));
  else summary.push(loc.fetched(snapshotTime(brief)));
  if (partial && !brief.cached) summary.push(loc.partial);
  summary.push(brief.ranker === 'bge-small-zh-v1.5' ? loc.bge : loc.rules);
  setStatus(summary.join(' · '), brief.cached ? 'stale' : partial ? 'limited' : 'live');

  watchTitle.textContent = brief.topic;
  showChannels(brief);
  const count = Number.isInteger(brief.recent) ? brief.recent : null;
  showMeta(count === null ? '' : loc.candidateCount(count, brief.cached));
  showFeedDetails(brief);

  const risk = brief.items.filter(item => item.section === 'challenge').slice(0, 2);
  const regular = brief.items.filter(item => item.section !== 'background' && item.section !== 'challenge')
    .slice(0, 5 - risk.length);
  const chosen = new Set([...risk, ...regular]);
  const primary = brief.items.filter(item => chosen.has(item));
  const older = brief.items.filter(item => item.section === 'background');
  const contents = [];
  if (primary.length) {
    const reading = element('section', '', 'story-group');
    reading.append(element('h2', withCount(loc.priority, primary.length)), ...primary.map(showItem));
    contents.push(reading);
  } else {
    contents.push(element('p', brief.seen === 0 ? loc.noCandidates : loc.noEvents, 'panel empty-state'));
  }
  if (older.length) {
    const details = element('details', '', 'background panel');
    details.open = keepBackgroundOpen;
    const archive = element('div', '', 'story-group');
    archive.append(...older.map(showItem));
    details.append(element('summary', withCount(loc.background, older.length)), archive);
    contents.push(details);
  }
  stories.replaceChildren(...contents);
}

function showFailed(brief, message) {
  const loc = t();
  if (visible) {
    setStatus(loc.refreshFailed + ' · ' + loc.asOf(snapshotTime(visible.brief)), 'stale');
    showMeta(loc.lastResult);
    if (brief) showFeedDetails(brief, {attemptOnly: true});
    return;
  }
  setStatus(message, 'error');
  showMeta('');
  showChannels(brief);
  showFeedDetails(brief, {attemptOnly: true});
  stories.replaceChildren(element('p', loc.noBrief, 'panel empty-state'));
}

function chooseWatch(value) {
  topic.value = value;
  form.requestSubmit();
}

function watchButton(value, label = value) {
  const button = element('button', label, 'secondary');
  button.type = 'button';
  button.dataset.topic = value;
  button.setAttribute('aria-pressed', topicKey(value) === activeKey);
  button.addEventListener('click', () => chooseWatch(value));
  return button;
}

function syncWatches() {
  for (const list of [presetList, savedList]) {
    for (const button of list.querySelectorAll('[data-topic]')) {
      button.setAttribute('aria-pressed', topicKey(button.dataset.topic) === activeKey);
    }
  }
  syncSaveButton();
}

function syncSaveButton() {
  const loc = t();
  const key = topicKey(topic.value);
  const exists = saved.some(value => topicKey(value) === key);
  saveWatch.textContent = exists ? loc.removeWatch : loc.saveWatch;
  saveWatch.disabled = !key;
}

function renderSaved() {
  savedList.replaceChildren(...saved.map(value => watchButton(value)));
  savedList.hidden = saved.length === 0;
  syncSaveButton();
}

function readWatches() {
  try {
    const values = JSON.parse(getStored(watchesStorage(language)) || '[]');
    if (!Array.isArray(values)) return [];
    return values.filter(value => typeof value === 'string' && value.trim() && value.length <= 80).slice(0, WATCH_LIMIT);
  } catch {
    return [];
  }
}

function clearPageOverrides() {
  const url = new URL(window.location.href);
  if (!url.searchParams.has('lang') && !url.searchParams.has('topic')) return;
  url.searchParams.delete('lang');
  url.searchParams.delete('topic');
  try { window.history.replaceState(window.history.state, '', url); } catch {}
}

function applyLanguage(overrideTopic = '') {
  const loc = t();
  document.documentElement.lang = loc.documentLanguage;
  document.title = 'PortfolioLens · ' + loc.title;
  const labels = {
    'review-link':loc.lab, 'brief-heading':loc.title, 'brief-intro':loc.intro, 'topic-label':loc.topicLabel,
    refresh:loc.refresh, 'feed-details-label':loc.sources, 'brief-note':loc.note,
  };
  for (const [id, text] of Object.entries(labels)) select(id).textContent = text;
  const aria = {
    'brief-nav':loc.navigation, 'language-switch':loc.languageSwitch, 'watch-presets':loc.shortcuts,
    'saved-list':loc.savedWatches, 'brief-summary':loc.briefStatus, channels:loc.coverage, stories:loc.news,
  };
  for (const [id, text] of Object.entries(aria)) select(id).setAttribute('aria-label', text);
  for (const button of languageButtons) button.setAttribute('aria-pressed', button.dataset.lang === language);
  topic.placeholder = loc.placeholder;
  const stored = getStored(topicStorage(language)) || (language === 'zh' ? getStored('portfolio-brief-topic') : '');
  topic.value = [overrideTopic, stored].find(value => value?.trim() && value.length <= 80)?.trim() || loc.presets[0];
  activeKey = topicKey(topic.value);
  saved = readWatches();
  presetList.replaceChildren(...loc.presets.map(value => watchButton(value, loc.presetLabels?.[value] || value)));
  renderSaved();
  saveStatus.textContent = '';
  loadBrief();
}

async function loadBrief() {
  const loc = t();
  const value = topic.value.trim();
  if (!value) return;
  const key = topicKey(value);
  if (pending?.key === key && pending.language === language) return;
  pending?.controller.abort();
  const request = {key, language, controller: new AbortController()};
  pending = request;
  refresh.setAttribute('aria-disabled', 'true');
  stories.setAttribute('aria-busy', 'true');
  activeKey = key;
  syncWatches();
  if (visible?.key !== key || visible.language !== language) {
    visible = null;
    watchTitle.textContent = value;
    showMeta('');
    showChannels(null);
    showFeedDetails(null);
    feedDetails.open = false;
    stories.replaceChildren(element('p', loc.loadingSources, 'panel empty-state'));
  }
  setStatus(visible ? loc.updating(snapshotTime(visible.brief)) : loc.loading, 'loading');
  try {
    const response = await fetch('/brief?' + new URLSearchParams({topic: value, lang: request.language}), {
      signal: request.controller.signal, cache: 'no-store',
    });
    const brief = await response.json();
    if (request !== pending) return;
    if (brief?.status === 'unavailable') {
      showFailed(brief, loc.noConnection);
      return;
    }
    if (!response.ok || !brief?.topic || !Array.isArray(brief.items)) {
      showFailed(null, response.status === 400 ? loc.invalidTopic : loc.failure);
      return;
    }
    const keepBackgroundOpen = visible?.key === key && stories.querySelector('details.background')?.open;
    showBrief(brief, {keepBackgroundOpen});
    visible = {key, language: request.language, brief};
  } catch (error) {
    if (error.name !== 'AbortError' && request === pending) showFailed(null, loc.failure);
  } finally {
    if (request === pending) {
      pending = null;
      refresh.removeAttribute('aria-disabled');
      stories.removeAttribute('aria-busy');
    }
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  if (!topic.value.trim()) return;
  clearPageOverrides();
  setStored(topicStorage(language), topic.value.trim());
  loadBrief();
});

topic.addEventListener('input', () => {
  saveStatus.textContent = '';
  syncSaveButton();
});

saveWatch.addEventListener('click', () => {
  const value = topic.value.trim();
  if (!value) return;
  const key = topicKey(value);
  const exists = saved.some(item => topicKey(item) === key);
  if (!exists && saved.length >= WATCH_LIMIT) {
    saveStatus.textContent = t().limit;
    return;
  }
  const next = exists ? saved.filter(item => topicKey(item) !== key) : [...saved, value];
  if (!setStored(watchesStorage(language), JSON.stringify(next))) {
    saveStatus.textContent = t().storageUnavailable;
    return;
  }
  saved = next;
  renderSaved();
  saveStatus.textContent = exists ? t().removed : t().saved;
});

for (const button of languageButtons) {
  button.addEventListener('click', () => {
    const selected = button.dataset.lang;
    if (selected === language) return;
    language = selected;
    clearPageOverrides();
    setStored(LANGUAGE_KEY, language);
    applyLanguage();
  });
}

applyLanguage(initialParams.get('topic'));
