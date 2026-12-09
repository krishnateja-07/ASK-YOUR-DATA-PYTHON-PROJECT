/**
 * app.js — Ask Your Data Studio Frontend
 * Pure vanilla JS: CSV file & paste upload, stateless-safe session transport,
 * chat Q&A with sortable result tables, live-themed Chart.js visualizations,
 * Data Explorer with loading/empty states, Schema filterable cards, and accessibility.
 */

'use strict';

const API_BASE = '/api';

const ICONS = {
  sun: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>',
  moon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>',
  info: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
  success: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>',
  error: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>',
  copy: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
  code: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>',
};

const state = {
  sessionId: null,
  filename: '',
  csvText: '',
  profile: null,
  validation: null,
  context: null,
  chatHistory: [],
  summaryText: '',
  activeTab: 'chat',
  isComputing: false,
  serverLlmConfigured: false,
  explorer: {
    search: '',
    filterCol: '',
    filterVal: '',
    sortCol: null,
    sortDir: 'asc',
    page: 1,
    pageSize: 50,
    totalPages: 1,
  },
  schemaFilter: {
    search: '',
    type: 'all',
  },
  ai: {
    provider: sessionStorage.getItem('ayd_provider') || 'auto',
    apiKey: sessionStorage.getItem('ayd_apikey') || '',
  },
  chartInstances: [],
  lastFocusedEl: null,
};

const $ = (id) => document.getElementById(id);

const els = {
  brandHome: $('brand-home'),
  uploadSection: $('upload-section'),
  workspaceSection: $('workspace-section'),
  modeFileBtn: $('mode-file-btn'),
  modePasteBtn: $('mode-paste-btn'),
  panelFileUpload: $('panel-file-upload'),
  pasteForm: $('paste-form'),
  pasteFilename: $('paste-filename'),
  btnPasteExample: $('btn-paste-example'),
  pasteCsvInput: $('paste-csv-input'),
  btnPasteSubmit: $('btn-paste-submit'),
  dropZone: $('drop-zone'),
  fileInput: $('file-input'),
  fileInputMini: $('file-input-mini'),
  uploadLoading: $('upload-loading'),
  workspaceTabs: $('workspace-tabs'),
  activeFilePill: $('active-file-pill'),
  headerFilename: $('header-filename'),
  headerDims: $('header-dims'),
  btnSummary: $('btn-summary'),
  btnExport: $('btn-export'),
  btnNew: $('btn-new-session'),
  btnSettings: $('btn-settings'),
  btnTheme: $('btn-theme'),
  themeIcon: $('theme-icon'),
  btnSidebarToggle: $('btn-sidebar-toggle'),
  btnSidebarClose: $('btn-sidebar-close'),
  sidebar: $('profile-panel'),
  sidebarBackdrop: $('sidebar-backdrop'),
  sidebarHealthBadge: $('sidebar-health-badge'),
  profileStats: $('profile-stats'),
  suggestedList: $('suggested-questions'),
  sidebarColumns: $('sidebar-columns'),
  colCountBadge: $('col-count-badge'),
  anomalyBlock: $('anomaly-block'),
  anomalyWarnings: $('anomaly-warnings'),
  activeEngineLabel: $('active-engine-label'),
  btnClearChat: $('btn-clear-chat'),
  chatMessages: $('chat-messages'),
  chatForm: $('chat-form'),
  chatInput: $('chat-input'),
  charCounter: $('char-counter'),
  btnSend: $('btn-send'),
  typingIndicator: $('typing-indicator'),
  explorerSearch: $('explorer-search'),
  explorerFilterCol: $('explorer-filter-col'),
  explorerFilterVal: $('explorer-filter-val'),
  explorerPageSize: $('explorer-page-size'),
  btnExplorerReset: $('btn-explorer-reset'),
  explorerLoading: $('explorer-loading'),
  explorerTableWrap: $('explorer-table-wrap'),
  explorerInfo: $('explorer-info'),
  explorerPageLabel: $('explorer-page-label'),
  btnFirstPage: $('btn-first-page'),
  btnPrevPage: $('btn-prev-page'),
  btnNextPage: $('btn-next-page'),
  btnLastPage: $('btn-last-page'),
  schemaSearch: $('schema-search'),
  schemaCards: $('schema-cards'),
  toast: $('toast'),
  toastIcon: $('toast-icon'),
  toastText: $('toast-text'),
  toastClose: $('toast-close'),
  exportModal: $('export-modal'),
  btnCloseExport: $('btn-close-export'),
  settingsModal: $('settings-modal'),
  btnCloseSettings: $('btn-close-settings'),
  serverLlmNotice: $('server-llm-notice'),
  settingsForm: $('settings-form'),
  settingProvider: $('setting-provider'),
  settingApikey: $('setting-apikey'),
  btnToggleKey: $('btn-toggle-key'),
  btnClearSettings: $('btn-clear-settings'),
};

/* ==========================================================================
   Security: Safe HTML Escaping + Block-Aware Subset Markdown
   ========================================================================== */
function escapeHTML(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatInlineMarkdown(escapedText) {
  return escapedText
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>');
}

function markdownToHTML(rawText) {
  if (!rawText) return '';
  const lines = String(rawText).replace(/\r\n/g, '\n').split('\n');
  const out = [];
  let inList = false;

  const closeList = () => {
    if (inList) {
      out.push('</ul>');
      inList = false;
    }
  };

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      closeList();
      continue;
    }

    if (trimmed.startsWith('## ')) {
      closeList();
      out.push(`<h3>${formatInlineMarkdown(escapeHTML(trimmed.slice(3)))}</h3>`);
      continue;
    }

    if (trimmed.startsWith('# ')) {
      closeList();
      out.push(`<h2>${formatInlineMarkdown(escapeHTML(trimmed.slice(2)))}</h2>`);
      continue;
    }

    const bulletMatch = trimmed.match(/^(?:[•\-*])\s+(.+)$/);
    if (bulletMatch) {
      if (!inList) {
        out.push('<ul>');
        inList = true;
      }
      out.push(`<li>${formatInlineMarkdown(escapeHTML(bulletMatch[1]))}</li>`);
      continue;
    }

    closeList();
    out.push(`<p>${formatInlineMarkdown(escapeHTML(trimmed))}</p>`);
  }

  closeList();
  return out.join('');
}

/* ==========================================================================
   Toast Notifications
   ========================================================================== */
let toastTimer = null;
function showToast(message, type = 'info') {
  clearTimeout(toastTimer);
  els.toastIcon.innerHTML = ICONS[type] || ICONS.info;
  els.toastText.textContent = message;
  els.toast.className = `toast ${type}`;
  els.toast.classList.remove('hidden');
  toastTimer = setTimeout(() => els.toast.classList.add('hidden'), 5000);
}

/* ==========================================================================
   Theme Management + Live Chart Retheming
   ========================================================================== */
function getChartThemeColors() {
  const isLight = document.documentElement.getAttribute('data-theme') === 'light';
  return {
    isLight,
    textColor: isLight ? '#334155' : '#cbd5e1',
    gridColor: isLight ? 'rgba(15, 23, 42, 0.08)' : 'rgba(148, 163, 184, 0.12)',
    borderColor: isLight ? '#ffffff' : '#0f172a',
    tooltipBg: isLight ? '#0f172a' : '#070b14',
    tooltipText: '#f8fafc',
  };
}

