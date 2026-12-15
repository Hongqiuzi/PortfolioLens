const form = document.querySelector('#watch-form');
const topic = document.querySelector('#topic');
const refresh = document.querySelector('#refresh');
const status = document.querySelector('#feed-status');
const feedMeta = document.querySelector('#feed-meta');
const feedDetails = document.querySelector('#feed-details');
const feedDetailsBody = document.querySelector('#feed-details-body');
const stories = document.querySelector('#stories');
const channels = document.querySelector('#channels');
const watchTitle = document.querySelector('#watch-title');
const presets = [...document.querySelectorAll('[data-topic]')];
const formatter = new Intl.DateTimeFormat('zh-CN', {
  year: 'numeric', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Shanghai',
});
const dayFormatter = new Intl.DateTimeFormat('zh-CN', {
  year: 'numeric', month: 'numeric', day: 'numeric', timeZone: 'Asia/Shanghai',
});
const aiNames = new Set(['ai', '中国ai', '国内ai', '中国 ai', '国内 ai', '人工智能', '中国 ai / aiot']);
const aiotNames = new Set(['aiot', '国内aiot', '国内 aiot', '海康', '海康威视', '海康相关', '002415', '智能物联', '国内 aiot / 海康威视']);
const changeLabels = {new: '新收录', update: '有新进展', seen: '本机曾收录'};
const sourceStates = {ok: '已响应', empty: '未返回候选', failed: '连接失败', stale: '内容可能滞后'};
let pending;
let visible;

function topicKey(value) {
  const key = value.normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim();
  if (aiNames.has(key)) return '中国 ai / aiot';
  if (aiotNames.has(key)) return '国内 aiot / 海康威视';
  return key;
}

function dateText(value, {dayOnly = false} = {}) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? '' : (dayOnly ? dayFormatter : formatter).format(date);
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
    anchor.setAttribute('aria-label', accessibleLabel + '（新标签页）');
    return anchor;
  } catch {
    return null;
  }
}

function cardField(label, value) {
  const paragraph = element('p', '', 'story-field');
  paragraph.append(element('strong', label + '：'), document.createTextNode(value));
  return paragraph;
}

