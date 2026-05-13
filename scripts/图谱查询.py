#!/usr/bin/env python3
"""
运动学知识图谱交互式查询工具

用法:
  python3 图谱查询.py --node "凹凸定律"           # 查询单个知识点
  python3 图谱查询.py --chapter "肩关节"           # 按章节查询
  python3 图谱查询.py --module "下肢"              # 按模块查询
  python3 图谱查询.py --all                        # 列出所有节点概览
  python3 图谱查询.py --id "KE_007"                # 按ID查询
"""

import sys
from pathlib import Path
import yaml

GRAPH_DIR = Path(__file__).resolve().parent.parent

def load_nodes():
    """加载与 Streamlit UI 相同的优化版知识节点库。"""
    with open(GRAPH_DIR / '01-知识节点库_优化版.yaml', 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f) or {}
    return [node for node in data.get('nodes', []) if node.get('id')]

def build_index(nodes):
    by_id = {}
    by_name = {}
    by_chapter = {}
    by_module = {}
    for n in nodes:
        by_id[n['id']] = n
        by_name[n.get('name', '')] = n
        by_chapter.setdefault(n.get('chapter', ''), []).append(n)
        by_module.setdefault(n.get('module', ''), []).append(n)
    return by_id, by_name, by_chapter, by_module

def show_node(node):
    if not node:
        return
    print(f"{'='*60}")
    print(f"  📌 {node.get('name', '')} ({node.get('id', '')})")
    print(f"{'='*60}")
    print(f"  模块: {node.get('module', '')}")
    print(f"  章节: {node.get('chapter', '')}")
    print(f"  类型: {node.get('type', '')}  |  难度: {'★' * node.get('difficulty', 1)}/5  |  重要性: {'★' * node.get('importance', 1)}/5")
    print(f"  描述: {node.get('desc', '')}")
    print()
    print(f"  📖 教材: {node.get('textbook', '')}")
    print(f"  📋 大纲: {node.get('syllabus', '')}")
    print(f"  📺 课件: {node.get('courseware', '')}")
    ex = node.get('exercises', [])
    if ex:
        print(f"  ✏️  练习: {'; '.join(ex[:3])}")
        if len(ex) > 3:
            print(f"         ... 共{len(ex)}条")
    em = node.get('exams', [])
    if em:
        print(f"  📝 考试: {'; '.join(em[:3])}")
        if len(em) > 3:
            print(f"         ... 共{len(em)}条")
    print(f"  🏥 临床: {node.get('clinical', '')[:80]}...")

def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    
    nodes = load_nodes()
    by_id, by_name, by_chapter, by_module = build_index(nodes)
    
    if '--all' in args:
        print(f"📊 运动学知识图谱概览 ({len(nodes)}个知识点)\n")
        for mod in ['绪论', '上肢', '躯干', '下肢', '步态', '综合']:
            if mod in by_module:
                ns = by_module[mod]
                print(f"┌─ {mod} ({len(ns)}个)")
                for n in sorted(ns, key=lambda x: x['id']):
                    imp = '★' * n.get('importance', 1)
                    print(f"│  {n['id']} {n['name']} ({imp})")
                print()
    
    elif '--node' in args:
        idx = args.index('--node') + 1
        if idx < len(args):
            name = args[idx]
            node = by_name.get(name)
            if not node:
                for k, v in by_name.items():
                    if name in k:
                        node = v
                        break
            show_node(node)
            if not node:
                print(f"未找到: {name}")
    
    elif '--id' in args:
        idx = args.index('--id') + 1
        if idx < len(args):
            node = by_id.get(args[idx].upper())
            show_node(node)
            if not node:
                print(f"未找到: {args[idx]}")
    
    elif '--chapter' in args:
        idx = args.index('--chapter') + 1
        if idx < len(args):
            ch_name = args[idx]
            found = False
            for ch, ns in by_chapter.items():
                if ch_name in ch:
                    found = True
                    print(f"\n📚 {ch} ({len(ns)}个知识点)")
                    print('-' * 40)
                    for n in sorted(ns, key=lambda x: x['id']):
                        print(f"  {n['id']} {n['name']}")
            if not found:
                print(f"未找到章节: {ch_name}")
    
    elif '--module' in args:
        idx = args.index('--module') + 1
        if idx < len(args):
            mod = args[idx]
            if mod in by_module:
                ns = by_module[mod]
                print(f"\n📦 {mod} 模块 ({len(ns)}个知识点)\n")
                # Group by chapter
                chs = {}
                for n in ns:
                    chs.setdefault(n.get('chapter', ''), []).append(n)
                for ch, ns_ch in chs.items():
                    print(f"  {ch}:")
                    for n in sorted(ns_ch, key=lambda x: x['id']):
                        print(f"    {n['id']} {n['name']}")
            else:
                print(f"未找到模块: {mod}")

if __name__ == '__main__':
    main()
