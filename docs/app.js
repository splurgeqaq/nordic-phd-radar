const STORAGE_KEY = "nordic_phd_radar_user_state_v1";

const FLAGS = {
  SE: "🇸🇪",
  FI: "🇫🇮",
  DK: "🇩🇰",
  NO: "🇳🇴",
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

let dataset = { positions: [], sources: [], tracks_meta: [], updated_at: null };
let userState = loadUserState();
let activeCountry = "ALL";
let activeTrack = "MATCHED"; // "MATCHED" | "track1" | "track2" | "track3" | "track4" | "track5" | "ALL"
let activeJobId = null;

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
  sortSelect: document.getElementById("sort-select"),
  countryTabs: document.getElementById("country-tabs"),
  toggleSalaried: document.getElementById("toggle-salaried"),
  toggleSaved: document.getElementById("toggle-saved"),
  resultsCount: document.getElementById("results-count"),
  jobList: document.getElementById("job-list"),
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
  const positions = dataset.positions || [];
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
  const positions = dataset.positions || [];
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
  els.uniSelect.innerHTML =
    `<option value="ALL">全部院校 (${unis.length})</option>` +
    unis.map((u) => `<option value="${escapeHtml(u)}">${escapeHtml(u)}</option>`).join("");
}

function getFilteredPositions() {
  const q = els.searchInput.value.trim().toLowerCase();
  const selectedUni = els.uniSelect.value;
  const onlySalaried = els.toggleSalaried.checked;
  const onlySaved = els.toggleSaved.checked;
  const sortBy = els.sortSelect.value;

  let list = (dataset.positions || []).filter((p) => {
    if (activeCountry !== "ALL" && p.country_code !== activeCountry) return false;
    if (selectedUni !== "ALL" && p.university !== selectedUni) return false;

    const matchedTracks = p.matched_tracks || [];
    if (activeTrack === "MATCHED" && matchedTracks.length === 0) return false;
    if (activeTrack.startsWith("track") && !matchedTracks.includes(activeTrack)) return false;

    if (onlySalaried && p.contract_type !== "salaried_employment") return false;
    if (onlySaved) {
      const meta = getJobUserMeta(p.id);
      if (!meta.starred && meta.status === "none") return false;
    }
    if (q) {
      const hay = `${p.title} ${p.university} ${p.department} ${p.city} ${(p.matched_keywords || []).join(" ")} ${p.summary || ""}`.toLowerCase();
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

function renderList() {
  const list = getFilteredPositions();
  els.resultsCount.textContent = `当前显示 ${list.length} 个博士岗位（共采集 ${dataset.positions.length} 个）`;

  if (!list.length) {
    els.jobList.innerHTML = `
      <div class="empty-state">
        <p style="margin:0 0 6px;font-weight:600;color:var(--text-primary)">暂无符合当前筛选条件的岗位</p>
        <p style="margin:0;font-size:12.5px">可以尝试切换到“全部四大方向”或“全部理工 PhD”，或放宽国家/院校筛选条件。</p>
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
          <div class="check-item"><strong>匹配切入点：</strong>${escapeHtml(job.ai_analysis.fit_reason)}</div>
          <div class="check-item warn"><strong>风险提示：</strong>${escapeHtml(job.ai_analysis.risk_alert)}</div>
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
        <div class="info-cell-label">工作地点 / 院系</div>
        <div class="info-cell-val">${escapeHtml(job.city)} · ${escapeHtml(job.department)}</div>
      </div>
      <div class="info-cell">
        <div class="info-cell-label">合同年限</div>
        <div class="info-cell-val">${escapeHtml(job.duration)}</div>
      </div>
      <div class="info-cell">
        <div class="info-cell-label">综合最高匹配度</div>
        <div class="info-cell-val" style="font-family:var(--font-mono)">${job.best_score ?? job.track1_score ?? 0} / 100</div>
      </div>
    </div>

    <div class="drawer-section">
      <h3>四大赛道匹配分布</h3>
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
    renderList();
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
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `nordic-phd-saved-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
}

// Event wiring
els.searchInput.addEventListener("input", renderList);
els.uniSelect.addEventListener("change", renderList);
els.sortSelect.addEventListener("change", renderList);
els.toggleSalaried.addEventListener("change", renderList);
els.toggleSaved.addEventListener("change", renderList);
els.exportBtn.addEventListener("click", exportSavedCsv);

els.trackTabs.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-track]");
  if (!btn) return;
  activeTrack = btn.dataset.track;
  els.trackTabs.querySelectorAll(".track-btn").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  renderList();
});

els.countryTabs.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-country]");
  if (!btn) return;
  activeCountry = btn.dataset.country;
  els.countryTabs.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  renderList();
});

els.jobList.addEventListener("click", (e) => {
  const starBtn = e.target.closest("[data-star-id]");
  if (starBtn) {
    e.stopPropagation();
    const id = starBtn.dataset.starId;
    const cur = getJobUserMeta(id);
    setJobUserMeta(id, { starred: !cur.starred });
    renderList();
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
  renderList();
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
    renderList();
  } catch (err) {
    els.syncMeta.textContent = "数据加载失败";
    els.jobList.innerHTML = `<div class="empty-state">无法加载 <code>data/positions.json</code>（${escapeHtml(err.message)}）。请先运行 <code>python3 scripts/collect.py</code>。</div>`;
  }
}

init();
