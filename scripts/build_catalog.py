#!/usr/bin/env python3
"""WorkBuddy 公开市场归档目录生成器。

扫描归档目录 + 官方元数据,生成:
  - CATALOG.md          全量清单(官方分类分组、双语说明、可点击链接)
  - index/*.json        结构化索引(便于程序化消费)
  - CHANGELOG.md        与上次 index 对比的变更记录(新增/移除/更新)
  - README.md           统计区块(<!-- STATS:BEGIN/END --> 之间)自动更新
仅使用 Python 标准库。
"""

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "meta"
INDEX = ROOT / "index"

SUMMARY_MAX = 120


def log(msg):
    print(msg, flush=True)


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def clip(text, n=SUMMARY_MAX):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text[: n - 1] + "…" if len(text) >= n else text


def rel_link(*parts):
    return "./" + "/".join(parts)


# ---------- skills ----------

def parse_skill_md_frontmatter(path: Path) -> dict:
    """从 SKILL.md 的 YAML frontmatter 兜底取 name/description。"""
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:2000]
    except Exception:
        return {}
    fm = {}
    m = re.match(r"^---\n(.*?)\n---", head, re.S)
    if m:
        for line in m.group(1).splitlines():
            kv = re.match(r'^(name|description|description_zh|description_en|version)\s*:\s*(.+)$', line.strip())
            if kv:
                fm[kv.group(1)] = kv.group(2).strip().strip('"').strip("'")
    return fm


def build_skills() -> list:
    catalog = read_json(META / "skill-marketplace.json") or {}
    by_source = {s.get("source"): s for s in catalog.get("skills", []) if isinstance(s, dict)}
    items = []
    skills_dir = ROOT / "skills"
    for d in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        skill_md = d / "SKILL.md"
        if not skill_md.exists():
            continue
        meta = by_source.get(d.name, {})
        fm = parse_skill_md_frontmatter(skill_md)
        items.append({
            "id": d.name,
            "name_zh": meta.get("name") or fm.get("name") or d.name,
            "description_zh": meta.get("description_zh") or meta.get("description") or fm.get("description_zh") or fm.get("description") or "",
            "description_en": meta.get("description_en") or fm.get("description_en") or "",
            "categories_zh": meta.get("tags_zh") or [],
            "categories_en": meta.get("tags_en") or [],
            "version": meta.get("version") or fm.get("version") or "",
            "path": rel_link("skills", d.name),
        })
    return items


# ---------- connectors ----------

def build_connectors() -> list:
    catalog = read_json(META / "connectors.json") or {}
    by_id = {c.get("id"): c for c in catalog.get("connectors", []) if isinstance(c, dict)}
    items = []
    conn_dir = ROOT / "connectors"
    for d in sorted(p for p in conn_dir.iterdir() if p.is_dir()):
        mcp = read_json(d / "mcp.json") or {}
        servers = mcp.get("mcpServers") or {}
        mcp_info = []
        for srv_name, srv in servers.items():
            if isinstance(srv, dict):
                mcp_info.append({"name": srv_name, "type": srv.get("type", ""), "url": srv.get("url", "")})
        meta = by_id.get(d.name, {})
        items.append({
            "id": d.name,
            "name_zh": meta.get("name") or d.name,
            "name_en": meta.get("name_en") or "",
            "description_zh": meta.get("description_zh") or meta.get("description") or "",
            "description_en": meta.get("description_en") or "",
            "mcp": mcp_info,
            "path": rel_link("connectors", d.name),
        })
    return items


# ---------- experts ----------

def build_experts() -> list:
    catalog = read_json(ROOT / "experts" / "expert_center.json") or {}
    cats = {c.get("id"): c for c in catalog.get("categories", [])}
    items = []
    exp_dir = ROOT / "experts"
    for e in catalog.get("experts", []):
        plugin = e.get("plugin")
        if not plugin or not (exp_dir / plugin).is_dir():
            continue
        cat = cats.get(e.get("categoryId"), {})
        tags = e.get("tags") or []
        items.append({
            "id": plugin,
            "display_name_zh": (e.get("displayName") or {}).get("zh", ""),
            "display_name_en": (e.get("displayName") or {}).get("en", ""),
            "profession_zh": (e.get("profession") or {}).get("zh", ""),
            "profession_en": (e.get("profession") or {}).get("en", ""),
            "description_zh": (e.get("description") or {}).get("zh", ""),
            "description_en": (e.get("description") or {}).get("en", ""),
            "category_zh": (cat.get("name") or {}).get("zh", "未分类"),
            "category_en": (cat.get("name") or {}).get("en", ""),
            "expert_type": e.get("expertType", ""),
            "tags_zh": [t.get("zh", "") for t in tags if isinstance(t, dict)],
            "path": rel_link("experts", plugin),
        })
    return sorted(items, key=lambda x: x["id"])