function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem('ayd_theme', theme);
  els.themeIcon.innerHTML = theme === 'light' ? ICONS.moon : ICONS.sun;

  const tc = getChartThemeColors();
  state.chartInstances.forEach((chart) => {
    if (!chart || !chart.options) return;
    if (chart.options.plugins?.legend?.labels) {
      chart.options.plugins.legend.labels.color = tc.textColor;
    }
    ['x', 'y'].forEach((axis) => {
      const sc = chart.options.scales?.[axis];
      if (!sc) return;
      if (sc.ticks) sc.ticks.color = tc.textColor;
      if (sc.grid) sc.grid.color = tc.gridColor;
      if (sc.title) sc.title.color = tc.textColor;
    });
    if (chart.config.type === 'doughnut') {
      chart.data.datasets.forEach((ds) => {
        ds.borderColor = tc.borderColor;
      });
    }
    chart.update('none');
  });
}

/* ==========================================================================
   Engine Status & Health Probe
   ========================================================================== */
async function probeServerHealth() {
  try {
    const res = await fetch(`${API_BASE}/health`);
    if (!res.ok) return;
    const data = await res.json();
    state.serverLlmConfigured = Boolean(data.llm_configured);
    updateEngineStatusDisplay();
  } catch {
    // Non-fatal
  }
}

function updateEngineStatusDisplay() {
  const prov = state.ai.provider;
  const hasKey = Boolean(state.ai.apiKey);
  let label = 'Python Rule Engine';

  if (prov !== 'auto' && (hasKey || state.serverLlmConfigured)) {
    const names = { gemini: 'Gemini AI + Python', anthropic: 'Claude AI + Python', openai: 'OpenAI + Python' };
    label = names[prov] || 'AI + Python';
  } else if (hasKey) {
    label = 'Session AI Key + Python';
  } else if (state.serverLlmConfigured) {
    label = 'Server AI + Python';
  }

  if (els.activeEngineLabel) {
    els.activeEngineLabel.textContent = label;
  }
  if (els.serverLlmNotice) {
    if (state.serverLlmConfigured) {
      els.serverLlmNotice.textContent = 'Server environment AI key detected — active automatically when Mode is Default.';
      els.serverLlmNotice.classList.remove('hidden');
    } else {
      els.serverLlmNotice.classList.add('hidden');
    }
  }
}

/* ==========================================================================
   Upload, Paste CSV & Sample Loading
   ========================================================================== */
function setupUpload() {
  els.modeFileBtn.addEventListener('click', () => switchUploadMode('file'));
  els.modePasteBtn.addEventListener('click', () => switchUploadMode('paste'));

  els.btnPasteExample.addEventListener('click', () => {
    els.pasteFilename.value = 'quarterly_sales.csv';
    els.pasteCsvInput.value = [
      'region,quarter,product,revenue,units',
      'North,Q1,Analytics Pro,42500,85',
      'South,Q1,Cloud Sync,31200,104',
      'East,Q2,Analytics Pro,51800,102',
      'West,Q2,Data Guard,28900,64',
      'North,Q2,Cloud Sync,36400,121',
      'South,Q3,Analytics Pro,47200,94',
    ].join('\n');
    els.pasteCsvInput.focus();
  });

  els.pasteForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const csvText = els.pasteCsvInput.value.trim();
    if (!csvText) {
      showToast('Please paste CSV text before analyzing.', 'error');
      els.pasteCsvInput.focus();
      return;
    }
    let fname = (els.pasteFilename.value || 'pasted_data.csv').trim();
    if (!fname.toLowerCase().endsWith('.csv')) {
      fname += '.csv';
    }
    await uploadRawCsvText(csvText, fname);
  });

  els.dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    els.dropZone.classList.add('drag-over');
  });
  els.dropZone.addEventListener('dragleave', () => els.dropZone.classList.remove('drag-over'));
  els.dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    els.dropZone.classList.remove('drag-over');
    const file = e.dataTransfer.files[0];
    if (file) handleFileUpload(file);
  });

  els.dropZone.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      els.fileInput.click();
    }
  });

  els.fileInput.addEventListener('change', (e) => {
    if (e.target.files[0]) handleFileUpload(e.target.files[0]);
    e.target.value = '';
  });

  els.fileInputMini.addEventListener('change', (e) => {
    if (e.target.files[0]) handleFileUpload(e.target.files[0]);
    e.target.value = '';
  });

  document.querySelectorAll('.sample-card').forEach((btn) => {
    btn.addEventListener('click', () => loadSample(btn.dataset.file));
  });
}

function switchUploadMode(mode) {
  const isFile = mode === 'file';
  els.modeFileBtn.classList.toggle('active', isFile);
  els.modeFileBtn.setAttribute('aria-selected', String(isFile));
  els.modePasteBtn.classList.toggle('active', !isFile);
  els.modePasteBtn.setAttribute('aria-selected', String(!isFile));
  els.panelFileUpload.classList.toggle('hidden', !isFile);
  els.pasteForm.classList.toggle('hidden', isFile);
}

async function uploadRawCsvText(csvText, filename) {
  els.btnPasteSubmit.disabled = true;
  els.btnPasteSubmit.textContent = 'Analyzing…';
  try {
    const res = await fetch(`${API_BASE}/upload`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ csv_text: csvText, filename }),
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      showToast(data.error || 'Could not process pasted CSV.', 'error');
      return;
    }
    activateDatasetSession(data);
    showToast(`Loaded ${data.filename} (${data.profile.num_rows.toLocaleString()} rows)`, 'success');
  } catch (err) {
    showToast(`Upload failed: ${err.message}`, 'error');
  } finally {
    els.btnPasteSubmit.disabled = false;
    els.btnPasteSubmit.textContent = 'Analyze Pasted CSV';
  }
}

