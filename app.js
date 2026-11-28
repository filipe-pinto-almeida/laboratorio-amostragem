'use strict';

// A interface apresenta apenas resultados devolvidos pelo motor Python.
const DEFAULTS = Object.freeze({sample_n: 100, seed: 20261126, confidence: 95});
const TECHNIQUES = [
  {key: 'aleatoria_simples', label: 'Aleatória simples', short: 'Aleatória simples', className: '', detail: 'Seleção na população'},
  {key: 'estratificada_idade', label: 'Estratificada por idade', short: 'Estratificada', className: 'stratified', detail: 'Proporção por idade'},
  {key: 'conveniencia', label: 'Conveniência', short: 'Conveniência', className: 'convenience', detail: 'Só computador'},
];
const el = Object.fromEntries([...document.querySelectorAll('[id]')].map(node => [node.id, node]));
let worker;
let runtimeReady = false;
let busy = false;
let result = null;
let requestId = 0;
let requestTimeout;
let toastTimeout;
let sharedParameterWarning = '';

function number(value, decimals = 1, fixed = false) {
  return new Intl.NumberFormat('pt-PT', {maximumFractionDigits: decimals, minimumFractionDigits: fixed ? decimals : 0}).format(value);
}
function percent(value, decimals = 1) { return `${number(value, decimals)}%`; }
function signedPoints(value) { return `${value < 0 ? '−' : value > 0 ? '+' : ''}${number(Math.abs(value), 1)} p.p.`; }
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]));
}
function showToast(message) {
  clearTimeout(toastTimeout);
  el.toast.textContent = message;
  el.toast.hidden = false;
  toastTimeout = setTimeout(() => { el.toast.hidden = true; }, 6500);
}
function setStatus(message, state = '') {
  el.statusText.textContent = message;
  el.runtimeStatus.className = `runtime-status ${state}`;
}
function updateSampleLabel() {
  el.sampleOutput.value = el.sampleSize.value;
  el.sampleFraction.textContent = `${number(Number(el.sampleSize.value) / 10)}% da população`;
}
function setForm(config) {
  el.sampleSize.value = config.sample_n;
  el.seed.value = config.seed;
  el.confidence.value = config.confidence;
  updateSampleLabel();
}
function readConfig() {
  const config = {sample_n: Number(el.sampleSize.value), seed: Number(el.seed.value), confidence: Number(el.confidence.value)};
  if (!Number.isInteger(config.sample_n) || config.sample_n < 20 || config.sample_n > 500 || config.sample_n % 20 !== 0) {
    throw new Error('Escolhe uma amostra entre 20 e 500 pessoas, em passos de 20.');
  }
  if (el.seed.value.trim() === '' || !Number.isInteger(config.seed) || config.seed < 0 || config.seed > 99999999) {
    throw new Error('O código da experiência deve ser um número inteiro entre 0 e 99 999 999.');
  }
  if (![90, 95, 99].includes(config.confidence)) throw new Error('Escolhe um nível de confiança de 90%, 95% ou 99%.');
  return config;
}
function parametersChanged() {
  if (!result) return false;
  try {
    const config = readConfig();
    return Object.keys(DEFAULTS).some(key => config[key] !== result.config[key]);
  } catch { return true; }
}
function updateControls() {
  el.controlFields.disabled = busy || !runtimeReady;
  const available = runtimeReady && !busy && Boolean(result) && !parametersChanged();
  for (const name of ['shareBtn', 'repeatBtn', 'largeSampleBtn', 'downloadCsvBtn', 'downloadJsonBtn']) el[name].disabled = !available;
  el.csvChoice.disabled = !available;
  el.previewTechnique.disabled = !available;
  el.pendingChanges.hidden = busy || !parametersChanged();
  el.resultsPanel.setAttribute('aria-busy', String(busy || !runtimeReady));
}
function restoreParameters() {
  const query = new URLSearchParams(location.search);
  const config = {...DEFAULTS};
  const rules = {
    n: value => Number.isInteger(value) && value >= 20 && value <= 500 && value % 20 === 0,
    seed: value => Number.isInteger(value) && value >= 0 && value <= 99999999,
    confidence: value => [90, 95, 99].includes(value),
  };
  for (const [key, valid] of Object.entries(rules)) {
    if (!query.has(key)) continue;
    const text = query.get(key);
    const value = Number(text);
    if (!/^\d+$/.test(text) || !valid(value)) {
      sharedParameterWarning = 'A ligação tinha parâmetros inválidos. Nesses campos foram usados os valores do exemplo.';
      continue;
    }
    config[key === 'n' ? 'sample_n' : key] = value;
  }
  setForm(config);
}
function shareUrl() {
  const url = new URL(location.href);
  url.search = '';
  url.hash = '';
  url.searchParams.set('n', result.config.sample_n);
  url.searchParams.set('seed', result.config.seed);
  url.searchParams.set('confidence', result.config.confidence);
  return url.href;
}

