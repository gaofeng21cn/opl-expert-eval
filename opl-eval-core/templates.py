"""Zero-build responsive HTML5/CSS3/Vanilla-JS assets for opl-eval-core (WeChat mobile & desktop ready).

Guarantees:
- Zero external CDN requests and inline SVG data-URI favicon (zero /favicon.ico 404s)
- All shared assets served under /_core/static/* and all APIs scoped strictly under /<slug>/*
- All browser localStorage keys strictly namespaced under eval:<slug>:*
- Active foreground visibility timer for duration_ms quality control
"""

from __future__ import annotations

import html
import json
import os
from typing import Any

FAVICON_DATA_URI = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' rx='8' fill='%230f172a'/%3E"
    "%3Cpath d='M9 16.5l4.5 4.5L23 11' stroke='%2338bdf8' stroke-width='3' "
    "fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E"
)

CORE_CSS = """
:root {
  --bg: #f8fafc;
  --surface: #ffffff;
  --surface-alt: #f1f5f9;
  --border: #e2e8f0;
  --text: #0f172a;
  --muted: #475569;
  --accent: #0284c7;
  --accent-hover: #0369a1;
  --accent-soft: #e0f2fe;
  --ok: #15803d;
  --ok-soft: #dcfce7;
  --warn: #b45309;
  --danger: #b91c1c;
  --radius: 12px;
  --shadow: 0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04);
}
* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Segoe UI", Roboto, sans-serif;
  line-height: 1.6;
  -webkit-text-size-adjust: 100%;
}
.container {
  max-width: 1120px;
  margin: 0 auto;
  padding: 20px 16px 56px;
}
.topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 16px;
  margin-bottom: 20px;
  border-bottom: 1px solid var(--border);
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 700;
  font-size: 1.08rem;
}
.badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 600;
  background: var(--accent-soft);
  color: var(--accent);
}
.badge-ok { background: var(--ok-soft); color: var(--ok); }
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  box-shadow: var(--shadow);
  margin-bottom: 16px;
}
h1, h2, h3 { margin: 0 0 10px; line-height: 1.35; }
h1 { font-size: 1.35rem; }
h2 { font-size: 1.12rem; }
h3 { font-size: 0.98rem; }
.muted { color: var(--muted); font-size: 0.9rem; }
.grid-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
  gap: 16px;
}
.arms-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 16px;
  margin: 16px 0;
}
.arm-box {
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px;
}
.arm-header {
  font-weight: 700;
  color: var(--accent);
  margin-bottom: 8px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--border);
}
.md-body {
  word-break: break-word;
  font-size: 0.95rem;
  line-height: 1.65;
}
.md-body > :first-child { margin-top: 0; }
.md-body > :last-child { margin-bottom: 0; }
.md-body p { margin: 0 0 10px; }
.md-body h3, .md-body h4, .md-body h5, .md-body h6 { margin: 12px 0 6px; font-weight: 700; }
.md-body ul, .md-body ol { margin: 6px 0 10px; padding-left: 22px; }
.md-body li { margin: 3px 0; }
.md-body blockquote {
  margin: 8px 0;
  padding: 6px 12px;
  border-left: 3px solid var(--accent);
  background: rgba(2, 132, 199, 0.06);
  color: var(--muted);
  border-radius: 0 6px 6px 0;
}
.md-body pre {
  margin: 8px 0;
  padding: 10px 12px;
  background: #0f172a;
  color: #f8fafc;
  border-radius: 8px;
  overflow-x: auto;
  font-size: 0.86rem;
}
.md-body code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 0.88em;
  background: rgba(15, 23, 42, 0.07);
  padding: 1px 5px;
  border-radius: 4px;
}
.md-body pre code { background: none; padding: 0; color: inherit; }
.md-body hr { border: none; border-top: 1px solid var(--border); margin: 12px 0; }
.md-body a { color: var(--accent); text-decoration: underline; }
.md-table-wrap { overflow-x: auto; margin: 10px 0; }
.md-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; background: var(--surface); }
.md-table th, .md-table td { border: 1px solid var(--border); padding: 7px 10px; }
.md-table thead th { background: var(--surface-alt); font-weight: 600; }
.media-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 10px;
  margin-top: 12px;
}
.media-card {
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.media-thumb-btn {
  border: none;
  padding: 0;
  background: #0f172a;
  cursor: zoom-in;
  display: block;
  width: 100%;
}
.media-thumb {
  display: block;
  width: 100%;
  max-height: 220px;
  object-fit: cover;
}
.media-video {
  display: block;
  width: 100%;
  max-height: 260px;
  background: #000;
}
.media-caption {
  padding: 6px 8px;
  font-size: 0.78rem;
  color: var(--muted);
  word-break: break-all;
}
.media-placeholder {
  padding: 12px;
  font-size: 0.82rem;
  color: var(--warn);
  background: #fef3c7;
}
.eval-lightbox {
  border: none;
  border-radius: 14px;
  padding: 0;
  max-width: min(94vw, 1200px);
  max-height: 92vh;
  background: #0f172a;
  color: #f8fafc;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
}
.eval-lightbox::backdrop { background: rgba(15, 23, 42, 0.78); }
.eval-lightbox-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.14);
}
.eval-lightbox-img {
  display: block;
  max-width: min(92vw, 1180px);
  max-height: 78vh;
  margin: 0 auto;
  object-fit: contain;
}
.case-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 16px;
}
.pill {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 0.86rem;
  cursor: pointer;
  font-weight: 500;
}
.pill.done { border-color: #86efac; background: var(--ok-soft); color: var(--ok); }
.pill.active { border-color: var(--accent); background: var(--accent); color: #fff; }
.q-block {
  padding: 14px 0;
  border-top: 1px solid var(--border);
}
.q-block:first-child { border-top: none; }
.q-title { font-weight: 600; margin-bottom: 6px; }
.req { color: var(--danger); margin-left: 4px; }
.opt-list { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; }
.opt-item {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface);
  cursor: pointer;
  min-height: 44px;
  font-size: 0.93rem;
}
.opt-item:has(input:checked) {
  border-color: var(--accent);
  background: var(--accent-soft);
  font-weight: 600;
}
input[type="text"], input[type="password"], textarea, select {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 0.96rem;
  font-family: inherit;
  background: var(--surface);
}
textarea { min-height: 92px; resize: vertical; }
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 10px 18px;
  min-height: 44px;
  border: none;
  border-radius: 10px;
  font-size: 0.95rem;
  font-weight: 600;
  cursor: pointer;
  background: var(--accent);
  color: #fff;
  text-decoration: none;
}
.btn:hover { background: var(--accent-hover); }
.btn-secondary {
  background: var(--surface-alt);
  color: var(--text);
  border: 1px solid var(--border);
}
.btn-secondary:hover { background: var(--border); }
.status-msg {
  margin-top: 12px;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 0.9rem;
  display: none;
}
.status-msg.err { display: block; background: #fee2e2; color: var(--danger); }
.status-msg.ok { display: block; background: var(--ok-soft); color: var(--ok); }
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.88rem;
}
th, td {
  text-align: left;
  padding: 10px 8px;
  border-bottom: 1px solid var(--border);
}
.rank-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}
@media (max-width: 640px) {
  .container { padding: 14px 12px 44px; }
  .card { padding: 15px; }
  .opt-list { flex-direction: column; }
  .opt-item { width: 100%; }
}
""".strip()

