const form = document.querySelector('#rank-form');
const headlines = document.querySelector('#headlines');
const query = document.querySelector('#query');
const upload = document.querySelector('#upload');
const inputNote = document.querySelector('#input-note');
const exportButton = document.querySelector('#export');
const submit = document.querySelector('#submit');
const status = document.querySelector('#status');
const summary = document.querySelector('#summary');
const results = document.querySelector('#results');
let csv = null;
let ranked = [];

function setCSV(content, filename) {
  csv = content;
  headlines.value = '';
  headlines.placeholder = filename;
  inputNote.textContent = filename + ' loaded. Paste text to replace it.';
}

document.querySelector('#demo').addEventListener('click', async () => {
  try {
    const response = await fetch('/demo.csv');
    if (!response.ok) throw new Error('Could not load the sample.');
    setCSV(await response.text(), 'Synthetic sample');
    query.value = 'Tesla TSLA';
    status.textContent = '';
  } catch (error) {
    status.textContent = error.message;
  }
});

upload.addEventListener('change', async () => {
  const file = upload.files[0];
  if (!file) return;
  if (file.size >= 2_000_000) {
    status.textContent = 'Choose a CSV smaller than 2 MB.';
    upload.value = '';
    return;
  }
  try {
    setCSV(await file.text(), file.name);
    status.textContent = '';
  } catch {
    status.textContent = 'Could not read that CSV.';
  }
  upload.value = '';
});

headlines.addEventListener('input', () => {
  csv = null;
  headlines.placeholder = 'Paste one headline per line';
  inputNote.textContent = 'CSV accepts text, headline or title, plus an optional URL.';
});

function renderResults(data) {
  ranked = data.results;
  results.replaceChildren();
  for (const [index, record] of ranked.entries()) {
    const item = document.createElement('li');
    item.className = 'result';
    const meta = document.createElement('div');
    meta.className = 'meta';
    meta.textContent = (index + 1) + ' · Similarity ' + record.score.toFixed(3);
    const title = document.createElement('p');
    title.textContent = record.text;
    item.append(meta, title);
    if (record.url) {
      const source = document.createElement('a');
      source.href = record.url;
      source.target = '_blank';
      source.rel = 'noopener noreferrer';
      source.textContent = 'Open source';
      item.append(source);
    }
    results.append(item);
  }
  const hidden = data.total - ranked.length;
  summary.textContent = 'Showing ' + ranked.length + ' of ' + data.total + ' unique items'
    + (hidden ? ' · ' + hidden + ' deferred' : '') + '.';
  exportButton.hidden = false;
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  submit.disabled = true;
  exportButton.hidden = true;
  results.replaceChildren();
  summary.textContent = 'Ranking your headlines…';
  status.textContent = '';
  try {
    const response = await fetch('/rank', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        query: query.value,
        content: csv ?? headlines.value,
        format: csv === null ? 'lines' : 'csv',
        method: document.querySelector('#model').value,
        top_k: Number(document.querySelector('#top-k').value)
      })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error ?? 'Could not rank headlines.');
    renderResults(data);
  } catch (error) {
    summary.textContent = 'Add headlines to see the highest-ranked matches.';
    status.textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});

exportButton.addEventListener('click', () => {
  const escapeCell = (value) => {
    const text = String(value);
    const safe = /^[\s]*[=+\-@\t\r]/.test(text) ? "'" + text : text;
    return '"' + safe.replaceAll('"', '""') + '"';
  };
  const lines = ['rank,similarity,text,url', ...ranked.map((row, index) =>
    [index + 1, row.score.toFixed(6), escapeCell(row.text), escapeCell(row.url)].join(','))];
  const url = URL.createObjectURL(new Blob([lines.join('\r\n')], {type: 'text/csv;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'portfoliolens-ranking.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
