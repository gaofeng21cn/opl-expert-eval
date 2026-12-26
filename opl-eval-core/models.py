"""Domain schemas, rubric/cases validation, deterministic HMAC blind arm ordering, and L2 export validation."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import re
from typing import Any

import yaml

from opl_eval_core.modules import (
    ALLOWED_DIALOGUE_ROLES,
    expand_rubric_preset,
    evaluate_condition,
    parse_stimulus_config,
    validate_condition,
)

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{2,31}$")
CASE_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
ARM_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
QUESTION_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")

RESERVED_SLUGS = frozenset(
    {
        "healthz",
        "_ops",
        "_core",
        "api",
        "admin",
        "auth",
        "assets",
        "static",
        "favicon.ico",
    }
)

SUPPORTED_QUESTION_TYPES = frozenset(
    {
        "single_choice",
        "multi_choice",
        "likert",
        "pairwise",
        "ranking",
        "text",
    }
)

PER_ARM_ALLOWED_TYPES = frozenset(
    {
        "single_choice",
        "multi_choice",
        "likert",
        "text",
    }
)

L2_SCHEMA_VERSION = "opl_eval_export.v1"


class ValidationError(ValueError):
    """Raised when rubric, cases, registry, or submission payload fails validation."""


def validate_slug(slug: str) -> str:
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise ValidationError(f"Invalid project slug {slug!r}: must match ^[a-z][a-z0-9-]{{2,31}}$")
    if slug in RESERVED_SLUGS or slug.startswith("_"):
        raise ValidationError(f"Slug {slug!r} conflicts with reserved system prefix")
    return slug


def parse_and_validate_rubric(yaml_text: str) -> dict[str, Any]:
    try:
        raw = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        raise ValidationError(f"Invalid rubric.yaml syntax: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValidationError("rubric.yaml root must be a mapping")

    raw, preset_id = expand_rubric_preset(raw)

    title = str(raw.get("title") or "").strip()
    if not title:
        raise ValidationError("rubric.yaml requires non-empty 'title'")

    rubric_version = str(raw.get("rubric_version") or "").strip()
    if not rubric_version:
        raise ValidationError("rubric.yaml requires non-empty 'rubric_version'")

    blind = bool(raw.get("blind", True))
    randomize_arms = bool(raw.get("randomize_arms", True))
    description = str(raw.get("description") or "").strip()
    stimulus = parse_stimulus_config(raw.get("stimulus"))

    def _normalize_options(opts_raw: Any, ctx_label: str) -> list[dict[str, str]]:
        if not isinstance(opts_raw, list) or len(opts_raw) < 2:
            raise ValidationError(f"{ctx_label} requires at least 2 options")
        norm_opts: list[dict[str, str]] = []
        seen_vals: set[str] = set()
        for opt in opts_raw:
            if isinstance(opt, dict):
                val = str(opt.get("value") or "").strip()
                lbl = str(opt.get("label") or val).strip()
            else:
                val = str(opt).strip()
                lbl = val
            if not val or val in seen_vals:
                raise ValidationError(f"{ctx_label} has empty or duplicate option value {val!r}")
            seen_vals.add(val)
            norm_opts.append({"value": val, "label": lbl})
        return norm_opts

    option_sets_raw = raw.get("option_sets") or {}
    if not isinstance(option_sets_raw, dict):
        raise ValidationError("rubric.yaml 'option_sets' must be a mapping")
    option_sets: dict[str, list[dict[str, str]]] = {}
    for set_name_raw, set_opts_raw in option_sets_raw.items():
        set_name = str(set_name_raw).strip()
        if not QUESTION_ID_RE.match(set_name):
            raise ValidationError(f"Invalid option_sets key {set_name!r}")
        option_sets[set_name] = _normalize_options(set_opts_raw, f"option_sets.{set_name}")

    questions_raw = raw.get("questions")
    if not isinstance(questions_raw, list) or not questions_raw:
        raise ValidationError("rubric.yaml requires a non-empty 'questions' list")

    seen_qids: set[str] = set()
    prior_by_id: dict[str, dict[str, Any]] = {}
    questions: list[dict[str, Any]] = []
    for idx, q in enumerate(questions_raw):
        if not isinstance(q, dict):
            raise ValidationError(f"Question #{idx + 1} must be an object")
        qid = str(q.get("id") or "").strip()
        if not QUESTION_ID_RE.match(qid):
            raise ValidationError(f"Question #{idx + 1} has invalid id {qid!r}")
        if qid in seen_qids:
            raise ValidationError(f"Duplicate question id {qid!r}")
        seen_qids.add(qid)

        qtype = str(q.get("type") or "").strip()
        if qtype not in SUPPORTED_QUESTION_TYPES:
            raise ValidationError(
                f"Question {qid!r} has unsupported type {qtype!r}; allowed: {sorted(SUPPORTED_QUESTION_TYPES)}"
            )

        scope = str(q.get("scope") or "case").strip()
        if scope not in ("case", "per_arm"):
            raise ValidationError(f"Question {qid!r} has invalid scope {scope!r}; allowed: ['case', 'per_arm']")
        if scope == "per_arm" and qtype not in PER_ARM_ALLOWED_TYPES:
            raise ValidationError(
                f"Question {qid!r} ({qtype}) cannot use scope='per_arm'; allowed types: {sorted(PER_ARM_ALLOWED_TYPES)}"
            )

        layout = str(q.get("layout") or "auto").strip()
        if layout not in ("auto", "matrix", "list"):
            raise ValidationError(f"Question {qid!r} has invalid layout {layout!r}; allowed: ['auto', 'matrix', 'list']")

        group_name = str(q.get("group") or "").strip()[:64]
        prompt = str(q.get("prompt") or q.get("label") or "").strip()
        if not prompt:
            raise ValidationError(f"Question {qid!r} requires non-empty 'prompt'")

        required = bool(q.get("required", True))
        show_if = validate_condition(
            q.get("show_if"),
            prior_by_id,
            scope,
            ctx_label=f"Question {qid!r}.show_if",
        )
        required_if = validate_condition(
            q.get("required_if"),
            prior_by_id,
            scope,
            ctx_label=f"Question {qid!r}.required_if",
        )
        norm_q: dict[str, Any] = {
            "id": qid,
            "type": qtype,
            "scope": scope,
            "group": group_name,
            "layout": layout,
            "prompt": prompt,
            "help_text": str(q.get("help_text") or "").strip(),
            "required": required,
            "show_if": show_if,
            "required_if": required_if,
        }

        if qtype in ("single_choice", "multi_choice"):
            options_ref = str(q.get("options_ref") or "").strip()
            if options_ref:
                if "options" in q and q["options"] is not None:
                    raise ValidationError(f"Question {qid!r} must not specify both 'options' and 'options_ref'")
                if options_ref not in option_sets:
                    raise ValidationError(
                        f"Question {qid!r} references unknown option_set {options_ref!r}"
                    )
                norm_opts = [dict(o) for o in option_sets[options_ref]]
                norm_q["options_ref"] = options_ref
            else:
                norm_opts = _normalize_options(q.get("options"), f"Question {qid!r} ({qtype})")
            norm_q["options"] = norm_opts
            if qtype == "multi_choice":
                norm_q["min_select"] = int(q.get("min_select", 1 if (required or required_if) else 0))
                norm_q["max_select"] = int(q.get("max_select", len(norm_opts)))

        elif qtype == "likert":
            min_v = int(q.get("min", 1))
            max_v = int(q.get("max", 5))
            if min_v >= max_v or (max_v - min_v) > 10:
                raise ValidationError(f"Question {qid!r} likert scale range [{min_v}, {max_v}] is invalid")
            anchors_raw = q.get("anchors") or {}
            if not isinstance(anchors_raw, dict):
                raise ValidationError(f"Question {qid!r} 'anchors' must be a mapping")
            norm_q["min"] = min_v
            norm_q["max"] = max_v
            norm_q["anchors"] = {str(k): str(v) for k, v in anchors_raw.items()}

        elif qtype == "pairwise":
            norm_q["allow_tie"] = bool(q.get("allow_tie", True))

        elif qtype == "ranking":
            pass

        elif qtype == "text":
            norm_q["max_length"] = int(q.get("max_length", 4000))
            norm_q["placeholder"] = str(q.get("placeholder") or "").strip()

        questions.append(norm_q)
        prior_by_id[qid] = norm_q

    assignment_raw = raw.get("assignment") or {}
    if not isinstance(assignment_raw, dict):
        raise ValidationError("rubric.yaml 'assignment' must be a mapping")
    assign_mode = str(assignment_raw.get("mode") or "all").strip()
    if assign_mode not in ("all", "subset"):
        raise ValidationError(f"assignment.mode must be 'all' or 'subset', got {assign_mode!r}")
    raters_per_case_raw = assignment_raw.get("raters_per_case")
    raters_per_case: int | None = None
    if assign_mode == "subset":
        if isinstance(raters_per_case_raw, bool) or not isinstance(raters_per_case_raw, int) or raters_per_case_raw < 1:
            raise ValidationError("assignment.raters_per_case must be a positive integer when mode='subset'")
        raters_per_case = raters_per_case_raw
    elif raters_per_case_raw is not None:
        if isinstance(raters_per_case_raw, bool) or not isinstance(raters_per_case_raw, int) or raters_per_case_raw < 1:
            raise ValidationError("assignment.raters_per_case must be a positive integer")
        raters_per_case = raters_per_case_raw

    sentinel_raw = assignment_raw.get("sentinel_case_ids") or []
    if not isinstance(sentinel_raw, list):
        raise ValidationError("assignment.sentinel_case_ids must be a list")
    sentinel_ids: list[str] = []
    for s in sentinel_raw:
        cid = str(s).strip()
        if not CASE_ID_RE.match(cid):
            raise ValidationError(f"Invalid sentinel case_id {cid!r}")
        if cid not in sentinel_ids:
            sentinel_ids.append(cid)

    min_dur_raw = assignment_raw.get("min_duration_ms", 5000)
    if isinstance(min_dur_raw, bool) or not isinstance(min_dur_raw, int) or not (0 <= min_dur_raw <= 600_000):
        raise ValidationError("assignment.min_duration_ms must be an integer within [0, 600000]")

    assignment = {
        "mode": assign_mode,
        "raters_per_case": raters_per_case,
        "stratify_by_group": bool(assignment_raw.get("stratify_by_group", False)),
        "randomize_case_order": bool(assignment_raw.get("randomize_case_order", False)),
        "sentinel_case_ids": sentinel_ids,
        "min_duration_ms": min_dur_raw,
    }

    out_rubric: dict[str, Any] = {
        "title": title,
        "description": description,
        "rubric_version": rubric_version,
        "blind": blind,
        "randomize_arms": randomize_arms,
        "stimulus": stimulus,
        "assignment": assignment,
        "questions": questions,
    }
    if preset_id:
        out_rubric["preset"] = preset_id
    if option_sets:
        out_rubric["option_sets"] = option_sets
    return out_rubric


def _validate_media_keys(raw_keys: Any, ctx_label: str) -> list[str]:
    if raw_keys is None:
        return []
    if not isinstance(raw_keys, list) or any(not isinstance(k, str) for k in raw_keys):
        raise ValidationError(f"{ctx_label} 'media_keys' must be list of strings")
    cleaned: list[str] = []
    for raw in raw_keys:
        k = raw.strip()
        if not k:
            continue
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in k) or "\\" in k:
            raise ValidationError(f"{ctx_label} contains unsafe media key {k!r}")
        lower = k.lower()
        if "://" in k:
            if not lower.startswith("https://"):
                raise ValidationError(f"{ctx_label} only allows https:// external media URLs, got {k!r}")
        elif lower.startswith(("javascript:", "data:", "vbscript:", "file:", "http:")):
            raise ValidationError(f"{ctx_label} rejects unsafe media scheme in {k!r}")
        else:
            if "?" in k or "#" in k:
                raise ValidationError(f"{ctx_label} relative media key must not contain '?' or '#': {k!r}")
            if any(seg in (".", "..") for seg in k.lstrip("/").split("/")):
                raise ValidationError(f"{ctx_label} relative media key must not traverse paths: {k!r}")
        cleaned.append(k)
    return cleaned


def _validate_messages(raw_messages: Any, ctx_label: str) -> list[dict[str, str]]:
    if raw_messages is None:
        return []
    if not isinstance(raw_messages, list):
        raise ValidationError(f"{ctx_label} 'messages' must be a list")
    cleaned: list[dict[str, str]] = []
    for idx, msg in enumerate(raw_messages):
        if not isinstance(msg, dict):
            raise ValidationError(f"{ctx_label} messages[{idx}] must be an object")
        role = str(msg.get("role") or "").strip().lower()
        if role not in ALLOWED_DIALOGUE_ROLES:
            raise ValidationError(
                f"{ctx_label} messages[{idx}] invalid role {role!r}; allowed: {sorted(ALLOWED_DIALOGUE_ROLES)}"
            )
        content_md = str(msg.get("content_md") or msg.get("content") or "").strip()
        if not content_md:
            raise ValidationError(f"{ctx_label} messages[{idx}] requires non-empty 'content_md'")
        cleaned.append(
            {
                "role": role,
                "role_label": str(msg.get("label") or ALLOWED_DIALOGUE_ROLES[role]).strip()[:32],
                "content_md": content_md,
            }
        )
    return cleaned


def _validate_metadata(raw_meta: Any, ctx_label: str) -> dict[str, str]:
    if raw_meta is None:
        return {}
    if not isinstance(raw_meta, dict):
        raise ValidationError(f"{ctx_label} 'metadata' must be a mapping")
    if len(raw_meta) > 12:
        raise ValidationError(f"{ctx_label} 'metadata' supports at most 12 entries")
    out: dict[str, str] = {}
    for k, v in raw_meta.items():
        sk = str(k).strip()[:32]
        sv = "" if v is None else str(v).strip()[:80]
        if sk and sv:
            out[sk] = sv
    return out


def parse_and_validate_cases(jsonl_text: str) -> list[dict[str, Any]]:
    lines = [ln.strip() for ln in jsonl_text.splitlines() if ln.strip()]
    if not lines:
        raise ValidationError("cases.jsonl must contain at least one non-empty JSON line")

    cases: list[dict[str, Any]] = []
    seen_cases: set[str] = set()
    for line_no, line in enumerate(lines, start=1):
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValidationError(f"cases.jsonl line {line_no} invalid JSON: {exc}") from exc
        if not isinstance(obj, dict):
            raise ValidationError(f"cases.jsonl line {line_no} must be a JSON object")

        case_id = str(obj.get("case_id") or "").strip()
        if not CASE_ID_RE.match(case_id):
            raise ValidationError(f"cases.jsonl line {line_no} invalid case_id {case_id!r}")
        if case_id in seen_cases:
            raise ValidationError(f"cases.jsonl duplicate case_id {case_id!r}")
        seen_cases.add(case_id)

        prompt_md = str(obj.get("prompt_md") or "").strip()
        case_messages = _validate_messages(obj.get("messages"), f"Case {case_id!r}")
        if not prompt_md and not case_messages:
            raise ValidationError(f"Case {case_id!r} requires non-empty 'prompt_md' or 'messages'")
        if not prompt_md and case_messages:
            prompt_md = case_messages[0]["content_md"]

        reference_md = str(obj.get("reference_md") or "").strip()
        metadata = _validate_metadata(obj.get("metadata"), f"Case {case_id!r}")
        case_media_keys = _validate_media_keys(obj.get("media_keys"), f"Case {case_id!r}")

        outputs_raw = obj.get("outputs")
        if not isinstance(outputs_raw, list) or not outputs_raw:
            raise ValidationError(f"Case {case_id!r} requires non-empty 'outputs' list")

        seen_arms: set[str] = set()
        outputs: list[dict[str, Any]] = []
        for arm in outputs_raw:
            if not isinstance(arm, dict):
                raise ValidationError(f"Case {case_id!r} output item must be an object")
            arm_id = str(arm.get("arm_id") or "").strip()
            if not ARM_ID_RE.match(arm_id) or arm_id == "tie" or arm_id.startswith("slot_"):
                raise ValidationError(f"Case {case_id!r} invalid or reserved arm_id {arm_id!r}")
            if arm_id in seen_arms:
                raise ValidationError(f"Case {case_id!r} duplicate arm_id {arm_id!r}")
            seen_arms.add(arm_id)
            arm_messages = _validate_messages(arm.get("messages"), f"Case {case_id!r} arm {arm_id!r}")
            content_md = str(arm.get("content_md") or "").strip()
            if not content_md and not arm_messages:
                raise ValidationError(f"Case {case_id!r} arm {arm_id!r} requires non-empty 'content_md' or 'messages'")
            if not content_md and arm_messages:
                content_md = arm_messages[0]["content_md"]
            arm_title = str(arm.get("title") or "").strip()[:64]
            media_keys = _validate_media_keys(arm.get("media_keys"), f"Case {case_id!r} arm {arm_id!r}")
            arm_obj: dict[str, Any] = {
                "arm_id": arm_id,
                "content_md": content_md,
                "media_keys": media_keys,
            }
            if arm_title:
                arm_obj["title"] = arm_title
            if arm_messages:
                arm_obj["messages"] = arm_messages
            outputs.append(arm_obj)

        tags_raw = obj.get("tags") or []
        if not isinstance(tags_raw, list):
            raise ValidationError(f"Case {case_id!r} 'tags' must be a list")

        case_obj: dict[str, Any] = {
            "case_id": case_id,
            "prompt_md": prompt_md,
            "media_keys": case_media_keys,
            "outputs": outputs,
            "tags": [str(t).strip() for t in tags_raw if str(t).strip()],
        }
        if case_messages:
            case_obj["messages"] = case_messages
        if reference_md:
            case_obj["reference_md"] = reference_md
        if metadata:
            case_obj["metadata"] = metadata
        cases.append(case_obj)
    return cases


def compute_arm_order(
    project_salt: str,
    case_id: str,
    rater_anon_id: str,
    arm_ids: list[str],
    randomize: bool = True,
) -> list[str]:
    """Deterministically permute candidate arms via HMAC-SHA256(project_salt, f'{case_id}:{rater_anon_id}')."""
    if not randomize or len(arm_ids) <= 1:
        return list(arm_ids)

    salt_bytes = project_salt.encode("utf-8")
    base_msg = f"{case_id}:{rater_anon_id}".encode("utf-8")
    base_digest = hmac.new(salt_bytes, base_msg, hashlib.sha256).digest()
    if len(arm_ids) == 2:
        if base_digest[0] & 1:
            return [arm_ids[1], arm_ids[0]]
        return [arm_ids[0], arm_ids[1]]

    scored = [
        (
            hmac.new(salt_bytes, f"{case_id}:{rater_anon_id}:{idx}".encode("utf-8"), hashlib.sha256).digest(),
            idx,
            arm_id,
        )
        for idx, arm_id in enumerate(arm_ids)
    ]
    scored.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in scored]


def _resolve_slot_or_arm(token: str, arm_order: list[str]) -> str:
    if token.startswith("slot_"):
        idx_str = token[len("slot_") :]
        if idx_str.isdigit():
            idx = int(idx_str)
            if 0 <= idx < len(arm_order):
                return arm_order[idx]
        raise ValidationError(f"Invalid blind slot reference {token!r}")
    if token in arm_order:
        return token
    raise ValidationError(f"Unknown arm choice {token!r}")


def compute_case_order(
    project_salt: str,
    rater_anon_id: str,
    case_ids: list[str],
    randomize: bool = False,
) -> list[str]:
    """Deterministically order case_ids for a rater via HMAC-SHA256 when randomize=True."""
    if not randomize or len(case_ids) <= 1:
        return list(case_ids)
    salt_bytes = project_salt.encode("utf-8")
    scored = [
        (
            hmac.new(salt_bytes, f"case_order:{rater_anon_id}:{cid}".encode("utf-8"), hashlib.sha256).digest(),
            idx,
            cid,
        )
        for idx, cid in enumerate(case_ids)
    ]
    scored.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in scored]


def compute_subset_assignments(
    project_salt: str,
    case_ids: list[str],
    raters: list[dict[str, str]],
    *,
    raters_per_case: int,
    stratify_by_group: bool = False,
    sentinel_case_ids: list[str] | tuple[str, ...] = (),
) -> dict[str, list[str]]:
    """Assign each case to k distinct raters with balanced load and optional group stratification.

    Returns {rater_anon_id: [case_id, ...]}.
    """
    active_raters = [r for r in raters if r.get("rater_anon_id")]
    out: dict[str, list[str]] = {str(r["rater_anon_id"]): [] for r in active_raters}
    if not active_raters or not case_ids:
        return out

    rater_group = {str(r["rater_anon_id"]): str(r.get("group") or "").strip() for r in active_raters}
    rater_ids = sorted(out.keys())
    load: dict[str, int] = {rid: 0 for rid in rater_ids}
    sentinel_set = set(sentinel_case_ids)
    target_k = min(max(1, int(raters_per_case)), len(rater_ids))
    salt_bytes = project_salt.encode("utf-8")

    def tie_key(cid: str, rid: str) -> bytes:
        return hmac.new(salt_bytes, f"assign:{cid}:{rid}".encode("utf-8"), hashlib.sha256).digest()

    distinct_groups = sorted({g for g in rater_group.values() if g})
    use_strata = bool(stratify_by_group and len(distinct_groups) >= 2)

    # Sentinels are assigned to every active rater so IRR / QC anchors have full overlap.
    non_sentinels: list[str] = []
    for cid in case_ids:
        if cid in sentinel_set:
            for rid in rater_ids:
                out[rid].append(cid)
                load[rid] += 1
        else:
            non_sentinels.append(cid)

    for cid in non_sentinels:
        chosen: list[str] = []
        chosen_set: set[str] = set()
        if use_strata:
            groups_present = sorted({rater_group[rid] for rid in rater_ids})
            # Rotate starting stratum deterministically per case so groups stay evenly balanced
            g_offset = hmac.new(salt_bytes, f"strata:{cid}".encode("utf-8"), hashlib.sha256).digest()[0]
            ordered_groups = groups_present[g_offset % len(groups_present) :] + groups_present[: g_offset % len(groups_present)]
            for grp in ordered_groups:
                if len(chosen) >= target_k:
                    break
                cands = [rid for rid in rater_ids if rater_group[rid] == grp and rid not in chosen_set]
                if not cands:
                    continue
                cands.sort(key=lambda rid: (load[rid], tie_key(cid, rid), rid))
                pick = cands[0]
                chosen.append(pick)
                chosen_set.add(pick)
        if len(chosen) < target_k:
            rem = [rid for rid in rater_ids if rid not in chosen_set]
            rem.sort(key=lambda rid: (load[rid], tie_key(cid, rid), rid))
            chosen.extend(rem[: target_k - len(chosen)])
        for rid in chosen:
            out[rid].append(cid)
            load[rid] += 1

    return out


def _validate_scalar_answer(
    q: dict[str, Any],
    val: Any,
    ctx_suffix: str = "",
    *,
    required_override: bool | None = None,
) -> Any:
    qid = f"{q['id']}{ctx_suffix}"
    qtype = q["type"]
    required = bool(q.get("required", True)) if required_override is None else bool(required_override)

    if qtype == "single_choice":
        allowed = {opt["value"] for opt in q["options"]}
        if val is None or val == "":
            if required:
                raise ValidationError(f"Question {qid!r} is required")
            return None
        sval = str(val)
        if sval not in allowed:
            raise ValidationError(f"Question {qid!r} value {sval!r} not in allowed options")
        return sval

    if qtype == "multi_choice":
        allowed = {opt["value"] for opt in q["options"]}
        if val is None:
            items: list[str] = []
        elif isinstance(val, list):
            items = [str(x) for x in val]
        else:
            raise ValidationError(f"Question {qid!r} expects a list of selected values")
        deduped: list[str] = []
        for item in items:
            if item not in allowed:
                raise ValidationError(f"Question {qid!r} option {item!r} is not valid")
            if item not in deduped:
                deduped.append(item)
        min_sel = int(q.get("min_select", 1 if required else 0))
        if not required and q.get("required_if"):
            min_sel = 0
        max_sel = int(q.get("max_select", len(allowed)))
        if required and len(deduped) < max(1, min_sel):
            raise ValidationError(f"Question {qid!r} requires at least {max(1, min_sel)} selection(s)")
        if len(deduped) < min_sel or len(deduped) > max_sel:
            raise ValidationError(f"Question {qid!r} selection count must be within [{min_sel}, {max_sel}]")
        return deduped

    if qtype == "likert":
        if val is None or val == "":
            if required:
                raise ValidationError(f"Question {qid!r} is required")
            return None
        if isinstance(val, bool):
            raise ValidationError(f"Question {qid!r} likert score must be an integer")
        try:
            ival = int(val)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"Question {qid!r} likert score must be an integer") from exc
        if not (int(q["min"]) <= ival <= int(q["max"])):
            raise ValidationError(f"Question {qid!r} score {ival} out of range [{q['min']}, {q['max']}]")
        return ival

    if qtype == "text":
        sval = "" if val is None else str(val).strip()
        if required and not sval:
            raise ValidationError(f"Question {qid!r} text rationale is required")
        max_len = int(q.get("max_length", 4000))
        if len(sval) > max_len:
            raise ValidationError(f"Question {qid!r} exceeds max_length {max_len}")
        return sval

    raise ValidationError(f"Unsupported scalar question type {qtype!r}")


def validate_and_canonicalize_responses(
    rubric: dict[str, Any],
    arm_order: list[str],
    raw_responses: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(raw_responses, dict):
        raise ValidationError("responses must be a JSON object")

    canonical: dict[str, Any] = {}
    for q in rubric["questions"]:
        qid = q["id"]
        qtype = q["type"]
        scope = q.get("scope", "case")
        base_required = bool(q.get("required", True))
        show_if = q.get("show_if")
        required_if = q.get("required_if")
        val = raw_responses.get(qid)

        if scope == "per_arm":
            if val is None:
                raw_arm_map: dict[str, Any] = {}
            elif isinstance(val, dict):
                raw_arm_map = val
            else:
                raise ValidationError(f"Question {qid!r} (scope='per_arm') expects a mapping keyed by arm/slot")

            resolved_inputs: dict[str, Any] = {}
            for raw_key, raw_item in raw_arm_map.items():
                arm_id = _resolve_slot_or_arm(str(raw_key).strip(), arm_order)
                if arm_id in resolved_inputs:
                    raise ValidationError(f"Question {qid!r} contains duplicate entry for arm {arm_id!r}")
                resolved_inputs[arm_id] = raw_item

            per_arm_out: dict[str, Any] = {}
            for arm_id in arm_order:
                is_visible = evaluate_condition(show_if, canonical, arm_key=arm_id)
                if not is_visible:
                    per_arm_out[arm_id] = "" if qtype == "text" else None
                    continue
                eff_required = base_required or (
                    bool(required_if) and evaluate_condition(required_if, canonical, arm_key=arm_id)
                )
                per_arm_out[arm_id] = _validate_scalar_answer(
                    q,
                    resolved_inputs.get(arm_id),
                    ctx_suffix=f"[{arm_id}]",
                    required_override=eff_required,
                )
            canonical[qid] = per_arm_out
            continue

        is_visible = evaluate_condition(show_if, canonical)
        if not is_visible:
            canonical[qid] = "" if qtype == "text" else ([] if qtype == "ranking" else None)
            continue

        eff_required = base_required or (bool(required_if) and evaluate_condition(required_if, canonical))

        if qtype in PER_ARM_ALLOWED_TYPES:
            canonical[qid] = _validate_scalar_answer(q, val, required_override=eff_required)

        elif qtype == "pairwise":
            if len(arm_order) < 2:
                raise ValidationError(f"Question {qid!r} pairwise requires at least 2 candidate outputs")
            if val is None or val == "":
                if eff_required:
                    raise ValidationError(f"Question {qid!r} is required")
                canonical[qid] = None
                continue
            sval = str(val).strip()
            if sval == "tie":
                if not q.get("allow_tie", True):
                    raise ValidationError(f"Question {qid!r} does not allow tie")
                canonical[qid] = "tie"
            else:
                canonical[qid] = _resolve_slot_or_arm(sval, arm_order)

        elif qtype == "ranking":
            if val is None or val == []:
                if eff_required:
                    raise ValidationError(f"Question {qid!r} ranking is required")
                canonical[qid] = []
                continue
            if not isinstance(val, list) or len(val) != len(arm_order):
                raise ValidationError(f"Question {qid!r} ranking must rank all {len(arm_order)} outputs")
            resolved = [_resolve_slot_or_arm(str(item).strip(), arm_order) for item in val]
            if len(set(resolved)) != len(arm_order):
                raise ValidationError(f"Question {qid!r} ranking contains duplicate outputs")
            canonical[qid] = resolved

    return canonical


def blind_responses_for_rater_view(
    rubric: dict[str, Any],
    arm_order: list[str],
    canonical_responses: dict[str, Any],
) -> dict[str, Any]:
    """Convert canonical arm_ids back into slot_0/slot_1 references matching display_outputs."""
    arm_to_slot = {arm_id: f"slot_{idx}" for idx, arm_id in enumerate(arm_order)}
    out: dict[str, Any] = {}
    q_by_id = {q["id"]: q for q in rubric["questions"]}
    for qid, val in canonical_responses.items():
        q = q_by_id.get(qid)
        if not q or val is None:
            out[qid] = val
            continue
        if q.get("scope") == "per_arm" and isinstance(val, dict):
            mapped: dict[str, Any] = {}
            for arm_id, arm_val in val.items():
                slot_key = arm_to_slot.get(str(arm_id))
                if slot_key is not None:
                    mapped[slot_key] = arm_val
            out[qid] = mapped
        elif q["type"] == "pairwise":
            out[qid] = "tie" if val == "tie" else arm_to_slot.get(str(val), val)
        elif q["type"] == "ranking" and isinstance(val, list):
            out[qid] = [arm_to_slot.get(str(item), item) for item in val]
        else:
            out[qid] = val
    return out


def validate_l2_export_record(record: dict[str, Any]) -> None:
    required_keys = (
        "schema_version",
        "project_slug",
        "rubric_version",
        "case_id",
        "rater_anon_id",
        "arm_order",
        "responses",
        "duration_ms",
        "submitted_at",
    )
    for key in required_keys:
        if key not in record:
            raise ValidationError(f"L2 export record missing required field {key!r}")

    if record["schema_version"] != L2_SCHEMA_VERSION:
        raise ValidationError(f"Invalid schema_version {record['schema_version']!r}")
    validate_slug(str(record["project_slug"]))
    if not str(record["rubric_version"]).strip():
        raise ValidationError("Empty rubric_version in L2 export record")
    if not CASE_ID_RE.match(str(record["case_id"])):
        raise ValidationError(f"Invalid case_id {record['case_id']!r} in L2 export record")
    if not str(record["rater_anon_id"]).strip():
        raise ValidationError("Empty rater_anon_id in L2 export record")
    if not isinstance(record["arm_order"], list) or not record["arm_order"]:
        raise ValidationError("arm_order must be a non-empty list")
    if not isinstance(record["responses"], dict):
        raise ValidationError("responses must be an object")
    dur = record["duration_ms"]
    if isinstance(dur, bool) or not isinstance(dur, int) or dur <= 0:
        raise ValidationError(f"duration_ms must be a positive integer, got {dur!r}")
    ts = str(record["submitted_at"])
    try:
        dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"Invalid ISO8601 submitted_at {ts!r}") from exc