async function handleFileUpload(file) {
  if (!file.name.toLowerCase().endsWith('.csv')) {
    showToast('Please select a .csv file only.', 'error');
    return;
  }
  if (file.size > 4 * 1024 * 1024) {
    showToast('File exceeds the 4 MB limit. Please upload a smaller CSV.', 'error');
    return;
  }

  setUploadingState(true);
  try {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${API_BASE}/upload`, { method: 'POST', body: formData });
    const data = await res.json();
    if (!res.ok || data.error) {
      showToast(data.error || 'Could not process CSV file.', 'error');
      return;
    }
    activateDatasetSession(data);
    showToast(`Loaded ${data.filename} (${data.profile.num_rows.toLocaleString()} rows)`, 'success');
  } catch (err) {
    showToast(`Upload failed: ${err.message}`, 'error');
  } finally {
    setUploadingState(false);
  }
}

async function loadSample(sampleName) {
  setUploadingState(true);
  try {
    const res = await fetch(`${API_BASE}/upload`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sample: sampleName }),
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      showToast(data.error || `Could not load ${sampleName}`, 'error');
      return;
    }
    activateDatasetSession(data);
    showToast(`Loaded sample: ${data.filename}`, 'success');
  } catch (err) {
    showToast(`Error loading sample: ${err.message}`, 'error');
  } finally {
    setUploadingState(false);
  }
}

function setUploadingState(loading) {
  els.uploadLoading.classList.toggle('hidden', !loading);
}

function activateDatasetSession(data) {
  destroyCharts();

  state.sessionId = data.session_id;
  state.filename = data.filename;
  state.csvText = data.csv_text || '';
  state.profile = data.profile;
  state.validation = data.validation || null;
  state.context = null;
  state.chatHistory = [];
  state.summaryText = '';
  state.isComputing = false;
  state.explorer = {
    search: '',
    filterCol: '',
    filterVal: '',
    sortCol: null,
    sortDir: 'asc',
    page: 1,
    pageSize: 50,
    totalPages: 1,
  };
  state.schemaFilter = { search: '', type: 'all' };
  if (els.schemaSearch) els.schemaSearch.value = '';
  document.querySelectorAll('.type-filter-btn').forEach((b) => {
    b.classList.toggle('active', b.dataset.type === 'all');
  });

  els.headerFilename.textContent = data.filename;
  els.headerDims.textContent = `${data.profile.num_rows.toLocaleString()} × ${data.profile.num_cols}`;

  els.uploadSection.classList.add('hidden');
  els.workspaceSection.classList.remove('hidden');
  els.workspaceTabs.classList.remove('hidden');
  els.activeFilePill.classList.remove('hidden');
  els.btnSummary.classList.remove('hidden');
  els.btnExport.classList.remove('hidden');
  els.btnNew.classList.remove('hidden');
  els.btnSidebarToggle.classList.remove('hidden');

  updateSendButtonState();
  renderSidebarProfile(data.profile);
  renderSchemaCards(data.profile);
  populateExplorerFilters(data.profile);

  els.chatMessages.innerHTML = '';
  appendWelcomeCard(data.profile, data.filename, data.validation);
  switchTab('chat');
  els.chatInput.focus();
}

function destroyCharts() {
  state.chartInstances.forEach((c) => {
    try { c.destroy(); } catch { /* ignore */ }
  });
  state.chartInstances = [];
}

function appendWelcomeCard(profile, filename, validation) {
  const row = document.createElement('div');
  row.className = 'msg-row assistant';

  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar';
  avatar.setAttribute('aria-hidden', 'true');
  avatar.textContent = 'Py';

  const content = document.createElement('div');
  content.className = 'msg-content';

  const card = document.createElement('div');
  card.className = 'welcome-card';

  const comp = profile.completeness_pct ?? 100;
  const groups = [];
  if (profile.numeric_cols?.length) {
    groups.push(`<div><strong>Numeric:</strong> ${profile.numeric_cols.slice(0, 6).map((c) => `<code>${escapeHTML(c)}</code>`).join(' ')}</div>`);
  }
  if (profile.categorical_cols?.length) {
    groups.push(`<div><strong>Categorical:</strong> ${profile.categorical_cols.slice(0, 6).map((c) => `<code>${escapeHTML(c)}</code>`).join(' ')}</div>`);
  }
  if (profile.datetime_cols?.length) {
    groups.push(`<div><strong>Date:</strong> ${profile.datetime_cols.map((c) => `<code>${escapeHTML(c)}</code>`).join(' ')}</div>`);
  }

  let warnHTML = '';
  if (validation?.warnings?.length) {
    warnHTML = `<div class="welcome-warnings">${validation.warnings.map((w) => `<div class="welcome-warning-item">${escapeHTML(w)}</div>`).join('')}</div>`;
  }

  card.innerHTML = `
    <div class="welcome-top">
      <h3>${escapeHTML(filename)} ready to explore</h3>
      <span class="welcome-meta">${profile.num_rows.toLocaleString()} rows × ${profile.num_cols} cols · ${comp}% complete</span>
    </div>
    <div class="welcome-groups">${groups.join('')}</div>
    ${warnHTML}
  `;

  const prompts = (profile.suggested_questions || []).slice(0, 4);
  if (prompts.length) {
    const promptRow = document.createElement('div');
    promptRow.className = 'quick-prompts-row';
    prompts.forEach((q) => {
      const chip = document.createElement('button');
      chip.type = 'button';
      chip.className = 'quick-prompt-chip';
      chip.textContent = q;
      chip.addEventListener('click', () => {
        els.chatInput.value = q;
        updateSendButtonState();
        submitQuestion();
      });
      promptRow.appendChild(chip);
    });
    card.appendChild(promptRow);
  }

  content.appendChild(card);
  row.appendChild(avatar);
  row.appendChild(content);
  els.chatMessages.appendChild(row);
  scrollChatToBottom();
}

/* ==========================================================================
   Sidebar Profile
   ========================================================================== */
function renderSidebarProfile(profile) {
  const missingCols = (profile.columns || []).filter((c) => c.missing > 0).length;
  const comp = profile.completeness_pct ?? 100;
  els.sidebarHealthBadge.textContent = `${comp}%`;
  els.sidebarHealthBadge.className = `health-pill ${comp >= 90 ? 'good' : 'warn'}`;

  els.profileStats.innerHTML = `
    <div class="kpi-tile"><span>Rows</span><strong>${profile.num_rows.toLocaleString()}</strong></div>
    <div class="kpi-tile"><span>Columns</span><strong>${profile.num_cols}</strong></div>
    <div class="kpi-tile"><span>Missing Cols</span><strong>${missingCols}</strong></div>
    <div class="kpi-tile"><span>Duplicates</span><strong>${profile.duplicate_count}</strong></div>
  `;

  els.suggestedList.innerHTML = '';
  (profile.suggested_questions || []).forEach((q) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'suggested-btn';
    btn.textContent = q;
    btn.addEventListener('click', () => {
      switchTab('chat');
      closeMobileSidebar();
      els.chatInput.value = q;
      updateSendButtonState();
      submitQuestion();
    });
    els.suggestedList.appendChild(btn);
  });

  els.colCountBadge.textContent = profile.columns.length;
  els.sidebarColumns.innerHTML = '';
  profile.columns.forEach((col) => {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'col-chip';
    chip.title = `${col.name} (${col.dtype_label}) — Click to query`;
    chip.innerHTML = `<span class="type-dot type-${escapeHTML(col.dtype_label)}"></span><span>${escapeHTML(col.name)}</span>`;
    chip.addEventListener('click', () => {
      switchTab('chat');
      closeMobileSidebar();
      const prompt = col.dtype_label === 'integer' || col.dtype_label === 'float'
        ? `What is the average ${col.name}?`
        : `What are the unique values in ${col.name}?`;
      els.chatInput.value = prompt;
      updateSendButtonState();
      submitQuestion();
    });
    els.sidebarColumns.appendChild(chip);
  });

  if (profile.anomalies && profile.anomalies.length) {
    els.anomalyBlock.classList.remove('hidden');
    els.anomalyWarnings.innerHTML = '';
    profile.anomalies.forEach((a) => {
      const div = document.createElement('div');
      div.className = 'anomaly-item';
      div.textContent = a;
      els.anomalyWarnings.appendChild(div);
    });
  } else {
    els.anomalyBlock.classList.add('hidden');
  }
}

/* ==========================================================================
   Chat & Query Execution
   ========================================================================== */
function updateSendButtonState() {
  const len = els.chatInput.value.trim().length;
  els.btnSend.disabled = !state.sessionId || state.isComputing || len === 0;

  const rawLen = els.chatInput.value.length;
  if (rawLen >= 420) {
    els.charCounter.textContent = `${rawLen}/600`;
    els.charCounter.classList.remove('hidden');
    els.charCounter.classList.toggle('warn', rawLen >= 560);
  } else {
    els.charCounter.classList.add('hidden');
  }
}

function setupChat() {
  els.chatForm.addEventListener('submit', (e) => {
    e.preventDefault();
    submitQuestion();
  });

  els.chatInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submitQuestion();
    }
  });

  els.chatInput.addEventListener('input', () => {
    els.chatInput.style.height = 'auto';
    els.chatInput.style.height = `${Math.min(els.chatInput.scrollHeight, 120)}px`;
    updateSendButtonState();
  });

  els.btnClearChat.addEventListener('click', () => {
    if (!state.sessionId) return;
    destroyCharts();
    state.context = null;
    state.chatHistory = [];
    els.chatMessages.innerHTML = '';
    appendWelcomeCard(state.profile, state.filename, state.validation);
    showToast('Conversation cleared.', 'info');
    els.chatInput.focus();
  });

  els.btnSummary.addEventListener('click', fetchExecutiveSummary);
  els.btnNew.addEventListener('click', resetWorkspace);
  els.brandHome.addEventListener('click', () => {
    if (state.sessionId) {
      switchTab('chat');
    }
  });
}

async function submitQuestion() {
  const question = els.chatInput.value.trim();
  if (!question || !state.sessionId || state.isComputing) return;

  els.chatInput.value = '';
  els.chatInput.style.height = 'auto';
  state.isComputing = true;
  updateSendButtonState();

  appendUserMessage(question);
  setTyping(true);

  try {
    const res = await fetch(`${API_BASE}/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: state.sessionId,
        csv_text: state.csvText,
        filename: state.filename,
        question,
        context: state.context,
        provider: state.ai.provider !== 'auto' ? state.ai.provider : undefined,
        api_key: state.ai.apiKey || undefined,
      }),
    });

    const data = await res.json();
    if (!res.ok || data.error) {
      appendAssistantMessage(data.error || 'Could not compute answer.', true);
      return;
    }

    state.context = data.plan;
    state.chatHistory.push({ role: 'user', text: question });
    state.chatHistory.push({ role: 'assistant', text: data.answer });

    renderAssistantResponse(data);
  } catch (err) {
    appendAssistantMessage(`Network error: ${err.message}`, true);
  } finally {
    state.isComputing = false;
    setTyping(false);
    updateSendButtonState();
    els.chatInput.focus();
  }
}

