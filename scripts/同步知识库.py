#!/usr/bin/env python3
"""
知识图谱双向同步工具

功能：
1. MD -> YAML：从 06-知识点总览.md 同步基础字段到 01-知识节点库_优化版.yaml
2. YAML -> MD：从 01-知识节点库_优化版.yaml 重新生成 06-知识点总览.md
3. status：检查两者是否一致
"""

import re
import sys
from pathlib import Path
from collections import defaultdict
from typing import Any, Dict, List

import yaml

BASE_DIR = Path(__file__).resolve().parent.parent
YAML_PATH = BASE_DIR / "01-知识节点库_优化版.yaml"
MD_PATH = BASE_DIR / "06-知识点总览.md"

MODULE_ORDER = ["绪论", "上肢", "躯干", "下肢", "步态", "综合"]
MODULE_ICONS = {
    "绪论": "📘",
    "上肢": "🦾",
    "躯干": "🦴",
    "下肢": "🦵",
    "步态": "🚶",
    "综合": "🧘",
}
CHAPTER_ORDER = {
    "绪论": ["关节运动学总论", "周围神经系统"],
    "上肢": ["肩关节肌动学", "肘关节肌动学", "腕关节和手肌动学"],
    "躯干": ["躯干肌动学"],
    "下肢": ["骨盆和髋关节肌动学", "膝关节肌动学", "足、踝肌动学"],
    "步态": ["步态肌动学"],
    "综合": ["体态肌动学"],
}
SYNC_FIELDS = ["name", "module", "chapter", "type", "difficulty", "importance"]


