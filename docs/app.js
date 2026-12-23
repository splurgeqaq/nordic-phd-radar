const STORAGE_KEY = "nordic_phd_radar_user_state_v1";

const FLAGS = {
  SE: "🇸🇪",
  FI: "🇫🇮",
  DK: "🇩🇰",
  NO: "🇳🇴",
  IS: "🇮🇸",
};

const TRACK_LABELS = {
  track1: { icon: "⚡", short: "AI Infra / Edge", full: "方向一：AI Infra / Edge" },
  track2: { icon: "🩺", short: "医疗 / 生医工 / 计算生物", full: "方向二：医疗 / 生医工 / 计算生物" },
  track3: { icon: "🤖", short: "具身智能 / 机器人", full: "方向三：具身智能 / 机器人 / 自主系统" },
  track4: { icon: "🔬", short: "科学计算 / AI4Science", full: "方向四：科学计算 / AI4Science / 数字孪生" },
  track5: { icon: "📡", short: "6G / LLM4SE / HCI", full: "方向五（备选）：6G / LLM4SE / HCI" },
};

const STATUS_LABELS = {
  none: "未标记",
  evaluating: "待评估",
  preparing: "准备材料中",
  contacted: "已套磁/咨询",
  applied: "已投递",
};

const WEEKDAY_ZH = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];

let dataset = { positions: [], sources: [], tracks_meta: [], updated_at: null };
let userState = loadUserState();
let activeCountry = "ALL";
let activeTrack = "MATCHED"; // "MATCHED" | "track1".."track5" | "ALL"
let activeView = "list"; // "list" | "calendar"
let activeJobId = null;

// Calendar state
const nowInit = new Date();
let calYear = nowInit.getFullYear();
let calMonth = nowInit.getMonth(); // 0-indexed
let selectedCalDate = toIsoDate(nowInit);

const els = {
  syncMeta: document.getElementById("sync-meta"),
  sourcePills: document.getElementById("source-pills"),
  statMatched: document.getElementById("stat-matched"),
  statTotal: document.getElementById("stat-total"),
  statUrgent: document.getElementById("stat-urgent"),
  statSaved: document.getElementById("stat-saved"),
  trackTabs: document.getElementById("track-tabs"),
  searchInput: document.getElementById("search-input"),
  uniSelect: document.getElementById("uni-select"),
  statusFilter: document.getElementById("status-filter"),
  sortSelect: document.getElementById("sort-select"),
  countryTabs: document.getElementById("country-tabs"),
  toggleHideExpired: document.getElementById("toggle-hide-expired"),
  toggleNew: document.getElementById("toggle-new"),
  toggleSalaried: document.getElementById("toggle-salaried"),
  toggleSaved: document.getElementById("toggle-saved"),
  resultsCount: document.getElementById("results-count"),
  viewListBtn: document.getElementById("view-list-btn"),
  viewCalBtn: document.getElementById("view-cal-btn"),
  jobList: document.getElementById("job-list"),
  calendarView: document.getElementById("calendar-view"),
  calPrevBtn: document.getElementById("cal-prev-btn"),
  calNextBtn: document.getElementById("cal-next-btn"),
  calTodayBtn: document.getElementById("cal-today-btn"),
  calMonthTitle: document.getElementById("cal-month-title"),
  calGrid: document.getElementById("cal-grid"),
  calSelectedTitle: document.getElementById("cal-selected-title"),
  calSelectedSub: document.getElementById("cal-selected-sub"),
  calDayList: document.getElementById("cal-day-list"),
  exportIcsBtn: document.getElementById("export-ics-btn"),
  backupJsonBtn: document.getElementById("backup-json-btn"),
  importJsonBtn: document.getElementById("import-json-btn"),
  importJsonInput: document.getElementById("import-json-input"),
  exportBtn: document.getElementById("export-btn"),
  drawerBackdrop: document.getElementById("drawer-backdrop"),
  drawer: document.getElementById("detail-drawer"),
  drawerClose: document.getElementById("drawer-close"),
  drawerMetaTop: document.getElementById("drawer-meta-top"),
  drawerTitle: document.getElementById("drawer-title"),
  drawerBody: document.getElementById("drawer-body"),
  drawerStarBtn: document.getElementById("drawer-star-btn"),
  drawerApplyLink: document.getElementById("drawer-apply-link"),
};

function toIsoDate(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function loadUserState() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
  } catch {
    return {};
  }
}

function saveUserState() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(userState));
}

function getJobUserMeta(id) {
  return userState[id] || { starred: false, status: "none", notes: "" };
}

function setJobUserMeta(id, patch) {
  userState[id] = { ...getJobUserMeta(id), ...patch };
  saveUserState();
  updateSavedStat();
}

function daysUntil(dateStr) {
  if (!dateStr) return null;
  const target = new Date(`${dateStr}T23:59:59`);
  if (Number.isNaN(target.getTime())) return null;
  const now = new Date();
  return Math.ceil((target.getTime() - now.getTime()) / (1000 * 60 * 60 * 24));
}

