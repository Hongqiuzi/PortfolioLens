const form = document.querySelector('#watch-form');
const topic = document.querySelector('#topic');
const refresh = document.querySelector('#refresh');
const status = document.querySelector('#feed-status');
const stories = document.querySelector('#stories');
const channels = document.querySelector('#channels');
const watchTitle = document.querySelector('#watch-title');
const formatter = new Intl.DateTimeFormat('zh-CN', {
  month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Shanghai',
});
let pending;

function element(tag, text, className = '') {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function link(label, url) {
  const anchor = element('a', label);
  anchor.href = url;
  anchor.target = '_blank';
  anchor.rel = 'noopener noreferrer';
  return anchor;
}

function showItem(item) {
  const card = element('article', '', 'panel story');
  if (item.relation === '海康直接相关') card.classList.add('direct');
  const meta = element('div', '', 'story-meta');
  meta.append(
    element('span', item.relation, 'story-tag'),
    element('span', item.event),
    element('span', item.thesis),
    element('span', '报道 ' + formatter.format(new Date(item.published)) + '（北京）'),
    element('span', item.source)
  );
  if (item.event_date) meta.append(element('span', '事件 ' + item.event_date));
  if (!item.verification_url) meta.append(element('span', '待核对'));
  const sourceLinks = element('div', '', 'story-links');
  if (item.verification_url) sourceLinks.append(link('查看已核对的来源', item.verification_url));
  sourceLinks.append(link('查看报道', item.url));
  card.append(meta, element('h3', item.title), element('p', item.impact), sourceLinks);
  return card;
}

async function loadBrief() {
  const value = topic.value.trim();
  if (!value) return;
  pending?.abort();
  const request = new AbortController();
  pending = request;
  refresh.disabled = true;
  status.textContent = '正在获取近期新闻…';
  stories.replaceChildren();
  channels.replaceChildren();
  try {
    const response = await fetch('/brief?' + new URLSearchParams({topic: value}), {
      signal: request.signal, cache: 'no-store',
    });
    const brief = await response.json();
    if (request !== pending) return;
    if (!response.ok && brief.status !== 'unavailable') throw new Error(brief.error ?? '简报暂时无法刷新。');

    watchTitle.textContent = brief.topic;
    channels.replaceChildren(...brief.channels.map(channel => element('li', channel)));
    const time = formatter.format(new Date(brief.fetched_at));
    if (brief.status === 'unavailable') {
      status.textContent = '暂时无法连接新闻源。';
      stories.append(element('p', '新闻源暂未返回数据，请稍后刷新。', 'panel'));
      return;
    }
    const model = brief.ranker === 'rules' ? '规则初筛' : '中文 BGE 模型排序';
    status.textContent = '北京时间 ' + time + ' 获取 · ' + model;
    if (brief.status === 'partial') status.textContent += ' · 部分来源不可用';
    const sourceText = '已连接 ' + brief.sources.join('、') + '。过去 24 小时读取 ' + brief.recent
      + ' 条候选资讯（筛选前）。';
    stories.append(element('p', sourceText
      + (brief.unavailable.length ? ' 暂未返回：' + brief.unavailable.join('、') + '。' : ''), 'muted'));
    if (!brief.items.length) {
      stories.append(element('p', '本次未筛到足够相关的近期事件。', 'panel'));
      return;
    }
    const sections = [
      ['fresh', '近 48 小时值得看', '近 48 小时暂未筛到符合条件的常规事件。'],
      ['challenge', '可能挑战原有判断', '本次暂未找到足够相关的风险或约束信号。'],
      ['background', '背景与追踪', ''],
    ];
    for (const [key, label, empty] of sections) {
      const entries = brief.items.filter(item => item.section === key);
      if (!entries.length && !empty) continue;
      const section = element('section', '', 'story-group ' + key);
      section.append(element('h2', label));
      if (entries.length) section.append(...entries.map(showItem));
      else section.append(element('p', empty, 'muted'));
      stories.append(section);
    }
  } catch (error) {
    if (error.name !== 'AbortError' && request === pending) {
      status.textContent = '获取失败。';
      stories.replaceChildren(element('p', error.message, 'panel'));
    }
  } finally {
    if (request === pending) refresh.disabled = false;
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  if (!topic.value.trim()) return;
  try { localStorage.setItem('portfolio-brief-topic', topic.value.trim()); } catch {}
  loadBrief();
});

document.querySelectorAll('[data-topic]').forEach(button => {
  button.addEventListener('click', () => {
    topic.value = button.dataset.topic;
    form.requestSubmit();
  });
});

try { topic.value = localStorage.getItem('portfolio-brief-topic') || topic.value; } catch {}
loadBrief();
