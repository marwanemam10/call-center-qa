#!/usr/bin/env python3
"""Validate raqeeb_kb.yaml.

Usage:
    python validate_kb.py raqeeb_kb.yaml
    python validate_kb.py raqeeb_kb.yaml --db-categories db_categories.txt   # one category_id per line

Exit code 0 = no errors (warnings are allowed), 1 = errors found.
"""
import argparse
import re
import sys

import yaml

STATUSES = {"verified", "general", "assumed"}
PHONE_MODES = {"never", "when_action", "always"}
VERIFICATION_PROFILES = {"standard", "lost_card_override"}
CATEGORY_ID_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--db-categories", help="text file, one category_id per line")
    args = parser.parse_args()

    with open(args.path, encoding="utf-8") as f:
        kb = yaml.safe_load(f)

    errors, warnings = [], []
    err = errors.append
    warn = warnings.append
    seen_ids = {}

    def register(item_id, where):
        if not item_id:
            err(f"{where}: missing id")
            return
        if item_id in seen_ids:
            err(f"duplicate id {item_id!r} ({where} and {seen_ids[item_id]})")
        seen_ids[item_id] = where

    for key in ("kb_version", "doc_name", "global_source_section", "severity_policy", "global_steps", "categories"):
        if key not in kb:
            err(f"missing top-level key: {key}")
    if errors:
        report(errors, warnings, kb)
        sys.exit(1)

    policy = kb["severity_policy"]
    for level in ("critical", "major", "minor"):
        if level not in policy or not isinstance(policy[level].get("weight"), int):
            err(f"severity_policy.{level} needs an integer weight")
    levels = set(policy)

    def check_status(item, where):
        status = item.get("status")
        if status not in STATUSES:
            err(f"{where}: status must be one of {sorted(STATUSES)} (got {status!r})")
        elif status != "verified":
            warn(f"{where}: status={status} (excluded or pending review)")

    def check_src(item, where):
        if "src_q" not in item:
            err(f"{where}: missing src_q (use null only for cross-cutting rules)")
            return
        q = item["src_q"]
        if q is None:
            return
        vals = q if isinstance(q, list) else [q]
        if not vals or not all(isinstance(v, int) and v >= 1 for v in vals):
            err(f"{where}: src_q must be a positive int, a list of ints, or null (got {q!r})")

    def check_step(step, where):
        register(step.get("id"), where)
        if not step.get("text_ar"):
            err(f"{where}: missing text_ar")
        if step.get("severity") not in levels:
            err(f"{where}: severity must be one of {sorted(levels)} (got {step.get('severity')!r})")
        if "order" in step and not isinstance(step["order"], int):
            err(f"{where}: order must be an integer")
        if step.get("order_matters") and "order" not in step and "position" not in step:
            warn(f"{where}: order_matters=true but no order/position given")
        if step.get("mandatory") is False and not step.get("applies_when"):
            err(f"{where}: optional step needs applies_when")
        sub_ids = set()
        for sub in step.get("sub_items", []):
            if not sub.get("id") or not sub.get("text_ar"):
                err(f"{where}: sub_item needs id and text_ar")
            elif sub["id"] in sub_ids:
                err(f"{where}: duplicate sub_item id {sub['id']!r}")
            sub_ids.add(sub.get("id"))
        check_status(step, where)
        check_src(step, where)

    def check_pitfall(pit, where):
        register(pit.get("id"), where)
        if not pit.get("text_ar") and not pit.get("ar"):
            err(f"{where}: missing text")
        if pit.get("severity") not in levels:
            err(f"{where}: bad severity {pit.get('severity')!r}")
        check_status(pit, where)
        check_src(pit, where)

    global_step_ids = set()
    for step in kb["global_steps"]:
        check_step(step, f"global_steps/{step.get('id')}")
        global_step_ids.add(step.get("id"))
    for pit in kb.get("global_pitfalls", []):
        check_pitfall(pit, f"global_pitfalls/{pit.get('id')}")

    category_ids = []
    step_ids_all = set()
    for cat in kb["categories"]:
        cid = cat.get("category_id")
        where = f"category {cid}"
        if not cid or not CATEGORY_ID_RE.match(cid):
            err(f"{where}: category_id must be UPPER_SNAKE_CASE")
        elif cid in category_ids:
            err(f"duplicate category_id {cid}")
        category_ids.append(cid)
        for field in ("group", "name_ar", "name_en", "source_section"):
            if not cat.get(field):
                err(f"{where}: missing {field}")
        if not cat.get("aliases"):
            err(f"{where}: aliases must be a non-empty list")
        if cat.get("registered_phone_required") not in PHONE_MODES:
            err(f"{where}: registered_phone_required must be one of {sorted(PHONE_MODES)}")
        if cat.get("verification_profile") not in VERIFICATION_PROFILES:
            err(f"{where}: verification_profile must be one of {sorted(VERIFICATION_PROFILES)}")
        if cat.get("verification_profile") == "lost_card_override" and not cat.get("overrides"):
            err(f"{where}: lost_card_override needs an overrides list")
        for ov in cat.get("overrides", []):
            if ov.get("global_step") not in global_step_ids:
                err(f"{where}: override references unknown global step {ov.get('global_step')!r}")
        if "required_steps" not in cat:
            err(f"{where}: missing required_steps (use [] if none)")
        for step in cat.get("required_steps", []):
            check_step(step, f"{cid}/{step.get('id')}")
            step_ids_all.add(step.get("id"))
        for fact in cat.get("facts", []):
            fwhere = f"{cid}/{fact.get('id')}"
            register(fact.get("id"), fwhere)
            if not fact.get("ar"):
                err(f"{fwhere}: missing ar")
            check_status(fact, fwhere)
            check_src(fact, fwhere)
        if not cat.get("facts") and not cat.get("required_steps"):
            err(f"{where}: needs at least one fact or required step")
        for pit in cat.get("pitfalls", []):
            check_pitfall(pit, f"{cid}/{pit.get('id')}")
            step_ids_all.add(pit.get("id"))

    for pit in kb.get("global_pitfalls", []):
        for ref in pit.get("not_applicable_for", []):
            if ref not in step_ids_all:
                err(f"global pitfall {pit.get('id')}: unknown step in not_applicable_for: {ref!r}")

    def src_range_check(items, sq, where):
        keys = set((sq or {}).keys())
        if not keys:
            err(f"{where}: source_questions missing or empty")
            return
        for it in items:
            q = it.get("src_q")
            if q is None:
                continue
            for n in (q if isinstance(q, list) else [q]):
                if n not in keys:
                    err(f"{where}/{it.get('id')}: src_q {n} not found in source_questions")

    src_range_check(kb["global_steps"] + kb.get("global_pitfalls", []),
                    kb.get("global_source_questions"), "global")
    for cat in kb["categories"]:
        src_range_check(cat.get("required_steps", []) + cat.get("facts", []) + cat.get("pitfalls", []),
                        cat.get("source_questions"), f"category {cat.get('category_id')}")

    for item in kb.get("open_items", []):
        register(item.get("id"), f"open_items/{item.get('id')}")
        if not item.get("text_ar"):
            err(f"open item {item.get('id')}: missing text_ar")

    if args.db_categories:
        with open(args.db_categories, encoding="utf-8") as f:
            db = {line.strip() for line in f if line.strip()}
        for cid in category_ids:
            if cid not in db:
                err(f"category {cid} not found in DB category list")
        for cid in sorted(db - set(category_ids)):
            warn(f"DB category {cid} has no SOP in the KB")

    report(errors, warnings, kb)
    sys.exit(1 if errors else 0)


def report(errors, warnings, kb):
    cats = kb.get("categories", [])
    n_steps = sum(len(c.get("required_steps", [])) for c in cats)
    n_facts = sum(len(c.get("facts", [])) for c in cats)
    print(f"KB {kb.get('kb_version')}: {len(cats)} categories, "
          f"{len(kb.get('global_steps', []))} global steps, {n_steps} category steps, {n_facts} facts, "
          f"{len(kb.get('open_items', []))} open items")
    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print("RESULT:", "FAILED" if errors else "OK", f"({len(errors)} errors, {len(warnings)} warnings)")


if __name__ == "__main__":
    main()