function showItem(item) {
  const card = element('article', '', 'panel story');
  if (item.relation === '海康直接相关') card.classList.add('direct');
  const isRisk = item.section === 'challenge' || item.challenge === true;
  if (isRisk) card.classList.add('risk');
  const title = item.title || '未命名事件';
  const meta = element('div', '', 'story-meta');
  for (const [label, className] of [
    [isRisk ? '风险与约束' : '', 'story-badge risk-badge'],
    [item.relation, 'story-badge relation-badge'],
    [changeLabels[item.change], 'story-badge change-badge'],
    [item.event, ''],
    [item.thesis, ''],
  ]) {
    if (label) meta.append(element('span', label, className));
  }
  const dateOnly = item.published_precision === 'date';
  const reported = dateText(item.published, {dayOnly: dateOnly});
  const dates = element('div', '', 'story-meta story-dates');
  if (item.event_date) dates.append(element('span', '事件 ' + item.event_date));
  if (reported) dates.append(element('span', (dateOnly ? '发布日期 ' : '报道 ') + reported + '（北京）'));
  if (item.source) dates.append(element('span', item.source));
  card.append(meta, element('h3', title), dates);

  const verified = link('查看核对来源', item.verification_url, '查看核对来源：' + title);
  const report = link('查看报道', item.url, '查看报道：' + title);
  const evidence = item.evidence_status || (verified ? '有核对来源' : '标题线索，待核对');
  card.append(cardField('证据', evidence));
  if (item.event_stage) card.append(cardField('阶段', item.event_stage));
  if (item.impact && item.impact !== item.next_check) card.append(cardField('为什么值得核对', item.impact));
  if (item.next_check) card.append(cardField('下一步核对', item.next_check));
  if (verified || report) {
    const sourceLinks = element('div', '', 'story-links');
    if (verified) sourceLinks.append(verified);
    if (report) sourceLinks.append(report);
    card.append(sourceLinks);
  }

  const otherLinks = [];
  const seen = new Set([report?.href, verified?.href]);
  for (const other of Array.isArray(item.also_reported) ? item.also_reported : []) {
    const label = [other.source, other.title].filter(Boolean).join('｜') || '查看其他报道';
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
    details.append(element('summary', '其他报道（' + otherLinks.length + '）'), list);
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
  const rows = [];
  const health = Array.isArray(brief?.source_health) ? brief.source_health : [];
  if (health.length) {
    const list = element('ul');
    for (const source of health) {
      const details = [sourceStates[source.state] || '状态未明'];
      if (Number.isInteger(source.count) && source.state !== 'failed') details.push('返回 ' + source.count + ' 条');
      const latest = dateText(source.latest, {dayOnly: true});
      if (latest) details.push('最近报道 ' + latest + '（北京）');
      list.append(element('li', source.name + '：' + details.join(' · ')));
    }
    rows.push(list);
  } else {
    if (brief?.sources?.length && !attemptOnly) rows.push(element('p', '已连接：' + brief.sources.join('、')));
    if (brief?.unavailable?.length) rows.push(element('p', '未返回：' + brief.unavailable.join('、')));
  }
  if (brief?.ranker_note && !attemptOnly) rows.push(element('p', '排序说明：' + brief.ranker_note));
  if (brief?.cached || attemptOnly) {
    const attempt = dateText(brief?.refresh_attempt_at);
    if (attempt) rows.push(element('p', '本次刷新尝试：北京时间 ' + attempt));
  }
  feedDetailsBody.replaceChildren(...rows);
  feedDetails.hidden = !rows.length;
}

function showMeta(value) {
  feedMeta.textContent = value;
  feedMeta.hidden = !value;
}

function snapshotTime(brief) {
  const time = dateText(brief.fetched_at || brief.cached_at);
  return time ? '北京时间 ' + time : '时间未标注';
}

function showBrief(brief, {keepBackgroundOpen = false} = {}) {
  const summary = [];
  const health = Array.isArray(brief.source_health) ? brief.source_health : [];
  const partial = brief.status === 'partial' || health.some(source => ['failed', 'stale'].includes(source.state));
  if (brief.cached) summary.push('显示上次快照，可能过时', '内容截至' + snapshotTime(brief));
  else summary.push(snapshotTime(brief) + ' 获取');
  if (partial && !brief.cached) summary.push('部分来源未刷新');
  const modelName = brief.ranker === 'bge-small-zh-v1.5' ? '中文 BGE 排序' : '规则排序（未使用 BGE）';
  summary.push(modelName);
  setStatus(summary.join(' · '), brief.cached ? 'stale' : partial || brief.ranker !== 'bge-small-zh-v1.5' ? 'limited' : 'live');

  watchTitle.textContent = brief.topic;
  showChannels(brief);
  const count = Number.isInteger(brief.recent) ? brief.recent : null;
  showMeta(count === null ? '' : (brief.cached ? '该快照' : '本次') + '统计：抓取前 24 小时读取 ' + count + ' 条候选资讯（筛选前）。');
  showFeedDetails(brief);

  // Legacy API versions can separately return 5 fresh + 2 risk items. Keep
  // room for up to two risk signals within, not in addition to, the five slots.
  const risk = brief.items.filter(item => item.section === 'challenge').slice(0, 2);
  const regular = brief.items.filter(item => item.section !== 'background' && item.section !== 'challenge')
    .slice(0, 5 - risk.length);
  const chosen = new Set([...risk, ...regular]);
  const primary = brief.items.filter(item => chosen.has(item));
  const older = brief.items.filter(item => item.section === 'background');
  const contents = [];
  if (primary.length) {
    const reading = element('section', '', 'story-group');
    reading.append(element('h2', '优先阅读（' + primary.length + '）'), ...primary.map(showItem));
    contents.push(reading);
  } else {
    const empty = brief.seen === 0
      ? '新闻来源已响应，但这份简报没有收到观察期内的候选。'
      : '这份简报未筛到值得优先阅读的近期事件。';
    contents.push(element('p', empty, 'panel empty-state'));
  }
  if (older.length) {
    const details = element('details', '', 'background panel');
    details.open = keepBackgroundOpen;
    const archive = element('div', '', 'story-group');
    archive.append(...older.map(showItem));
    details.append(element('summary', '较早背景（' + older.length + '）'), archive);
    contents.push(details);
  }
  stories.replaceChildren(...contents);
}

function showFailed(brief, message) {
  if (visible) {
    setStatus('本次刷新未成功 · 暂显示上次简报 · 内容截至' + snapshotTime(visible.brief), 'stale');
    showMeta('下方保留同一主题的上次结果，不是本次更新。');
    if (brief) showFeedDetails(brief, {attemptOnly: true});
    return;
  }
  setStatus(message, 'error');
  showMeta('');
  showChannels(brief);
  showFeedDetails(brief, {attemptOnly: true});
  stories.replaceChildren(element('p', '没有可显示的简报。可以稍后刷新，或尝试另一个主题。', 'panel empty-state'));
}

async function loadBrief() {
  const value = topic.value.trim();
  if (!value) return;
  const key = topicKey(value);
  if (pending?.key === key) return;
  pending?.controller.abort();
  const request = {key, controller: new AbortController()};
  pending = request;
  refresh.setAttribute('aria-disabled', 'true');
  stories.setAttribute('aria-busy', 'true');
  for (const preset of presets) preset.setAttribute('aria-pressed', topicKey(preset.dataset.topic) === key);
  if (visible?.key !== key) {
    visible = null;
    watchTitle.textContent = value;
    showMeta('');
    showChannels(null);
    showFeedDetails(null);
    feedDetails.open = false;
    stories.replaceChildren(element('p', '正在读取这个主题的新闻来源。', 'panel empty-state'));
  }
  setStatus(visible ? '正在刷新 · 暂显示上次简报（' + snapshotTime(visible.brief) + '）' : '正在获取近期新闻…', 'loading');
  try {
    const response = await fetch('/brief?' + new URLSearchParams({topic: value}), {
      signal: request.controller.signal, cache: 'no-store',
    });
    const brief = await response.json();
    if (request !== pending) return;
    if (brief?.status === 'unavailable') {
      showFailed(brief, '本次无法连接新闻来源。');
      return;
    }
    if (!response.ok || !brief?.topic || !Array.isArray(brief.items)) {
      showFailed(null, response.status === 400 && brief?.error ? brief.error : '暂时无法刷新简报。');
      return;
    }
    const keepBackgroundOpen = visible?.key === key && stories.querySelector('details.background')?.open;
    showBrief(brief, {keepBackgroundOpen});
    visible = {key, brief};
  } catch (error) {
    if (error.name !== 'AbortError' && request === pending) showFailed(null, '暂时无法刷新简报。');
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
  try { localStorage.setItem('portfolio-brief-topic', topic.value.trim()); } catch {}
  loadBrief();
});

for (const button of presets) {
  button.addEventListener('click', () => {
    topic.value = button.dataset.topic;
    form.requestSubmit();
  });
}

try { topic.value = localStorage.getItem('portfolio-brief-topic') || topic.value; } catch {}
loadBrief();