function isExpired(job) {
  const d = daysUntil(job.deadline);
  return d !== null && d < 0;
}

function isNewPosition(job) {
  const fs = job.first_seen || job.posted_date;
  if (!fs) return false;
  const refIso = dataset.updated_at ? dataset.updated_at.slice(0, 10) : toIsoDate(new Date());
  const refDate = new Date(`${refIso}T00:00:00`);
  const seenDate = new Date(`${fs}T00:00:00`);
  if (Number.isNaN(refDate.getTime()) || Number.isNaN(seenDate.getTime())) return false;
  const diffDays = Math.floor((refDate.getTime() - seenDate.getTime()) / (1000 * 60 * 60 * 24));
  return diffDays >= 0 && diffDays <= 3;
}

function shortUniName(uni) {
  if (!uni) return "";
  if (uni.includes("KTH")) return "KTH";
  if (uni.includes("Chalmers")) return "Chalmers";
  if (uni.includes("Uppsala")) return "Uppsala";
  if (uni.includes("Lund")) return "Lund";
  if (uni.includes("Linköping")) return "LiU";
  if (uni.includes("Aalto")) return "Aalto";
  if (uni.includes("Helsinki")) return "Helsinki";
  if (uni.includes("Oulu")) return "Oulu";
  if (uni.includes("DTU")) return "DTU";
  if (uni.includes("Aarhus")) return "AU";
  if (uni.includes("NTNU")) return "NTNU";
  if (uni.includes("Oslo")) return "UiO";
  return uni.split(" ")[0];
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatUpdatedAt(iso) {
  if (!iso) return "尚未同步";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `上次采集：${d.toLocaleString("zh-CN", { hour12: false })}`;
}

function getActiveScore(job) {
  if (activeTrack.startsWith("track") && job.tracks && job.tracks[activeTrack]) {
    return job.tracks[activeTrack].score || 0;
  }
  return job.best_score ?? job.track1_score ?? 0;
}

function getActiveScoreLabel() {
  if (activeTrack.startsWith("track") && TRACK_LABELS[activeTrack]) {
    return `${TRACK_LABELS[activeTrack].short} 匹配度`;
  }
  return "综合赛道匹配度";
}

function renderSources() {
  els.sourcePills.innerHTML = (dataset.sources || [])
    .map((s) => {
      const errCls = s.status === "ok" ? "" : "err";
      const label = s.status === "ok" ? `${s.name} · ${s.total_phd} 岗` : `${s.name} · 异常`;
      return `<span class="source-pill"><span class="source-dot ${errCls}"></span>${escapeHtml(label)}</span>`;
    })
    .join("");
}

function renderTrackTabs() {
  const hideExp = els.toggleHideExpired.checked;
  const positions = (dataset.positions || []).filter((p) => !hideExp || !isExpired(p));
  const matchedAny = positions.filter((p) => (p.matched_tracks || []).length > 0).length;
  const counts = {
    MATCHED: matchedAny,
    ALL: positions.length,
  };
  for (const tid of Object.keys(TRACK_LABELS)) {
    counts[tid] = positions.filter((p) => (p.matched_tracks || []).includes(tid)).length;
  }

  const tabs = [
    { id: "MATCHED", label: "🎯 全部五大方向" },
    { id: "track1", label: "⚡ 方向一：AI Infra / Edge" },
    { id: "track2", label: "🩺 方向二：医疗 / 生医工 / 计算生物" },
    { id: "track3", label: "🤖 方向三：具身智能 / 机器人 / 自主系统" },
    { id: "track4", label: "🔬 方向四：科学计算 / AI4Science / 数字孪生" },
    { id: "track5", label: "📡 方向五（备选）：6G / LLM4SE / HCI" },
    { id: "ALL", label: "🌐 全部理工 PhD" },
  ];

  els.trackTabs.innerHTML = tabs
    .map(
      (t) => `
      <button type="button" class="track-btn ${activeTrack === t.id ? "active" : ""}" data-track="${t.id}">
        <span>${t.label}</span>
        <span class="track-count">${counts[t.id] ?? 0}</span>
      </button>
    `
    )
    .join("");
}

function updateStats() {
  const hideExp = els.toggleHideExpired.checked;
  const positions = (dataset.positions || []).filter((p) => !hideExp || !isExpired(p));
  const matched = positions.filter((p) => (p.matched_tracks || []).length > 0).length;
  const urgent = positions.filter((p) => {
    const d = daysUntil(p.deadline);
    return d !== null && d >= 0 && d <= 14;
  }).length;

  els.statMatched.textContent = String(matched);
  els.statTotal.textContent = String(positions.length);
  els.statUrgent.textContent = String(urgent);
  updateSavedStat();
}

function updateSavedStat() {
  const count = Object.values(userState).filter(
    (m) => m.starred || (m.status && m.status !== "none")
  ).length;
  els.statSaved.textContent = String(count);
}

function populateUniversities() {
  const unis = Array.from(new Set((dataset.positions || []).map((p) => p.university))).sort();
  const totalSources = (dataset.sources || []).length;
  const label = totalSources > unis.length ? `全部有岗院校 (${unis.length}/${totalSources})` : `全部院校 (${unis.length})`;
  els.uniSelect.innerHTML =
    `<option value="ALL">${label}</option>` +
    unis.map((u) => `<option value="${escapeHtml(u)}">${escapeHtml(u)}</option>`).join("");
}

function getFilteredPositions() {
  const q = els.searchInput.value.trim().toLowerCase();
  const selectedUni = els.uniSelect.value;
  const selectedStatus = els.statusFilter.value;
  const hideExpired = els.toggleHideExpired.checked;
  const onlyNew = els.toggleNew.checked;
  const onlySalaried = els.toggleSalaried.checked;
  const onlySaved = els.toggleSaved.checked;
  const sortBy = els.sortSelect.value;

  let list = (dataset.positions || []).filter((p) => {
    if (hideExpired && isExpired(p)) return false;
    if (onlyNew && !isNewPosition(p)) return false;
    if (activeCountry !== "ALL" && p.country_code !== activeCountry) return false;
    if (selectedUni !== "ALL" && p.university !== selectedUni) return false;

    const matchedTracks = p.matched_tracks || [];
    if (activeTrack === "MATCHED" && matchedTracks.length === 0) return false;
    if (activeTrack.startsWith("track") && !matchedTracks.includes(activeTrack)) return false;

    if (onlySalaried && p.contract_type !== "salaried_employment") return false;

    const meta = getJobUserMeta(p.id);
    if (selectedStatus !== "ALL" && meta.status !== selectedStatus) return false;
    if (onlySaved && !meta.starred && meta.status === "none") return false;

    if (q) {
      const zh = p.ai_analysis?.zh_summary || "";
      const hay = `${p.title} ${p.university} ${p.department} ${p.city} ${(p.matched_keywords || []).join(" ")} ${p.summary || ""} ${zh}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  list = [...list].sort((a, b) => {
    if (sortBy === "deadline") {
      const da = a.deadline || "9999-12-31";
      const db = b.deadline || "9999-12-31";
      return da.localeCompare(db) || getActiveScore(b) - getActiveScore(a);
    }
    if (sortBy === "newest") {
      const fa = a.first_seen || "0000-00-00";
      const fb = b.first_seen || "0000-00-00";
      return fb.localeCompare(fa) || getActiveScore(b) - getActiveScore(a);
    }
    if (sortBy === "university") {
      return (a.university || "").localeCompare(b.university || "") || getActiveScore(b) - getActiveScore(a);
    }
    return (
      getActiveScore(b) - getActiveScore(a) ||
      (a.deadline || "9999-12-31").localeCompare(b.deadline || "9999-12-31")
    );
  });

  return list;
}

function renderActiveView() {
  const list = getFilteredPositions();
  els.resultsCount.textContent = `当前显示 ${list.length} 个博士岗位（总库 ${dataset.positions.length} 个）`;

  if (activeView === "calendar") {
    els.jobList.hidden = true;
    els.calendarView.hidden = false;
    renderCalendar(list);
  } else {
    els.calendarView.hidden = true;
    els.jobList.hidden = false;
    renderList(list);
  }
}

function renderList(list) {
  if (!list.length) {
    els.jobList.innerHTML = `
      <div class="empty-state">
        <p style="margin:0 0 6px;font-weight:600;color:var(--text-primary)">暂无符合当前筛选条件的岗位</p>
        <p style="margin:0;font-size:12.5px">可以尝试切换到“全部五大方向”或“全部理工 PhD”，或取消勾选“仅看近 3 天新增 / 隐藏已截止”。</p>
      </div>
    `;
    return;
  }

  const scoreLabel = getActiveScoreLabel();

  els.jobList.innerHTML = list
    .map((p) => {
      const meta = getJobUserMeta(p.id);
      const d = daysUntil(p.deadline);
      let dlSub = "详见官网";
      let urgentCls = "";
      if (d !== null) {
        if (d < 0) {
          dlSub = "已截止";
        } else if (d <= 14) {
          dlSub = `剩 ${d} 天`;
          urgentCls = "urgent";
        } else {
          dlSub = `剩 ${d} 天`;
        }
      }

      const newChip = isNewPosition(p) ? `<span class="chip chip-new">NEW</span>` : "";

      const trackChips = (p.matched_tracks || [])
        .map((tid) => {
          const info = TRACK_LABELS[tid];
          if (!info) return "";
          return `<span class="chip chip-${tid}">${info.icon} ${escapeHtml(info.short)}</span>`;
        })
        .join("");

      const activeKws =
        activeTrack.startsWith("track") && p.tracks && p.tracks[activeTrack]
          ? p.tracks[activeTrack].keywords || []
          : p.matched_keywords || [];

      const kwChips = activeKws
        .slice(0, 4)
        .map((k) => `<span class="chip chip-kw">${escapeHtml(k)}</span>`)
        .join("");

      const statusChip =
        meta.status && meta.status !== "none"
          ? `<span class="chip chip-neutral">${escapeHtml(STATUS_LABELS[meta.status])}</span>`
          : "";

      const ectsChip = p.ects_warning
        ? `<span class="chip chip-warning">⚠️ 120 ECTS 提示</span>`
        : "";

      const contractChip =
        p.contract_type === "salaried_employment"
          ? `<span class="chip chip-salaried">✓ 带薪雇员</span>`
          : `<span class="chip chip-warning">需核实合同性质</span>`;

      const aiBadge =
        p.classified_by === "gemini"
          ? `<span class="chip chip-neutral">✦ Gemini 语义分类</span>`
          : "";

      const displaySummary =
        p.ai_analysis && p.ai_analysis.zh_summary
          ? p.ai_analysis.zh_summary
          : p.summary;

      const score = getActiveScore(p);

      return `
        <article class="job-card" data-job-id="${escapeHtml(p.id)}">
          <div class="job-main">
            <div class="job-meta-row">
              <span>${FLAGS[p.country_code] || ""} ${escapeHtml(p.country)}</span>
              <span>·</span>
              <span class="uni-badge">${escapeHtml(p.university)}</span>
              <span>·</span>
              <span>${escapeHtml(p.department)}</span>
            </div>
            <h3 class="job-title">${escapeHtml(p.title)}</h3>
            <p class="job-summary">${escapeHtml(displaySummary)}</p>
            <div class="badge-row">
              ${newChip}
              ${trackChips}
              ${contractChip}
              ${ectsChip}
              ${aiBadge}
              ${statusChip}
              ${kwChips}
            </div>
          </div>

          <div class="job-right">
            <div class="deadline-block">
              <div class="deadline-date">${escapeHtml(p.deadline || "滚动 / 见官网")}</div>
              <div class="deadline-sub ${urgentCls}">${dlSub}</div>
            </div>

            <div class="score-block">
              <div class="score-label">
                <span>${escapeHtml(scoreLabel)}</span>
                <span class="score-num">${score}</span>
              </div>
              <div class="score-bar-track">
                <div class="score-bar-fill" style="width:${score}%"></div>
              </div>
            </div>

            <div class="card-actions">
              <button
                type="button"
                class="star-btn ${meta.starred ? "starred" : ""}"
                data-star-id="${escapeHtml(p.id)}"
              >
                ${meta.starred ? "★ 已收藏" : "☆ 收藏"}
              </button>
            </div>
          </div>
        </article>
      `;
    })
    .join("");
}

/* ---------------------------------------------------------------------------
 * Calendar View
 * ------------------------------------------------------------------------- */

function renderCalendar(filteredList) {
  els.calMonthTitle.textContent = `${calYear} 年 ${calMonth + 1} 月`;

  // Group filtered jobs by deadline YYYY-MM-DD
  // Also ALWAYS include starred jobs (even if outside current track filter? Respect current filters,
  // but also ensure starred jobs in the filtered list are highlighted prominently).
  const byDate = new Map();
  for (const p of filteredList) {
    if (!p.deadline) continue;
    if (!byDate.has(p.deadline)) byDate.set(p.deadline, []);
    byDate.get(p.deadline).push(p);
  }

  // Sort each date bucket: starred first, then active score desc
  for (const [dateKey, arr] of byDate.entries()) {
    arr.sort((a, b) => {
      const sa = getJobUserMeta(a.id).starred ? 1 : 0;
      const sb = getJobUserMeta(b.id).starred ? 1 : 0;
      return sb - sa || getActiveScore(b) - getActiveScore(a);
    });
    byDate.set(dateKey, arr);
  }

  const todayStr = toIsoDate(new Date());
  const firstDay = new Date(calYear, calMonth, 1);
  const startOffset = (firstDay.getDay() + 6) % 7; // Monday = 0
  const gridStart = new Date(calYear, calMonth, 1 - startOffset);

  const cellsHtml = [];
  for (let i = 0; i < 42; i++) {
    const cellDate = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i);
    const iso = toIsoDate(cellDate);
    const inMonth = cellDate.getMonth() === calMonth;
    const jobs = byDate.get(iso) || [];
    const starredJobs = jobs.filter((j) => getJobUserMeta(j.id).starred);
    const regularCount = jobs.length - starredJobs.length;

    const classes = ["cal-cell"];
    if (!inMonth) classes.push("outside");
    if (iso === todayStr) classes.push("today");
    if (iso === selectedCalDate) classes.push("selected");

    const dLeft = daysUntil(iso);
    const isUrgentDay = dLeft !== null && dLeft >= 0 && dLeft <= 7;

    const countBadge =
      regularCount > 0
        ? `<span class="cal-count-badge ${isUrgentDay ? "has-urgent" : ""}" title="${regularCount} 个普通岗位截止">${regularCount} 岗</span>`
        : "";

    const starredHtml = starredJobs
      .slice(0, 2)
      .map((j) => {
        const label = `★ ${shortUniName(j.university)} · ${j.title}`;
        return `<div class="cal-starred-pill" title="${escapeHtml(label)}">${escapeHtml(label)}</div>`;
      })
      .join("");

    const moreTag =
      starredJobs.length > 2
        ? `<div class="cal-more-tag">+${starredJobs.length - 2} 收藏</div>`
        : "";

    cellsHtml.push(`
      <button type="button" class="${classes.join(" ")}" data-cal-date="${iso}">
        <div class="cal-cell-top">
          <span class="cal-day-num">${cellDate.getDate()}</span>
          ${countBadge}
        </div>
        <div class="cal-starred-list">
          ${starredHtml}
          ${moreTag}
        </div>
      </button>
    `);
  }

  els.calGrid.innerHTML = cellsHtml.join("");
  renderCalendarSidebar(selectedCalDate, byDate);
}

function renderCalendarSidebar(dateStr, byDate) {
  const jobs = byDate.get(dateStr) || [];
  const dObj = new Date(`${dateStr}T12:00:00`);
  const wd = Number.isNaN(dObj.getTime()) ? "" : WEEKDAY_ZH[dObj.getDay()];
  const dLeft = daysUntil(dateStr);
  let leftText = "";
  if (dLeft !== null) {
    leftText = dLeft < 0 ? "（已截止）" : dLeft === 0 ? "（今天截止！）" : `（还有 ${dLeft} 天）`;
  }

  els.calSelectedTitle.textContent = `${dateStr} ${wd}`;
  els.calSelectedSub.textContent = jobs.length
    ? `当天共有 ${jobs.length} 个符合筛选条件的岗位截止 ${leftText}`
    : `当天无符合筛选条件的截止岗位 ${leftText}`;

  if (!jobs.length) {
    els.calDayList.innerHTML = `
      <div class="empty-state" style="padding:24px 14px">
        <p style="margin:0 0 6px;font-weight:600;color:var(--text-primary)">这一天没有截止岗位</p>
        <p style="margin:0;font-size:12px">点击左侧带有数量徽标或 ★ 收藏标签的日期，即可查看当天截止明细。</p>
      </div>
    `;
    return;
  }

  els.calDayList.innerHTML = jobs
    .map((p) => {
      const meta = getJobUserMeta(p.id);
      const summary = p.ai_analysis?.zh_summary || p.summary || "";
      const newTag = isNewPosition(p) ? `<span class="chip chip-new">NEW</span>` : "";
      const starMark = meta.starred ? "★ 已收藏" : `${FLAGS[p.country_code] || ""} ${p.country}`;
      return `
        <article class="cal-day-item ${meta.starred ? "starred-item" : ""}" data-cal-job-id="${escapeHtml(p.id)}">
          <div class="cal-day-item-top">
            <span><strong>${escapeHtml(shortUniName(p.university))}</strong> · ${starMark}</span>
            <span style="font-family:var(--font-mono);color:var(--accent);font-weight:600">${getActiveScore(p)} 分</span>
          </div>
          <h4 class="cal-day-item-title">${escapeHtml(p.title)}</h4>
          <p class="cal-day-item-summary">${escapeHtml(summary)}</p>
          <div class="badge-row" style="margin-top:6px">
            ${newTag}
            ${meta.status && meta.status !== "none" ? `<span class="chip chip-neutral">${escapeHtml(STATUS_LABELS[meta.status])}</span>` : ""}
          </div>
        </article>
      `;
    })
    .join("");
}

/* ---------------------------------------------------------------------------
 * Detail Drawer
 * ------------------------------------------------------------------------- */

function openDrawer(jobId) {
  const job = (dataset.positions || []).find((p) => p.id === jobId);
  if (!job) return;
  activeJobId = jobId;
  const meta = getJobUserMeta(jobId);

  els.drawerMetaTop.textContent = `${FLAGS[job.country_code] || ""} ${job.country} · ${job.university}`;
  els.drawerTitle.textContent = job.title;
  els.drawerApplyLink.href = job.url;
  els.drawerStarBtn.textContent = meta.starred ? "★ 取消收藏" : "☆ 收藏岗位";

  const breakdownHtml = Object.entries(TRACK_LABELS)
    .map(([tid, info]) => {
      const tdata = (job.tracks && job.tracks[tid]) || { score: 0, matched: false };
      return `
        <div class="track-meter">
          <div class="score-label" style="margin-bottom:5px">
            <span>${info.icon} ${escapeHtml(info.short)}</span>
            <span class="score-num">${tdata.score}</span>
          </div>
          <div class="score-bar-track">
            <div class="score-bar-fill" style="width:${tdata.score}%"></div>
          </div>
        </div>
      `;
    })
    .join("");

  const aiBlock = job.ai_analysis
    ? `
      <div class="drawer-section">
        <h3>AI Agent 深度评估</h3>
        <div class="check-list">
          <div class="check-item ok"><strong>中文速览：</strong>${escapeHtml(job.ai_analysis.zh_summary)}</div>
          ${job.ai_analysis.fit_reason ? `<div class="check-item"><strong>匹配切入点：</strong>${escapeHtml(job.ai_analysis.fit_reason)}</div>` : ""}
          ${job.ai_analysis.risk_alert ? `<div class="check-item warn"><strong>风险提示：</strong>${escapeHtml(job.ai_analysis.risk_alert)}</div>` : ""}
        </div>
      </div>
    `
    : "";

  const kwHtml = (job.matched_keywords || []).length
    ? job.matched_keywords.map((k) => `<span class="chip chip-kw">${escapeHtml(k)}</span>`).join(" ")
    : `<span class="chip chip-neutral">暂无目标方向高频词</span>`;

  els.drawerBody.innerHTML = `
    <div class="info-grid">
      <div class="info-cell">
        <div class="info-cell-label">截止日期 (DDL)</div>
        <div class="info-cell-val" style="font-family:var(--font-mono)">${escapeHtml(job.deadline || "滚动 / 见官网")}</div>
      </div>
      <div class="info-cell">
        <div class="info-cell-label">首次发现日期</div>
        <div class="info-cell-val" style="font-family:var(--font-mono)">${escapeHtml(job.first_seen || "—")}${isNewPosition(job) ? " (NEW)" : ""}</div>
      </div>
      <div class="info-cell">
        <div class="info-cell-label">工作地点 / 院系</div>
        <div class="info-cell-val">${escapeHtml(job.city)} · ${escapeHtml(job.department)}</div>
      </div>
      <div class="info-cell">
        <div class="info-cell-label">综合最高匹配度</div>
        <div class="info-cell-val" style="font-family:var(--font-mono)">${job.best_score ?? job.track1_score ?? 0} / 100</div>
      </div>
    </div>

    <div class="drawer-section">
      <h3>五大赛道匹配分布</h3>
      <div class="track-breakdown">${breakdownHtml}</div>
    </div>

    <div class="drawer-section">
      <h3>个人硬门槛自检（基于 4+1 港硕 & 带薪雇员诉求）</h3>
      <ul class="check-list">
        <li class="check-item ${job.contract_type === "salaried_employment" ? "ok" : "warn"}">
          <strong>合同性质：</strong>${escapeHtml(job.contract_note)}
        </li>
        <li class="check-item">
          <strong>薪资待遇：</strong>${escapeHtml(job.salary_info)}
        </li>
        <li class="check-item ${job.ects_warning ? "warn" : ""}">
          <strong>学历 / ECTS 核验：</strong>${escapeHtml(job.ects_note)}
        </li>
        <li class="check-item">
          <strong>英语要求：</strong>${escapeHtml(job.english_requirement)}
        </li>
        <li class="check-item">
          <strong>研究计划 (Proposal)：</strong>${job.proposal_required ? "原文提及 Research Proposal / Plan，建议准备 2 页方案" : "原文未明确强制要求自拟 Proposal（请以官网申请表为准）"}
        </li>
      </ul>
    </div>

    ${aiBlock}

    <div class="drawer-section">
      <h3>命中的技术关键词</h3>
      <div class="badge-row">${kwHtml}</div>
    </div>

    <div class="drawer-section">
      <h3>岗位摘要</h3>
      <p style="margin:0;font-size:13px;color:var(--text-secondary)">${escapeHtml(job.summary)}</p>
    </div>

    <div class="drawer-section">
      <h3>我的申请追踪（自动保存到本地）</h3>
      <select class="status-select" id="drawer-status-select">
        ${Object.entries(STATUS_LABELS)
          .map(([k, v]) => `<option value="${k}" ${meta.status === k ? "selected" : ""}>状态：${v}</option>`)
          .join("")}
      </select>
      <textarea class="notes-area" id="drawer-notes" placeholder="记录导师姓名、套磁进度、需要补充的材料或疑问...">${escapeHtml(meta.notes)}</textarea>
    </div>
  `;

  document.getElementById("drawer-status-select").addEventListener("change", (e) => {
    setJobUserMeta(jobId, { status: e.target.value });
    renderActiveView();
  });

  document.getElementById("drawer-notes").addEventListener("input", (e) => {
    setJobUserMeta(jobId, { notes: e.target.value });
  });

  els.drawerBackdrop.hidden = false;
  els.drawer.classList.add("open");
  els.drawer.setAttribute("aria-hidden", "false");
}

function closeDrawer() {
  activeJobId = null;
  els.drawerBackdrop.hidden = true;
  els.drawer.classList.remove("open");
  els.drawer.setAttribute("aria-hidden", "true");
}

/* ---------------------------------------------------------------------------
 * Exports & Backups (CSV, .ics Calendar, JSON Backup/Restore)
 * ------------------------------------------------------------------------- */

function exportSavedCsv() {
  const saved = (dataset.positions || []).filter((p) => {
    const m = getJobUserMeta(p.id);
    return m.starred || (m.status && m.status !== "none");
  });
  if (!saved.length) {
    alert("你还没有收藏或标记任何岗位。先点几个 ☆ 收藏再导出吧！");
    return;
  }
  const headers = ["Country", "University", "Department", "Title", "MatchedTracks", "BestScore", "Deadline", "Status", "Notes", "URL"];
  const rows = saved.map((p) => {
    const m = getJobUserMeta(p.id);
    const trackNames = (p.matched_tracks || []).map((t) => TRACK_LABELS[t]?.short || t).join(" | ");
    return [
      p.country,
      p.university,
      p.department,
      p.title,
      trackNames,
      p.best_score ?? p.track1_score ?? 0,
      p.deadline || "",
      STATUS_LABELS[m.status] || "",
      m.notes || "",
      p.url,
    ]
      .map((v) => `"${String(v).replace(/"/g, '""')}"`)
      .join(",");
  });
  const csv = "\uFEFF" + [headers.join(","), ...rows].join("\n");
  downloadBlob(new Blob([csv], { type: "text/csv;charset=utf-8;" }), `nordic-phd-saved-${toIsoDate(new Date())}.csv`);
}