function failRuntime(message) {
  clearTimeout(requestTimeout);
  worker?.terminate();
  runtimeReady = false;
  busy = false;
  result = null;
  setStatus(message, 'failed');
  el.retryBtn.hidden = false;
  el.loadingPlaceholder.hidden = false;
  el.loadingPlaceholder.querySelector('p').textContent = 'Ainda não existem resultados. Tenta carregar novamente o motor Python.';
  el.resultContent.hidden = true;
  el.marginContent.hidden = true;
  el.marginLoading.hidden = false;
  el.repetitionContent.hidden = true;
  el.repeatStatus.textContent = 'É necessário voltar a carregar o motor antes de repetir a experiência.';
  updateControls();
  el.resultsPanel.setAttribute('aria-busy', 'false');
}
function startWorker() {
  worker?.terminate();
  clearTimeout(requestTimeout);
  runtimeReady = false;
  busy = true;
  el.retryBtn.hidden = true;
  el.inputError.hidden = true;
  setStatus('A carregar o Python… Na primeira visita pode demorar alguns segundos.');
  updateControls();
  try {
    worker = new Worker('python-worker.js?v=20261128-2');
    const thisWorker = worker;
    worker.onmessage = ({data}) => {
      if (thisWorker !== worker) return;
      if (data.type === 'status') setStatus(data.message);
      if (data.type === 'ready') {
        clearTimeout(requestTimeout);
        runtimeReady = true;
        busy = false;
        runSimulation();
      }
      if (data.type === 'result' && data.requestId === requestId) {
        clearTimeout(requestTimeout);
        try {
          if (data.result.schema_version !== 1) throw new Error('Versão de dados não reconhecida.');
          result = data.result;
          renderResult(result);
          busy = false;
          updateControls();
          setStatus('Simulação calculada em Python. Dados fictícios.', 'ready');
          history.replaceState(null, '', shareUrl());
          if (sharedParameterWarning) { showToast(sharedParameterWarning); sharedParameterWarning = ''; }
        } catch (error) {
          failRuntime(`Não foi possível apresentar o resultado: ${String(error.message).slice(0, 150)}`);
        }
      }
      if (data.type === 'error' && (data.phase === 'init' || data.requestId === requestId)) {
        const detail = String(data.message || '').split('\n')[0].slice(0, 180);
        failRuntime(`Não foi possível executar o Python. Verifica a ligação à Internet e tenta novamente. ${detail}`);
      }
    };
    worker.onerror = () => failRuntime('Não foi possível carregar o Python. Verifica a ligação à Internet e tenta novamente. Abre esta página através da ligação do site, em vez de abrir o HTML diretamente.');
    requestTimeout = setTimeout(() => failRuntime('O carregamento demorou demasiado. Verifica a ligação à Internet e tenta novamente.'), 120000);
    worker.postMessage({type: 'init'});
  } catch {
    failRuntime('Este navegador não conseguiu iniciar o Python. Tenta abrir o site numa versão recente do Chrome, Edge ou Firefox.');
  }
}
function runSimulation(repetitions = 0) {
  if (!runtimeReady || busy) return;
  let config;
  try { config = readConfig(); }
  catch (error) { el.inputError.textContent = error.message; el.inputError.hidden = false; return; }
  el.inputError.hidden = true;
  busy = true;
  requestId += 1;
  updateControls();
  setStatus(repetitions ? 'A executar 1000 seleções por técnica em Python…' : 'A calcular as três amostras em Python…');
  if (repetitions) el.repeatStatus.textContent = 'A calcular 1000 amostras por técnica. Pode demorar alguns segundos.';
  requestTimeout = setTimeout(() => failRuntime('O cálculo demorou demasiado e foi interrompido. Podes tentar novamente.'), 90000);
  worker.postMessage({type: 'simulate', requestId, config: {...config, repetitions}});
}