function appendUserMessage(text) {
  const row = document.createElement('div');
  row.className = 'msg-row user';
  row.innerHTML = `
    <div class="msg-avatar" aria-hidden="true">You</div>
    <div class="msg-content">
      <div class="msg-bubble">${escapeHTML(text)}</div>
    </div>
  `;
  els.chatMessages.appendChild(row);
  scrollChatToBottom();
}

function appendAssistantMessage(markdownText, isError = false) {
  const row = document.createElement('div');
  row.className = 'msg-row assistant';
  const prefix = isError ? '**Error:** ' : '';
  row.innerHTML = `
    <div class="msg-avatar" aria-hidden="true">Py</div>
    <div class="msg-content">
      <div class="msg-bubble">${markdownToHTML(prefix + markdownText)}</div>
    </div>
  `;
  els.chatMessages.appendChild(row);
  scrollChatToBottom();
}

function renderAssistantResponse(data) {
  const row = document.createElement('div');
  row.className = 'msg-row assistant';

  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar';
  avatar.setAttribute('aria-hidden', 'true');
  avatar.textContent = 'Py';

  const content = document.createElement('div');
  content.className = 'msg-content';

  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  bubble.innerHTML = markdownToHTML(data.answer || '');
  content.appendChild(bubble);

  if (data.scalar !== null && data.scalar !== undefined && !data.chart_spec) {
    const scalarCard = document.createElement('div');
    scalarCard.className = 'scalar-card';
    const numStr = typeof data.scalar === 'number'
      ? data.scalar.toLocaleString(undefined, { maximumFractionDigits: 4 })
      : String(data.scalar);
    scalarCard.innerHTML = `<span class="scalar-value">${escapeHTML(numStr)}</span>`;
    content.appendChild(scalarCard);
  }

  if (data.chart_spec && (data.chart_spec.labels?.length || data.chart_spec.datasets?.[0]?.data?.length)) {
    content.appendChild(buildInteractiveChart(data.chart_spec, data.chart_b64));
  }

  if (data.table && data.table.columns && data.table.rows && data.table.rows.length) {
    content.appendChild(buildResultTable(data.table));
  }

  const metaRow = document.createElement('div');
  metaRow.className = 'msg-meta-row';

  if (data.planner_mode) {
    const badge = document.createElement('span');
    badge.className = 'mode-badge';
    badge.textContent = data.planner_mode;
    metaRow.appendChild(badge);
  }

  if (data.answer) {
    const copyBtn = document.createElement('button');
    copyBtn.type = 'button';
    copyBtn.className = 'meta-action-btn';
    copyBtn.innerHTML = `${ICONS.copy}<span>Copy</span>`;
    copyBtn.addEventListener('click', () => copyToClipboard(data.answer, copyBtn, 'Copy'));
    metaRow.appendChild(copyBtn);
  }

  let workPanel = null;
  if (data.work_shown) {
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'meta-action-btn';
    toggle.setAttribute('aria-expanded', 'false');
    toggle.innerHTML = `${ICONS.code}<span>Show Python logic</span>`;

    workPanel = document.createElement('pre');
    workPanel.className = 'work-panel';
    workPanel.textContent = data.work_shown;

    toggle.addEventListener('click', () => {
      const open = workPanel.classList.toggle('open');
      toggle.setAttribute('aria-expanded', String(open));
      toggle.innerHTML = `${ICONS.code}<span>${open ? 'Hide Python logic' : 'Show Python logic'}</span>`;
    });

    metaRow.appendChild(toggle);
  }

  content.appendChild(metaRow);
  if (workPanel) content.appendChild(workPanel);

  row.appendChild(avatar);
  row.appendChild(content);
  els.chatMessages.appendChild(row);
  scrollChatToBottom();
}

async function copyToClipboard(text, btn, defaultLabel) {
  try {
    await navigator.clipboard.writeText(text);
    const labelSpan = btn.querySelector('span');
    if (labelSpan) labelSpan.textContent = 'Copied!';
    setTimeout(() => {
      if (labelSpan) labelSpan.textContent = defaultLabel;
    }, 1600);
  } catch {
    showToast('Clipboard permission denied.', 'error');
  }
}

/* ==========================================================================
   Interactive Charts (Chart.js + SVG Fallback)
   ========================================================================== */