function escapeIcsText(str) {
  return String(str || "")
    .replace(/\\/g, "\\\\")
    .replace(/\n/g, "\\n")
    .replace(/,/g, "\\,")
    .replace(/;/g, "\\;");
}

function exportStarredIcs() {
  const starred = (dataset.positions || []).filter((p) => getJobUserMeta(p.id).starred && p.deadline);
  if (!starred.length) {
    alert("暂无带有明确截止日期的已收藏岗位。先收藏几个心仪岗位再导出 .ics 日历吧！");
    return;
  }

  const dtStamp = new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Nordic PhD Radar//DDL Calendar//CN",
    "CALSCALE:GREGORIAN",
    "X-WR-CALNAME:Nordic PhD 收藏截止日历",
  ];

  for (const p of starred) {
    const startCompact = p.deadline.replace(/-/g, "");
    const nextDay = new Date(`${p.deadline}T12:00:00`);
    nextDay.setDate(nextDay.getDate() + 1);
    const endCompact = toIsoDate(nextDay).replace(/-/g, "");
    const meta = getJobUserMeta(p.id);
    const descParts = [
      `学校：${p.university}（${p.country}）`,
      `院系：${p.department}`,
      p.ai_analysis?.zh_summary ? `摘要：${p.ai_analysis.zh_summary}` : "",
      meta.notes ? `个人备注：${meta.notes}` : "",
      `申请链接：${p.url}`,
    ].filter(Boolean);

    lines.push(
      "BEGIN:VEVENT",
      `UID:${p.id}@nordic-phd-radar`,
      `DTSTAMP:${dtStamp}`,
      `DTSTART;VALUE=DATE:${startCompact}`,
      `DTEND;VALUE=DATE:${endCompact}`,
      `SUMMARY:${escapeIcsText(`[PhD DDL] ${shortUniName(p.university)} - ${p.title}`)}`,
      `DESCRIPTION:${escapeIcsText(descParts.join("\n"))}`,
      `URL:${p.url}`,
      "BEGIN:VALARM",
      "ACTION:DISPLAY",
      "DESCRIPTION:PhD 申请还有 7 天截止",
      "TRIGGER:-P7D",
      "END:VALARM",
      "BEGIN:VALARM",
      "ACTION:DISPLAY",
      "DESCRIPTION:PhD 申请还有 2 天截止",
      "TRIGGER:-P2D",
      "END:VALARM",
      "END:VEVENT"
    );
  }

  lines.push("END:VCALENDAR");
  const blob = new Blob([lines.join("\r\n")], { type: "text/calendar;charset=utf-8;" });
  downloadBlob(blob, `nordic-phd-deadlines-${toIsoDate(new Date())}.ics`);
}