function barRow(label, detail, value, className) {
  return `<div class="bar-row"><div class="bar-label">${label}<small>${detail}</small></div><div class="bar-track" aria-hidden="true"><div class="bar-fill ${className}" style="width:${value}%"></div></div><div class="bar-number">${percent(value)}</div></div>`;
}
function renderResult(data) {
  const {population, samples, config, margin} = data;
  el.loadingPlaceholder.hidden = true;
  el.resultContent.hidden = false;
  el.marginContent.hidden = false;
  el.marginLoading.hidden = true;
  el.populationValue.textContent = percent(population.lentidao_pct);
  el.populationCount.textContent = `${population.lentidao_n} em ${number(population.n, 0)} referem lentidão`;
  el.comparisonChart.innerHTML = barRow('População', `${number(population.n, 0)} pessoas fictícias`, population.lentidao_pct, 'population') + TECHNIQUES.map(method => barRow(method.short, method.detail, samples[method.key].lentidao_pct, method.className)).join('');
  el.snapshotSummary.textContent = `Amostras de ${config.sample_n} pessoas (${percent(config.sample_n / 10)} da população) · Código ${config.seed} · Confiança ${config.confidence}%. A amostra de conveniência inclui apenas utilizadores de computador.`;
  el.resultsTable.innerHTML = [
    `<tr><th scope="row">População</th><td>${percent(population.lentidao_pct)}</td><td>Referência</td><td>${percent(population.leitura_pct)}</td><td>${percent(100 * (population.dispositivos.telemovel || 0) / population.n)}</td></tr>`,
    ...TECHNIQUES.map(method => {
      const sample = samples[method.key];
      return `<tr><th scope="row">${method.label}</th><td>${percent(sample.lentidao_pct)}</td><td${sample.erro_lentidao_pp < 0 ? ' class="negative"' : ''}>${signedPoints(sample.erro_lentidao_pp)}</td><td>${percent(sample.leitura_pct)}</td><td>${percent(100 * (sample.dispositivos.telemovel || 0) / sample.n)}</td></tr>`;
    }),
  ].join('');
  el.ageTable.innerHTML = ['18-29', '30-44', '45-59', '60+'].map(group => `<tr><th scope="row">${group === '60+' ? '60 ou mais' : group.replace('-', '–')} anos</th><td>${population.grupos[group] || 0}</td>${TECHNIQUES.map(method => `<td>${samples[method.key].grupos[group] || 0}</td>`).join('')}</tr>`).join('');
  renderPreview(data);
  const srs = samples.aleatoria_simples.lentidao_pct;
  const conv = samples.conveniencia.lentidao_pct;
  el.srsIntervalValue.innerHTML = `${percent(srs)} ± ${number(margin.margin_pp, 2, true)} p.p.<small>Intervalo aproximado a ${config.confidence}%: ${percent(margin.srs.lower, 2)} a ${percent(margin.srs.upper, 2)}</small>`;
  el.convenienceIntervalValue.innerHTML = `${percent(conv)} ± ${number(margin.margin_pp, 2, true)} p.p.<small>Mesma fórmula mal aplicada: ${percent(margin.convenience_invalid.lower, 2)} a ${percent(margin.convenience_invalid.upper, 2)}</small>`;
  el.srsIntervalChart.innerHTML = intervalSvg('Intervalo aproximado da amostra aleatória simples', srs, margin.srs, population.lentidao_pct);
  el.convenienceIntervalChart.innerHTML = intervalSvg('Intervalo inválido da amostra por conveniência', conv, margin.convenience_invalid, population.lentidao_pct);
  el.srsIntervalExplanation.textContent = margin.srs.contains
    ? `Nesta experiência, o intervalo inclui os ${percent(population.lentidao_pct)} da população. O erro observado é ${signedPoints(samples.aleatoria_simples.erro_lentidao_pp)}; a margem descreve a incerteza do método.`
    : `Nesta experiência, o intervalo não inclui os ${percent(population.lentidao_pct)} da população. Isso pode acontecer mesmo com um método adequado: o nível de confiança não garante o resultado de cada seleção.`;
  el.convenienceIntervalExplanation.textContent = `A seleção excluiu todos os utilizadores de telemóvel. Por isso, a fórmula não sustenta uma conclusão sobre os 1000 utilizadores, ${margin.convenience_invalid.contains ? 'mesmo quando o intervalo desenhado inclui' : 'independentemente de o intervalo desenhado não incluir'} o valor da população. O erro observado é ${signedPoints(samples.conveniencia.erro_lentidao_pp)}.`;
  el.formulaValues.textContent = `Neste exemplo: N = ${population.n}; n = ${config.sample_n}; z ≈ ${number(margin.z, 4)} para ${config.confidence}% de confiança. A margem máxima aproximada é ${number(margin.margin_pp, 2, true)} pontos percentuais. Os limites desenhados são limitados a 0% e 100%.`;
  renderRepetitions(data);
}
function renderPreview(data) {
  const method = el.previewTechnique.value;
  const rows = data.sample_preview?.[method];
  if (!Array.isArray(rows)) {
    el.previewTable.innerHTML = '';
    el.previewSummary.textContent = 'A prévia das respostas não está disponível nesta execução. Recarrega a página para atualizar o motor.';
    return;
  }
  const groupLabel = group => group === '60+' ? '60 ou mais' : group.replace('-', '–');
  const answer = value => `<span class="response-answer ${value === 1 ? 'yes' : 'no'}">${value === 1 ? 'Sim' : 'Não'}</span>`;
  el.previewSummary.textContent = `Mostram-se ${rows.length} das ${data.config.sample_n} respostas desta amostra. Todas são fictícias. ${method === 'estratificada_idade' ? 'A lista está organizada por faixa etária; aqui aparecem apenas as primeiras linhas.' : 'São as primeiras linhas na ordem de seleção. Os cálculos usam a amostra completa.'}`;
  el.previewTable.innerHTML = rows.map(row => `<tr><th scope="row">${escapeHtml(row.id)}</th><td>${escapeHtml(groupLabel(row.grupo_etario))}</td><td>${row.dispositivo === 'telemovel' ? 'Telemóvel' : 'Computador'}</td><td>${answer(row.lentidao)}</td><td>${answer(row.leitura)}</td></tr>`).join('');
}
function intervalSvg(title, estimate, interval, truth) {
  const x = value => 18 + 344 * value / 100;
  return `<svg viewBox="0 0 380 88" role="img" aria-label="${escapeHtml(title)}: ${escapeHtml(percent(interval.lower, 2))} a ${escapeHtml(percent(interval.upper, 2))}; população ${escapeHtml(percent(truth))}."><line class="track" x1="18" x2="362" y1="42" y2="42"/><line class="interval" x1="${x(interval.lower)}" x2="${x(interval.upper)}" y1="42" y2="42"/><line class="truth" x1="${x(truth)}" x2="${x(truth)}" y1="12" y2="58"/><circle class="estimate" cx="${x(estimate)}" cy="42" r="6"/><text x="${x(truth)}" y="9" text-anchor="middle">População ${percent(truth)}</text><text x="18" y="78">0%</text><text x="190" y="78" text-anchor="middle">50%</text><text x="362" y="78" text-anchor="end">100%</text></svg>`;
}
function renderRepetitions(data) {
  const simple = data.repetitions.aleatoria_simples;
  const stratified = data.repetitions.estratificada_idade;
  el.repetitionContent.hidden = !simple;
  if (!simple) {
    el.repeatStatus.textContent = `Pronto para repetir 1000 vezes com amostras de ${data.config.sample_n} pessoas e confiança de ${data.config.confidence}%.`;
    return;
  }
  el.repeatStatus.textContent = `Concluídas ${number(simple.count, 0)} seleções por técnica. ${simple.coverage_count} intervalos da aleatória simples incluíram os ${percent(data.population.lentidao_pct)} da população. A cobertura observada pode diferir do nível de confiança escolhido.`;
  el.repeatSummary.innerHTML = `<div class="repeat-metric"><strong>${number(simple.mae_pp, 2, true)} p.p.</strong><span>Erro absoluto médio · aleatória simples</span></div><div class="repeat-metric"><strong>${number(stratified.mae_pp, 2, true)} p.p.</strong><span>Erro absoluto médio · estratificada</span></div><div class="repeat-metric"><strong>${percent(simple.coverage * 100)}</strong><span>Cobertura observada · intervalos da aleatória simples</span></div>`;
  el.distributionChart.innerHTML = histogramSvg(simple.estimates_pct, stratified.estimates_pct, data.population.lentidao_pct);
}
function histogramSvg(simpleValues, stratifiedValues, truth) {
  const countBins = values => {
    const bins = Array(20).fill(0);
    values.forEach(value => { bins[Math.min(19, Math.floor(value / 5))] += 1; });
    return bins;
  };
  const simple = countBins(simpleValues);
  const stratified = countBins(stratifiedValues);
  const max = Math.max(...simple, ...stratified);
  const ceiling = Math.ceil(max / 50) * 50;
  const plot = {x: 50, y: 34, width: 900, height: 240};
  const base = plot.y + plot.height;
  const x = value => plot.x + value / 100 * plot.width;
  const y = count => base - count / ceiling * plot.height;
  let content = '';
  for (let i = 0; i <= 4; i++) {
    const count = ceiling * i / 4;
    content += `<line x1="${plot.x}" x2="950" y1="${y(count)}" y2="${y(count)}" stroke="#d9e2e5"/><text x="40" y="${y(count) + 4}" text-anchor="end">${number(count, 0)}</text>`;
  }
  for (let i = 0; i < 20; i++) {
    const groupX = x(i * 5);
    content += `<rect x="${groupX + 3}" y="${y(simple[i])}" width="18" height="${base - y(simple[i])}" fill="#087f75"><title>Aleatória simples: ${i * 5}% a ${i === 19 ? '100% inclusive' : `${(i + 1) * 5}% exclusive`}; ${simple[i]} experiências</title></rect><rect x="${groupX + 23}" y="${y(stratified[i])}" width="18" height="${base - y(stratified[i])}" fill="#356da4"><title>Estratificada: ${i * 5}% a ${i === 19 ? '100% inclusive' : `${(i + 1) * 5}% exclusive`}; ${stratified[i]} experiências</title></rect>`;
  }
  for (let tick = 0; tick <= 100; tick += 10) content += `<text x="${x(tick)}" y="296" text-anchor="middle">${tick}%</text>`;
  content += `<line x1="${x(truth)}" x2="${x(truth)}" y1="25" y2="${base}" stroke="#122e42" stroke-width="2" stroke-dasharray="4 3"/><text x="${x(truth)}" y="15" text-anchor="middle">População ${percent(truth)}</text><text x="50" y="15">Experiências</text>`;
  return `<svg viewBox="0 0 980 314" role="img" aria-label="Distribuição de 1000 estimativas por técnica. Média da aleatória simples ${percent(simpleValues.reduce((a, b) => a + b, 0) / simpleValues.length, 2)}; média da estratificada ${percent(stratifiedValues.reduce((a, b) => a + b, 0) / stratifiedValues.length, 2)}. População ${percent(truth)}.">${content}</svg><div class="histogram-legend"><span><i aria-hidden="true"></i>Aleatória simples</span><span><i class="stratified" aria-hidden="true"></i>Estratificada por idade</span></div>`;
}