CORE_JS = """
(function () {
  "use strict";
  const cfgEl = document.getElementById("eval-boot-config");
  if (!cfgEl) return;
  const CFG = JSON.parse(cfgEl.textContent);
  const SLUG = CFG.slug;
  const BASE = "/" + SLUG;
  const LS_PREFIX = "eval:" + SLUG + ":";

  function lsGet(key) {
    try { return window.localStorage.getItem(LS_PREFIX + key); } catch (_) { return null; }
  }
  function lsSet(key, val) {
    try { window.localStorage.setItem(LS_PREFIX + key, val); } catch (_) {}
  }
  function lsDel(key) {
    try { window.localStorage.removeItem(LS_PREFIX + key); } catch (_) {}
  }

  function showMsg(el, kind, text) {
    if (!el) return;
    el.className = "status-msg " + kind;
    el.textContent = text;
  }

  // Login view handler
  const loginForm = document.getElementById("eval-login-form");
  if (loginForm) {
    loginForm.addEventListener("submit", async function (ev) {
      ev.preventDefault();
      const msgEl = document.getElementById("login-msg");
      const code = (document.getElementById("short-code-input").value || "").trim();
      if (!code) {
        showMsg(msgEl, "err", "请输入项目专属短口令或使用邀请链接打开。");
        return;
      }
      try {
        const res = await fetch(BASE + "/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ short_code: code })
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          showMsg(msgEl, "err", data.detail || "口令无效或已停用。");
          return;
        }
        window.location.href = BASE + "/";
      } catch (e) {
        showMsg(msgEl, "err", "网络请求失败，请重试。");
      }
    });
    return;
  }

  // Rater grading workspace handler
  const appRoot = document.getElementById("eval-workspace");
  if (!appRoot) return;

  let STATE = null;
  let currentIdx = 0;
  let activeStartMs = Date.now();
  let accumulatedActiveMs = 0;

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      accumulatedActiveMs += Math.max(0, Date.now() - activeStartMs);
    } else {
      activeStartMs = Date.now();
    }
  });

  function resetCaseTimer() {
    accumulatedActiveMs = 0;
    activeStartMs = Date.now();
  }

  function currentDwellMs() {
    const live = document.hidden ? 0 : Math.max(0, Date.now() - activeStartMs);
    return Math.max(50, accumulatedActiveMs + live);
  }

  const logoutBtn = document.getElementById("logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", async function () {
      await fetch(BASE + "/auth/logout", { method: "POST", credentials: "same-origin" });
      window.location.href = BASE + "/";
    });
  }

  function escapeHtml(s) {
    const div = document.createElement("div");
    div.textContent = s == null ? "" : String(s);
    return div.innerHTML;
  }

  async function notifyCaseOpen(caseId) {
    try {
      await fetch(BASE + "/api/cases/" + encodeURIComponent(caseId) + "/open", {
        method: "POST",
        credentials: "same-origin"
      });
    } catch (_) {}
  }

  function loadDraftOrSaved(caseItem) {
    const rawDraft = lsGet("draft:" + caseItem.case_id);
    if (rawDraft) {
      try { return JSON.parse(rawDraft); } catch (_) {}
    }
    return caseItem.saved_responses ? JSON.parse(JSON.stringify(caseItem.saved_responses)) : {};
  }

  function collectFormResponses(rubric, caseItem) {
    const out = {};
    for (const q of rubric.questions) {
      if (q.type === "single_choice" || q.type === "pairwise" || q.type === "likert") {
        const checked = document.querySelector('input[name="q_' + q.id + '"]:checked');
        if (checked) {
          out[q.id] = q.type === "likert" ? parseInt(checked.value, 10) : checked.value;
        } else {
          out[q.id] = null;
        }
      } else if (q.type === "multi_choice") {
        const nodes = document.querySelectorAll('input[name="q_' + q.id + '"]:checked');
        out[q.id] = Array.from(nodes).map(function (n) { return n.value; });
      } else if (q.type === "ranking") {
        const selects = document.querySelectorAll('select[data-rank-q="' + q.id + '"]');
        const vals = Array.from(selects).map(function (s) { return s.value; }).filter(Boolean);
        out[q.id] = vals;
      } else if (q.type === "text") {
        const ta = document.getElementById("q_text_" + q.id);
        out[q.id] = ta ? ta.value : "";
      }
    }
    return out;
  }

  function renderQuestionHtml(q, caseItem, draft) {
    const val = draft[q.id];
    const reqMark = q.required ? '<span class="req">*</span>' : "";
    const help = q.help_text ? '<div class="muted">' + escapeHtml(q.help_text) + "</div>" : "";
    let body = "";

    if (q.type === "single_choice") {
      body = '<div class="opt-list">' + q.options.map(function (opt) {
        const ck = val === opt.value ? " checked" : "";
        return '<label class="opt-item"><input type="radio" name="q_' + escapeHtml(q.id) + '" value="' + escapeHtml(opt.value) + '"' + ck + '><span>' + escapeHtml(opt.label) + "</span></label>";
      }).join("") + "</div>";
    } else if (q.type === "multi_choice") {
      const arr = Array.isArray(val) ? val : [];
      body = '<div class="opt-list">' + q.options.map(function (opt) {
        const ck = arr.indexOf(opt.value) >= 0 ? " checked" : "";
        return '<label class="opt-item"><input type="checkbox" name="q_' + escapeHtml(q.id) + '" value="' + escapeHtml(opt.value) + '"' + ck + '><span>' + escapeHtml(opt.label) + "</span></label>";
      }).join("") + "</div>";
    } else if (q.type === "likert") {
      const items = [];
      for (let score = q.min; score <= q.max; score++) {
        const anchor = (q.anchors && q.anchors[String(score)]) ? (" · " + q.anchors[String(score)]) : "";
        const ck = Number(val) === score ? " checked" : "";
        items.push('<label class="opt-item"><input type="radio" name="q_' + escapeHtml(q.id) + '" value="' + score + '"' + ck + '><span>' + score + escapeHtml(anchor) + "</span></label>");
      }
      body = '<div class="opt-list">' + items.join("") + "</div>";
    } else if (q.type === "pairwise") {
      const opts = caseItem.display_outputs.map(function (arm) {
        return { value: arm.slot_id, label: arm.label + " 更优" };
      });
      if (q.allow_tie) {
        opts.push({ value: "tie", label: "难分高下 / 平局 (Tie)" });
      }
      body = '<div class="opt-list">' + opts.map(function (opt) {
        const ck = val === opt.value ? " checked" : "";
        return '<label class="opt-item"><input type="radio" name="q_' + escapeHtml(q.id) + '" value="' + escapeHtml(opt.value) + '"' + ck + '><span>' + escapeHtml(opt.label) + "</span></label>";
      }).join("") + "</div>";
    } else if (q.type === "ranking") {
      const cur = Array.isArray(val) ? val : [];
      const rows = caseItem.display_outputs.map(function (_, rankIdx) {
        const selectedVal = cur[rankIdx] || "";
        const optionsHtml = '<option value="">请选择第 ' + (rankIdx + 1) + ' 名...</option>' +
          caseItem.display_outputs.map(function (arm) {
            const sel = selectedVal === arm.slot_id ? " selected" : "";
            return '<option value="' + escapeHtml(arm.slot_id) + '"' + sel + '>' + escapeHtml(arm.label) + "</option>";
          }).join("");
        return '<div class="rank-row"><span class="badge">第 ' + (rankIdx + 1) + ' 名</span><select data-rank-q="' + escapeHtml(q.id) + '">' + optionsHtml + "</select></div>";
      });
      body = '<div style="margin-top:8px">' + rows.join("") + "</div>";
    } else if (q.type === "text") {
      const txt = typeof val === "string" ? val : "";
      body = '<div style="margin-top:8px"><textarea id="q_text_' + escapeHtml(q.id) + '" placeholder="' + escapeHtml(q.placeholder || "请输入临床判断依据或修改建议...") + '">' + escapeHtml(txt) + "</textarea></div>";
    }

    return '<div class="q-block"><div class="q-title">' + escapeHtml(q.prompt) + reqMark + "</div>" + help + body + "</div>";
  }

  function renderMediaGallery(items) {
    if (!Array.isArray(items) || !items.length) return "";
    const cards = items.map(function (m) {
      const label = escapeHtml(m.label || m.key || "附件");
      if (m.status !== "ok" || !m.url) {
        const hint = m.status === "unconfigured" ? "媒体存储未配置" : "媒体链接不可用";
        return '<div class="media-card"><div class="media-placeholder">' + hint + '：' + label + "</div></div>";
      }
      const urlEsc = escapeHtml(m.url);
      if (m.kind === "image") {
        return '<div class="media-card">' +
          '<button type="button" class="media-thumb-btn" data-zoom-src="' + urlEsc + '" data-zoom-label="' + label + '" aria-label="放大查看 ' + label + '">' +
            '<img class="media-thumb" src="' + urlEsc + '" alt="' + label + '" loading="lazy" referrerpolicy="no-referrer">' +
          "</button>" +
          '<div class="media-caption">' + label + "</div></div>";
      }
      if (m.kind === "video") {
        return '<div class="media-card">' +
          '<video class="media-video" controls playsinline preload="metadata" referrerpolicy="no-referrer" src="' + urlEsc + '"></video>' +
          '<div class="media-caption">' + label + "</div></div>";
      }
      return '<div class="media-card"><div class="media-caption"><a href="' + urlEsc + '" target="_blank" rel="noopener noreferrer">打开附件：' + label + "</a></div></div>";
    }).join("");
    return '<div class="media-grid">' + cards + "</div>";
  }

  function ensureLightbox() {
    let dlg = document.getElementById("eval-lightbox");
    if (dlg) return dlg;
    dlg = document.createElement("dialog");
    dlg.id = "eval-lightbox";
    dlg.className = "eval-lightbox";
    dlg.innerHTML =
      '<div class="eval-lightbox-bar">' +
        '<span id="eval-lightbox-title" style="font-size:0.88rem;word-break:break-all"></span>' +
        '<button type="button" id="eval-lightbox-close" class="btn btn-secondary" style="min-height:34px;padding:4px 12px">关闭</button>' +
      "</div>" +
      '<img id="eval-lightbox-img" class="eval-lightbox-img" alt="" referrerpolicy="no-referrer">';
    document.body.appendChild(dlg);
    document.getElementById("eval-lightbox-close").addEventListener("click", function () { dlg.close(); });
    dlg.addEventListener("click", function (ev) { if (ev.target === dlg) dlg.close(); });
    return dlg;
  }

  function renderCurrentCase() {
    if (!STATE || !STATE.cases.length) {
      appRoot.innerHTML = '<div class="card">暂无待评测病例。</div>';
      return;
    }
    const c = STATE.cases[currentIdx];
    resetCaseTimer();
    notifyCaseOpen(c.case_id);
    lsSet("last_case_id", c.case_id);

    const doneCount = STATE.cases.filter(function (x) { return x.completed; }).length;
    const pillsHtml = STATE.cases.map(function (item, idx) {
      const cls = ["pill"];
      if (item.completed) cls.push("done");
      if (idx === currentIdx) cls.push("active");
      return '<button type="button" class="' + cls.join(" ") + '" data-case-idx="' + idx + '">' +
        escapeHtml(item.case_id) + (item.completed ? " ✓" : "") + "</button>";
    }).join("");

    const promptBody = c.prompt_html ? c.prompt_html : escapeHtml(c.prompt_md);
    const caseMediaHtml = renderMediaGallery(c.media_items);

    const armsHtml = c.display_outputs.map(function (arm) {
      const armBody = arm.content_html ? arm.content_html : escapeHtml(arm.content_md);
      return '<div class="arm-box"><div class="arm-header">' + escapeHtml(arm.label) +
        '</div><div class="md-body">' + armBody + "</div>" + renderMediaGallery(arm.media_items) + "</div>";
    }).join("");

    const draft = loadDraftOrSaved(c);
    const questionsHtml = STATE.rubric.questions.map(function (q) {
      return renderQuestionHtml(q, c, draft);
    }).join("");

    appRoot.innerHTML =
      '<div class="card">' +
        '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">' +
          '<div><strong>评测进度：' + doneCount + " / " + STATE.cases.length + '</strong> <span class="muted">（专家编号：' + escapeHtml(STATE.rater.rater_anon_id) + " · 量表 " + escapeHtml(STATE.rubric.rubric_version) + "）</span></div>" +
          (doneCount === STATE.cases.length ? '<span class="badge badge-ok">全部病例已完成</span>' : '<span class="badge">支持随时关闭断点续评</span>') +
        "</div>" +
        '<div class="case-pills">' + pillsHtml + "</div>" +
      "</div>" +
      '<div class="card">' +
        '<h2>病例 ' + escapeHtml(c.case_id) + (c.completed ? ' <span class="badge badge-ok">已提交，可修改重提</span>' : "") + "</h2>" +
        '<div class="md-body" style="background:var(--surface-alt);padding:14px;border-radius:10px;margin-top:8px">' + promptBody + "</div>" +
        caseMediaHtml +
        '<div class="arms-grid">' + armsHtml + "</div>" +
      "</div>" +
      '<form id="case-grade-form" class="card">' +
        "<h2>专家评分表</h2>" +
        questionsHtml +
        '<div style="display:flex;gap:12px;flex-wrap:wrap;margin-top:16px">' +
          '<button type="submit" class="btn">保存并进入下一例</button>' +
          (currentIdx > 0 ? '<button type="button" id="prev-case-btn" class="btn btn-secondary">上一例</button>' : "") +
          (currentIdx + 1 < STATE.cases.length ? '<button type="button" id="next-case-btn" class="btn btn-secondary">下一例</button>' : "") +
        "</div>" +
        '<div id="grade-msg" class="status-msg"></div>' +
      "</form>";

    appRoot.querySelectorAll("[data-zoom-src]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const dlg = ensureLightbox();
        document.getElementById("eval-lightbox-title").textContent = btn.getAttribute("data-zoom-label") || "";
        const img = document.getElementById("eval-lightbox-img");
        img.src = btn.getAttribute("data-zoom-src") || "";
        img.alt = btn.getAttribute("data-zoom-label") || "";
        if (typeof dlg.showModal === "function") dlg.showModal();
      });
    });

    appRoot.querySelectorAll("[data-case-idx]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        currentIdx = parseInt(btn.getAttribute("data-case-idx"), 10);
        renderCurrentCase();
      });
    });
    const prevBtn = document.getElementById("prev-case-btn");
    if (prevBtn) prevBtn.addEventListener("click", function () { currentIdx--; renderCurrentCase(); });
    const nextBtn = document.getElementById("next-case-btn");
    if (nextBtn) nextBtn.addEventListener("click", function () { currentIdx++; renderCurrentCase(); });

    const formEl = document.getElementById("case-grade-form");
    formEl.addEventListener("change", function () {
      lsSet("draft:" + c.case_id, JSON.stringify(collectFormResponses(STATE.rubric, c)));
    });
    formEl.addEventListener("input", function () {
      lsSet("draft:" + c.case_id, JSON.stringify(collectFormResponses(STATE.rubric, c)));
    });
    formEl.addEventListener("submit", async function (ev) {
      ev.preventDefault();
      const msgEl = document.getElementById("grade-msg");
      const responses = collectFormResponses(STATE.rubric, c);
      const durationMs = currentDwellMs();
      try {
        const res = await fetch(BASE + "/api/cases/" + encodeURIComponent(c.case_id) + "/submit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ responses: responses, duration_ms: durationMs })
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          showMsg(msgEl, "err", data.detail || "提交校验未通过，请检查必填项。");
          return;
        }
        lsDel("draft:" + c.case_id);
        c.completed = true;
        c.saved_responses = responses;
        showMsg(msgEl, "ok", "已保存！");
        const nextPending = STATE.cases.findIndex(function (item, i) { return i > currentIdx && !item.completed; });
        if (nextPending >= 0) {
          currentIdx = nextPending;
        } else if (currentIdx + 1 < STATE.cases.length) {
          currentIdx += 1;
        }
        renderCurrentCase();
      } catch (e) {
        showMsg(msgEl, "err", "网络异常，草稿已保存在本地，请稍后重试。");
      }
    });
  }

  async function bootWorkspace() {
    const res = await fetch(BASE + "/api/state", { credentials: "same-origin" });
    if (!res.ok) {
      window.location.reload();
      return;
    }
    STATE = await res.json();
    if (CFG.initial_case_id) {
      const targetIdx = STATE.cases.findIndex(function (x) { return x.case_id === CFG.initial_case_id; });
      if (targetIdx >= 0) {
        currentIdx = targetIdx;
        renderCurrentCase();
        return;
      }
    }
    const firstPending = STATE.cases.findIndex(function (x) { return !x.completed; });
    currentIdx = firstPending >= 0 ? firstPending : 0;
    renderCurrentCase();
  }

  bootWorkspace();
})();
""".strip()


