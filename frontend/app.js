(() => {
  const DEFAULT_API = "http://127.0.0.1:8000/api/v1";
  let apiBase = localStorage.getItem("mc_api") || DEFAULT_API;
  let participantId = localStorage.getItem("mc_pid") || null;
  let sessionId = localStorage.getItem("mc_session") || null;
  const state = { options: [], recommendationId: null, selectedOption: null, lastSummary: null, extracted: null, pendingAction: null };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => [...document.querySelectorAll(sel)];

  const toastEl = $("#toast");
  let toastTimer;
  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toastEl.classList.remove("show"), 2200);
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  async function api(path, options = {}) {
    const res = await fetch(apiBase + path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    let body = null;
    try {
      body = await res.json();
    } catch {
      body = null;
    }
    if (!res.ok || (body && body.error)) {
      const message = body?.error?.message || `请求失败（${res.status}）`;
      throw new Error(typeof message === "string" ? message : JSON.stringify(message));
    }
    return body?.data;
  }

  async function ensureParticipant() {
    if (participantId) return participantId;
    const data = await api("/participants/anonymous", {
      method: "POST",
      body: JSON.stringify({ mode: "manual", is_demo: false }),
    });
    participantId = data.id;
    localStorage.setItem("mc_pid", participantId);
    return participantId;
  }

  async function turn(payload) {
    const pid = await ensureParticipant();
    const data = await api(`/participants/${pid}/agent/turn`, {
      method: "POST",
      body: JSON.stringify({ ...payload, session_id: sessionId }),
    });
    sessionId = data.session_id;
    localStorage.setItem("mc_session", sessionId);
    return data;
  }

  const SOURCE_LABELS = {
    device_measurement: "设备测量",
    phone_estimate: "手机估计",
    user_report: "用户自报",
    simulated_demo: "模拟数据",
    rule_engine: "规则引擎",
    llm_generated: "模型生成",
  };

  const FIELD_LABELS = {
    sleep_hours: "睡眠",
    resting_hr: "静息心率",
    steps: "步数",
    hot_flash_count: "潮热",
    night_awakenings: "夜醒",
    fatigue: "疲劳",
    mood: "心情",
  };
  const FATIGUE_LABELS = { low: "轻微", moderate: "中等", high: "明显" };
  const STATUS_LABELS = { selected: "已选择", completed: "已完成", partial: "做了一部分", not_done: "没做" };

  function setMetric(valueSel, sourceSel, value, source) {
    $(valueSel).textContent = value;
    $(sourceSel).textContent = source;
  }

  async function loadSummary() {
    const pid = await ensureParticipant();
    const summary = await api(`/participants/${pid}/health-summary`);
    state.lastSummary = summary;
    const f = summary.fields || {};
    const src = summary.metric_source || {};
    const label = (key) => SOURCE_LABELS[src[key]?.source_type] || "用户自报";

    setMetric("#m-sleep", "#s-sleep", f.sleep_hours != null ? `${f.sleep_hours}` : "–", f.sleep_hours != null ? `小时 · ${label("sleep_hours")}` : "暂无数据");
    setMetric("#m-hr", "#s-hr", f.resting_hr != null ? `${f.resting_hr}` : "–", f.resting_hr != null ? `次/分 · ${label("resting_hr")}` : "暂无数据");
    setMetric("#m-steps", "#s-steps", f.steps != null ? `${f.steps}` : "–", f.steps != null ? `步 · ${label("steps")}` : "暂无数据");
    setMetric("#m-hot", "#s-hot", f.hot_flash_count != null ? `${f.hot_flash_count}` : "–", f.hot_flash_count != null ? `次 · ${label("hot_flash_count")}` : "暂无数据");

    const missing = (summary.missing_fields || [])
      .filter((key) => FIELD_LABELS[key])
      .map((key) => FIELD_LABELS[key]);
    $("#missing-hint").textContent = missing.length
      ? `还没记录：${missing.join("、")}。说一句就能补上。`
      : "";
    $("#mode-badge").textContent = summary.has_data ? "已记录" : "手动模式";
    return summary;
  }

  function hideCards() {
    ["#confirm-card", "#safety-card", "#advice-card", "#action-card", "#message-card"].forEach((sel) => $(sel).classList.add("hidden"));
  }

  function handleTurnResult(data) {
    hideCards();
    if (data.safety && data.safety.triggered) {
      $("#safety-card").classList.remove("hidden");
      $("#safety-title").textContent = data.safety.title || "请注意安全";
      $("#safety-message").textContent = data.message || "";
      toast("已优先显示安全提示");
      return;
    }
    if (data.needs_confirmation && data.extracted) {
      state.extracted = data.extracted;
      fillConfirm(data.extracted);
      $("#confirm-card").classList.remove("hidden");
      return;
    }
    if (data.options && data.options.length) {
      state.options = data.options;
      state.recommendationId = data.recommendation_id;
      renderAdvice(data);
      $("#advice-card").classList.remove("hidden");
      return;
    }
    if (data.message) {
      $("#message-text").textContent = data.message;
      $("#message-card").classList.remove("hidden");
    }
  }

  function fillConfirm(extracted) {
    const f = extracted.fields || {};
    $("#f-night").value = f.night_awakenings ?? "";
    $("#f-hot").value = f.hot_flash_count ?? "";
    $("#f-sweat").value = f.night_sweats === true ? "yes" : f.night_sweats === false ? "no" : "";
    $("#f-fatigue").value = f.fatigue || "";
    $("#f-mood").value = f.mood || "";
    $("#f-energy").value = f.energy || "";
  }

  function collectConfirm() {
    const payload = {};
    const night = $("#f-night").value;
    if (night !== "") payload.night_awakenings = Number(night);
    const hot = $("#f-hot").value;
    if (hot !== "") {
      payload.hot_flash_count = Number(hot);
      payload.hot_flash = true;
    }
    const sweat = $("#f-sweat").value;
    if (sweat === "yes") payload.night_sweats = true;
    if (sweat === "no") payload.night_sweats = false;
    if ($("#f-fatigue").value) payload.fatigue = $("#f-fatigue").value;
    if ($("#f-mood").value) payload.mood = $("#f-mood").value;
    if ($("#f-energy").value) payload.energy = $("#f-energy").value;
    return payload;
  }

  function renderAdvice(data) {
    const summary = data.state_summary || state.lastSummary;
    const observations = (summary && summary.observations) || [];
    const messageEl = $("#advice-message");
    if (messageEl) {
      messageEl.textContent = data.message || "";
      messageEl.classList.toggle("hidden", !data.message);
    }
    $("#observations").innerHTML = observations.map((o) => `<li>${escapeHtml(o)}</li>`).join("");
    const optionsEl = $("#options");
    optionsEl.innerHTML = "";
    (data.options || []).forEach((option) => {
      const card = document.createElement("div");
      card.className = "option-card";
      card.innerHTML = `
        <h3>${escapeHtml(option.title)}</h3>
        <p>${escapeHtml(option.summary || "")}</p>
        <p class="why">${escapeHtml(option.why || "")}</p>
        <p class="source">${option.duration_min} 分钟 · 依据：${escapeHtml(option.evidence_title || "知识库")}${option.evidence_source ? " / " + escapeHtml(option.evidence_source) : ""}</p>
        <button class="ghost" type="button" data-choose="${escapeHtml(option.id)}">选这个</button>
      `;
      optionsEl.appendChild(card);
    });
  }

  async function selectOption(id) {
    try {
      const data = await turn({ selected_action_id: id });
      const option = (data.options && data.options[0]) || state.options.find((o) => o.id === id);
      if (!option) return;
      state.selectedOption = option;
      hideCards();
      $("#action-title").textContent = option.title;
      $("#action-steps").innerHTML = (option.instructions || []).map((step) => `<li>${escapeHtml(step)}</li>`).join("");
      $("#action-why").textContent = option.why || "";
      $("#action-status-row").classList.remove("hidden");
      $("#feedback-row").classList.add("hidden");
      $("#action-card").classList.remove("hidden");
    } catch (e) {
      toast(e.message || "请求失败");
    }
  }

  async function recordStatus(status) {
    try {
      const pid = await ensureParticipant();
      const option = state.selectedOption;
      if (!option) return;
      await api(`/participants/${pid}/actions`, {
        method: "POST",
        body: JSON.stringify({ recommendation_id: state.recommendationId, option_id: option.id, status }),
      });
      $("#action-status-row").classList.add("hidden");
      $("#feedback-row").classList.remove("hidden");
      toast("已记录行动");
      await loadHistory();
    } catch (e) {
      toast(e.message || "请求失败");
    }
  }

  async function sendText(text) {
    const value = (text || "").trim();
    if (!value) {
      toast("先说一句");
      return;
    }
    try {
      const data = await turn({ text: value });
      handleTurnResult(data);
      await loadSummary();
      await loadHistory();
    } catch (e) {
      toast(e.message || "请求失败，请检查后端是否启动");
    }
  }

  async function negotiate(reason) {
    try {
      const data = await turn({ text: reason });
      hideCards();
      if (data.options && data.options.length) {
        state.options = data.options;
        state.recommendationId = data.recommendation_id;
        renderAdvice(data);
        $("#advice-card").classList.remove("hidden");
      } else {
        $("#message-text").textContent = data.message;
        $("#message-card").classList.remove("hidden");
      }
    } catch (e) {
      toast(e.message || "请求失败");
    }
  }

  async function sendFeedback(text) {
    try {
      const data = await turn({ text });
      hideCards();
      $("#message-text").textContent = data.message;
      $("#message-card").classList.remove("hidden");
      await loadHistory();
    } catch (e) {
      toast(e.message || "请求失败");
    }
  }

  function describeSymptom(event) {
    const p = event.payload || {};
    const parts = [];
    if (p.night_awakenings != null) parts.push(`夜醒 ${p.night_awakenings} 次`);
    if (p.hot_flash_count != null) parts.push(`潮热 ${p.hot_flash_count} 次`);
    if (p.night_sweats) parts.push("盗汗");
    if (p.insomnia) parts.push("睡不好");
    if (p.fatigue) parts.push(`疲劳 ${FATIGUE_LABELS[p.fatigue] || p.fatigue}`);
    if (p.mood) parts.push(`心情 ${p.mood}`);
    return parts.join("、") || event.raw_text || "症状记录";
  }

  async function loadHistory() {
    const pid = await ensureParticipant();
    const data = await api(`/participants/${pid}/timeline?days=7`);
    const trendEl = $("#trend");
    trendEl.innerHTML = "";
    (data.trend || []).forEach((day) => {
      const sleep = day.sleep_hours != null ? Math.min(100, (day.sleep_hours / 10) * 100) : 0;
      const row = document.createElement("div");
      row.className = "trend-row";
      row.innerHTML = `
        <span>${day.date.slice(5)}</span>
        <div>
          <div class="bar-track"><div class="bar-fill" style="width:${sleep}%"></div></div>
          <small>睡眠 ${day.sleep_hours ?? "–"}h · 潮热 ${day.hot_flash_count ?? "–"} 次</small>
        </div>`;
      trendEl.appendChild(row);
    });

    const eventsEl = $("#events");
    eventsEl.innerHTML = "";
    const items = [
      ...(data.symptoms || []).map((s) => ({ at: s.recorded_at, text: describeSymptom(s) })),
      ...(data.actions || []).map((a) => ({ at: a.created_at, text: `行动：${a.title}（${STATUS_LABELS[a.status] || a.status}）` })),
    ].sort((a, b) => (b.at || "").localeCompare(a.at || ""));
    if (!items.length) {
      eventsEl.innerHTML = `<p class="sub">还没有记录。</p>`;
      return;
    }
    items.forEach((item) => {
      const div = document.createElement("div");
      div.className = "event";
      div.innerHTML = `<time>${escapeHtml((item.at || "").replace("T", " ").slice(0, 16))}</time><br>${escapeHtml(item.text)}`;
      eventsEl.appendChild(div);
    });
  }

  async function loadWeeklyReport() {
    try {
      const pid = await ensureParticipant();
      const d = await api(`/participants/${pid}/weekly-report?days=7`);
      const lines = (d.highlights || []).map(escapeHtml);
      const el = $("#weekly-report");
      el.innerHTML = `
        <div class="event"><strong>${escapeHtml(d.period.start)} 至 ${escapeHtml(d.period.end)}</strong><br>${lines.join("<br>")}</div>
        ${d.narrative ? `<div class="event">${escapeHtml(d.narrative)}</div>` : ""}
        <p class="sub">${escapeHtml(d.disclaimer || "")}</p>`;
    } catch (e) {
      toast(e.message || "生成失败");
    }
  }

  async function loadDoctorSummary() {
    try {
      const pid = await ensureParticipant();
      const d = await api(`/participants/${pid}/doctor-summary?days=14`);
      const s = d.stats || {};
      const lines = [];
      lines.push(`统计周期：${d.period.start} 至 ${d.period.end}（${s.data_days}/${s.total_days} 天有记录）`);
      if (s.sleep_avg != null) lines.push(`平均睡眠：${s.sleep_avg} 小时`);
      if (s.night_wake_avg != null) lines.push(`平均夜醒：${s.night_wake_avg} 次`);
      lines.push(`潮热合计：${s.hot_flash_total ?? 0} 次`);
      if (s.actions_selected) lines.push(`行动完成：${s.actions_completed}/${s.actions_selected}`);
      if (d.narrative) lines.push("摘要：" + d.narrative);
      const qs = (d.questions || []).map((q, i) => `${i + 1}. ${q}`);
      const el = $("#doctor-summary");
      el.innerHTML = `
        <div class="event"><strong>记录摘要</strong><br>${lines.map(escapeHtml).join("<br>")}</div>
        <div class="event"><strong>可以问医生</strong><br>${qs.map(escapeHtml).join("<br>")}</div>
        <p class="sub">${escapeHtml(d.disclaimer || "")}</p>
        <button id="btn-doctor-copy" class="ghost" type="button">复制文本</button>`;
      const text = lines.join("\n") + "\n\n可以问医生：\n" + qs.join("\n") + "\n\n" + (d.disclaimer || "");
      $("#btn-doctor-copy").addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(text);
          toast("已复制");
        } catch {
          toast("复制失败，请手动选择文本");
        }
      });
    } catch (e) {
      toast(e.message || "生成失败");
    }
  }

  function getSettings() {
    try {
      return JSON.parse(localStorage.getItem("mc_settings") || "{}");
    } catch {
      return {};
    }
  }

  function saveSettings(settings) {
    localStorage.setItem("mc_settings", JSON.stringify(settings));
  }

  function hideFeedbackPrompt() {
    const el = $("#feedback-prompt");
    if (el) el.classList.add("hidden");
  }

  function updatePromptToggle() {
    const el = $("#btn-toggle-prompt");
    if (!el) return;
    el.textContent = `询问上次感受：${getSettings().feedbackPrompt === false ? "关" : "开"}`;
  }

  async function checkPendingFeedback() {
    const settings = getSettings();
    if (settings.feedbackPrompt === false) {
      hideFeedbackPrompt();
      return;
    }
    const today = new Date().toISOString().slice(0, 10);
    if (localStorage.getItem("mc_pf_dismissed") === today) {
      hideFeedbackPrompt();
      return;
    }
    try {
      const pid = await ensureParticipant();
      const data = await api(`/participants/${pid}/pending-feedback`);
      if (data.action) {
        state.pendingAction = data.action;
        $("#feedback-prompt-title").textContent = `「${data.action.title}」`;
        $("#feedback-prompt").classList.remove("hidden");
      } else {
        hideFeedbackPrompt();
      }
    } catch {
      hideFeedbackPrompt();
    }
  }

  async function submitPendingFeedback(feeling) {
    const action = state.pendingAction;
    if (!action) return;
    try {
      const pid = await ensureParticipant();
      await api(`/participants/${pid}/feedback`, {
        method: "POST",
        body: JSON.stringify({ action_id: action.id, feeling }),
      });
      state.pendingAction = null;
      hideFeedbackPrompt();
      toast("谢谢反馈");
    } catch (e) {
      toast(e.message || "提交失败");
    }
  }

  const TITLES = { home: "今天", companion: "陪伴", history: "历史", me: "我的" };
  function showView(name) {
    $$(".view").forEach((view) => view.classList.toggle("hidden", view.id !== `view-${name}`));
    $$(".nav-item").forEach((btn) => btn.classList.toggle("active", btn.dataset.view === name));
    $("#page-title").textContent = TITLES[name] || "今天";
    if (name === "history") loadHistory().catch((e) => toast(e.message || "加载失败"));
  }

  function appendChat(text, type) {
    const div = document.createElement("div");
    div.className = `bubble ${type}`;
    div.textContent = text;
    $("#chat-list").appendChild(div);
    div.scrollIntoView({ behavior: "smooth", block: "end" });
  }

  async function sendChat(text) {
    const value = (text || "").trim();
    if (!value) return;
    appendChat(value, "user");
    try {
      const data = await turn({ text: value });
      appendChat(data.message || "", data.safety && data.safety.triggered ? "crisis" : "ai");
      if (data.needs_confirmation) {
        appendChat("请回到「今天」页确认这条记录，确认后我再给建议。", "ai");
      }
    } catch (e) {
      appendChat(e.message || "请求失败", "ai");
    }
  }

  function startSpeech(input, button) {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      toast("当前浏览器不支持语音识别，请直接输入");
      return;
    }
    try {
      const rec = new SR();
      rec.lang = "zh-CN";
      rec.interimResults = false;
      button.classList.add("listening");
      rec.onresult = (event) => {
        input.value = event.results[0][0].transcript;
        toast("已转成文字，请确认后发送");
      };
      rec.onerror = () => toast("语音识别失败，请直接输入");
      rec.onend = () => button.classList.remove("listening");
      rec.start();
      toast("正在聆听…");
    } catch {
      toast("语音识别不可用，请直接输入");
    }
  }

  async function seedDemo() {
    try {
      const pid = await ensureParticipant();
      const data = await api(`/participants/${pid}/demo-seed`, { method: "POST" });
      toast(`已填充 ${data.seeded} 天演示数据`);
      await loadSummary();
      await loadHistory();
    } catch (e) {
      toast(e.message || "填充失败");
    }
  }

  async function exportData() {
    try {
      const pid = await ensureParticipant();
      const data = await api(`/participants/${pid}/export`);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `zhigeng-export-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      toast("已导出 JSON");
    } catch (e) {
      toast(e.message || "导出失败");
    }
  }

  async function deleteAll() {
    if (!window.confirm("确定删除全部记录吗？此操作不可恢复。")) return;
    try {
      const pid = await ensureParticipant();
      await api(`/participants/${pid}/data`, { method: "DELETE" });
      localStorage.removeItem("mc_pid");
      localStorage.removeItem("mc_session");
      participantId = null;
      sessionId = null;
      toast("已删除全部数据");
      window.setTimeout(() => window.location.reload(), 600);
    } catch (e) {
      toast(e.message || "删除失败");
    }
  }

  function wire() {
    $("#btn-send").addEventListener("click", () => {
      const input = $("#symptom-input");
      sendText(input.value);
      input.value = "";
    });
    $("#symptom-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const input = $("#symptom-input");
        sendText(input.value);
        input.value = "";
      }
    });
    $("#btn-mic").addEventListener("click", () => startSpeech($("#symptom-input"), $("#btn-mic")));
    $$("#quick-chips .chip").forEach((chip) => chip.addEventListener("click", () => sendText(chip.dataset.text)));

    $("#btn-confirm").addEventListener("click", async () => {
      try {
        const data = await turn({ text: "对", confirm_symptoms: collectConfirm() });
        handleTurnResult(data);
        await loadSummary();
        await loadHistory();
      } catch (e) {
        toast(e.message || "请求失败");
      }
    });
    $("#btn-retry").addEventListener("click", () => {
      $("#confirm-card").classList.add("hidden");
      $("#symptom-input").focus();
    });

    $("#options").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-choose]");
      if (btn) selectOption(btn.dataset.choose);
    });
    $("#negotiate-row").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-reason]");
      if (btn) negotiate(btn.dataset.reason);
    });
    $("#action-status-row").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-status]");
      if (btn) recordStatus(btn.dataset.status);
    });
    $("#feedback-row").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-feeling]");
      if (btn) sendFeedback(btn.dataset.feeling);
    });

    $$(".nav-item").forEach((btn) => btn.addEventListener("click", () => showView(btn.dataset.view)));
    $("#mode-badge").addEventListener("click", () => showView("me"));

    $("#chat-send").addEventListener("click", () => {
      const input = $("#chat-input");
      sendChat(input.value);
      input.value = "";
    });
    $("#chat-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const input = $("#chat-input");
        sendChat(input.value);
        input.value = "";
      }
    });
    $$("#chat-chips .chip").forEach((chip) => chip.addEventListener("click", () => sendChat(chip.dataset.text)));

    $("#btn-seed").addEventListener("click", seedDemo);
    $("#btn-doctor").addEventListener("click", loadDoctorSummary);
    $("#btn-weekly").addEventListener("click", loadWeeklyReport);
    $("#btn-toggle-prompt").addEventListener("click", () => {
      const settings = getSettings();
      settings.feedbackPrompt = settings.feedbackPrompt === false;
      saveSettings(settings);
      updatePromptToggle();
      toast(settings.feedbackPrompt ? "已开启询问" : "已关闭询问");
      if (settings.feedbackPrompt) checkPendingFeedback();
    });
    $("#feedback-prompt").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-pf]");
      if (btn) submitPendingFeedback(btn.dataset.pf);
    });
    $("#btn-pf-dismiss").addEventListener("click", () => {
      localStorage.setItem("mc_pf_dismissed", new Date().toISOString().slice(0, 10));
      hideFeedbackPrompt();
    });
    $("#btn-pf-off").addEventListener("click", () => {
      const settings = getSettings();
      settings.feedbackPrompt = false;
      saveSettings(settings);
      hideFeedbackPrompt();
      updatePromptToggle();
      toast("已关闭提醒");
    });
    $("#btn-export").addEventListener("click", exportData);
    $("#btn-delete").addEventListener("click", deleteAll);
    $("#btn-save-api").addEventListener("click", () => {
      apiBase = $("#api-base").value.trim() || DEFAULT_API;
      localStorage.setItem("mc_api", apiBase);
      toast("已保存后端地址");
    });

    $("#btn-agree").addEventListener("click", async () => {
      localStorage.setItem("mc_agreed", "1");
      $("#onboarding").classList.add("hidden");
      try {
        const pid = await ensureParticipant();
        await api(`/participants/${pid}/consents`, { method: "POST", body: JSON.stringify({ scope: "privacy", granted: true }) });
        await loadSummary();
        await loadHistory();
      } catch {
        /* 后端未启动时允许离线浏览 */
      }
    });
    $("#btn-demo").addEventListener("click", async () => {
      localStorage.setItem("mc_agreed", "1");
      $("#onboarding").classList.add("hidden");
      await seedDemo();
    });
  }

  async function init() {
    $("#api-base").value = apiBase;
    wire();
    updatePromptToggle();
    if (localStorage.getItem("mc_agreed") === "1") {
      $("#onboarding").classList.add("hidden");
      try {
        await loadSummary();
        await loadHistory();
        await checkPendingFeedback();
      } catch (e) {
        toast(e.message || "后端未启动，请先在 backend 运行 uvicorn");
      }
    }
  }

  init();
})();
