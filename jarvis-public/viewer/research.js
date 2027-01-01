// Deep Research UI - Small Draggable Card (like Spotify)
class ResearchUI {
  constructor() {
    this.enabled = this.loadEnabled();
    this.container = this.createCard();
    document.body.appendChild(this.container);

    this.collapseBtn = this.container.querySelector('[data-collapse]');
    this.closeBtn = this.container.querySelector('[data-close]');
    this.body = this.container.querySelector('#research-body');
    this.completionNotice = this.container.querySelector('.research-completion-notice');
    this.active = false;
    this.collapsed = false;
    this.currentJobId = null;
    this.pollInterval = null;
    this.reportWindow = null;
    this.shownCompletedJobs = new Set();

    this.loadPosition();

    this.collapseBtn.addEventListener('click', () => this.toggleCollapse());
    this.closeBtn.addEventListener('click', () => this.close());
    const dismissNoticeBtn = this.completionNotice ? this.completionNotice.querySelector('button') : null;
    if (dismissNoticeBtn) {
      dismissNoticeBtn.addEventListener('click', () => {
        if (this.completionNotice) this.completionNotice.style.display = 'none';
      });
    }

    // Make draggable using existing makeDraggable function
    if (window.makeDraggable) {
      window.makeDraggable(this.container, "jarvis.card.research");
    }

    // Initialize as closed
    this.container.classList.remove('open');

    // Listen for settings changes
    window.addEventListener('storage', (e) => {
      if (e.key === 'jarvis.ui' || e.key === 'jarvis.research.enabled') {
        const newEnabled = this.loadEnabled();
        if (newEnabled !== this.enabled) {
          this.enabled = newEnabled;
          if (!newEnabled) this.close();
        }
      }
    });

    // Check for completed jobs periodically
    this.completionCheckInterval = setInterval(() => this.checkCompletedJobs(), 3000);
  }

  loadEnabled() {
    try {
      // Check global UI settings first
      const uiSettings = JSON.parse(localStorage.getItem('jarvis.ui') || '{}');
      if (uiSettings.research === false) return false;
      // Then check research-specific setting
      const val = localStorage.getItem('jarvis.research.enabled');
      return val !== 'false'; // Default to true
    } catch (_) {
      return true;
    }
  }

  saveEnabled(enabled) {
    try {
      localStorage.setItem('jarvis.research.enabled', enabled ? 'true' : 'false');
    } catch (_) {}
  }

  setEnabled(enabled) {
    this.enabled = enabled;
    this.saveEnabled(enabled);
    if (!enabled) {
      this.close();
    }
  }

  createCard() {
    const card = document.createElement('div');
    card.className = 'research-card';
    card.id = 'research-card';

    // Header
    const header = document.createElement('div');
    header.className = 'research-header';
    header.setAttribute('data-drag', '');

    const title = document.createElement('span');
    title.className = 'research-title';
    title.textContent = 'DEEP RESEARCH';

    const tools = document.createElement('div');
    tools.className = 'research-tools';

    const collapseBtn = document.createElement('button');
    collapseBtn.className = 'research-btn';
    collapseBtn.type = 'button';
    collapseBtn.setAttribute('data-collapse', '');
    collapseBtn.title = 'Minimize';
    collapseBtn.setAttribute('aria-label', 'Minimize');
    collapseBtn.textContent = '−';

    const closeBtn = document.createElement('button');
    closeBtn.className = 'research-btn';
    closeBtn.type = 'button';
    closeBtn.setAttribute('data-close', '');
    closeBtn.title = 'Close';
    closeBtn.setAttribute('aria-label', 'Close');
    closeBtn.textContent = '×';

    tools.appendChild(collapseBtn);
    tools.appendChild(closeBtn);
    header.appendChild(title);
    header.appendChild(tools);

    // Completion notice area - shown when research finishes
    const completionNotice = document.createElement('div');
    completionNotice.className = 'research-completion-notice';
    completionNotice.style.cssText = `
      padding: 8px 12px;
      background: rgba(94, 234, 212, 0.15);
      border-top: 1px solid rgba(94, 234, 212, 0.4);
      color: #5eead4;
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.3px;
      display: none;
      align-items: center;
      gap: 6px;
      margin-top: 8px;
    `;
    completionNotice.innerHTML = `
      <span>Research complete</span>
      <button class="research-btn tiny" aria-label="Dismiss" style="background: transparent; border: none; color: #5eead4; font-size: 10px; padding: 0;">✕</button>
    `;

    // Body
    const body = document.createElement('div');
    body.className = 'research-body';
    body.id = 'research-body';

    card.appendChild(header);
    card.appendChild(completionNotice);
    card.appendChild(body);

    return card;
  }