function backupUserStateJson() {
  const payload = {
    version: 1,
    exported_at: new Date().toISOString(),
    source: "nordic-phd-radar",
    userState,
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8;" });
  downloadBlob(blob, `nordic-phd-backup-${toIsoDate(new Date())}.json`);
}

function handleImportJson(file) {
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const parsed = JSON.parse(String(reader.result || "{}"));
      const incoming = parsed.userState && typeof parsed.userState === "object" ? parsed.userState : parsed;
      if (!incoming || typeof incoming !== "object" || Array.isArray(incoming)) {
        throw new Error("无效的备份文件格式");
      }
      // Merge incoming entries into current userState
      let mergedCount = 0;
      for (const [id, meta] of Object.entries(incoming)) {
        if (meta && typeof meta === "object") {
          userState[id] = {
            starred: Boolean(meta.starred),
            status: STATUS_LABELS[meta.status] ? meta.status : "none",
            notes: typeof meta.notes === "string" ? meta.notes : "",
          };
          mergedCount++;
        }
      }
      saveUserState();
      updateSavedStat();
      renderActiveView();
      alert(`备份恢复成功！已合并 ${mergedCount} 条收藏与追踪记录。`);
    } catch (err) {
      alert(`导入失败：${err.message}`);
    } finally {
      els.importJsonInput.value = "";
    }
  };
  reader.readAsText(file);
}

