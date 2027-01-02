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

  function collectSingleControl(q, namePrefix, textId) {
    if (q.type === "single_choice" || q.type === "pairwise" || q.type === "likert") {
      const checked = document.querySelector('input[name="' + namePrefix + '"]:checked');
      if (checked) {
        return q.type === "likert" ? parseInt(checked.value, 10) : checked.value;
      }
      return null;
    }
    if (q.type === "multi_choice") {
      const nodes = document.querySelectorAll('input[name="' + namePrefix + '"]:checked');
      return Array.from(nodes).map(function (n) { return n.value; });
    }
    if (q.type === "text") {
      const ta = document.getElementById(textId);
      return ta ? ta.value : "";
    }
    return null;
  }

  function collectFormResponses(rubric, caseItem) {
    const out = {};
    const arms = (caseItem && caseItem.display_outputs) || [];
    for (const q of rubric.questions) {
      if (q.scope === "per_arm") {
        const armMap = {};
        for (const arm of arms) {
          armMap[arm.slot_id] = collectSingleControl(
            q,
            "q_" + q.id + "__" + arm.slot_id,
            "q_text_" + q.id + "__" + arm.slot_id
          );
        }
        out[q.id] = armMap;
      } else if (q.type === "ranking") {
        const selects = document.querySelectorAll('select[data-rank-q="' + q.id + '"]');
        const vals = Array.from(selects).map(function (s) { return s.value; }).filter(Boolean);
        out[q.id] = vals;
      } else {
        out[q.id] = collectSingleControl(q, "q_" + q.id, "q_text_" + q.id);
      }
    }
    return out;
  }

  function evalScalarClause(op, expected, actual) {
    if (op === "is_answered") {
      let answered = false;
      if (Array.isArray(actual)) answered = actual.length > 0;
      else if (typeof actual === "string") answered = actual.trim().length > 0;
      else answered = actual !== null && actual !== undefined;
      return answered === Boolean(expected);
    }
    if (op === "equals") return actual === expected;
    if (op === "not_equals") return actual !== expected;
    if (op === "in") return Array.isArray(expected) && expected.indexOf(actual) >= 0;
    if (op === "not_in") return Array.isArray(expected) && expected.indexOf(actual) < 0;
    if (op === "contains") return Array.isArray(actual) && actual.indexOf(expected) >= 0;
    if (op === "contains_any") {
      return Array.isArray(actual) && Array.isArray(expected) && expected.some(function (x) { return actual.indexOf(x) >= 0; });
    }
    if (op === "lt" || op === "lte" || op === "gt" || op === "gte") {
      if (typeof actual !== "number" || Number.isNaN(actual)) return false;
      if (op === "lt") return actual < expected;
      if (op === "lte") return actual <= expected;
      if (op === "gt") return actual > expected;
      return actual >= expected;
    }
    return false;
  }

  function evaluateCondition(cond, answersMap, slotKey) {
    if (!cond) return true;
    if (Array.isArray(cond.any)) {
      return cond.any.some(function (item) { return evaluateCondition(item, answersMap, slotKey); });
    }
    if (Array.isArray(cond.all)) {
      return cond.all.every(function (item) { return evaluateCondition(item, answersMap, slotKey); });
    }
    const qid = cond.question;
    const keys = Object.keys(cond).filter(function (k) { return k !== "question" && k !== "match"; });
    if (!keys.length) return false;
    const op = keys[0];
    const expected = cond[op];
    const actual = answersMap[qid];
    if (actual && typeof actual === "object" && !Array.isArray(actual)) {
      if (slotKey && Object.prototype.hasOwnProperty.call(actual, slotKey)) {
        return evalScalarClause(op, expected, actual[slotKey]);
      }
      const vals = Object.keys(actual).map(function (k) { return actual[k]; });
      if (!vals.length) return false;
      if (cond.match === "all_arms") {
        return vals.every(function (v) { return evalScalarClause(op, expected, v); });
      }
      return vals.some(function (v) { return evalScalarClause(op, expected, v); });
    }
    return evalScalarClause(op, expected, actual);
  }

  function isShortOptionSet(opts) {
    if (!Array.isArray(opts) || opts.length < 2 || opts.length > 6) return false;
    return opts.every(function (o) { return String(o.label || o.value || "").length <= 12; });
  }

  function sameOptionSignature(a, b) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
    for (let i = 0; i < a.length; i++) {
      if (a[i].value !== b[i].value || a[i].label !== b[i].label) return false;
    }
    return true;
  }

  function canMatrixRow(q) {
    return q.scope === "case" && q.type === "single_choice" && q.layout !== "list" && isShortOptionSet(q.options);
  }

  function renderDialogueHtml(messages) {
    if (!Array.isArray(messages) || !messages.length) return "";
    return '<div class="dialogue-thread">' + messages.map(function (m) {
      const role = escapeHtml(m.role || "user");
      const roleLabel = escapeHtml(m.role_label || m.role || "");
      const body = m.content_html || "";
      return '<div class="dialogue-turn dialogue-turn--' + role + '">' +
        '<div class="dialogue-role">' + roleLabel + "</div>" +
        '<div class="md-body">' + body + "</div></div>";
    }).join("") + "</div>";
  }

  function renderMetadataChips(meta) {
    if (!meta || typeof meta !== "object") return "";
    const keys = Object.keys(meta);
    if (!keys.length) return "";
    return '<div class="case-meta-chips">' + keys.map(function (k) {
      return '<span class="meta-chip"><strong>' + escapeHtml(k) + "</strong>" + escapeHtml(meta[k]) + "</span>";
    }).join("") + "</div>";
  }

  function renderLikertBar(nameAttr, val, q) {
    const items = [];
    for (let score = q.min; score <= q.max; score++) {
      const ck = val !== null && val !== undefined && val !== "" && Number(val) === score ? " checked" : "";
      items.push(
        '<label class="likert-cell"><input type="radio" name="' + escapeHtml(nameAttr) +
        '" value="' + score + '"' + ck + "><span>" + score + "</span></label>"
      );
    }
    return '<div class="likert-bar">' + items.join("") + "</div>";
  }

  function renderOptionBar(nameAttr, val, q) {
    return '<div class="per-arm-opt-bar">' + q.options.map(function (opt) {
      const ck = val === opt.value ? " checked" : "";
      return '<label class="opt-pill"><input type="radio" name="' + escapeHtml(nameAttr) +
        '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
    }).join("") + "</div>";
  }

  function renderLikertAnchors(q) {
    if (!q.anchors) return "";
    const keys = Object.keys(q.anchors).sort(function (a, b) { return Number(a) - Number(b); });
    if (!keys.length) return "";
    return '<div class="likert-anchors">' + keys.map(function (k) {
      return "<span>" + escapeHtml(k) + " " + escapeHtml(q.anchors[k]) + "</span>";
    }).join("") + "</div>";
  }

  function renderOptionMatrixHtml(groupQuestions, draft, prevGroup) {
    const opts = groupQuestions[0].options;
    const grp = groupQuestions[0].group || "";
    const groupHead = (grp && grp !== prevGroup) ? '<div class="q-group-head">' + escapeHtml(grp) + "</div>" : "";
    const thead = "<thead><tr><th>评估维度</th>" + opts.map(function (opt) {
      return "<th>" + escapeHtml(opt.label) + "</th>";
    }).join("") + "</tr></thead>";
    const tbodyRows = groupQuestions.map(function (q) {
      const val = draft[q.id];
      const reqMark = q.required ? '<span class="req">*</span>' : "";
      const help = q.help_text ? '<div class="muted" style="font-size:0.75rem;margin-top:2px">' + escapeHtml(q.help_text) + "</div>" : "";
      const cells = opts.map(function (opt) {
        const ck = val === opt.value ? " checked" : "";
        return '<td><label class="opt-matrix-cell"><input type="radio" name="q_' + escapeHtml(q.id) +
          '" value="' + escapeHtml(opt.value) + '"' + ck + ' aria-label="' + escapeHtml(q.prompt + "：" + opt.label) + '">' +
          '<span class="opt-matrix-mobile-lbl">' + escapeHtml(opt.label) + "</span></label></td>";
      }).join("");
      return '<tr class="q-matrix-row" data-qid="' + escapeHtml(q.id) + '" data-qtype="single_choice" data-scope="case">' +
        '<th scope="row">' + escapeHtml(q.prompt) + reqMark + help + "</th>" + cells + "</tr>";
    }).join("");
    return groupHead + '<div class="opt-matrix-wrap" tabindex="0" role="region" aria-label="' + escapeHtml(grp || "多维选项矩阵") + '">' +
      '<table class="opt-matrix-table">' + thead + "<tbody>" + tbodyRows + "</tbody></table></div>";
  }

  function renderQuestionHtml(q, caseItem, draft, prevGroup) {
    const val = draft[q.id];
    const reqMark = q.required ? '<span class="req">*</span>' : "";
    const help = q.help_text ? '<div class="muted">' + escapeHtml(q.help_text) + "</div>" : "";
    const grp = q.group || "";
    const groupHead = (grp && grp !== prevGroup) ? '<div class="q-group-head">' + escapeHtml(grp) + "</div>" : "";
    let body = "";

    if (q.scope === "per_arm") {
      const armDraft = (val && typeof val === "object" && !Array.isArray(val)) ? val : {};
      if (q.type === "likert") {
        body = '<div class="per-arm-matrix">' + caseItem.display_outputs.map(function (arm) {
          return '<div class="per-arm-row" data-arm-slot="' + escapeHtml(arm.slot_id) + '"><div class="per-arm-label">' + escapeHtml(arm.label) +
            "</div>" + renderLikertBar("q_" + q.id + "__" + arm.slot_id, armDraft[arm.slot_id], q) + "</div>";
        }).join("") + renderLikertAnchors(q) + "</div>";
      } else if (q.type === "single_choice" && q.layout !== "list" && isShortOptionSet(q.options) && q.options.length <= 5) {
        body = '<div class="per-arm-matrix">' + caseItem.display_outputs.map(function (arm) {
          return '<div class="per-arm-row" data-arm-slot="' + escapeHtml(arm.slot_id) + '"><div class="per-arm-label">' + escapeHtml(arm.label) +
            "</div>" + renderOptionBar("q_" + q.id + "__" + arm.slot_id, armDraft[arm.slot_id], q) + "</div>";
        }).join("") + "</div>";
      } else {
        body = caseItem.display_outputs.map(function (arm) {
          const av = armDraft[arm.slot_id];
          const nameAttr = "q_" + q.id + "__" + arm.slot_id;
          let inner = "";
          if (q.type === "single_choice") {
            inner = '<div class="opt-list">' + q.options.map(function (opt) {
              const ck = av === opt.value ? " checked" : "";
              return '<label class="opt-item"><input type="radio" name="' + escapeHtml(nameAttr) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
            }).join("") + "</div>";
          } else if (q.type === "multi_choice") {
            const arr = Array.isArray(av) ? av : [];
            inner = '<div class="opt-list">' + q.options.map(function (opt) {
              const ck = arr.indexOf(opt.value) >= 0 ? " checked" : "";
              return '<label class="opt-item"><input type="checkbox" name="' + escapeHtml(nameAttr) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
            }).join("") + "</div>";
          } else if (q.type === "text") {
            const txt = typeof av === "string" ? av : "";
            inner = '<div style="margin-top:6px"><textarea id="q_text_' + escapeHtml(q.id + "__" + arm.slot_id) + '" placeholder="' + escapeHtml(q.placeholder || "请输入该方案的评估意见...") + '">' + escapeHtml(txt) + "</textarea></div>";
          }
          return '<div class="per-arm-sub" data-arm-slot="' + escapeHtml(arm.slot_id) + '"><div class="per-arm-sub__title">' + escapeHtml(arm.label) + "</div>" + inner + "</div>";
        }).join("");
      }
      return groupHead + '<div class="q-block" data-qid="' + escapeHtml(q.id) + '" data-qtype="' + escapeHtml(q.type) + '" data-scope="per_arm"><div class="q-title">' + escapeHtml(q.prompt) + reqMark + "</div>" + help + body + "</div>";
    }

    if (q.type === "single_choice") {
      if (q.layout === "matrix" && isShortOptionSet(q.options) && q.options.length <= 5) {
        body = '<div style="margin-top:10px">' + renderOptionBar("q_" + q.id, val, q) + "</div>";
      } else {
        body = '<div class="opt-list">' + q.options.map(function (opt) {
          const ck = val === opt.value ? " checked" : "";
          return '<label class="opt-item"><input type="radio" name="q_' + escapeHtml(q.id) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
        }).join("") + "</div>";
      }
    } else if (q.type === "multi_choice") {
      const arr = Array.isArray(val) ? val : [];
      body = '<div class="opt-list">' + q.options.map(function (opt) {
        const ck = arr.indexOf(opt.value) >= 0 ? " checked" : "";
        return '<label class="opt-item"><input type="checkbox" name="q_' + escapeHtml(q.id) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
      }).join("") + "</div>";
    } else if (q.type === "likert") {
      body = '<div class="likert-wrap">' + renderLikertBar("q_" + q.id, val, q) + renderLikertAnchors(q) + "</div>";
    } else if (q.type === "pairwise") {
      const opts = caseItem.display_outputs.map(function (arm) {
        return { value: arm.slot_id, label: arm.label + " 更优" };
      });
      if (q.allow_tie) {
        opts.push({ value: "tie", label: "难分高下 / 平局 (Tie)" });
      }
      body = '<div class="opt-list">' + opts.map(function (opt) {
        const ck = val === opt.value ? " checked" : "";
        return '<label class="opt-item"><input type="radio" name="q_' + escapeHtml(q.id) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
      }).join("") + "</div>";
    } else if (q.type === "ranking") {
      const cur = Array.isArray(val) ? val : [];
      const rows = caseItem.display_outputs.map(function (_, rankIdx) {
        const selectedVal = cur[rankIdx] || "";
        const optionsHtml = '<option value="">请选择第 ' + (rankIdx + 1) + ' 名...</option>' +
          caseItem.display_outputs.map(function (arm) {
            const sel = selectedVal === arm.slot_id ? " selected" : "";
            return '<option value="' + escapeHtml(arm.slot_id) + '"' + sel + ">" + escapeHtml(arm.label) + "</option>";
          }).join("");
        return '<div class="rank-row"><span class="rank-label">第 ' + (rankIdx + 1) + ' 名</span><select data-rank-q="' + escapeHtml(q.id) + '">' + optionsHtml + "</select></div>";
      });
      body = '<div style="margin-top:10px">' + rows.join("") + "</div>";
    } else if (q.type === "text") {
      const txt = typeof val === "string" ? val : "";
      body = '<div style="margin-top:10px"><textarea id="q_text_' + escapeHtml(q.id) + '" placeholder="' + escapeHtml(q.placeholder || "请输入临床判断依据或修改建议...") + '">' + escapeHtml(txt) + "</textarea></div>";
    }

    return groupHead + '<div class="q-block" data-qid="' + escapeHtml(q.id) + '" data-qtype="' + escapeHtml(q.type) + '" data-scope="case"><div class="q-title">' + escapeHtml(q.prompt) + reqMark + "</div>" + help + body + "</div>";
  }

  function applyConditionalRules(rubric, caseItem) {
    const formEl = document.getElementById("case-grade-form");
    if (!formEl) return;
    const answers = collectFormResponses(rubric, caseItem);

    function setDisabled(container, disabled) {
      container.querySelectorAll("input, select, textarea").forEach(function (el) {
        el.disabled = disabled;
      });
    }

    function updateRequiredBadge(container, isCondReq) {
      const titleEl = container.querySelector(".q-title, th[scope='row']");
      if (!titleEl) return;
      let badge = titleEl.querySelector(".cond-req-badge");
      if (isCondReq) {
        if (!badge) {
          badge = document.createElement("span");
          badge.className = "cond-req-badge";
          badge.textContent = "已触发必填";
          titleEl.appendChild(badge);
        }
      } else if (badge) {
        badge.remove();
      }
    }

    for (const q of rubric.questions) {
      const qNode = formEl.querySelector('[data-qid="' + q.id + '"]');
      if (!qNode) continue;

      if (q.scope === "per_arm") {
        let anyVisible = false;
        let anyCondReq = false;
        for (const arm of caseItem.display_outputs) {
          const armNode = qNode.querySelector('[data-arm-slot="' + arm.slot_id + '"]');
          const vis = evaluateCondition(q.show_if, answers, arm.slot_id);
          if (armNode) {
            armNode.classList.toggle("is-cond-hidden", !vis);
            setDisabled(armNode, !vis);
          }
          if (vis) {
            anyVisible = true;
            if (!q.required && q.required_if && evaluateCondition(q.required_if, answers, arm.slot_id)) {
              anyCondReq = true;
            }
          }
        }
        qNode.classList.toggle("is-cond-hidden", !anyVisible);
        qNode.classList.toggle("is-cond-required", anyCondReq);
        updateRequiredBadge(qNode, anyCondReq);
      } else {
        const vis = evaluateCondition(q.show_if, answers, null);
        qNode.classList.toggle("is-cond-hidden", !vis);
        setDisabled(qNode, !vis);
        const condReq = vis && !q.required && q.required_if && evaluateCondition(q.required_if, answers, null);
        qNode.classList.toggle("is-cond-required", Boolean(condReq));
        updateRequiredBadge(qNode, Boolean(condReq));
      }
    }
  }

  function renderMediaGallery(items) {
    if (!Array.isArray(items) || !items.length) return "";
    const cards = items.map(function (m) {
      const label = escapeHtml(m.label || m.key || "附件");
      if (m.status !== "ok" || !m.url) {
        const hint = m.status === "unconfigured" ? "媒体存储未配置" : "媒体链接不可用";
        return '<div class="media-card"><div class="media-placeholder">' + hint + "：" + label + "</div></div>";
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
    dlg.setAttribute("closedby", "any");
    dlg.setAttribute("aria-labelledby", "eval-lightbox-title");
    dlg.innerHTML =
      '<div class="eval-lightbox-bar">' +
        '<span id="eval-lightbox-title" class="eval-lightbox-title"></span>' +
        '<div class="eval-lightbox-tools">' +
          '<button type="button" id="eval-lightbox-zoom" class="btn btn--sm btn--outline eval-lightbox-tool" aria-pressed="false">2× 放大</button>' +
          '<button type="button" id="eval-lightbox-contrast" class="btn btn--sm btn--outline eval-lightbox-tool" aria-pressed="false">高对比</button>' +
          '<button type="button" id="eval-lightbox-invert" class="btn btn--sm btn--outline eval-lightbox-tool" aria-pressed="false">负片反相</button>' +
          '<button type="button" id="eval-lightbox-close" class="btn btn--sm btn--outline eval-lightbox-close">关闭</button>' +
        "</div>" +
      "</div>" +
      '<div class="eval-lightbox-stage"><img id="eval-lightbox-img" class="eval-lightbox-img" alt="" referrerpolicy="no-referrer"></div>';
    document.body.appendChild(dlg);
    const imgEl = document.getElementById("eval-lightbox-img");
    function bindToggle(btnId, clsName) {
      const b = document.getElementById(btnId);
      if (!b) return;
      b.addEventListener("click", function () {
        const on = imgEl.classList.toggle(clsName);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }
    bindToggle("eval-lightbox-zoom", "is-zoomed");
    bindToggle("eval-lightbox-contrast", "is-high-contrast");
    bindToggle("eval-lightbox-invert", "is-inverted");
    imgEl.addEventListener("click", function () {
      if (imgEl.classList.contains("is-zoomed")) {
        imgEl.classList.remove("is-zoomed");
        const zb = document.getElementById("eval-lightbox-zoom");
        if (zb) zb.setAttribute("aria-pressed", "false");
      }
    });
    document.getElementById("eval-lightbox-close").addEventListener("click", function () { dlg.close(); });
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      dlg.addEventListener("click", function (event) {
        if (event.target !== dlg) return;
        const rect = dlg.getBoundingClientRect();
        const isDialogContent = (
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width
        );
        if (isDialogContent) return;
        dlg.close();
      });
    }
    return dlg;
  }

  function renderCurrentCase() {
    if (!STATE || !STATE.cases.length) {
      appRoot.innerHTML = '<div class="card"><p class="muted" style="margin:0">暂无待评测病例。</p></div>';
      return;
    }
    const c = STATE.cases[currentIdx];
    resetCaseTimer();
    notifyCaseOpen(c.case_id);
    lsSet("last_case_id", c.case_id);

    const total = STATE.cases.length;
    const doneCount = STATE.cases.filter(function (x) { return x.completed; }).length;
    const pct = Math.round((doneCount / total) * 100);
    const hairlineEl = document.getElementById("wb-hairline-fill");
    if (hairlineEl) hairlineEl.style.width = pct + "%";
    const pillsHtml = STATE.cases.map(function (item, idx) {
      const cls = ["pill"];
      if (item.completed) cls.push("done");
      if (idx === currentIdx) cls.push("active");
      return '<button type="button" class="' + cls.join(" ") + '" data-case-idx="' + idx + '">' +
        escapeHtml(item.case_id) + (item.completed ? " ✓" : "") + "</button>";
    }).join("");

    const stimCfg = (STATE.rubric && STATE.rubric.stimulus) || {};
    const showMeta = stimCfg.show_metadata !== false;
    const metaHtml = showMeta ? renderMetadataChips(c.metadata) : "";
    const hasCaseDialogue = Array.isArray(c.messages_html) && c.messages_html.length > 0 && (stimCfg.mode === "dialogue" || !c.prompt_md);
    const promptBody = hasCaseDialogue
      ? renderDialogueHtml(c.messages_html)
      : ('<div class="case-prompt-box md-body">' + (c.prompt_html ? c.prompt_html : escapeHtml(c.prompt_md)) + "</div>" +
          (Array.isArray(c.messages_html) && c.messages_html.length ? renderDialogueHtml(c.messages_html) : ""));
    const caseMediaHtml = renderMediaGallery(c.media_items);

    let refHtml = "";
    if (c.reference_html && stimCfg.reference_visibility !== "hidden") {
      const openAttr = stimCfg.reference_visibility === "always" ? " open" : "";
      refHtml = '<details class="ref-disclosure"' + openAttr + ">" +
        "<summary>参考标准答案 / 指南依据</summary>" +
        '<div class="ref-disclosure__body md-body">' + c.reference_html + "</div></details>";
    }

    const armsHtml = c.display_outputs.map(function (arm) {
      const armBody = (Array.isArray(arm.messages_html) && arm.messages_html.length)
        ? renderDialogueHtml(arm.messages_html)
        : ('<div class="md-body">' + (arm.content_html ? arm.content_html : escapeHtml(arm.content_md)) + "</div>");
      return '<div class="arm-box"><div class="arm-header">' + escapeHtml(arm.label) +
        "</div>" + armBody + renderMediaGallery(arm.media_items) + "</div>";
    }).join("");

    const draft = loadDraftOrSaved(c);
    let lastGroup = "";
    const qParts = [];
    const qs = STATE.rubric.questions;
    let qi = 0;
    while (qi < qs.length) {
      const q = qs[qi];
      if (canMatrixRow(q)) {
        const batch = [q];
        let qj = qi + 1;
        while (
          qj < qs.length &&
          canMatrixRow(qs[qj]) &&
          (qs[qj].group || "") === (q.group || "") &&
          sameOptionSignature(qs[qj].options, q.options)
        ) {
          batch.push(qs[qj]);
          qj++;
        }
        if (batch.length >= 2) {
          qParts.push(renderOptionMatrixHtml(batch, draft, lastGroup));
          lastGroup = q.group || "";
          qi = qj;
          continue;
        }
      }
      qParts.push(renderQuestionHtml(q, c, draft, lastGroup));
      lastGroup = q.group || "";
      qi++;
    }
    const questionsHtml = qParts.join("");

    const singleArmClass = c.display_outputs.length === 1 ? ' style="grid-template-columns:1fr"' : "";

    const hasSavedDraft = Boolean(lsGet("draft:" + c.case_id));
    const initialDraftLabel = hasSavedDraft ? "本地草稿已恢复 · 实时自动保存" : "草稿实时自动保存";
    appRoot.innerHTML =
      '<div class="card wb-overview-card">' +
        '<div class="progress-row">' +
          '<div class="progress-summary">评测进度 ' + doneCount + " / " + total + "</div>" +
          '<div class="muted">' +
            (doneCount === total ? "全部病例已完成，可点击任意病例复核修改" : ("量表 " + escapeHtml(STATE.rubric.rubric_version) + ' · 支持随时关闭续评<span class="kb-hint-text"> · 按 ? 查看快捷键</span>')) +
          "</div>" +
        "</div>" +
        '<div class="progress-track" role="progressbar" aria-valuenow="' + doneCount + '" aria-valuemin="0" aria-valuemax="' + total + '" aria-label="评测完成进度">' +
          '<div class="progress-fill" style="width:' + pct + '%"></div>' +
        "</div>" +
        '<div class="case-pills">' + pillsHtml + "</div>" +
      "</div>" +
      '<div class="wb-split">' +
        '<section class="wb-case-pane card" style="margin-bottom:0">' +
          '<div class="case-head">' +
            "<h2>病例 " + escapeHtml(c.case_id) + "</h2>" +
            (c.completed ? '<span class="case-status">已提交，可修改重提</span>' : "") +
          "</div>" +
          metaHtml +
          promptBody +
          caseMediaHtml +
          refHtml +
          '<div class="arms-grid"' + singleArmClass + ">" + armsHtml + "</div>" +
        "</section>" +
        '<form id="case-grade-form" class="wb-rubric-pane card" style="margin-bottom:0">' +
          '<div class="wb-rubric-body">' +
            "<h2>专家评分表</h2>" +
            questionsHtml +
          "</div>" +
          '<div class="wb-rubric-footer">' +
            '<div class="form-actions">' +
              '<button type="submit" class="btn btn--cta btn--lg">保存并进入下一例</button>' +
              (currentIdx > 0 ? '<button type="button" id="prev-case-btn" class="btn btn--outline btn--lg">上一例</button>' : "") +
              (currentIdx + 1 < total ? '<button type="button" id="next-case-btn" class="btn btn--outline btn--lg">下一例</button>' : "") +
            "</div>" +
            '<div class="wb-rubric-meta">' +
              '<span id="draft-save-stamp" class="draft-save-stamp">' + initialDraftLabel + "</span>" +
              '<div id="grade-msg" class="status-msg"></div>' +
            "</div>" +
          "</div>" +
        "</form>" +
      "</div>";

    appRoot.querySelectorAll("[data-zoom-src]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const dlg = ensureLightbox();
        document.getElementById("eval-lightbox-title").textContent = btn.getAttribute("data-zoom-label") || "";
        const img = document.getElementById("eval-lightbox-img");
        img.classList.remove("is-zoomed", "is-high-contrast", "is-inverted");
        ["eval-lightbox-zoom", "eval-lightbox-contrast", "eval-lightbox-invert"].forEach(function (tid) {
          const tb = document.getElementById(tid);
          if (tb) tb.setAttribute("aria-pressed", "false");
        });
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
    function persistDraftAndStamp() {
      applyConditionalRules(STATE.rubric, c);
      lsSet("draft:" + c.case_id, JSON.stringify(collectFormResponses(STATE.rubric, c)));
      const stampEl = document.getElementById("draft-save-stamp");
      if (stampEl) {
        const now = new Date();
        const hh = String(now.getHours()).padStart(2, "0");
        const mm = String(now.getMinutes()).padStart(2, "0");
        const ss = String(now.getSeconds()).padStart(2, "0");
        stampEl.textContent = "本地草稿已保存 " + hh + ":" + mm + ":" + ss;
      }
    }
    applyConditionalRules(STATE.rubric, c);
    formEl.addEventListener("change", persistDraftAndStamp);
    formEl.addEventListener("input", persistDraftAndStamp);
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
        } else if (currentIdx + 1 < total) {
          currentIdx += 1;
        }
        renderCurrentCase();
      } catch (e) {
        showMsg(msgEl, "err", "网络异常，草稿已保存在本地，请稍后重试。");
      }
    });
  }

  function ensureShortcutDialog() {
    let dlg = document.getElementById("eval-kb-dialog");
    if (dlg) return dlg;
    dlg = document.createElement("dialog");
    dlg.id = "eval-kb-dialog";
    dlg.className = "kb-help-dlg";
    dlg.setAttribute("closedby", "any");
    dlg.setAttribute("aria-labelledby", "eval-kb-title");
    dlg.innerHTML =
      '<h3 id="eval-kb-title" style="margin:0">评分键盘快捷键</h3>' +
      '<div class="kb-list">' +
        '<div class="kb-row"><span>为当前未答量表 / 单选打分</span><span><span class="kbd">1</span> – <span class="kbd">9</span></span></div>' +
        '<div class="kb-row"><span>保存并跳到下一未评病例</span><span><span class="kbd">Ctrl/⌘</span> + <span class="kbd">Enter</span></span></div>' +
        '<div class="kb-row"><span>切换上一例 / 下一例</span><span><span class="kbd">Alt</span> + <span class="kbd">←</span> / <span class="kbd">→</span></span></div>' +
        '<div class="kb-row"><span>切换沉浸盲评模式</span><span><span class="kbd">F</span></span></div>' +
        '<div class="kb-row"><span>打开 / 关闭此帮助窗口</span><span><span class="kbd">?</span></span></div>' +
      "</div>" +
      '<button type="button" id="eval-kb-close" class="btn btn--sm btn--cta" style="width:100%">知道了</button>';
    document.body.appendChild(dlg);
    document.getElementById("eval-kb-close").addEventListener("click", function () { dlg.close(); });
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      dlg.addEventListener("click", function (ev) {
        if (ev.target !== dlg) return;
        const rect = dlg.getBoundingClientRect();
        const inside = rect.top <= ev.clientY && ev.clientY <= rect.top + rect.height && rect.left <= ev.clientX && ev.clientX <= rect.left + rect.width;
        if (!inside) dlg.close();
      });
    }
    return dlg;
  }

  const wbPageEl = document.querySelector(".eval-page--workbench");
  const focusModeBtn = document.getElementById("focus-mode-btn");
  function setFocusMode(active) {
    if (!wbPageEl) return;
    if (active) wbPageEl.setAttribute("data-focus-mode", "1");
    else wbPageEl.removeAttribute("data-focus-mode");
    if (focusModeBtn) {
      focusModeBtn.setAttribute("aria-pressed", active ? "true" : "false");
      focusModeBtn.textContent = active ? "退出沉浸" : "沉浸盲评";
    }
    if (active) lsSet("focus_mode", "1");
    else lsDel("focus_mode");
  }
  if (focusModeBtn && wbPageEl) {
    if (lsGet("focus_mode") === "1") setFocusMode(true);
    focusModeBtn.addEventListener("click", function () {
      setFocusMode(wbPageEl.getAttribute("data-focus-mode") !== "1");
    });
  }

  const helpBtn = document.getElementById("shortcut-help-btn");
  if (helpBtn) {
    helpBtn.addEventListener("click", function () {
      const dlg = ensureShortcutDialog();
      if (typeof dlg.showModal === "function") dlg.showModal();
    });
  }

  let kbFocusRadioGroup = null;
  function findActiveRadioGroups() {
    const groups = [];
    const seen = new Set();
    const formEl = document.getElementById("case-grade-form");
    if (!formEl) return groups;
    formEl.querySelectorAll('input[type="radio"]').forEach(function (inp) {
      if (inp.disabled || inp.closest(".is-cond-hidden")) return;
      if (!seen.has(inp.name)) {
        seen.add(inp.name);
        groups.push(inp.name);
      }
    });
    return groups;
  }

  function highlightGroup(name) {
    appRoot.querySelectorAll(".is-kb-focus").forEach(function (el) { el.classList.remove("is-kb-focus"); });
    if (!name) return;
    const inp = document.querySelector('input[type="radio"][name="' + name + '"]');
    if (!inp) return;
    const armTarget = inp.closest(".q-matrix-row, .per-arm-row, .per-arm-sub");
    if (armTarget) {
      armTarget.classList.add("is-kb-focus");
      return;
    }
    const block = inp.closest(".q-block");
    if (block) block.classList.add("is-kb-focus");
  }

  document.addEventListener("keydown", function (ev) {
    if (!STATE || !STATE.cases.length) return;
    const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : "";
    const isTyping = tag === "input" && ev.target.type !== "radio" && ev.target.type !== "checkbox" || tag === "textarea" || tag === "select";

    if ((ev.metaKey || ev.ctrlKey) && ev.key === "Enter") {
      const formEl = document.getElementById("case-grade-form");
      if (formEl) {
        ev.preventDefault();
        if (typeof formEl.requestSubmit === "function") formEl.requestSubmit();
        else formEl.dispatchEvent(new Event("submit", { cancelable: true }));
      }
      return;
    }

    if (isTyping) return;

    if (ev.key === "?") {
      ev.preventDefault();
      const dlg = ensureShortcutDialog();
      if (dlg.open) dlg.close();
      else if (typeof dlg.showModal === "function") dlg.showModal();
      return;
    }

    if ((ev.key === "f" || ev.key === "F") && !ev.metaKey && !ev.ctrlKey && !ev.altKey && focusModeBtn && wbPageEl) {
      ev.preventDefault();
      setFocusMode(wbPageEl.getAttribute("data-focus-mode") !== "1");
      return;
    }

    if ((ev.altKey && ev.key === "ArrowLeft") || ev.key === "[") {
      if (currentIdx > 0) {
        ev.preventDefault();
        currentIdx -= 1;
        kbFocusRadioGroup = null;
        renderCurrentCase();
      }
      return;
    }
    if ((ev.altKey && ev.key === "ArrowRight") || ev.key === "]") {
      if (currentIdx + 1 < STATE.cases.length) {
        ev.preventDefault();
        currentIdx += 1;
        kbFocusRadioGroup = null;
        renderCurrentCase();
      }
      return;
    }

    if (/^[1-9]$/.test(ev.key) && !ev.metaKey && !ev.ctrlKey && !ev.altKey) {
      const groups = findActiveRadioGroups();
      if (!groups.length) return;
      let targetGroup = kbFocusRadioGroup && groups.indexOf(kbFocusRadioGroup) >= 0 ? kbFocusRadioGroup : null;
      if (!targetGroup) {
        targetGroup = groups.find(function (nm) {
          return !document.querySelector('input[type="radio"][name="' + nm + '"]:checked');
        }) || groups[0];
      }
      const radios = document.querySelectorAll('input[type="radio"][name="' + targetGroup + '"]');
      const idxChoice = parseInt(ev.key, 10) - 1;
      if (idxChoice >= 0 && idxChoice < radios.length) {
        ev.preventDefault();
        radios[idxChoice].checked = true;
        radios[idxChoice].dispatchEvent(new Event("change", { bubbles: true }));
        const nextUnanswered = groups.find(function (nm) {
          return !document.querySelector('input[type="radio"][name="' + nm + '"]:checked');
        }) || null;
        kbFocusRadioGroup = nextUnanswered;
        highlightGroup(nextUnanswered);
      }
    }
  });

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