function buildInteractiveChart(spec, svgB64) {
  const card = document.createElement('div');
  card.className = 'chart-card';

  const head = document.createElement('div');
  head.className = 'chart-card-head';

  const title = document.createElement('span');
  title.className = 'chart-title';
  title.textContent = spec.title || 'Chart';

  const actions = document.createElement('div');
  actions.className = 'chart-actions';

  const initialType = spec.type === 'pie' ? 'doughnut' : (spec.type || 'bar');
  const canToggleType = initialType === 'bar' || initialType === 'doughnut';
  let currentType = initialType;

  const dlBtn = document.createElement('button');
  dlBtn.type = 'button';
  dlBtn.className = 'btn-ghost btn-sm';
  dlBtn.textContent = 'Download PNG';

  let switchBtn = null;
  if (canToggleType && typeof window.Chart !== 'undefined') {
    switchBtn = document.createElement('button');
    switchBtn.type = 'button';
    switchBtn.className = 'btn-ghost btn-sm';
    switchBtn.textContent = currentType === 'bar' ? 'Doughnut' : 'Bar';
    actions.appendChild(switchBtn);
  }
  actions.appendChild(dlBtn);

  head.appendChild(title);
  head.appendChild(actions);
  card.appendChild(head);

  if (typeof window.Chart !== 'undefined') {
    const wrap = document.createElement('div');
    wrap.className = 'chart-canvas-wrap';
    const canvas = document.createElement('canvas');
    wrap.appendChild(canvas);
    card.appendChild(wrap);

    const palette = ['#38bdf8', '#818cf8', '#34d399', '#fb923c', '#f472b6', '#a78bfa', '#2dd4bf', '#facc15'];
    let instance = null;

    const createChart = (chartType) => {
      if (instance) {
        const idx = state.chartInstances.indexOf(instance);
        if (idx >= 0) state.chartInstances.splice(idx, 1);
        instance.destroy();
      }
      const tc = getChartThemeColors();
      const datasets = (spec.datasets || []).map((ds) => {
        if (chartType === 'line') {
          return {
            ...ds,
            borderColor: '#38bdf8',
            backgroundColor: 'rgba(56, 189, 248, 0.14)',
            borderWidth: 2.5,
            pointRadius: 3,
            pointHoverRadius: 5,
            fill: true,
            tension: 0.28,
          };
        }
        if (chartType === 'scatter') {
          return {
            ...ds,
            backgroundColor: 'rgba(56, 189, 248, 0.72)',
            pointRadius: 4,
            pointHoverRadius: 6,
          };
        }
        return {
          ...ds,
          backgroundColor: (spec.labels || []).map((_, idx) => palette[idx % palette.length]),
          borderRadius: chartType === 'bar' ? 6 : 0,
          borderWidth: chartType === 'doughnut' ? 2 : 0,
          borderColor: tc.borderColor,
        };
      });

      instance = new window.Chart(canvas.getContext('2d'), {
        type: chartType,
        data: { labels: spec.labels || [], datasets },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          animation: { duration: 350 },
          plugins: {
            legend: {
              display: chartType === 'doughnut' || (spec.datasets || []).length > 1,
              labels: { color: tc.textColor, font: { family: 'Inter', size: 11 }, padding: 12 },
            },
            tooltip: {
              backgroundColor: tc.tooltipBg,
              titleColor: tc.tooltipText,
              bodyColor: tc.tooltipText,
              padding: 10,
              cornerRadius: 8,
            },
          },
          scales: chartType === 'doughnut'
            ? {}
            : {
                x: {
                  ticks: { color: tc.textColor, maxRotation: 40, font: { size: 11 } },
                  grid: { color: tc.gridColor },
                  title: spec.x_label ? { display: true, text: spec.x_label, color: tc.textColor } : undefined,
                },
                y: {
                  ticks: { color: tc.textColor, font: { size: 11 } },
                  grid: { color: tc.gridColor },
                  title: spec.y_label ? { display: true, text: spec.y_label, color: tc.textColor } : undefined,
                },
              },
        },
      });
      state.chartInstances.push(instance);
    };

    createChart(currentType);

    if (switchBtn) {
      switchBtn.addEventListener('click', () => {
        currentType = currentType === 'bar' ? 'doughnut' : 'bar';
        switchBtn.textContent = currentType === 'bar' ? 'Doughnut' : 'Bar';
        createChart(currentType);
      });
    }

    dlBtn.addEventListener('click', () => {
      if (!instance) return;
      const a = document.createElement('a');
      a.href = instance.toBase64Image('image/png', 1);
      a.download = `${(spec.title || 'chart').toLowerCase().replace(/[^a-z0-9]+/g, '_')}.png`;
      a.click();
    });
  } else if (svgB64) {
    const img = document.createElement('img');
    img.src = `data:image/svg+xml;base64,${svgB64}`;
    img.alt = spec.title || 'Chart';
    img.style.width = '100%';
    img.style.borderRadius = '8px';
    card.appendChild(img);
    dlBtn.classList.add('hidden');
  }

  return card;
}

/* ==========================================================================
   Sortable Inline Result Table
   ========================================================================== */