function downloadText(content, filename, type) {
  const url = URL.createObjectURL(new Blob([content], {type}));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
el.simulationForm.addEventListener('submit', event => { event.preventDefault(); runSimulation(); });
el.sampleSize.addEventListener('input', () => { updateSampleLabel(); updateControls(); });
el.seed.addEventListener('input', updateControls);
el.confidence.addEventListener('change', updateControls);
el.previewTechnique.addEventListener('change', () => { if (result) renderPreview(result); });
el.newDrawBtn.addEventListener('click', () => {
  // O número apenas identifica uma experiência; não tem finalidade criptográfica.
  const seedValues = new Uint32Array(1);
  crypto.getRandomValues(seedValues);
  el.seed.value = seedValues[0] % 100000000;
  runSimulation();
});
el.resetBtn.addEventListener('click', () => { setForm(DEFAULTS); runSimulation(); });
el.largeSampleBtn.addEventListener('click', () => { el.sampleSize.value = 500; updateSampleLabel(); runSimulation(); });
el.repeatBtn.addEventListener('click', () => runSimulation(1000));
el.retryBtn.addEventListener('click', startWorker);
el.downloadCsvBtn.addEventListener('click', () => {
  if (!result) return;
  const key = el.csvChoice.value;
  const exportKey = key === 'populacao' ? 'population_csv' : `sample_${key}_csv`;
  downloadText(result.exports[exportKey], `dados_simulados_${key}_n${result.config.sample_n}_sorteio${result.config.seed}.csv`, 'text/csv;charset=utf-8');
});
el.downloadJsonBtn.addEventListener('click', () => {
  if (!result) return;
  const {exports, ...data} = result;
  downloadText(JSON.stringify({...data, metadata: JSON.parse(exports.metadata_json)}, null, 2), `resultados_simulacao_n${result.config.sample_n}_sorteio${result.config.seed}.json`, 'application/json;charset=utf-8');
});
el.shareBtn.addEventListener('click', async () => {
  if (!result) return;
  const url = shareUrl();
  try {
    await navigator.clipboard.writeText(url);
    showToast('Ligação copiada. Abre a mesma população, tamanho da amostra, código da experiência e confiança.');
  } catch {
    window.prompt('Copia esta ligação para repetir a experiência:', url);
  }
});
restoreParameters();
startWorker();