function downloadBlob(blob, filename) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}

/* ---------------------------------------------------------------------------
 * Event Wiring
 * ------------------------------------------------------------------------- */

els.searchInput.addEventListener("input", renderActiveView);
els.uniSelect.addEventListener("change", renderActiveView);
els.statusFilter.addEventListener("change", renderActiveView);
els.sortSelect.addEventListener("change", renderActiveView);
els.toggleNew.addEventListener("change", renderActiveView);
els.toggleSalaried.addEventListener("change", renderActiveView);
els.toggleSaved.addEventListener("change", renderActiveView);

els.toggleHideExpired.addEventListener("change", () => {
  renderTrackTabs();
  updateStats();
  renderActiveView();
});

els.exportBtn.addEventListener("click", exportSavedCsv);
els.exportIcsBtn.addEventListener("click", exportStarredIcs);
els.backupJsonBtn.addEventListener("click", backupUserStateJson);
els.importJsonBtn.addEventListener("click", () => els.importJsonInput.click());
els.importJsonInput.addEventListener("change", (e) => handleImportJson(e.target.files?.[0]));

els.viewListBtn.addEventListener("click", () => {
  activeView = "list";
  els.viewListBtn.classList.add("active");
  els.viewCalBtn.classList.remove("active");
  renderActiveView();
});