# ---------- CATALOG.md ----------

def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["------"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


def render_catalog(skills, connectors, experts, now_str) -> str:
    L = []
    L.append("# WorkBuddy 公开市场完整清单")
    L.append("")
    L.append(f"技能包 **{len(skills)}** · 连接器 **{len(connectors)}** · 专家 **{len(experts)}**")
    L.append("")
    L.append(f"> 清单由脚本自动生成自 WorkBuddy 公开市场;最近生成:{now_str}")
    L.append("")
    L.append("## 目录")
    L.append("")
    L.append("1. [技能包 skills/](#1-技能包-skills)")
    L.append("2. [连接器 connectors/](#2-连接器-connectors)")
    L.append("3. [专家包 experts/](#3-专家包-experts)")
    L.append("")
    L.append("## 1. 技能包 `skills/`")
    L.append("")
    # 按官方一级分类分组
    groups = {}
    for s in skills:
        key = (s["categories_zh"] or ["未分类"])[0] or "未分类"
        groups.setdefault(key, []).append(s)
    for gname in sorted(groups, key=lambda g: (-len(groups[g]), g)):
        L.append(f"### {gname}({len(groups[gname])})")
        L.append("")
        rows = []
        for s in sorted(groups[gname], key=lambda x: x["id"]):
            desc = clip(s["description_zh"] or s["description_en"])
            ver = f"`{s['version']}`" if s["version"] else ""
            rows.append([f"[`{s['id']}`]({s['path']}/)", s["name_zh"], desc, ver])
        L.append(md_table(["目录", "名称", "说明", "版本"], rows))
        L.append("")
    L.append("## 2. 连接器 `connectors/`")
    L.append("")
    rows = []
    for c in connectors:
        desc = clip(c["description_zh"] or c["description_en"])
        mcp_types = "/".join(sorted({m["type"] for m in c["mcp"] if m["type"]})) if c["mcp"] else ""
        rows.append([f"[`{c['id']}`]({c['path']}/)", c["name_zh"], clip(desc), mcp_types])
    L.append(md_table(["目录", "名称", "说明", "MCP 类型"], rows))
    L.append("")
    L.append("> 连接器启用仍需在 WorkBuddy App 内完成 OAuth / 扫码;归档仅含配置模板。")
    L.append("")
    L.append("## 3. 专家包 `experts/`")
    L.append("")
    groups = {}
    for e in experts:
        groups.setdefault(e["category_zh"] or "未分类", []).append(e)
    for gname in sorted(groups, key=lambda g: (-len(groups[g]), g)):
        L.append(f"### {gname}({len(groups[gname])})")
        L.append("")
        rows = []
        for e in sorted(groups[gname], key=lambda x: x["id"]):
            desc = clip(e["description_zh"] or e["description_en"])
            name = e["display_name_zh"] or e["display_name_en"] or e["id"]
            rows.append([f"[`{e['id']}`]({e['path']}/)", name, clip(e["profession_zh"]), desc])
        L.append(md_table(["目录", "专家", "职能", "说明"], rows))
        L.append("")
    return "\n".join(L) + "\n"


# ---------- CHANGELOG ----------

def diff_section(old, new, now_date):
    """对比新旧 index,生成当日变更段落;无变更返回 None。"""
    if old is None:
        return None

    def keyed(items):
        return {i["id"]: i for i in items}

    lines = []
    for label, okey, nkey in (
        ("技能", old.get("skills"), new.get("skills")),
        ("连接器", old.get("connectors"), new.get("connectors")),
        ("专家", old.get("experts"), new.get("experts")),
    ):
        o, n = keyed(okey or {}), keyed(nkey or {})
        added = sorted(set(n) - set(o))
        removed = sorted(set(o) - set(n))
        changed = sorted(
            k for k in set(n) & set(o)
            if json.dumps(o[k], sort_keys=True, ensure_ascii=False) != json.dumps(n[k], sort_keys=True, ensure_ascii=False)
        )
        if not (added or removed or changed):
            continue
        lines.append(f"### {label}")
        if added:
            lines.append(f"- 新增 {len(added)}:" + ", ".join(f"`{k}`" for k in added[:50]) + ("…" if len(added) > 50 else ""))
        if removed:
            lines.append(f"- 移除 {len(removed)}:" + ", ".join(f"`{k}`" for k in removed[:50]) + ("…" if len(removed) > 50 else ""))
        if changed:
            lines.append(f"- 更新 {len(changed)}:" + ", ".join(f"`{k}`" for k in changed[:50]) + ("…" if len(changed) > 50 else ""))
    if not lines:
        return None
    return f"## {now_date}\n\n" + "\n".join(lines) + "\n"


def update_changelog(old_index, new_index, now_date):
    cl = ROOT / "CHANGELOG.md"
    section = diff_section(old_index, new_index, now_date)
    if section is None:
        log("CHANGELOG:无变更")
        return
    header = (
        "# 变更记录\n\n"
        "每日同步时与上一版对比的技能 / 连接器 / 专家增删改记录,新条目在最上。\n\n"
    )
    if cl.exists():
        body = cl.read_text(encoding="utf-8")
        body = re.sub(r"^# 变更记录\n\n[^\n]*\n+[^\n]*\n\n", "", body, count=1)
        cl.write_text(header + "\n" + section + "\n" + body, encoding="utf-8")
    else:
        cl.write_text(header + "\n" + section, encoding="utf-8")
    log(f"CHANGELOG:已追加 {now_date} 段")


# ---------- README 统计区块 ----------

STATS_BEGIN = "<!-- STATS:BEGIN(脚本自动更新,勿手改) -->"
STATS_END = "<!-- STATS:END -->"


def update_readme(skills, connectors, experts, now_date):
    rd = ROOT / "README.md"
    if not rd.exists():
        log("README.md 不存在,跳过统计更新")
        return
    text = rd.read_text(encoding="utf-8")
    block = (
        f"{STATS_BEGIN}\n"
        f"| 分类 | 数量 |\n|------|------|\n"
        f"| 技能包 `skills/` | **{len(skills)}** |\n"
        f"| 连接器 `connectors/` | **{len(connectors)}** |\n"
        f"| 专家包 `experts/` | **{len(experts)}** |\n\n"
        f"最近同步:**{now_date}**(每日自动)\n"
        f"{STATS_END}"
    )
    pattern = re.compile(re.escape(STATS_BEGIN) + r".*?" + re.escape(STATS_END), re.S)
    if pattern.search(text):
        text = pattern.sub(lambda _: block, text, count=1)
    else:
        text = text.rstrip("\n") + "\n\n" + block + "\n"
    rd.write_text(text, encoding="utf-8")


def main() -> int:
    now = datetime.now(timezone.utc) + timedelta(hours=8)
    now_str = now.strftime("%Y-%m-%d %H:%M")
    now_date = now.strftime("%Y-%m-%d")

    skills = build_skills()
    connectors = build_connectors()
    experts = build_experts()
    log(f"扫描:技能 {len(skills)} / 连接器 {len(connectors)} / 专家 {len(experts)}")

    old_index = read_json(INDEX / "index.json")
    new_index = {
        "updated_at": now_str,
        "skills": skills,
        "connectors": connectors,
        "experts": experts,
    }

    INDEX.mkdir(exist_ok=True)
    (INDEX / "index.json").write_text(
        json.dumps(new_index, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (INDEX / "skills.json").write_text(
        json.dumps(skills, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (INDEX / "connectors.json").write_text(
        json.dumps(connectors, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (INDEX / "experts.json").write_text(
        json.dumps(experts, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    (ROOT / "CATALOG.md").write_text(
        render_catalog(skills, connectors, experts, now_str), encoding="utf-8"
    )
    update_changelog(old_index, new_index, now_date)
    update_readme(skills, connectors, experts, now_date)
    log("CATALOG.md / index/ / CHANGELOG.md / README.md 已生成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