function buildResultTable(tableData) {
  const card = document.createElement('div');
  card.className = 'result-table-card';

  const head = document.createElement('div');
  head.className = 'result-table-head';
  const countLabel = tableData.total_rows > tableData.shown_rows
    ? `Showing ${tableData.shown_rows.toLocaleString()} of ${tableData.total_rows.toLocaleString()} rows`
    : `${tableData.rows.length.toLocaleString()} row(s)`;

  const dlBtn = document.createElement('button');
  dlBtn.type = 'button';
  dlBtn.className = 'btn-ghost btn-sm';
  dlBtn.textContent = 'Download CSV';
  dlBtn.addEventListener('click', () => {
    const csvRows = [tableData.columns, ...tableData.rows]
      .map((r) => r.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(','))
      .join('\n');
    triggerDownload(csvRows, 'text/csv', 'query_result.csv');
  });

  head.innerHTML = `<span>${escapeHTML(countLabel)}</span>`;
  head.appendChild(dlBtn);
  card.appendChild(head);

  const scroll = document.createElement('div');
  scroll.className = 'result-table-scroll';
  const table = document.createElement('table');
  table.className = 'data-table';

  let sortColIdx = -1;
  let sortAsc = true;
  const rowsCopy = tableData.rows.map((r) => [...r]);

  const thead = document.createElement('thead');
  const tbody = document.createElement('tbody');

  const renderBody = (rows) => {
    tbody.innerHTML = '';
    rows.forEach((r) => {
      const tr = document.createElement('tr');
      r.forEach((cell) => {
        const td = document.createElement('td');
        if (cell === '' || cell === null || cell === undefined) {
          td.innerHTML = '<span class="null-cell">—</span>';
        } else {
          td.textContent = cell;
          td.title = cell;
        }
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
  };

  const renderHead = () => {
    thead.innerHTML = '';
    const htr = document.createElement('tr');
    tableData.columns.forEach((col, idx) => {
      const th = document.createElement('th');
      th.className = 'sortable-th' + (sortColIdx === idx ? ' active-sort' : '');
      const arrow = sortColIdx === idx ? (sortAsc ? ' ↑' : ' ↓') : '';
      th.textContent = col + arrow;
      th.title = `Sort by ${col}`;
      th.addEventListener('click', () => {
        if (sortColIdx === idx) {
          sortAsc = !sortAsc;
        } else {
          sortColIdx = idx;
          sortAsc = true;
        }
        rowsCopy.sort((a, b) => {
          const av = String(a[idx] ?? '').replace(/,/g, '');
          const bv = String(b[idx] ?? '').replace(/,/g, '');
          const an = Number(av);
          const bn = Number(bv);
          if (av !== '' && bv !== '' && !Number.isNaN(an) && !Number.isNaN(bn)) {
            return sortAsc ? an - bn : bn - an;
          }
          return sortAsc ? av.localeCompare(bv) : bv.localeCompare(av);
        });
        renderHead();
        renderBody(rowsCopy);
      });
      htr.appendChild(th);
    });
    thead.appendChild(htr);
  };

  renderHead();
  renderBody(rowsCopy);

  table.appendChild(thead);
  table.appendChild(tbody);
  scroll.appendChild(table);
  card.appendChild(scroll);
  return card;
}

async function fetchExecutiveSummary() {
  if (!state.sessionId || state.isComputing) return;
  switchTab('chat');
  state.isComputing = true;
  updateSendButtonState();
  appendUserMessage('Generate executive summary');
  setTyping(true);

  try {
    const res = await fetch(`${API_BASE}/summary`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: state.sessionId,
        csv_text: state.csvText,
        filename: state.filename,
      }),
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      appendAssistantMessage(data.error || 'Summary generation failed.', true);
      return;
    }

    state.summaryText = data.text || '';
    state.chatHistory.push({ role: 'user', text: 'Generate executive summary' });
    state.chatHistory.push({ role: 'assistant', text: state.summaryText });

    const row = document.createElement('div');
    row.className = 'msg-row assistant';
    const avatar = document.createElement('div');
    avatar.className = 'msg-avatar';
    avatar.setAttribute('aria-hidden', 'true');
    avatar.textContent = 'Py';

    const content = document.createElement('div');
    content.className = 'msg-content';

    const grid = document.createElement('div');
    grid.className = 'summary-grid';
    (data.sections || []).forEach((sec) => {
      const card = document.createElement('div');
      card.className = 'summary-section-card';
      card.innerHTML = `<h3>${escapeHTML(sec.title)}</h3><div>${markdownToHTML(sec.content)}</div>`;
      grid.appendChild(card);
    });

    content.appendChild(grid);
    row.appendChild(avatar);
    row.appendChild(content);
    els.chatMessages.appendChild(row);
    scrollChatToBottom();
  } catch (err) {
    appendAssistantMessage(`Failed to generate summary: ${err.message}`, true);
  } finally {
    state.isComputing = false;
    setTyping(false);
    updateSendButtonState();
  }
}

/* ==========================================================================
   Workspace Tabs + Explorer + Schema
   ========================================================================== */
function setupTabs() {
  const tabBtns = Array.from(document.querySelectorAll('.tab-btn'));
  tabBtns.forEach((btn, index) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
    btn.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        const dir = e.key === 'ArrowRight' ? 1 : -1;
        const nextBtn = tabBtns[(index + dir + tabBtns.length) % tabBtns.length];
        nextBtn.focus();
        switchTab(nextBtn.dataset.tab);
      }
    });
  });
}

function switchTab(tabName) {
  state.activeTab = tabName;
  document.querySelectorAll('.tab-btn').forEach((b) => {
    const isActive = b.dataset.tab === tabName;
    b.classList.toggle('active', isActive);
    b.setAttribute('aria-selected', String(isActive));
  });
  $('tab-chat').classList.toggle('hidden', tabName !== 'chat');
  $('tab-explore').classList.toggle('hidden', tabName !== 'explore');
  $('tab-schema').classList.toggle('hidden', tabName !== 'schema');

  if (tabName === 'explore' && state.sessionId) {
    loadExplorerPage();
  }
}

function populateExplorerFilters(profile) {
  els.explorerFilterCol.innerHTML = '<option value="">All columns</option>';
  profile.columns.forEach((c) => {
    const opt = document.createElement('option');
    opt.value = c.name;
    opt.textContent = c.name;
    els.explorerFilterCol.appendChild(opt);
  });
  els.explorerSearch.value = '';
  els.explorerFilterVal.value = '';
  updateExplorerResetVisibility();
}

function updateExplorerResetVisibility() {
  const hasFilter = Boolean(
    state.explorer.search ||
    state.explorer.filterCol ||
    state.explorer.filterVal ||
    state.explorer.sortCol
  );
  els.btnExplorerReset.classList.toggle('hidden', !hasFilter);
}

function resetExplorerFilters() {
  state.explorer.search = '';
  state.explorer.filterCol = '';
  state.explorer.filterVal = '';
  state.explorer.sortCol = null;
  state.explorer.sortDir = 'asc';
  state.explorer.page = 1;
  els.explorerSearch.value = '';
  els.explorerFilterCol.value = '';
  els.explorerFilterVal.value = '';
  updateExplorerResetVisibility();
  loadExplorerPage();
}

function setupExplorer() {
  let debounceTimer = null;
  const triggerReload = () => {
    updateExplorerResetVisibility();
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      state.explorer.page = 1;
      loadExplorerPage();
    }, 200);
  };

  els.explorerSearch.addEventListener('input', (e) => {
    state.explorer.search = e.target.value;
    triggerReload();
  });
  els.explorerFilterCol.addEventListener('change', (e) => {
    state.explorer.filterCol = e.target.value;
    triggerReload();
  });
  els.explorerFilterVal.addEventListener('input', (e) => {
    state.explorer.filterVal = e.target.value;
    triggerReload();
  });
  els.explorerPageSize.addEventListener('change', (e) => {
    state.explorer.pageSize = Number(e.target.value);
    state.explorer.page = 1;
    loadExplorerPage();
  });
  els.btnExplorerReset.addEventListener('click', resetExplorerFilters);

  els.btnFirstPage.addEventListener('click', () => {
    if (state.explorer.page > 1) {
      state.explorer.page = 1;
      loadExplorerPage();
    }
  });
  els.btnPrevPage.addEventListener('click', () => {
    if (state.explorer.page > 1) {
      state.explorer.page -= 1;
      loadExplorerPage();
    }
  });
  els.btnNextPage.addEventListener('click', () => {
    if (state.explorer.page < state.explorer.totalPages) {
      state.explorer.page += 1;
      loadExplorerPage();
    }
  });
  els.btnLastPage.addEventListener('click', () => {
    if (state.explorer.page < state.explorer.totalPages) {
      state.explorer.page = state.explorer.totalPages;
      loadExplorerPage();
    }
  });
}

async function loadExplorerPage() {
  if (!state.sessionId) return;
  els.explorerLoading.classList.remove('hidden');
  try {
    const res = await fetch(`${API_BASE}/explore`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: state.sessionId,
        csv_text: state.csvText,
        filename: state.filename,
        search: state.explorer.search,
        filter_col: state.explorer.filterCol || null,
        filter_val: state.explorer.filterVal,
        sort_col: state.explorer.sortCol,
        sort_dir: state.explorer.sortDir,
        page: state.explorer.page,
        page_size: state.explorer.pageSize,
      }),
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      showToast(data.error || 'Could not load explorer rows.', 'error');
      return;
    }
    state.explorer.totalPages = data.total_pages || 1;
    renderExplorerTable(data);
  } catch (err) {
    showToast(`Explorer error: ${err.message}`, 'error');
  } finally {
    els.explorerLoading.classList.add('hidden');
  }
}