  toggleCollapse() {
    this.collapsed = !this.collapsed;
    this.container.classList.toggle('collapsed', this.collapsed);
    this.collapseBtn.textContent = this.collapsed ? '+' : '−';
    this.collapseBtn.title = this.collapsed ? 'Expand' : 'Minimize';
  }

  loadPosition() {
    try {
      const saved = JSON.parse(localStorage.getItem('jarvis.card.research') || "null");
      if (saved && typeof saved.x === "number" && typeof saved.y === "number") {
        const card = this.container;
        const maxX = Math.max(8, window.innerWidth - card.offsetWidth - 8);
        const maxY = Math.max(8, window.innerHeight - card.offsetHeight - 8);
        card.style.left = Math.min(Math.max(8, saved.x), maxX) + "px";
        card.style.top = Math.min(Math.max(8, saved.y), maxY) + "px";
      }
    } catch (_) {}
  }

  savePosition() {
    try {
      const card = this.container;
      const rect = card.getBoundingClientRect();
      localStorage.setItem('jarvis.card.research', JSON.stringify({
        x: Math.round(rect.left),
        y: Math.round(rect.top)
      }));
    } catch (_) {}
  }

  open() {
    if (!this.enabled) return;
    this.active = true;
    this.container.classList.add('open');
    this.container.classList.remove('collapsed');
    this.collapsed = false;
    this.collapseBtn.textContent = '−';
    this.collapseBtn.title = 'Minimize';
    this.currentJobId = null;
    this.lastSig = null;
    this.loadJobs();
    this.startPolling();
  }

  close() {
    if (!this.active) return;
    this.savePosition();
    this.active = false;
    this.container.classList.remove('open');
    this.stopPolling();
  }

  startPolling() {
    this.stopPolling();
    this.pollInterval = setInterval(() => this.loadJobs(), 2000);
  }

  stopPolling() {
    if (this.pollInterval) {
      clearInterval(this.pollInterval);
      this.pollInterval = null;
    }
  }