els.viewCalBtn.addEventListener("click", () => {
  activeView = "calendar";
  els.viewCalBtn.classList.add("active");
  els.viewListBtn.classList.remove("active");
  renderActiveView();
});

els.calPrevBtn.addEventListener("click", () => {
  calMonth -= 1;
  if (calMonth < 0) {
    calMonth = 11;
    calYear -= 1;
  }
  renderActiveView();
});

els.calNextBtn.addEventListener("click", () => {
  calMonth += 1;
  if (calMonth > 11) {
    calMonth = 0;
    calYear += 1;
  }
  renderActiveView();
});

els.calTodayBtn.addEventListener("click", () => {
  const now = new Date();
  calYear = now.getFullYear();
  calMonth = now.getMonth();
  selectedCalDate = toIsoDate(now);
  renderActiveView();
});

els.calGrid.addEventListener("click", (e) => {
  const cell = e.target.closest("[data-cal-date]");
  if (!cell) return;
  selectedCalDate = cell.dataset.calDate;
  const dObj = new Date(`${selectedCalDate}T12:00:00`);
  if (!Number.isNaN(dObj.getTime()) && (dObj.getMonth() !== calMonth || dObj.getFullYear() !== calYear)) {
    calYear = dObj.getFullYear();
    calMonth = dObj.getMonth();
  }
  renderActiveView();
});