function renderExplorerTable(data) {
  if (!data.rows.length) {
    const empty = document.createElement('div');
    empty.className = 'empty-table-state';
    empty.innerHTML = '<p>No matching rows found for the current filter or search query.</p>';
    const resetBtn = document.createElement('button');
    resetBtn.type = 'button';
    resetBtn.className = 'btn-ghost btn-sm';
    resetBtn.textContent = 'Reset filters';
    resetBtn.addEventListener('click', resetExplorerFilters);
    empty.appendChild(resetBtn);
    els.explorerTableWrap.innerHTML = '';
    els.explorerTableWrap.appendChild(empty);
  } else {
    const table = document.createElement('table');
    table.className = 'data-table';

    const thead = document.createElement('thead');
    const htr = document.createElement('tr');
    data.columns.forEach((col) => {
      const th = document.createElement('th');
      const isSorted = state.explorer.sortCol === col;
      th.className = 'sortable-th' + (isSorted ? ' active-sort' : '');
      const dtype = (data.dtypes && data.dtypes[col]) || 'text';
      const arrow = isSorted ? (state.explorer.sortDir === 'asc' ? ' ↑' : ' ↓') : '';

      const inner = document.createElement('span');
      inner.className = 'th-inner';
      inner.innerHTML = `<span class="type-dot type-${escapeHTML(dtype)}"></span><span>${escapeHTML(col + arrow)}</span>`;
      th.appendChild(inner);

      th.addEventListener('click', () => {
        if (state.explorer.sortCol === col) {
          state.explorer.sortDir = state.explorer.sortDir === 'asc' ? 'desc' : 'asc';
        } else {
          state.explorer.sortCol = col;
          state.explorer.sortDir = 'asc';
        }
        updateExplorerResetVisibility();
        loadExplorerPage();
      });
      htr.appendChild(th);
    });
    thead.appendChild(htr);

    const tbody = document.createElement('tbody');
    data.rows.forEach((r) => {
      const tr = document.createElement('tr');
      r.forEach((cell) => {
        const td = document.createElement('td');
        if (cell === '' || cell === null || cell === undefined) {
          td.innerHTML = '<span class="null-cell">—</span>';
        } else {
          td.textContent = cell;
          td.title = cell;
        }
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });

    table.appendChild(thead);
    table.appendChild(tbody);
    els.explorerTableWrap.innerHTML = '';
    els.explorerTableWrap.appendChild(table);
  }

  els.explorerInfo.textContent = `${data.total_rows.toLocaleString()} matching row(s)`;
  els.explorerPageLabel.textContent = `Page ${data.page} of ${data.total_pages}`;
  els.btnFirstPage.disabled = data.page <= 1;
  els.btnPrevPage.disabled = data.page <= 1;
  els.btnNextPage.disabled = data.page >= data.total_pages;
  els.btnLastPage.disabled = data.page >= data.total_pages;
}

/* ==========================================================================
   Schema & Profile Tab
   ========================================================================== */
function setupSchemaFilters() {
  if (els.schemaSearch) {
    els.schemaSearch.addEventListener('input', (e) => {
      state.schemaFilter.search = e.target.value.trim().toLowerCase();
      if (state.profile) renderSchemaCards(state.profile);
    });
  }
  document.querySelectorAll('.type-filter-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.schemaFilter.type = btn.dataset.type;
      document.querySelectorAll('.type-filter-btn').forEach((b) => {
        b.classList.toggle('active', b === btn);
      });
      if (state.profile) renderSchemaCards(state.profile);
    });
  });
}

function renderSchemaCards(profile) {
  els.schemaCards.innerHTML = '';
  const search = state.schemaFilter.search;
  const typeFilter = state.schemaFilter.type;

  const filtered = profile.columns.filter((col) => {
    if (search && !col.name.toLowerCase().includes(search)) return false;
    if (typeFilter === 'numeric') return col.dtype_label === 'integer' || col.dtype_label === 'float';
    if (typeFilter === 'categorical') return col.dtype_label === 'text' || col.dtype_label === 'boolean';
    if (typeFilter === 'datetime') return col.dtype_label === 'datetime';
    return true;
  });

  if (!filtered.length) {
    const empty = document.createElement('div');
    empty.className = 'empty-table-state surface-card';
    empty.style.gridColumn = '1 / -1';
    empty.innerHTML = '<p>No columns match the active search or type filter.</p>';
    els.schemaCards.appendChild(empty);
    return;
  }

  filtered.forEach((col) => {
    const card = document.createElement('div');
    card.className = 'schema-card surface-card';
    const completePct = Math.max(0, Math.min(100, 100 - (col.missing_pct || 0)));
    const barClass = completePct < 50 ? 'danger' : completePct < 90 ? 'warn' : '';

    let statsHTML = '';
    if (col.stats && (col.dtype_label === 'integer' || col.dtype_label === 'float')) {
      statsHTML = `
        <div class="schema-stats-list">
          <div><span>Mean</span><span>${col.stats.mean ?? '—'}</span></div>
          <div><span>Median</span><span>${col.stats.median ?? '—'}</span></div>
          <div><span>Min</span><span>${col.stats.min ?? '—'}</span></div>
          <div><span>Max</span><span>${col.stats.max ?? '—'}</span></div>
          <div><span>Std Dev</span><span>${col.stats.std ?? '—'}</span></div>
          <div><span>Outliers</span><span>${col.stats.outlier_count ?? 0}</span></div>
        </div>
      `;
    } else if (col.stats && col.dtype_label === 'datetime') {
      statsHTML = `
        <div class="schema-stats-list">
          <div><span>Earliest</span><span>${escapeHTML(col.stats.min || '—')}</span></div>
          <div><span>Latest</span><span>${escapeHTML(col.stats.max || '—')}</span></div>
          <div><span>Span (days)</span><span>${col.stats.range_days ?? '—'}</span></div>
          <div><span>Unique</span><span>${col.unique}</span></div>
        </div>
      `;
    } else if (col.stats) {
      statsHTML = `
        <div class="schema-stats-list">
          <div><span>Unique</span><span>${col.stats.unique ?? col.unique}</span></div>
          <div><span>Top Value</span><span title="${escapeHTML(col.stats.most_common || '')}">${escapeHTML(col.stats.most_common || '—')}</span></div>
          <div><span>Top Count</span><span>${col.stats.most_common_count ?? 0}</span></div>
          <div><span>Missing</span><span>${col.missing}</span></div>
        </div>
      `;
    }

    card.innerHTML = `
      <div class="schema-card-head">
        <strong>${escapeHTML(col.name)}</strong>
        <span class="dtype-pill">${escapeHTML(col.dtype_label)}</span>
      </div>
      <div class="health-bar-wrap">
        <div class="health-bar-meta">
          <span>Completeness</span>
          <span>${completePct.toFixed(1)}% (${col.missing} missing)</span>
        </div>
        <div class="health-bar-track"><div class="health-bar-fill ${barClass}" style="width:${completePct}%"></div></div>
      </div>
      ${statsHTML}
    `;

    const actions = document.createElement('div');
    actions.className = 'schema-card-actions';

    const askBtn = document.createElement('button');
    askBtn.type = 'button';
    askBtn.className = 'btn-ghost btn-sm';
    askBtn.textContent = col.dtype_label === 'integer' || col.dtype_label === 'float'
      ? `Plot ${col.name} histogram`
      : `Show ${col.name} breakdown`;
    askBtn.addEventListener('click', () => {
      switchTab('chat');
      els.chatInput.value = col.dtype_label === 'integer' || col.dtype_label === 'float'
        ? `Plot histogram of ${col.name}`
        : `Show distribution of ${col.name}`;
      updateSendButtonState();
      submitQuestion();
    });

    const exploreBtn = document.createElement('button');
    exploreBtn.type = 'button';
    exploreBtn.className = 'btn-ghost btn-sm';
    exploreBtn.textContent = 'Sort';
    exploreBtn.title = `Sort Explorer by ${col.name}`;
    exploreBtn.addEventListener('click', () => {
      state.explorer.sortCol = col.name;
      state.explorer.sortDir = 'desc';
      state.explorer.page = 1;
      updateExplorerResetVisibility();
      switchTab('explore');
    });

    actions.appendChild(askBtn);
    actions.appendChild(exploreBtn);
    card.appendChild(actions);

    els.schemaCards.appendChild(card);
  });
}