def load_yaml_data() -> Dict[str, Any]:
    with open(YAML_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {"nodes": []}


def save_yaml_data(data: Dict[str, Any]) -> None:
    with open(YAML_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def parse_yaml_nodes() -> List[Dict[str, Any]]:
    data = load_yaml_data()
    return [n for n in data.get("nodes", []) if n.get("id")]


def _star_count(value: str) -> int:
    value = value.strip()
    if not value:
        return 0
    if set(value) <= {"★", "☆"}:
        return value.count("★")
    if set(value) <= {"⭐"}:
        return value.count("⭐")
    if value.isdigit():
        return int(value)
    return 0


def parse_md_nodes() -> List[Dict[str, Any]]:
    """从 06-知识点总览.md 的表格中提取可同步字段。"""
    if not MD_PATH.exists():
        return []

    nodes = []
    current_module = ""
    current_chapter = ""

    for raw in MD_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()

        mod_match = re.match(r"^##\s+(?:[一二三四五六、.．]+\s*)?(?:[📘🦾🦴🦵🚶🧘]\s*)?(.+?)(?:模块)?(?:\s*[（(].*)?$", line)
        if mod_match and not line.startswith("## 附录"):
            name = mod_match.group(1).strip()
            if name in MODULE_ORDER:
                current_module = name
                current_chapter = ""
                continue

        chap_match = re.match(r"^###\s+(.+?)(?:\s*[（(].*)?$", line)
        if chap_match and "|" not in line:
            current_chapter = chap_match.group(1).strip()
            continue

        if not line.startswith("|") or "KE_" not in line:
            continue

        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 5 or not re.fullmatch(r"KE_\d+", cells[0]):
            continue

        nodes.append({
            "id": cells[0],
            "name": cells[1],
            "module": current_module,
            "chapter": current_chapter,
            "type": cells[2],
            "difficulty": _star_count(cells[3]),
            "importance": _star_count(cells[4]),
        })

    return nodes


def _diff_nodes(md_by_id: Dict[str, Dict], yaml_by_id: Dict[str, Dict]) -> List[str]:
    diffs = []
    for nid in sorted(md_by_id.keys() & yaml_by_id.keys()):
        md_node = md_by_id[nid]
        yaml_node = yaml_by_id[nid]
        node_diffs = []
        for field in SYNC_FIELDS:
            if str(md_node.get(field, "")) != str(yaml_node.get(field, "")):
                node_diffs.append(f"{field}: YAML={yaml_node.get(field)} vs MD={md_node.get(field)}")
        if node_diffs:
            diffs.append(f"  [{nid}] {yaml_node.get('name', md_node.get('name', ''))}:")
            diffs.extend(f"    {d}" for d in node_diffs)
    return diffs


def md2yaml() -> None:
    print("=" * 60)
    print("  MD -> YAML 同步")
    print("=" * 60)

    data = load_yaml_data()
    yaml_nodes = [n for n in data.get("nodes", []) if n.get("id")]
    md_nodes = parse_md_nodes()

    yaml_by_id = {n["id"]: n for n in yaml_nodes}
    md_by_id = {n["id"]: n for n in md_nodes}

    if not md_nodes:
        print("\n未从 MD 表格中解析到知识点，已跳过写入。")
        return

    changes = []
    for nid, md_node in md_by_id.items():
        yaml_node = yaml_by_id.get(nid)
        if not yaml_node:
            continue
        node_changes = []
        for field in SYNC_FIELDS:
            old = yaml_node.get(field)
            new = md_node.get(field)
            if new not in ("", 0) and str(old) != str(new):
                yaml_node[field] = new
                node_changes.append(f"    {field}: {old} -> {new}")
        if node_changes:
            changes.append(f"  [{nid}] {yaml_node.get('name', '')}")
            changes.extend(node_changes)

    only_md = sorted(md_by_id.keys() - yaml_by_id.keys())
    only_yaml = sorted(yaml_by_id.keys() - md_by_id.keys())

    if changes:
        print("\n检测到以下修改：")
        print("\n".join(changes))
        save_yaml_data(data)
        print(f"\n已写回：{YAML_PATH.name}")
    else:
        print("\n基础字段无变化。")

    if only_md:
        print(f"\nMD 中有但 YAML 中没有：{', '.join(only_md)}")
    if only_yaml:
        print(f"\nYAML 中有但 MD 中没有：{', '.join(only_yaml[:20])}" + (" ..." if len(only_yaml) > 20 else ""))


def yaml2md() -> None:
    print("=" * 60)
    print("  YAML -> MD 同步")
    print("=" * 60)

    nodes = parse_yaml_nodes()
    print(f"  从 YAML 读取到 {len(nodes)} 个节点")

    by_module = defaultdict(list)
    for node in nodes:
        by_module[node.get("module", "其他")].append(node)

    lines = [
        "# 运动学知识图谱 — 知识点总览",
        "",
        f"> 共 **{len(nodes)}** 个知识点，按6大模块组织",
        ">",
        f"> 数据来源：`{YAML_PATH.name}`",
        ">",
        "> 难度：★1~5（越难越高） | 重要性：★1~5（越重要越高）",
        "",
        "---",
        "",
    ]

    type_count = defaultdict(int)
    for node in nodes:
        type_count[node.get("type", "unknown")] += 1

    for mod in MODULE_ORDER:
        if mod not in by_module:
            continue
        mod_nodes = sorted(by_module[mod], key=lambda n: n["id"])
        lines.extend([f"## {MODULE_ICONS.get(mod, '')} {mod}（{len(mod_nodes)}个）", ""])

        by_chapter = defaultdict(list)
        for node in mod_nodes:
            by_chapter[node.get("chapter", "其他")].append(node)

        ordered_chapters = [c for c in CHAPTER_ORDER.get(mod, []) if c in by_chapter]
        ordered_chapters += sorted(c for c in by_chapter if c not in ordered_chapters)

        for chapter in ordered_chapters:
            chapter_nodes = sorted(by_chapter[chapter], key=lambda n: n["id"])
            lines.extend([
                f"### {chapter}（{len(chapter_nodes)}个）",
                "",
                "| ID | 知识点名称 | 类型 | 难度 | 重要性 |",
                "|:---:|:---|:---:|:---:|:---:|",
            ])
            for node in chapter_nodes:
                diff = "★" * int(node.get("difficulty", 1))
                imp = "★" * int(node.get("importance", 1))
                lines.append(f"| {node['id']} | {node.get('name', '')} | {node.get('type', '')} | {diff} | {imp} |")
            lines.append("")

    type_desc = {
        "concept": "基本概念/术语",
        "structure": "解剖结构",
        "theory": "理论/原理",
        "clinical": "临床联系",
        "synthesis": "综合专题",
        "skill": "技能/操作",
    }

    lines.extend([
        "---",
        "",
        "## 附录",
        "",
        "### 知识点类型说明",
        "",
        "| 类型 | 说明 | 数量 |",
        "|:---:|:---|:---:|",
    ])
    for node_type, desc in type_desc.items():
        lines.append(f"| {node_type} | {desc} | {type_count.get(node_type, 0)} |")

    lines.extend([
        "",
        "### 模块统计",
        "",
        "| 模块 | 数量 | 章节数 |",
        "|:---|:---:|:---:|",
    ])
    total_chapters = 0
    for mod in MODULE_ORDER:
        if mod not in by_module:
            continue
        chapters = {n.get("chapter", "") for n in by_module[mod] if n.get("chapter")}
        total_chapters += len(chapters)
        lines.append(f"| {MODULE_ICONS.get(mod, '')} {mod} | {len(by_module[mod])} | {len(chapters)} |")
    lines.extend([
        f"| **合计** | **{len(nodes)}** | **{total_chapters}** |",
        "",
        "---",
        "",
        "> 生成时间：自动同步",
        f"> 数据来源：`{YAML_PATH.name}`",
        "> 编辑说明：修改此文件后运行 `python scripts/同步知识库.py md2yaml` 同步回YAML",
        "",
    ])

    MD_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"已重新生成：{MD_PATH}")


def check_status() -> None:
    print("=" * 60)
    print("  状态检查")
    print("=" * 60)

    md_nodes = parse_md_nodes()
    yaml_nodes = parse_yaml_nodes()
    md_by_id = {n["id"]: n for n in md_nodes}
    yaml_by_id = {n["id"]: n for n in yaml_nodes}

    print("\n统计：")
    print(f"  YAML节点数: {len(yaml_nodes)}")
    print(f"  MD节点数:   {len(md_nodes)}")

    only_yaml = sorted(yaml_by_id.keys() - md_by_id.keys())
    only_md = sorted(md_by_id.keys() - yaml_by_id.keys())
    if only_yaml:
        print(f"\nYAML中有但MD中没有 ({len(only_yaml)}个)：")
        for nid in only_yaml[:30]:
            print(f"  [{nid}] {yaml_by_id[nid].get('name', '')}")
    if only_md:
        print(f"\nMD中有但YAML中没有 ({len(only_md)}个)：")
        for nid in only_md[:30]:
            print(f"  [{nid}] {md_by_id[nid].get('name', '')}")

    diffs = _diff_nodes(md_by_id, yaml_by_id)
    if diffs:
        print(f"\n字段不一致 ({sum(1 for line in diffs if line.startswith('  ['))}个节点)：")
        print("\n".join(diffs))
    elif not only_yaml and not only_md:
        print("\nMD与YAML完全一致。")


def main() -> None:
    if len(sys.argv) < 2:
        print("用法：")
        print("  python scripts/同步知识库.py md2yaml")
        print("  python scripts/同步知识库.py yaml2md")
        print("  python scripts/同步知识库.py status")
        return

    cmd = sys.argv[1]
    if cmd == "md2yaml":
        md2yaml()
    elif cmd == "yaml2md":
        yaml2md()
    elif cmd == "status":
        check_status()
    else:
        print(f"未知命令: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()