  async loadJobs() {
    try {
      const res = await fetch('/research/jobs');
      if (!res.ok) return;
      const data = await res.json();
      const jobs = Array.isArray(data) ? data : (data && data.jobs) || [];
      const sig = JSON.stringify(jobs);
      if (sig === this.lastSig) return;
      this.body.classList.toggle('research-animate', !this.lastSig);
      this.lastSig = sig;
      this.renderJobs(jobs);
    } catch (e) {
      console.error('Failed to load research jobs:', e);
    }
  }
  renderJobs(jobs) {
    // Filter out cancelled, errored, or stuck jobs (no progress for too long)
    const validJobs = jobs.filter(job => {
      if (job.status === 'cancelled' || job.status === 'error') return false;
      if (job.status === 'running' && job.progress === 0) {
        const created = new Date(job.created_at).getTime();
        const now = Date.now();
        if (now - created > 5 * 60 * 1000) return false;
      }
      return true;
    });

    this.clearNode(this.body);

    if (!validJobs || validJobs.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'research-empty';

      const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      icon.setAttribute('class', 'research-empty-icon');
      icon.setAttribute('viewBox', '0 0 24 24');
      icon.setAttribute('fill', 'none');
      icon.setAttribute('stroke', 'currentColor');
      icon.setAttribute('stroke-width', '1.5');
      icon.innerHTML = '<path d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/><path d="M2 12h6m7-7v6m-7 7v6"/>';

      const text = document.createTextNode('No research jobs yet. Say "Jarvis, research about [topic]" to start one.');

      empty.appendChild(icon);
      empty.appendChild(text);
      this.body.appendChild(empty);
      return;
    }

    // Sort: running first, then by created_at desc
    validJobs.sort((a, b) => {
      if (a.status === 'running' && b.status !== 'running') return -1;
      if (b.status === 'running' && a.status !== 'running') return 1;
      return new Date(b.created_at) - new Date(a.created_at);
    });

    validJobs.forEach(job => {
      try {
        const jobEl = this.createJobElement(job);
        this.body.appendChild(jobEl);
      } catch (e) {
        console.error('Failed to render research job:', e);
      }
    });

  }
  createJobElement(job) {
    const statusClass = job.status || 'pending';
    const progress = job.progress || 0;
    const steps = job.steps || [];

    // Define the 5 research stages
    const allStages = ['plan', 'search', 'fetch', 'summarise', 'report'];
    const stageLabels = {
      'plan': 'Plan',
      'search': 'Search',
      'fetch': 'Read',
      'summarise': 'Summarise',
      'report': 'Write'
    };

    const card = document.createElement('div');
    card.className = `research-job ${job.status === 'running' ? 'running' : ''}`;
    card.dataset.jobId = job.id;

    // Header
    const header = document.createElement('div');
    header.className = 'research-job-header';

    const topic = document.createElement('span');
    topic.className = 'research-job-topic';
    topic.title = job.topic;
    topic.textContent = job.topic;

    const idSpan = document.createElement('span');
    idSpan.className = 'research-job-id';
    idSpan.textContent = job.id.slice(0, 8);

    header.appendChild(topic);
    header.appendChild(idSpan);

    // Progress bar
    const progressBar = document.createElement('div');
    progressBar.className = 'research-progress-bar';

    const progressFill = document.createElement('div');
    progressFill.className = 'research-progress-fill';
    progressFill.style.width = `${progress}%`;

    progressBar.appendChild(progressFill);

    // Status
    const status = document.createElement('div');
    status.className = 'research-job-status';

    const badge = document.createElement('span');
    badge.className = `research-status-badge ${statusClass}`;

    const dot = document.createElement('span');
    dot.className = 'research-status-dot';

    const statusText = document.createTextNode(statusClass);

    badge.appendChild(dot);
    badge.appendChild(statusText);

    const progressText = document.createElement('span');
    progressText.textContent = `${progress}% complete`;

    status.appendChild(badge);
    status.appendChild(progressText);

    // Steps
    const stepsContainer = document.createElement('div');
    stepsContainer.className = 'research-job-steps';

    allStages.forEach(stage => {
      const stepData = steps.find(s => s.stage === stage);
      const raw = stepData ? stepData.status : '';
      const finished = job.status === 'completed' || ['done', 'completed', 'complete'].includes(raw) || Boolean(stepData && stepData.ended_at);
      const status = finished ? 'done' : ['running', 'in_progress', 'active'].includes(raw) ? 'running' : 'waiting';
      const detail = stepData ? stepData.detail : '';
      const iconHtml = status === 'done'
        ? '<polyline points="20 6 9 17 4 12"/>'
        : status === 'running'
          ? '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>'
          : '<circle cx="12" cy="12" r="10"/>';
      const statusClassStep = status === 'done' ? 'done' : status === 'running' ? 'current' : 'waiting';

      const stepEl = document.createElement('div');
      stepEl.className = `research-step ${statusClassStep}`;

      const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      icon.setAttribute('class', 'research-step-icon');
      icon.setAttribute('viewBox', '0 0 24 24');
      icon.setAttribute('fill', 'none');
      icon.setAttribute('stroke', 'currentColor');
      icon.setAttribute('stroke-width', '2');
      icon.innerHTML = iconHtml;

      const content = document.createElement('div');
      content.className = 'research-step-content';

      const name = document.createElement('div');
      name.className = 'research-step-name';
      name.textContent = stageLabels[stage];

      content.appendChild(name);

      if (detail) {
        const detailEl = document.createElement('div');
        detailEl.className = 'research-step-detail';
        detailEl.textContent = detail;
        content.appendChild(detailEl);
      }

      stepEl.appendChild(icon);
      stepEl.appendChild(content);
      stepsContainer.appendChild(stepEl);
    });

    card.appendChild(header);
    card.appendChild(progressBar);
    card.appendChild(status);
    card.appendChild(stepsContainer);

    const more = document.createElement('button');
    more.type = 'button';
    more.className = 'research-more';
    more.textContent = 'More info';
    more.addEventListener('click', async () => {
      try {
        const res = await fetch(`/research/job/${job.id}`);
        if (res.ok) this.openReportWindow(await res.json());
      } catch (e) {
        console.error('Failed to open report:', e);
      }
    });
    card.appendChild(more);
    const del = document.createElement('button');
    del.type = 'button';
    del.className = 'research-more research-delete';
    const active = job.status === 'running' || job.status === 'pending';
    del.textContent = active ? 'Stop' : 'Delete';
    del.addEventListener('click', async () => {
      if (!confirm((active ? 'Stop' : 'Delete') + ' research on "' + job.topic + '"?')) return;
      await fetch('/research/job/delete', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({job_id: job.id})});
      this.lastSig = null;
      this.loadJobs();
    });
    card.appendChild(del);
    return card;
  }
  async showJob(jobId) {
    this.currentJobId = jobId;
    try {
      const res = await fetch(`/research/job/${jobId}`);
      if (!res.ok) return;
      const job = await res.json();
      this.renderJobDetail(job);
    } catch (e) {
      console.error('Failed to load job:', e);
    }
  }

  renderJobDetail(job) {
    const statusClass = job.status || 'pending';
    const progress = job.progress || 0;
    const steps = job.steps || [];
    const notes = job.notes || '';
    const summary = job.summary || '';

    // Define the 5 research stages
    const allStages = ['plan', 'search', 'fetch', 'summarise', 'report'];
    const stageLabels = {
      'plan': 'Plan',
      'search': 'Search',
      'fetch': 'Read',
      'summarise': 'Summarise',
      'report': 'Write'
    };

    this.clearNode(this.body);

    const card = document.createElement('div');
    card.className = `research-job ${job.status === 'running' ? 'running' : ''}`;
    card.dataset.jobId = job.id;

    // Header
    const header = document.createElement('div');
    header.className = 'research-job-header';

    const topic = document.createElement('span');
    topic.className = 'research-job-topic';
    topic.title = job.topic;
    topic.textContent = job.topic;

    const idSpan = document.createElement('span');
    idSpan.className = 'research-job-id';
    idSpan.textContent = job.id.slice(0, 8);

    header.appendChild(topic);
    header.appendChild(idSpan);

    // Progress bar
    const progressBar = document.createElement('div');
    progressBar.className = 'research-progress-bar';

    const progressFill = document.createElement('div');
    progressFill.className = 'research-progress-fill';
    progressFill.style.width = `${progress}%`;

    progressBar.appendChild(progressFill);

    // Status with back button
    const status = document.createElement('div');
    status.className = 'research-job-status';

    const badge = document.createElement('span');
    badge.className = `research-status-badge ${statusClass}`;

    const dot = document.createElement('span');
    dot.className = 'research-status-dot';

    const statusText = document.createTextNode(`${statusClass}  ${progress}% complete`);

    badge.appendChild(dot);
    badge.appendChild(statusText);

    const backBtn = document.createElement('button');
    backBtn.className = 'research-btn';
    backBtn.type = 'button';
    backBtn.textContent = '← Back to list';
    backBtn.addEventListener('click', () => this.showAllJobs());

    status.appendChild(badge);
    status.appendChild(backBtn);

    // Steps with timestamps
    const stepsContainer = document.createElement('div');
    stepsContainer.className = 'research-job-steps';

    allStages.forEach(stage => {
      const stepData = steps.find(s => s.stage === stage);
      const status = stepData ? stepData.status : 'waiting';
      const detail = stepData ? stepData.detail : '';
      const startedAt = stepData ? stepData.started_at : null;
      const completedAt = stepData ? stepData.ended_at : null;
      const iconHtml = status === 'done'
        ? '<polyline points="20 6 9 17 4 12"/>'
        : status === 'running'
          ? '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>'
          : '<circle cx="12" cy="12" r="10"/>';
      const statusClassStep = status === 'done' ? 'done' : status === 'running' ? 'current' : 'waiting';

      const stepEl = document.createElement('div');
      stepEl.className = `research-step ${statusClassStep}`;

      const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      icon.setAttribute('class', 'research-step-icon');
      icon.setAttribute('viewBox', '0 0 24 24');
      icon.setAttribute('fill', 'none');
      icon.setAttribute('stroke', 'currentColor');
      icon.setAttribute('stroke-width', '2');
      icon.innerHTML = iconHtml;

      const content = document.createElement('div');
      content.className = 'research-step-content';

      const name = document.createElement('div');
      name.className = 'research-step-name';
      name.textContent = stageLabels[stage];

      content.appendChild(name);

      if (detail) {
        const detailEl = document.createElement('div');
        detailEl.className = 'research-step-detail';
        detailEl.textContent = detail;
        content.appendChild(detailEl);
      }

      if (startedAt) {
        const startedEl = document.createElement('div');
        startedEl.className = 'research-step-detail';
        startedEl.textContent = `Started: ${new Date(startedAt).toLocaleTimeString()}`;
        content.appendChild(startedEl);
      }

      if (completedAt) {
        const completedEl = document.createElement('div');
        completedEl.className = 'research-step-detail';
        completedEl.textContent = `Completed: ${new Date(completedAt).toLocaleTimeString()}`;
        content.appendChild(completedEl);
      }

      stepEl.appendChild(icon);
      stepEl.appendChild(content);
      stepsContainer.appendChild(stepEl);
    });

    // Notepad
    const notepad = document.createElement('div');
    notepad.className = 'research-notepad';

    const notepadHeader = document.createElement('div');
    notepadHeader.className = 'research-notepad-header';

    const notepadTitle = document.createElement('span');
    notepadTitle.className = 'research-notepad-title';
    notepadTitle.textContent = 'Research Notepad';

    const notepadActions = document.createElement('div');
    notepadActions.className = 'research-notepad-actions';

    const saveBtn = document.createElement('button');
    saveBtn.className = 'research-btn primary';
    saveBtn.type = 'button';
    saveBtn.textContent = 'Save Notes';
    saveBtn.addEventListener('click', () => this.saveNotes(job.id));

    notepadActions.appendChild(saveBtn);

    if (job.status === 'completed') {
      const copyBtn = document.createElement('button');
      copyBtn.className = 'research-btn';
      copyBtn.type = 'button';
      copyBtn.textContent = 'Copy Summary';
      copyBtn.addEventListener('click', () => this.copySummary(job.id));
      notepadActions.appendChild(copyBtn);
    }

    notepadHeader.appendChild(notepadTitle);
    notepadHeader.appendChild(notepadActions);

    const textarea = document.createElement('textarea');
    textarea.className = 'research-textarea';
    textarea.id = `research-notes-${job.id}`;
    textarea.placeholder = 'Add your notes, observations, or questions here...';
    textarea.value = notes;

    notepad.appendChild(notepadHeader);
    notepad.appendChild(textarea);

    if (summary) {
      const summaryDiv = document.createElement('div');
      summaryDiv.className = 'research-summary';

      const summaryLabel = document.createElement('div');
      summaryLabel.className = 'research-summary-label';
      summaryLabel.textContent = 'AI Summary';

      const summaryText = document.createTextNode(summary);

      summaryDiv.appendChild(summaryLabel);
      summaryDiv.appendChild(summaryText);
      notepad.appendChild(summaryDiv);
    }

    card.appendChild(header);
    card.appendChild(progressBar);
    card.appendChild(status);
    card.appendChild(stepsContainer);
    card.appendChild(notepad);

    this.body.appendChild(card);
  }

  async saveNotes(jobId) {
    const textarea = document.getElementById(`research-notes-${jobId}`);
    if (!textarea) return;

    try {
      const res = await fetch('/research/job/notes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ job_id: jobId, notes: textarea.value })
      });
      if (res.ok) {
        this.showToast('Notes saved');
      }
    } catch (e) {
      console.error('Failed to save notes:', e);
    }
  }

  async copySummary(jobId) {
    try {
      const res = await fetch(`/research/job/${jobId}`);
      if (!res.ok) return;
      const job = await res.json();
      if (job.summary) {
        await navigator.clipboard.writeText(job.summary);
        this.showToast('Summary copied to clipboard');
      }
    } catch (e) {
      console.error('Failed to copy summary:', e);
    }
  }

  showAllJobs() {
    this.currentJobId = null;
    this.loadJobs();
  }

  openReportWindow(job) {
    if (this.reportWindow) {
      this.reportWindow.remove();
    }

    const report = job.summary || job.report || '';
    const topic = job.topic || 'Research';
    const steps = job.steps || [];

    const windowEl = document.createElement('div');
    windowEl.className = 'research-report-window';

    // Header
    const header = document.createElement('div');
    header.className = 'research-report-header';
    header.setAttribute('data-drag', '');

    const titleContainer = document.createElement('div');
    titleContainer.className = 'research-report-title';

    const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    icon.setAttribute('class', 'research-report-icon');
    icon.setAttribute('viewBox', '0 0 24 24');
    icon.setAttribute('fill', 'none');
    icon.setAttribute('stroke', 'currentColor');
    icon.setAttribute('stroke-width', '1.5');
    icon.innerHTML = '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/>';

    const titleText = document.createElement('span');
    titleText.textContent = topic;

    titleContainer.appendChild(icon);
    titleContainer.appendChild(titleText);

    const actions = document.createElement('div');
    actions.className = 'research-report-actions';

    const copyBtn = document.createElement('button');
    copyBtn.className = 'research-report-btn';
    copyBtn.id = 'report-copy';
    copyBtn.title = 'Copy report';
    copyBtn.textContent = 'Copy';

    const closeBtn = document.createElement('button');
    closeBtn.className = 'research-report-btn';
    closeBtn.id = 'report-close';
    closeBtn.title = 'Close';
    closeBtn.textContent = '×';

    actions.appendChild(copyBtn);
    actions.appendChild(closeBtn);

    header.appendChild(titleContainer);
    header.appendChild(actions);

    // Content
    const content = document.createElement('div');
    content.className = 'research-report-content';
    content.id = 'report-content';
    content.innerHTML = this.renderReportContent(report, steps, job);

    windowEl.appendChild(header);
    windowEl.appendChild(content);

    document.body.appendChild(windowEl);
    this.reportWindow = windowEl;

    // Add event listeners
    windowEl.querySelector('#report-close').addEventListener('click', () => this.closeReportWindow());
    windowEl.querySelector('#report-copy').addEventListener('click', () => this.copyReport(job));

    this.enableReportDrag(windowEl, header);
  }
  closeReportWindow() {
    const el = this.reportWindow;
    if (!el) return;
    this.reportWindow = null;
    el.classList.add('closing');
    setTimeout(() => el.remove(), 180);
  }
  enableReportDrag(el, handle) {
    const place = (x, y) => {
      el.style.left = Math.max(8, Math.min(x, window.innerWidth - el.offsetWidth - 8)) + 'px';
      el.style.top = Math.max(8, Math.min(y, window.innerHeight - el.offsetHeight - 8)) + 'px';
    };
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem('jarvis.research.report') || 'null'); } catch (_) {}
    if (saved) place(saved.x, saved.y);
    else place((window.innerWidth - el.offsetWidth) / 2, (window.innerHeight - el.offsetHeight) / 2);
    let drag = null, frame = 0, next = null;
    handle.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 || e.target.closest('button')) return;
      drag = { x: e.clientX - el.offsetLeft, y: e.clientY - el.offsetTop };
      handle.setPointerCapture(e.pointerId);
      el.classList.add('dragging');
    });
    handle.addEventListener('pointermove', (e) => {
      if (!drag) return;
      next = { x: e.clientX - drag.x, y: e.clientY - drag.y };
      if (!frame) frame = requestAnimationFrame(() => { frame = 0; place(next.x, next.y); });
    });
    const stop = () => {
      if (!drag) return;
      drag = null;
      el.classList.remove('dragging');
      try { localStorage.setItem('jarvis.research.report', JSON.stringify({ x: el.offsetLeft, y: el.offsetTop })); } catch (_) {}
    };
    handle.addEventListener('pointerup', stop);
    handle.addEventListener('pointercancel', stop);
  }
  async copyReport(job) {
    const report = job.summary || job.report || '';
    if (report) {
      try {
        await navigator.clipboard.writeText(report);
        this.showToast('Report copied to clipboard');
      } catch (e) {
        console.error('Failed to copy report:', e);
      }
    }
  }

  renderReportContent(report, steps, job) {
    let html = '';

    html += `<div class="report-findings">${this.formatReportContent(report)}</div>`;
    // Sources
    const sources = this.extractSources(steps);
    if (sources.length > 0) {
      html += `<h2 class="report-heading">Sources</h2>`;
      html += `<div class="report-sources">`;
      sources.forEach(src => {
        html += `<div class="report-source">`;
        html += `<a href="${this.escapeHtml(src.url)}" target="_blank" rel="noopener">${this.escapeHtml(src.title)}</a>`;
        if (src.snippet) {
          html += `<div class="source-snippet">${this.escapeHtml(src.snippet)}</div>`;
        }
        html += `</div>`;
      });
      html += `</div>`;
    }

    return html;
  }

  extractSources(steps) {
    const sources = [];
    steps.forEach(step => {
      if (step.data && step.data.sources) {
        step.data.sources.forEach(src => {
          if (src.title && src.url) {
            sources.push(src);
          }
        });
      }
      if (step.data && step.data.content) {
        step.data.content.forEach(item => {
          if (item.source && !sources.find(s => s.title === item.source)) {
            sources.push({ title: item.source, url: '#', snippet: '' });
          }
        });
      }
    });
    return sources;
  }

  formatReportContent(text) {
    if (!text) return '<p class="report-empty">No report content available.</p>';

    // Convert markdown-like formatting to HTML
    let html = this.escapeHtml(text);

    // Headers
    html = html.replace(/^### (.*$)/gm, '<h3>$1</h3>');
    html = html.replace(/^## (.*$)/gm, '<h2 class="report-subheading">$1</h2>');
    html = html.replace(/^# (.*$)/gm, '<h1 class="report-main-heading">$1</h1>');

    // Bold
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');

    // Italic
    html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');

    // Lists
    html = html.replace(/^\- (.*$)/gm, '<li>$1</li>');
    html = html.replace(/(<li>.*<\/li>)/s, '<ul>$1</ul>');

    // Paragraphs
    html = html.replace(/\n\n/g, '</p><p>');
    html = '<p>' + html + '</p>';

    // Clean up empty paragraphs
    html = html.replace(/<p><\/p>/g, '');
    html = html.replace(/<p><h/g, '<h');
    html = html.replace(/<\/h([1-3])><\/p>/g, '</h$1>');

    return html;
  }

  checkCompletedJobs() {
    if (!this.active) return;
    fetch('/research/jobs')
      .then(res => res.ok ? res.json() : null)
      .then(data => {
        if (!data) return;
        const jobs = Array.isArray(data) ? data : data.jobs || [];
        let seen = null;
        try { seen = JSON.parse(localStorage.getItem('jarvis.research.seen')); } catch (_) {}
        const first = !Array.isArray(seen);
        if (first) seen = [];
        const fresh = jobs.filter(j => j.status === 'completed' && !seen.includes(j.id));
        if (!first && !fresh.length) return;
        localStorage.setItem('jarvis.research.seen', JSON.stringify(seen.concat(fresh.map(j => j.id))));
        if (first || !fresh.length) return;
        this.notifyCompletion(fresh[0]);
        setTimeout(() => {
          const notice = this.container.querySelector('.research-completion-notice');
          if (notice) notice.style.display = 'none';
        }, 6000);
      })
      .catch(e => console.error('Completion check failed:', e));
  }
  notifyCompletion(job) {
    fetch('/research/job/notes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_id: job.id, notes: job.notes || '', notified: true })
    }).catch(() => {});
    const notice = this.container.querySelector('.research-completion-notice');
    if (notice) {
      notice.style.display = 'flex';
      const label = notice.querySelector('span');
      if (label) label.textContent = `Research on "${job.topic}" complete`;
    }
  }
  showToast(message) {
    const toast = document.createElement('div');
    toast.style.cssText = `
      position: fixed;
      bottom: 24px;
      left: 50%;
      transform: translateX(-50%);
      background: var(--glass);
      border: 1px solid var(--line);
      color: var(--ink);
      padding: 12px 24px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 500;
      z-index: 10000;
      box-shadow: 0 12px 30px rgba(0,0,0,0.4);
      animation: toast-in 0.3s ease-out;
    `;
    toast.textContent = message;
    document.body.appendChild(toast);

    setTimeout(() => {
      toast.style.animation = 'toast-out 0.3s ease-in forwards';
      setTimeout(() => toast.remove(), 300);
    }, 3000);
  }

  clearNode(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }
}

// Toast animations
const style = document.createElement('style');
style.textContent = `
  @keyframes toast-in {
    from { opacity: 0; transform: translateX(-50%) translateY(20px); }
    to { opacity: 1; transform: translateX(-50%) translateY(0); }
  }
  @keyframes toast-out {
    from { opacity: 1; transform: translateX(-50%) translateY(0); }
    to { opacity: 0; transform: translateX(-50%) translateY(-20px); }
  }
`;
document.head.appendChild(style);

const researchUIInstance = new ResearchUI();
window.researchUI = researchUIInstance;