/* ==========================================================================
   Export & Settings Modals + Focus Trap Accessibility
   ========================================================================== */
function openModal(modalEl, focusTarget) {
  state.lastFocusedEl = document.activeElement;
  modalEl.classList.remove('hidden');
  if (focusTarget) {
    requestAnimationFrame(() => focusTarget.focus());
  }
}

function closeModal(modalEl) {
  if (modalEl.classList.contains('hidden')) return;
  modalEl.classList.add('hidden');
  if (state.lastFocusedEl && typeof state.lastFocusedEl.focus === 'function') {
    state.lastFocusedEl.focus();
  }
  state.lastFocusedEl = null;
}

function setupModals() {
  els.btnExport.addEventListener('click', () => openModal(els.exportModal, els.btnCloseExport));
  els.btnCloseExport.addEventListener('click', () => closeModal(els.exportModal));
  els.exportModal.addEventListener('click', (e) => {
    if (e.target === els.exportModal) closeModal(els.exportModal);
  });

  document.querySelectorAll('.export-opt').forEach((btn) => {
    btn.addEventListener('click', () => runExport(btn.dataset.format));
  });

  els.btnSettings.addEventListener('click', () => {
    els.settingProvider.value = state.ai.provider;
    els.settingApikey.value = state.ai.apiKey;
    els.settingApikey.type = 'password';
    els.btnToggleKey.textContent = 'Show';
    openModal(els.settingsModal, els.settingProvider);
  });
  els.btnCloseSettings.addEventListener('click', () => closeModal(els.settingsModal));
  els.settingsModal.addEventListener('click', (e) => {
    if (e.target === els.settingsModal) closeModal(els.settingsModal);
  });

  els.btnToggleKey.addEventListener('click', () => {
    const isHidden = els.settingApikey.type === 'password';
    els.settingApikey.type = isHidden ? 'text' : 'password';
    els.btnToggleKey.textContent = isHidden ? 'Hide' : 'Show';
  });

  els.settingsForm.addEventListener('submit', (e) => {
    e.preventDefault();
    state.ai.provider = els.settingProvider.value;
    state.ai.apiKey = els.settingApikey.value.trim();
    sessionStorage.setItem('ayd_provider', state.ai.provider);
    sessionStorage.setItem('ayd_apikey', state.ai.apiKey);
    updateEngineStatusDisplay();
    closeModal(els.settingsModal);
    showToast('Query engine settings saved for this session.', 'success');
  });

  els.btnClearSettings.addEventListener('click', () => {
    state.ai.provider = 'auto';
    state.ai.apiKey = '';
    sessionStorage.removeItem('ayd_provider');
    sessionStorage.removeItem('ayd_apikey');
    els.settingProvider.value = 'auto';
    els.settingApikey.value = '';
    updateEngineStatusDisplay();
    showToast('Reset to built-in Python engine.', 'info');
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeModal(els.exportModal);
      closeModal(els.settingsModal);
      closeMobileSidebar();
    }
    if (e.key === 'Tab') {
      const openOverlay = [els.exportModal, els.settingsModal].find((m) => !m.classList.contains('hidden'));
      if (!openOverlay) return;
      const focusables = openOverlay.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
  });
}

async function runExport(format) {
  closeModal(els.exportModal);
  if (!state.sessionId) return;
  try {
    const res = await fetch(`${API_BASE}/export`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: state.sessionId,
        csv_text: state.csvText,
        filename: state.filename,
        format,
        messages: state.chatHistory,
        summary: state.summaryText,
      }),
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      showToast(data.error || 'Export failed.', 'error');
      return;
    }
    triggerDownload(data.content, data.mime, data.filename);
    showToast(`Exported ${data.filename}`, 'success');
  } catch (err) {
    showToast(`Export failed: ${err.message}`, 'error');
  }
}

function triggerDownload(content, mime, filename) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function resetWorkspace() {
  destroyCharts();
  state.sessionId = null;
  state.filename = '';
  state.csvText = '';
  state.profile = null;
  state.validation = null;
  state.context = null;
  state.chatHistory = [];
  state.summaryText = '';
  state.isComputing = false;

  els.workspaceSection.classList.add('hidden');
  els.workspaceTabs.classList.add('hidden');
  els.activeFilePill.classList.add('hidden');
  els.btnSummary.classList.add('hidden');
  els.btnExport.classList.add('hidden');
  els.btnNew.classList.add('hidden');
  els.btnSidebarToggle.classList.add('hidden');
  els.uploadSection.classList.remove('hidden');
  updateSendButtonState();
  closeMobileSidebar();
}

function closeMobileSidebar() {
  els.sidebar.classList.remove('open');
  els.sidebarBackdrop.classList.add('hidden');
  els.btnSidebarToggle.setAttribute('aria-expanded', 'false');
}

function setTyping(show) {
  els.typingIndicator.classList.toggle('hidden', !show);
  if (show) scrollChatToBottom();
}

function scrollChatToBottom() {
  els.chatMessages.scrollTop = els.chatMessages.scrollHeight;
}

/* ==========================================================================
   Bootstrap
   ========================================================================== */
document.addEventListener('DOMContentLoaded', () => {
  const savedTheme = localStorage.getItem('ayd_theme') || 'dark';
  applyTheme(savedTheme);
  updateEngineStatusDisplay();
  probeServerHealth();

  els.btnTheme.addEventListener('click', () => {
    const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    applyTheme(next);
  });

  els.btnSidebarToggle.addEventListener('click', () => {
    const isOpen = els.sidebar.classList.toggle('open');
    els.sidebarBackdrop.classList.toggle('hidden', !isOpen);
    els.btnSidebarToggle.setAttribute('aria-expanded', String(isOpen));
  });
  els.btnSidebarClose.addEventListener('click', closeMobileSidebar);
  els.sidebarBackdrop.addEventListener('click', closeMobileSidebar);
  els.toastClose.addEventListener('click', () => els.toast.classList.add('hidden'));

  setupUpload();
  setupChat();
  setupTabs();
  setupExplorer();
  setupSchemaFilters();
  setupModals();
});