els.calDayList.addEventListener("click", (e) => {
  const item = e.target.closest("[data-cal-job-id]");
  if (item) openDrawer(item.dataset.calJobId);
});

els.trackTabs.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-track]");
  if (!btn) return;
  activeTrack = btn.dataset.track;
  els.trackTabs.querySelectorAll(".track-btn").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  renderActiveView();
});

els.countryTabs.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-country]");
  if (!btn) return;
  activeCountry = btn.dataset.country;
  els.countryTabs.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  renderActiveView();
});

els.jobList.addEventListener("click", (e) => {
  const starBtn = e.target.closest("[data-star-id]");
  if (starBtn) {
    e.stopPropagation();
    const id = starBtn.dataset.starId;
    const cur = getJobUserMeta(id);
    setJobUserMeta(id, { starred: !cur.starred });
    renderActiveView();
    return;
  }
  const card = e.target.closest("[data-job-id]");
  if (card) {
    openDrawer(card.dataset.jobId);
  }
});

els.drawerClose.addEventListener("click", closeDrawer);
els.drawerBackdrop.addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && activeJobId) closeDrawer();
});

els.drawerStarBtn.addEventListener("click", () => {
  if (!activeJobId) return;
  const cur = getJobUserMeta(activeJobId);
  setJobUserMeta(activeJobId, { starred: !cur.starred });
  els.drawerStarBtn.textContent = !cur.starred ? "★ 取消收藏" : "☆ 收藏岗位";
  renderActiveView();
});

async function init() {
  try {
    const res = await fetch("./data/positions.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    dataset = await res.json();
    els.syncMeta.textContent = formatUpdatedAt(dataset.updated_at);
    renderSources();
    renderTrackTabs();
    populateUniversities();
    updateStats();
    renderActiveView();
  } catch (err) {
    els.syncMeta.textContent = "数据加载失败";
    els.jobList.innerHTML = `<div class="empty-state">无法加载 <code>data/positions.json</code>（${escapeHtml(err.message)}）。请先运行 <code>python3 scripts/collect.py</code>。</div>`;
  }
}

init();
