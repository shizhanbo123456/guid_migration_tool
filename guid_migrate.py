#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Unity GUID 迁移工具
==================
将 Tuanjie 引擎的 41 字节 Base64 GUID 迁移为标准 Unity 32-hex(128-bit) GUID。

前提：项目已设为 Force Text (Edit > Project Settings > Editor > Asset Serialization > Mode)。

工作流：
  1) scan    : 只扫描、构建 old_guid -> new_guid 映射表 + 检测重复/孤儿 GUID，不改动任何文件。
  2) replace : 基于映射表全局替换 guid: 令牌（需先 scan 生成 mapping.json）。
  3) verify  : 替换后重新扫描，校验无残留旧 GUID、引用均有定义、无重复新 GUID。

⚠️ 运行前必须用真实 .meta 校准 OLD_GUID_PATTERN（长度/字符集/是否含前缀或 padding）。
   默认按"41 字符 Base64 字母"近似匹配，仅为占位，实际项目务必调整。
"""

import argparse
import json
import os
import re
import secrets
import hashlib
import sys

# ----------------------------- 配置区（运行前请校准） -----------------------------
ASSET_EXTENSIONS = {
    ".meta", ".unity", ".prefab", ".asset", ".mat",
    ".anim", ".controller", ".overridecontroller", ".playable",
    ".mask", ".physicsmaterial", ".physicsmaterial2d", ".rendertexture",
    ".lightingdata", ".navmesh",
}
EXCLUDE_DIRS = {"Library", "Temp", "obj", "Logs", "Build", ".git", ".vs", "Packages"}

# Tuanjie GUID：默认 41 字符 Base64。请用真实 .meta 校验后修改！
OLD_GUID_PATTERN = r"[A-Za-z0-9+/]{41}"
# 标准 Unity GUID：32 hex。用于碰撞检测，避免新 GUID 与项目已有 32-hex 冲突。
STD_GUID_PATTERN = r"[0-9a-f]{32}"


def iter_target_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d.lower() not in EXCLUDE_DIRS]
        for fn in filenames:
            ext = os.path.splitext(fn)[1].lower()
            if ext in ASSET_EXTENSIONS:
                yield os.path.join(dirpath, fn)


def scan(root, old_pattern=OLD_GUID_PATTERN, std_pattern=STD_GUID_PATTERN):
    old_re = re.compile(r"guid:\s*(" + old_pattern + r")")
    std_re = re.compile(r"guid:\s*(" + std_pattern + r")")
    def_sites = {}   # old_guid -> [meta paths]
    ref_sites = {}   # old_guid -> [asset paths]
    std_guids = set()
    file_count = 0
    for path in iter_target_files(root):
        file_count += 1
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception as e:
            print(f"[warn] 读取失败跳过 {path}: {e}", file=sys.stderr)
            continue
        is_meta = path.lower().endswith(".meta")
        for m in std_re.finditer(content):
            std_guids.add(m.group(1))
        for m in old_re.finditer(content):
            g = m.group(1)
            if is_meta:
                def_sites.setdefault(g, []).append(path)
            else:
                ref_sites.setdefault(g, []).append(path)
    return def_sites, ref_sites, std_guids, file_count


def generate_new_guid(used, deterministic, old):
    if deterministic:
        cand = hashlib.sha256(old.encode("utf-8")).digest()[:16].hex()
        while cand in used:
            cand = secrets.token_hex(16)
    else:
        cand = secrets.token_hex(16)
        while cand in used:
            cand = secrets.token_hex(16)
    return cand


def build_mapping(def_sites, ref_sites, std_guids, deterministic=False):
    mapping = {}
    used = set(std_guids)
    for old in sorted(set(def_sites) | set(ref_sites)):
        new = generate_new_guid(used, deterministic, old)
        used.add(new)
        mapping[old] = new
    return mapping


def analyze(def_sites, ref_sites, mapping):
    records = []
    for old in sorted(mapping):
        defs = def_sites.get(old, [])
        refs = ref_sites.get(old, [])
        flags = []
        if len(defs) > 1:
            flags.append("DUPLICATE_DEF")
        if len(defs) == 0:
            flags.append("ORPHAN")
        records.append({
            "old": old,
            "new": mapping[old],
            "def_sites": defs,
            "ref_sites": sorted(set(refs)),
            "flags": flags,
        })
    return records


def cmd_scan(args):
    old_re = args.old_pattern or OLD_GUID_PATTERN
    std_re = args.std_pattern or STD_GUID_PATTERN
    def_sites, ref_sites, std_guids, file_count = scan(args.root, old_re, std_re)
    mapping = build_mapping(def_sites, ref_sites, std_guids, args.deterministic)
    records = analyze(def_sites, ref_sites, mapping)
    dup = [r for r in records if "DUPLICATE_DEF" in r["flags"]]
    orph = [r for r in records if "ORPHAN" in r["flags"]]
    def_count = sum(1 for r in records if r["def_sites"])
    summary = {
        "root": os.path.abspath(args.root),
        "file_count": file_count,
        "old_guid_count": len(mapping),
        "def_count": def_count,
        "orphan_count": len(orph),
        "duplicate_def": len(dup),
        "new_guid_unique": len(set(mapping.values())) == len(mapping),
        "collision_with_std": bool(set(mapping.values()) & std_guids),
        "deterministic": args.deterministic,
        "old_pattern": old_re,
        "std_pattern": std_re,
    }
    out = {"config": {"old_pattern": old_re, "std_pattern": std_re, "deterministic": args.deterministic},
           "summary": summary, "mapping": mapping, "records": records}
    with open(args.mapping, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    lines = []
    lines.append("=== Unity GUID 迁移扫描报告 ===")
    lines.append(f"扫描根目录 : {summary['root']}")
    lines.append(f"扫描文件数 : {file_count}")
    lines.append(f"旧 GUID 总数 : {summary['old_guid_count']}")
    lines.append(f"  - 有 .meta 定义 : {def_count}")
    lines.append(f"  - 仅被引用(孤儿) : {len(orph)}")
    lines.append(f"重复定义(DUPLICATE_DEF) : {len(dup)}")
    lines.append(f"新 GUID 唯一 : {summary['new_guid_unique']}")
    lines.append(f"新 GUID 与现有32-hex冲突 : {summary['collision_with_std']}")
    lines.append(f"匹配模式 OLD_GUID_PATTERN = {old_re}")
    lines.append(f"(若检测到的旧 GUID 数量与预期不符，请先用真实 .meta 校准该模式)")
    if dup:
        lines.append("--- 重复定义清单(需人工去重) ---")
        for r in dup:
            lines.append(f"  {r['old']} -> {len(r['def_sites'])} 个 .meta: {r['def_sites']}")
    if orph:
        lines.append("--- 孤儿 GUID 清单(必须恢复对应 .meta) ---")
        for r in orph:
            lines.append(f"  {r['old']} 被引用 {len(r['ref_sites'])} 处: {r['ref_sites']}")
    lines.append(f"\n映射表已写入: {os.path.abspath(args.mapping)}")
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("[scan] 未改动任何文件。确认报告无误后执行 replace。")


def cmd_replace(args):
    with open(args.mapping, "r", encoding="utf-8") as f:
        data = json.load(f)
    mapping = data.get("mapping", {})
    if not mapping:
        print("[replace] 映射表为空，无需替换。")
        return
    old_keys = list(mapping.keys())
    old_keys.sort(key=len, reverse=True)
    alt = re.compile(r"(guid:\s*)(" + "|".join(re.escape(o) for o in old_keys) + r")")

    def repl(m):
        return m.group(1) + mapping[m.group(2)]

    changed = 0
    total = 0
    for path in iter_target_files(args.root):
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        new_content, n = alt.subn(repl, content)
        if n:
            if not args.dry_run:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new_content)
            changed += 1
            total += n
            if args.verbose:
                print(f"  替换 {path}: {n} 处")
    if args.dry_run:
        print(f"[replace --dry-run] 将改动 {changed} 个文件，共 {total} 处替换（未写入）。")
    else:
        print(f"[replace] 已改动 {changed} 个文件，共 {total} 处替换。")


def cmd_verify(args):
    all_re = re.compile(r"guid:\s*([^\s,}\]]+)")
    old_re = re.compile(args.old_pattern or OLD_GUID_PATTERN)
    std_re = re.compile(args.std_pattern or STD_GUID_PATTERN)
    def_sites = {}
    ref_sites = {}
    for path in iter_target_files(args.root):
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        is_meta = path.lower().endswith(".meta")
        for m in all_re.finditer(content):
            g = m.group(1)
            if is_meta:
                def_sites.setdefault(g, []).append(path)
            else:
                ref_sites.setdefault(g, []).append(path)
    issues = []
    old_found = [g for g in set(def_sites) | set(ref_sites) if old_re.fullmatch(g)]
    if old_found:
        issues.append(f"仍有 {len(old_found)} 个旧格式 GUID 未被替换（示例: {old_found[:3]}）")
    def_guids = set(def_sites)
    for g, sites in ref_sites.items():
        if old_re.fullmatch(g):
            continue
        if g not in def_guids and not std_re.fullmatch(g):
            issues.append(f"引用了无定义的 GUID: {g}（在 {len(sites)} 处）")
    for g, sites in def_sites.items():
        if len(sites) > 1:
            issues.append(f"重复定义 GUID: {g}（{len(sites)} 个 .meta）")
    if args.mapping and os.path.exists(args.mapping):
        with open(args.mapping, "r", encoding="utf-8") as f:
            data = json.load(f)
        for old, new in data.get("mapping", {}).items():
            if new not in def_guids:
                issues.append(f"映射后的新 GUID 无 .meta 定义(原孤儿/缺失): {new} (旧: {old})")
    if issues:
        print("=== VERIFY FAILED ===")
        for i in issues:
            print("  - " + i)
        sys.exit(1)
    else:
        print("=== VERIFY PASSED ===")
        print("无残留旧 GUID；所有引用均有定义（或为标准 32-hex 外部资源）；无重复定义。")


def main():
    p = argparse.ArgumentParser(description="Unity GUID 迁移工具 (Tuanjie 41B Base64 -> 32-hex)")
    sub = p.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("scan", help="扫描并生成映射表（不改动文件）")
    ps.add_argument("--root", required=True, help="Assets 目录")
    ps.add_argument("--mapping", default="mapping.json")
    ps.add_argument("--report", default=None)
    ps.add_argument("--old-pattern", dest="old_pattern", default=None)
    ps.add_argument("--std-pattern", dest="std_pattern", default=None)
    ps.add_argument("--deterministic", action="store_true")
    pr = sub.add_parser("replace", help="基于映射表替换")
    pr.add_argument("--root", required=True)
    pr.add_argument("--mapping", default="mapping.json")
    pr.add_argument("--dry-run", action="store_true")
    pr.add_argument("--verbose", action="store_true")
    pv = sub.add_parser("verify", help="替换后校验")
    pv.add_argument("--root", required=True)
    pv.add_argument("--mapping", default="mapping.json")
    pv.add_argument("--old-pattern", dest="old_pattern", default=None)
    pv.add_argument("--std-pattern", dest="std_pattern", default=None)
    args = p.parse_args()
    if args.cmd == "scan":
        cmd_scan(args)
    elif args.cmd == "replace":
        cmd_replace(args)
    elif args.cmd == "verify":
        cmd_verify(args)


if __name__ == "__main__":
    main()