def _page_shell(*, title: str, body_html: str, include_js: bool = False) -> str:
    esc_title = html.escape(title)
    script_tag = '<script src="/_core/static/eval.js" defer></script>' if include_js else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="referrer" content="no-referrer">
  <title>{esc_title}</title>
  <link rel="icon" href="{FAVICON_DATA_URI}">
  <link rel="stylesheet" href="/_core/static/eval.css">
</head>
<body>
{body_html}
{script_tag}
</body>
</html>
"""


def render_root_portal(public_projects: list[dict[str, Any]]) -> str:
    if public_projects:
        cards = []
        for p in public_projects:
            slug = html.escape(str(p["slug"]))
            title = html.escape(str(p.get("title") or p["slug"]))
            track_badge = "问卷盲评 (Track A)" if p.get("track") == "survey" else "定制交互 (Track B)"
            expires = html.escape(str(p.get("expires_on") or ""))
            cards.append(
                f"""
                <div class="card" style="margin-bottom:0;display:flex;flex-direction:column;justify-content:space-between">
                  <div>
                    <div style="margin-bottom:8px"><span class="badge">{html.escape(track_badge)}</span></div>
                    <h2>{title}</h2>
                    <p class="muted">路径入口：<code>/{slug}/</code> · 有效期至 {expires}</p>
                  </div>
                  <div style="margin-top:12px">
                    <a class="btn" href="/{slug}/">进入评测项目</a>
                  </div>
                </div>
                """
            )
        list_html = f'<div class="grid-cards">{"".join(cards)}</div>'
    else:
        list_html = (
            '<div class="card"><p class="muted" style="margin:0">'
            "当前无公开列出的评测项目。受邀临床专家请直接通过项目负责人发送的专属邀请链接访问。"
            "</p></div>"
        )

    brand_badge = html.escape(os.environ.get("EVAL_BRAND_BADGE", "Clinical AI Lab").strip() or "Clinical AI Lab")
    body = f"""
    <div class="container">
      <header class="topbar">
        <div class="brand">
          <span>OPL Eval 临床 AI 专家评测平台</span>
          <span class="badge">{brand_badge}</span>
        </div>
        <div class="muted">去标识化盲评基座</div>
      </header>
      <div class="card">
        <h1>公开评测项目导航</h1>
        <p class="muted" style="margin-bottom:0">
          未公开私密研究项目默认隐藏防枚举；受邀评审专家请使用专属 Magic Link 或项目短口令进入对应子路径。
        </p>
      </div>
      {list_html}
    </div>
    """
    return _page_shell(title="OPL Eval · 临床 AI 专家评测平台", body_html=body, include_js=False)


def render_project_login(slug: str, title: str, description: str, error_msg: str = "") -> str:
    boot_json = json.dumps({"slug": slug}, ensure_ascii=False)
    err_block = (
        f'<div id="login-msg" class="status-msg err">{html.escape(error_msg)}</div>'
        if error_msg
        else '<div id="login-msg" class="status-msg"></div>'
    )
    desc_html = f'<p class="muted">{html.escape(description)}</p>' if description else ""
    body = f"""
    <div class="container" style="max-width:540px">
      <header class="topbar">
        <div class="brand">
          <span>{html.escape(title)}</span>
          <span class="badge">/{html.escape(slug)}/</span>
        </div>
      </header>
      <div class="card">
        <h1>受邀专家登录</h1>
        {desc_html}
        <p class="muted">请点击项目负责人发送的专属 Magic Link 直接进入，或在下方输入项目短口令：</p>
        <form id="eval-login-form">
          <div style="margin:14px 0">
            <input id="short-code-input" type="password" autocomplete="one-time-code" placeholder="例如 R01-8F3A2C">
          </div>
          <button type="submit" class="btn" style="width:100%">进入盲评工作台</button>
          {err_block}
        </form>
      </div>
    </div>
    <script id="eval-boot-config" type="application/json">{boot_json}</script>
    """
    return _page_shell(title=f"{title} · 专家登录", body_html=body, include_js=True)


def render_project_workspace(slug: str, title: str, rater_anon_id: str, initial_case_id: str | None = None) -> str:
    boot_obj: dict[str, Any] = {"slug": slug}
    if initial_case_id:
        boot_obj["initial_case_id"] = initial_case_id
    boot_json = json.dumps(boot_obj, ensure_ascii=False)
    body = f"""
    <div class="container">
      <header class="topbar">
        <div class="brand">
          <span>{html.escape(title)}</span>
          <span class="badge">专家 {html.escape(rater_anon_id)}</span>
        </div>
        <button id="logout-btn" type="button" class="btn btn-secondary" style="min-height:36px;padding:6px 12px">退出登录</button>
      </header>
      <main id="eval-workspace">
        <div class="card"><p class="muted" style="margin:0">正在加载评测病例与历史进度...</p></div>
      </main>
    </div>
    <script id="eval-boot-config" type="application/json">{boot_json}</script>
    """
    return _page_shell(title=f"{title} · 盲评工作台", body_html=body, include_js=True)


def render_admin_page(
    *,
    slug: str,
    title: str,
    rubric_version: str,
    authenticated: bool,
    progress_rows: list[dict[str, Any]] | None = None,
) -> str:
    esc_slug = html.escape(slug)
    if not authenticated:
        body = f"""
        <div class="container" style="max-width:520px">
          <header class="topbar">
            <div class="brand"><span>{html.escape(title)} · 管理端</span></div>
          </header>
          <form method="post" action="/{esc_slug}/admin/login" class="card">
            <h1>项目管理鉴权</h1>
            <p class="muted">请输入项目级 Admin Token 查看专家完成度并导出揭盲结果：</p>
            <div style="margin:12px 0">
              <input type="password" name="admin_token" required placeholder="Admin Token">
            </div>
            <button type="submit" class="btn" style="width:100%">登录管理台</button>
          </form>
        </div>
        """
        return _page_shell(title=f"{title} · 管理登录", body_html=body, include_js=False)

    rows = progress_rows or []
    trs = []
    for r in rows:
        missing_txt = ", ".join(r["missing_case_ids"][:6])
        if len(r["missing_case_ids"]) > 6:
            missing_txt += f" 等 {len(r['missing_case_ids'])} 例"
        trs.append(
            f"<tr>"
            f"<td><code>{html.escape(r['rater_anon_id'])}</code></td>"
            f"<td>{html.escape(r['display_name'] or '-')}</td>"
            f"<td>{html.escape(r['affiliation'] or '-')}</td>"
            f"<td>{r['completed_count']} / {r['total_cases']}</td>"
            f"<td>{round(r['total_duration_ms'] / 1000.0, 1)}s</td>"
            f"<td><code>{html.escape(r['short_code'])}</code></td>"
            f"<td class='muted'>{html.escape(missing_txt or '全部完成')}</td>"
            f"</tr>"
        )
    table_body = "".join(trs) or "<tr><td colspan='7' class='muted'>尚未导入受邀专家名单（raters.csv）。</td></tr>"

    body = f"""
    <div class="container">
      <header class="topbar">
        <div class="brand">
          <span>{html.escape(title)} · 项目管理后台</span>
          <span class="badge">量表 {html.escape(rubric_version)}</span>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
          <a class="btn" href="/{esc_slug}/admin/export.jsonl">导出 L2 eval-export.jsonl</a>
          <a class="btn btn-secondary" href="/{esc_slug}/admin/export.csv">导出揭盲 CSV</a>
          <form method="post" action="/{esc_slug}/admin/logout" style="margin:0"><button type="submit" class="btn btn-secondary">退出管理台</button></form>
        </div>
      </header>
      <div class="card">
        <h2>专家评分进度与质控</h2>
        <div style="overflow-x:auto">
          <table>
            <thead>
              <tr>
                <th>匿名编号</th><th>姓名(仅管理可见)</th><th>单位</th><th>完成进度</th><th>累计有效耗时</th><th>短口令</th><th>缺漏病例</th>
              </tr>
            </thead>
            <tbody>{table_body}</tbody>
          </table>
        </div>
      </div>
      <form method="post" action="/{esc_slug}/admin/raters/import-form" class="card">
        <h2>导入受邀专家名单（raters.csv）</h2>
        <p class="muted">字段格式：<code>rater_anon_id,display_name,affiliation,group,email</code>（严禁提交至公开 Git 仓库）。导入后将生成一次性 Magic Link。</p>
        <textarea name="csv_text" placeholder="rater_anon_id,display_name,affiliation,group,email&#10;R01,张医生,示范医院,senior,doc1@example.org"></textarea>
        <div style="margin-top:12px">
          <button type="submit" class="btn">导入并签发 Magic Link</button>
        </div>
      </form>
    </div>
    """
    return _page_shell(title=f"{title} · 管理后台", body_html=body, include_js=False)
