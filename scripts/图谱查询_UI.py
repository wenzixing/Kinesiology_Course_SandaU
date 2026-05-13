#!/usr/bin/env python3
"""运动学知识图谱交互式查询工具 — Streamlit UI版（优化重构版）"""

import sys
import os
import re
import subprocess
import tempfile
import logging
from pathlib import Path
from typing import Dict, List, Any, Tuple
from collections import defaultdict, Counter
from datetime import datetime

import streamlit as st

from config import (
    GRAPH_DIR, SYNC_SCRIPT, YAML_FILES, MODULE_COLORS, MODULE_ORDER,
    TYPE_LABELS, QUESTION_ICONS, TYPE_ORDER, NETWORK_OPTIONS,
    EDGE_STYLES
)
from utils import (
    validate_path, load_yaml_file, save_yaml_file,
    load_nodes, load_edges, load_clinical_scenarios, load_exam_mapping,
    load_question_bank, save_question_bank, build_index, parse_exam_text,
    match_knowledge_points, get_edge_style, get_type_label, get_next_question_id,
    add_question_to_bank, update_question_in_bank, delete_question_from_bank,
    add_paper, delete_paper, save_exam_mapping
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="运动学知识图谱",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded"
)


def run_sync_command(cmd: str) -> Tuple[bool, str]:
    """执行同步命令"""
    try:
        result = subprocess.run(
            [sys.executable, str(SYNC_SCRIPT), cmd],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=GRAPH_DIR
        )
        return result.returncode == 0, result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        logger.error("同步命令超时")
        return False, "同步超时"
    except Exception as e:
        logger.error(f"同步失败: {e}")
        return False, f"同步失败: {str(e)}"


def render_node_card(node: Dict[str, Any], by_id: Dict, edges: List[Dict]) -> None:
    """渲染知识点卡片"""
    nid = node.get('id', '')
    st.markdown(f"## 📌 {node.get('name', '')}")

    diff = node.get('difficulty', 1)
    imp = node.get('importance', 1)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**难度:** {'⭐'*diff}{'☆'*(5-diff)}")
    with c2:
        st.markdown(f"**重要性:** {'⭐'*imp}{'☆'*(5-imp)}")

    st.markdown(f"### 📝 描述\n{node.get('desc', '')}")

    st.markdown("### 📚 学习资源")
    st.markdown(f"- **教材:** {node.get('textbook', '-')}")
    st.markdown(f"- **课件:** {node.get('courseware', '-')}")
    st.markdown(f"- **大纲:** {node.get('syllabus', '-')}")
    st.markdown(f"- **临床:** {node.get('clinical', '-')}")

    st.markdown("### ✏️ 练习")

    exs = node.get('exercises', [])
    questions = load_question_bank()

    with st.expander(f"📋 当前练习题 ({len(exs)}题)", expanded=False):
        if not exs:
            st.info("暂无练习题")
        else:
            for i, ex in enumerate(exs):
                c1, c2 = st.columns([5, 1])
                with c1:
                    st.markdown(f"{i+1}. {ex}")
                with c2:
                    if st.button("🗑️", key=f"del_ex_{nid}_{i}"):
                        exs.pop(i)
                        node['exercises'] = exs
                        nodes_data = load_nodes()
                        for n in nodes_data:
                            if n['id'] == nid:
                                n['exercises'] = exs
                                break
                        from utils import save_yaml_file
                        save_yaml_file(GRAPH_DIR / '01-知识节点库_优化版.yaml', {'nodes': nodes_data})
                        st.cache_data.clear()
                        st.rerun()

    tab_add, tab_select = st.tabs(["➕ 添加新题目", "📚 从题库选择"])

    with tab_add:
        with st.form(f"add_ex_form_{nid}"):
            new_ex = st.text_area("输入练习题内容", height=100, key=f"new_ex_{nid}")
            if st.form_submit_button("添加", type="primary"):
                if new_ex.strip():
                    exs.append(new_ex.strip())
                    node['exercises'] = exs

                    nodes_data = load_nodes()
                    for n in nodes_data:
                        if n['id'] == nid:
                            n['exercises'] = exs
                            break

                    from utils import save_yaml_file
                    save_yaml_file(GRAPH_DIR / '01-知识节点库_优化版.yaml', {'nodes': nodes_data})
                    st.cache_data.clear()
                    st.success("已添加")
                    st.rerun()

    with tab_select:
        st.caption("从试题库中选择题目添加到练习")

        c1, c2 = st.columns(2)
        with c1:
            filter_type = st.selectbox("题型", ["全部"] + TYPE_ORDER, key=f"sel_type_{nid}")
        with c2:
            search_kw = st.text_input("搜索", key=f"sel_search_{nid}")

        filtered_qs = questions
        if filter_type != "全部":
            filtered_qs = [q for q in filtered_qs if q.get('type') == filter_type]
        if search_kw:
            filtered_qs = [q for q in filtered_qs if search_kw.lower() in q.get('question', '').lower()]

        if not filtered_qs:
            st.info("没有匹配的试题")
        else:
            for q in filtered_qs[:20]:
                c1, c2 = st.columns([5, 1])
                with c1:
                    st.markdown(f"**{q.get('id', '?')}** {q.get('question', '')[:60]}")
                with c2:
                    if st.button("➕", key=f"add_q_{nid}_{q.get('id', '')}"):
                        ex_text = f"[{q.get('type', '')}] {q.get('question', '')}"
                        if ex_text not in exs:
                            exs.append(ex_text)
                            node['exercises'] = exs

                            nodes_data = load_nodes()
                            for n in nodes_data:
                                if n['id'] == nid:
                                    n['exercises'] = exs
                                    break

                            from utils import save_yaml_file
                            save_yaml_file(GRAPH_DIR / '01-知识节点库_优化版.yaml', {'nodes': nodes_data})
                            st.cache_data.clear()
                            st.success("已添加")
                            st.rerun()

    if edges:
        related = []
        for e in edges:
            if e['source'] == nid:
                tn = by_id.get(e['target'], {})
                related.append(('→', tn.get('name', e['target']), e['target'], e['type'], e['note']))
            elif e['target'] == nid:
                sn = by_id.get(e['source'], {})
                related.append(('←', sn.get('name', e['source']), e['source'], e['type'], e['note']))

        if related:
            st.markdown(f"### 🔗 关联 ({len(related)}条)")
            for d, nm, oid, tp, note in related[:10]:
                st.markdown(f"{'➡️' if d=='→' else '⬅️'} **{nm}** ({oid}) — {get_type_label(tp)}")
                st.caption(f"  {note}")


def render_overview(nodes: List, by_module: Dict, by_chapter: Dict) -> None:
    """渲染知识点概览"""
    st.markdown(f"## 📊 知识点概览 ({len(nodes)}个)")

    tabs = st.tabs([
        f"{m}({len(by_module[m])})"
        for m in MODULE_ORDER if m in by_module
    ])

    for ti, mod in enumerate(MODULE_ORDER):
        if mod not in by_module:
            continue

        with tabs[ti]:
            chs = defaultdict(list)
            for n in by_module[mod]:
                chs[n.get('chapter', '其他')].append(n)

            for ch, chn in chs.items():
                with st.expander(f"📖 {ch} ({len(chn)}个)", expanded=True):
                    for n in sorted(chn, key=lambda x: x['id']):
                        imp = '⭐' * n.get('importance', 1)
                        diff = '🔥' * n.get('difficulty', 1)
                        c1, c2 = st.columns([1, 5])
                        with c1:
                            st.markdown(f"`{n['id']}`")
                        with c2:
                            if st.button(
                                f"{n['name']} {imp} {diff}",
                                key=f"ov_{n['id']}",
                                use_container_width=True
                            ):
                                st.session_state['selected_node_id'] = n['id']
                                st.session_state['page'] = 'detail'
                                st.rerun()


def render_search(
    nodes: List,
    by_id: Dict,
    by_name: Dict,
    by_chapter: Dict,
    by_module: Dict,
    edges: List
) -> None:
    """渲染知识点查询"""
    st.markdown("## 🔍 知识点查询")
    stype = st.radio("方式", ["按名称", "按ID", "按章节", "按模块"], horizontal=True)

    if stype == "按名称":
        nm = st.text_input("名称")
        if nm:
            node = by_name.get(nm)
            if not node:
                for k, v in by_name.items():
                    if nm in k:
                        node = v
                        break
            if node:
                render_node_card(node, by_id, edges)
            else:
                st.warning("未找到")

    elif stype == "按ID":
        nid = st.text_input("ID", placeholder="KE_007")
        if nid:
            node = by_id.get(nid.upper())
            if node:
                render_node_card(node, by_id, edges)
            else:
                st.warning("未找到")

    elif stype == "按章节":
        ch = st.selectbox("章节", sorted(by_chapter.keys()))
        if ch:
            for n in sorted(by_chapter.get(ch, []), key=lambda x: x['id']):
                st.markdown(f"`{n['id']}` **{n['name']}**")

    elif stype == "按模块":
        mod = st.selectbox("模块", sorted(by_module.keys()))
        if mod:
            chs = defaultdict(list)
            for n in by_module[mod]:
                chs[n.get('chapter', '')].append(n)
            for ch, chn in chs.items():
                st.markdown(f"**{ch}**")
                for n in sorted(chn, key=lambda x: x['id']):
                    st.markdown(f"`{n['id']}` {n['name']}")


def render_graph(nodes: List, by_id: Dict, edges: List) -> None:
    """渲染知识关系图谱"""
    from pyvis.network import Network

    st.markdown("## 🕸️ 知识关系图谱")
    st.markdown("拖拽节点、滚轮缩放、点击查看详情。颜色代表模块，大小代表重要性。")

    col_btn, col_info = st.columns([1, 3])
    with col_btn:
        if st.button("✏️ 编辑关系", type="primary", use_container_width=True):
            st.session_state['page'] = 'yaml_editor'
            st.rerun()
    with col_info:
        st.caption(f"当前共 {len(edges)} 条关系。点击「编辑关系」跳转到内容编辑器修改，或使用下方表单快速添加/删除。")

    all_mods = sorted(set(n.get('module', '') for n in nodes if n.get('module')))
    mod_sel = st.selectbox("筛选模块", ["全部"] + all_mods)

    if mod_sel == "全部":
        active_nodes = nodes
        active_ids = set(n['id'] for n in active_nodes)
    else:
        active_nodes = [n for n in nodes if n.get('module') == mod_sel]
        active_ids = set(n['id'] for n in active_nodes)

    es = [e for e in edges if e['source'] in active_ids and e['target'] in active_ids]

    net = Network(height="650px", width="100%", directed=True, notebook=False)
    net.set_options(NETWORK_OPTIONS)

    for n in active_nodes:
        nid = n['id']
        name = n.get('name', nid)
        mod = n.get('module', '')
        imp = n.get('importance', 1)
        color = MODULE_COLORS.get(mod, '#cccccc')
        size = 12 + imp * 5
        title_html = (
            f"<b>{name}</b><br>ID: {nid}<br>模块: {mod}<br>"
            f"章节: {n.get('chapter', '')}<br>重要性: {'★'*imp}<br>类型: {n.get('type', '')}"
        )
        net.add_node(nid, label=name, title=title_html, color=color, size=size, shape='dot')

    for e in es:
        style = get_edge_style(e.get('type', ''))
        label = get_type_label(e.get('type', ''))
        net.add_edge(
            e['source'], e['target'],
            title=f"{label}: {e.get('note', '')}",
            label=label,
            color=style.get('color', '#999'),
            width=style.get('width', 1),
            dashes=style.get('dashes', False),
            arrows='to'
        )

    with tempfile.NamedTemporaryFile(suffix='.html', delete=False, mode='w') as f:
        net.save_graph(f.name)
        html_path = f.name

    with open(html_path, 'r') as f:
        graph_html = f.read()
    os.unlink(html_path)
    st.components.v1.html(graph_html, height=700, scrolling=True)

    st.markdown("### 🔍 节点详情")
    node_ids = [n['id'] for n in sorted(active_nodes, key=lambda x: x['id'])]
    sel_id = st.selectbox(
        "选择节点查看详情",
        node_ids,
        format_func=lambda x: f"{x} — {by_id.get(x, {}).get('name', '')}"
    )
    if sel_id and sel_id in by_id:
        node = by_id[sel_id]
        st.markdown(f"**{node.get('name', '')}** ({node.get('module', '')} > {node.get('chapter', '')})")
        st.markdown(node.get('desc', '')[:200])
        if node.get('clinical'):
            st.markdown(f"🏥 {node.get('clinical', '')[:100]}")

    st.caption("🎨 模块颜色：")
    cols = st.columns(len(all_mods))
    for i, mod in enumerate(all_mods):
        with cols[i]:
            st.markdown(
                f'<span style="display:inline-block;width:12px;height:12px;'
                f'border-radius:50%;background:{MODULE_COLORS.get(mod, "#ccc")};'
                f'margin-right:4px;"></span>{mod}',
                unsafe_allow_html=True
            )

    render_quick_edge_operations(node_ids, by_id, edges)


def render_quick_edge_operations(node_ids: List, by_id: Dict, edges: List) -> None:
    """渲染快速边操作界面"""
    st.markdown("---")
    st.markdown("### ⚡ 快速操作")

    tab_add, tab_del = st.tabs(["➕ 添加关系", "🗑️ 删除关系"])

    with tab_add:
        st.caption("在当前模块中快速添加一条知识关系")
        c1, c2, c3 = st.columns(3)
        with c1:
            add_src = st.selectbox(
                "源节点",
                node_ids,
                format_func=lambda x: f"{x} — {by_id.get(x, {}).get('name', '')}",
                key="qk_src"
            )
        with c2:
            add_tgt = st.selectbox(
                "目标节点",
                node_ids,
                format_func=lambda x: f"{x} — {by_id.get(x, {}).get('name', '')}",
                key="qk_tgt"
            )
        with c3:
            add_type = st.selectbox(
                "关系类型",
                list(TYPE_LABELS.keys()),
                format_func=lambda x: TYPE_LABELS[x],
                key="qk_tp"
            )
        add_note = st.text_input("关系说明", key="qk_note")

        if st.button("➕ 添加此关系", type="primary"):
            edge_path = GRAPH_DIR / "02-知识关系.yaml"
            data = load_yaml_file(edge_path)
            if 'edges' not in data:
                data['edges'] = []

            data['edges'].append({
                'source': add_src,
                'target': add_tgt,
                'type': add_type,
                'note': add_note
            })

            if save_yaml_file(edge_path, data):
                st.success(f"✅ 已添加: {add_src} → {add_tgt}")
                st.cache_data.clear()
                st.rerun()

    with tab_del:
        st.caption("选择涉及某个节点的关系进行删除")
        del_node = st.selectbox(
            "目标节点",
            node_ids,
            format_func=lambda x: f"{x} — {by_id.get(x, {}).get('name', '')}",
            key="qk_del"
        )
        if del_node:
            related = [e for e in edges if e['source'] == del_node or e['target'] == del_node]
            if related:
                for i, e in enumerate(related):
                    d = '→' if e['source'] == del_node else '←'
                    sn = by_id.get(e['source'], {}).get('name', '')
                    tn = by_id.get(e['target'], {}).get('name', '')
                    st.markdown(
                        f"{i+1}. {sn} → {tn} — {get_type_label(e['type'])} | {e['note'][:30]}"
                    )

                del_idx = st.number_input(
                    "输入要删除的序号",
                    min_value=1,
                    max_value=len(related),
                    step=1,
                    key="qk_del_idx"
                )

                if st.button("🗑️ 确认删除", type="primary"):
                    target_edge = related[del_idx - 1]
                    edge_path = GRAPH_DIR / "02-知识关系.yaml"
                    data = load_yaml_file(edge_path)

                    if 'edges' in data:
                        data['edges'] = [
                            e for e in data['edges']
                            if not (
                                e['source'] == target_edge['source'] and
                                e['target'] == target_edge['target'] and
                                e['type'] == target_edge['type']
                            )
                        ]

                        if save_yaml_file(edge_path, data):
                            st.success("✅ 已删除关系")
                            st.cache_data.clear()
                            st.rerun()
            else:
                st.caption("该节点没有关联关系")


def render_clinical(nodes: List, by_id: Dict, edges: List) -> None:
    """渲染临床场景查询"""
    st.markdown("## 🏥 临床场景查询")
    scenarios = load_clinical_scenarios()
    st.info(f"共 {len(scenarios)} 个场景")

    for sc in scenarios:
        with st.expander(f"🏥 {sc['condition']}", expanded=False):
            if sc.get('tips'):
                st.markdown(f"**临床提示:** {sc['tips']}")
            st.markdown("#### 关联知识点")
            for nd in sc.get('nodes', []):
                node = by_id.get(nd['id'])
                if node:
                    render_node_card(node, by_id, edges)


def render_exam(nodes: List, by_id: Dict) -> None:
    """渲染试卷库"""
    st.markdown("## 📚 试卷库")
    papers = load_exam_mapping()
    questions = load_question_bank()
    question_map = {q['id']: q for q in questions}

    if not papers:
        st.warning("暂无试卷，请上传")
        if st.button("📤 前往上传", type="primary"):
            st.session_state['page'] = 'upload'
            st.rerun()
        return

    total_questions = sum(
        get_part_question_count(part)
        for p in papers
        for part in p.get('parts', [])
    )
    st.info(f"📊 {len(papers)}套试卷, 共{total_questions}道题")

    for pi, paper in enumerate(papers):
        parts = paper.get('parts', [])
        q_count = sum(
            get_part_question_count(part)
            for part in parts
        )

        with st.expander(f"📄 {paper['name']}（{q_count}题）", expanded=(pi == 0)):
            c1, c2 = st.columns([3, 1])
            with c1:
                date_str = paper.get('date', '')
                if date_str:
                    st.caption(f"📅 考试日期: {date_str}")

                part_info = []
                for part in parts:
                    q_count_part = get_part_question_count(part)
                    if q_count_part:
                        part_info.append(f"{part['name']}({q_count_part}题)")
                st.caption(f"题型: {' | '.join(part_info)}")

            with c2:
                if st.button("🗑️ 删除试卷", key=f"dp_{pi}"):
                    if delete_paper(paper['name']):
                        st.cache_data.clear()
                        st.success("已删除")
                        st.rerun()

            st.markdown("---")

            for part in parts:
                st.markdown(f"### {part['name']}")
                question_ids = part.get('question_ids', [])
                items = part.get('items', [])

                if not question_ids and not items:
                    st.caption("暂无试题")
                    continue

                if question_ids:
                    for idx, qid in enumerate(question_ids):
                        q = question_map.get(qid)
                        if q:
                            with st.expander(
                                f"📝 {idx+1}. {q.get('question', '')[:50]}",
                                expanded=False
                            ):
                                st.markdown(f"**ID:** {qid}")
                                st.markdown(f"**题型:** {q.get('type', '-')}")
                                st.markdown(f"**章节:** {q.get('chapter', '-')}")
                                st.markdown(f"**题目:** {q.get('question', '')}")

                                options = q.get('options', [])
                                if options:
                                    st.markdown("**选项:**")
                                    for opt in options:
                                        st.markdown(f"- {opt}")

                                answer = q.get('answer', '')
                                if answer:
                                    st.markdown(f"**答案:** {answer}")

                                st.markdown(f"**难度:** {'⭐' * q.get('difficulty', 3)}")

                                node_ids = q.get('nodes', [])
                                if node_ids:
                                    st.markdown("**关联知识点:**")
                                    for nid in node_ids:
                                        node = by_id.get(nid)
                                        if node:
                                            st.markdown(f"- ✅ {node.get('name', nid)} ({nid})")
                                        else:
                                            st.markdown(f"- ❌ {nid}")
                        else:
                            st.warning(f"试题 {qid} 不存在，可能已被删除")
                elif items:
                    for idx, item in enumerate(items):
                        if isinstance(item, dict):
                            q_text = item.get('q', item.get('question', ''))
                            node_ids = item.get('nodes', [])
                            with st.expander(
                                f"📝 {idx+1}. {q_text[:50]}",
                                expanded=False
                            ):
                                st.markdown(f"**题目:** {q_text}")
                                if node_ids:
                                    st.markdown("**关联知识点:**")
                                    for nid in node_ids:
                                        node = by_id.get(nid)
                                        if node:
                                            st.markdown(f"- ✅ {node.get('name', nid)} ({nid})")
                                        else:
                                            st.markdown(f"- ❌ {nid}")


def render_detail(nodes: List, by_id: Dict, edges: List) -> None:
    """渲染知识点详情"""
    nid = st.session_state.get('selected_node_id', '')
    if nid and nid in by_id:
        render_node_card(by_id[nid], by_id, edges)
        if st.button("← 返回"):
            st.session_state['page'] = 'overview'
            st.rerun()
    else:
        st.warning("未选择")
        st.session_state['page'] = 'overview'
        st.rerun()


def normalize_question_type(qtype: str) -> str:
    """统一题型名称，兼容旧数据中的“选择题”。"""
    return {'选择题': '单项选择题', '单选题': '单项选择题'}.get(qtype, qtype or '单项选择题')


def parse_node_id_text(text: Any) -> List[str]:
    """从列表或文本中提取 KE_ID。"""
    if isinstance(text, list):
        return [str(x).strip() for x in text if str(x).strip()]
    if not text:
        return []
    return re.findall(r'KE_\d+', str(text))


def get_part_question_ids(part: Dict[str, Any]) -> List[Any]:
    """兼容 question_ids 与旧 items 两种试卷结构。"""
    return part.get('question_ids') or []


def get_part_node_ids(part: Dict[str, Any], question_map: Dict[Any, Dict[str, Any]]) -> List[str]:
    """提取一个题型部分覆盖的知识点。"""
    node_ids = []
    for qid in get_part_question_ids(part):
        for nid in question_map.get(qid, {}).get('nodes', []):
            if nid not in node_ids:
                node_ids.append(nid)

    for item in part.get('items', []) or []:
        if isinstance(item, dict):
            for nid in parse_node_id_text(item.get('nodes', [])):
                if nid not in node_ids:
                    node_ids.append(nid)
    return node_ids


def get_part_question_count(part: Dict[str, Any]) -> int:
    """兼容两种结构的题目数。"""
    return len(part.get('question_ids') or part.get('items', []) or [])


def render_node_form_editor(file_path: Path) -> None:
    """渲染节点表单编辑器"""
    nodes = load_nodes()
    if not nodes:
        st.error("无法加载")
        return

    st.info(f"📝 {len(nodes)}个知识点")
    sr = st.text_input("🔍 搜索", key="ne_sr")
    fd = [
        n for n in nodes
        if sr.lower() in n.get('name', '').lower() or sr.upper() in n.get('id', '').upper()
    ] if sr else nodes

    with st.form("nef"):
        changes = {}
        for node in fd:
            nid = node['id']
            with st.expander(f"{nid} — {node.get('name', '')}", expanded=False):
                nm = st.text_input("名称", value=node.get('name', ''), key=f"nm_{nid}")
                ch = st.text_input("章节", value=node.get('chapter', ''), key=f"ch_{nid}")
                tp = st.selectbox(
                    "类型",
                    ["concept", "structure", "theory", "clinical", "synthesis", "skill"],
                    index=["concept", "structure", "theory", "clinical", "synthesis", "skill"].index(
                        node.get('type', 'concept')
                    ),
                    key=f"tp_{nid}"
                )
                c1, c2 = st.columns(2)
                with c1:
                    df = st.slider("难度", 1, 5, int(node.get('difficulty', 1)), key=f"df_{nid}")
                with c2:
                    im = st.slider("重要性", 1, 5, int(node.get('importance', 3)), key=f"im_{nid}")
                de = st.text_area("描述", value=node.get('desc', ''), height=80, key=f"de_{nid}")
                tb = st.text_input("教材", value=node.get('textbook', ''), key=f"tb_{nid}")
                cw = st.text_input("课件", value=node.get('courseware', ''), key=f"cw_{nid}")
                cl = st.text_input("临床", value=node.get('clinical', ''), key=f"cl_{nid}")

                diff = {}
                if nm != node.get('name', ''): diff['name'] = nm
                if ch != node.get('chapter', ''): diff['chapter'] = ch
                if tp != node.get('type', 'concept'): diff['type'] = tp
                if df != node.get('difficulty', 1): diff['difficulty'] = df
                if im != node.get('importance', 3): diff['importance'] = im
                if de != node.get('desc', ''): diff['desc'] = de
                if tb != node.get('textbook', ''): diff['textbook'] = tb
                if cw != node.get('courseware', ''): diff['courseware'] = cw
                if cl != node.get('clinical', ''): diff['clinical'] = cl
                if diff:
                    changes[nid] = diff

        if st.form_submit_button("💾 保存", type="primary", use_container_width=True):
            if not changes:
                st.info("无修改")
                return

            data = load_yaml_file(file_path)
            if 'nodes' in data:
                for node in data['nodes']:
                    nid = node.get('id')
                    if nid in changes:
                        node.update(changes[nid])

                if save_yaml_file(file_path, data):
                    st.success(f"✅ 保存{len(changes)}个修改")
                    st.cache_data.clear()
                    st.rerun()


def render_edges_editor(file_path: Path) -> None:
    """渲染知识关系编辑器"""
    data = load_yaml_file(file_path)
    edges = data.get('edges', [])

    st.info(f"📊 {len(edges)}条关系")

    sr = st.text_input("🔍 搜索关系", key="ee_sr")
    fd = [e for e in edges if sr.lower() in str(e).lower()] if sr else edges

    del_indices = set()
    changed = False

    for i, e in enumerate(fd[:80]):
        with st.expander(
            f"{e['source']} → {e['target']} — {get_type_label(e['type'])} | {e['note'][:30]}",
            expanded=False
        ):
            c1, c2 = st.columns(2)
            with c1:
                new_src = st.text_input("源节点", value=e['source'], key=f"ee_src_{i}")
                new_tgt = st.text_input("目标节点", value=e['target'], key=f"ee_tgt_{i}")
            with c2:
                type_keys = list(TYPE_LABELS.keys())
                cur_idx = type_keys.index(e['type']) if e['type'] in type_keys else 0
                new_type = st.selectbox("关系类型", type_keys, index=cur_idx, key=f"ee_tp_{i}")
                new_note = st.text_input("说明", value=e['note'], key=f"ee_note_{i}")

            if (new_src != e['source'] or new_tgt != e['target'] or
                new_type != e['type'] or new_note != e['note']):
                edges[i] = {'source': new_src, 'target': new_tgt, 'type': new_type, 'note': new_note}
                changed = True

            if st.button("🗑️ 删除此关系", key=f"ee_del_{i}"):
                del_indices.add(i)
                changed = True

    with st.expander("➕ 添加新关系"):
        c1, c2, c3 = st.columns(3)
        with c1:
            ns = st.text_input("源ID", placeholder="KE_007", key="ee_ns")
        with c2:
            nt2 = st.text_input("目标ID", placeholder="KE_083", key="ee_nt")
        with c3:
            nty = st.selectbox("类型", list(TYPE_LABELS.keys()), key="ee_nty")
        nn2 = st.text_input("说明", key="ee_nn")
        if st.button("➕ 添加"):
            edges.append({'source': ns, 'target': nt2, 'type': nty, 'note': nn2})
            changed = True

    if changed or del_indices:
        if st.button("💾 保存所有修改", type="primary", use_container_width=True):
            keep = [e for i, e in enumerate(edges) if i not in del_indices]
            data['edges'] = keep
            if save_yaml_file(file_path, data):
                st.success(f"✅ 保存{len(keep)}条关系")
                st.cache_data.clear()
                st.rerun()

    with st.expander("✏️ 直接编辑 YAML", expanded=False):
        import yaml
        ed = st.text_area("YAML", value=yaml.dump(data, allow_unicode=True), height=400)
        if st.button("💾 直接保存", type="primary"):
            try:
                new_data = yaml.safe_load(ed)
                if save_yaml_file(file_path, new_data):
                    st.success("已保存")
                    st.cache_data.clear()
                    st.rerun()
            except Exception as e:
                st.error(f"YAML解析错误: {e}")


def render_exam_editor(file_path: Path) -> None:
    """渲染试卷编辑器"""
    data = load_yaml_file(file_path)
    papers = data.get('papers', [])

    st.info(f"📝 {len(papers)}套试卷")
    changed = False
    del_indices = set()
    questions = load_question_bank()
    question_ids = {q.get('id') for q in questions}

    for pi, paper in enumerate(papers):
        qc = sum(get_part_question_count(part) for part in paper.get('parts', []))
        with st.expander(f"📄 {paper['name']}（{len(paper['parts'])}题型/{qc}题）", expanded=False):
            new_name = st.text_input("试卷名称", value=paper['name'], key=f"xp_nm_{pi}")
            if new_name != paper['name']:
                paper['name'] = new_name
                changed = True

            for pj, part in enumerate(paper['parts']):
                st.markdown(f"**{part['name']}**")
                if 'question_ids' in part:
                    edited_qids = st.text_area(
                        "试题ID（每行一个或逗号分隔）",
                        value='\n'.join(str(qid) for qid in part.get('question_ids', [])),
                        key=f"xp_qids_{pi}_{pj}",
                        height=100
                    )
                    new_qids = [
                        x.strip() for x in re.split(r'[\n,，]+', edited_qids)
                        if x.strip()
                    ]
                    missing = [qid for qid in new_qids if qid not in question_ids]
                    if missing:
                        st.warning(f"试题库中不存在：{', '.join(missing[:5])}")
                    if new_qids != part.get('question_ids', []):
                        part['question_ids'] = new_qids
                        changed = True
                else:
                    new_items_text = ""
                    for item in part.get('items', []):
                        new_items_text += f"{item.get('q', '')}  →  {','.join(parse_node_id_text(item.get('nodes', [])))}\n"
                    edited = st.text_area(
                        "格式: 题干 → KE_xxx,KE_yyy",
                        value=new_items_text.strip(),
                        key=f"xp_items_{pi}_{pj}",
                        height=100
                    )

                    new_items = []
                    for line in edited.strip().split('\n'):
                        line = line.strip()
                        if '→' in line:
                            q_part, n_part = line.rsplit('→', 1)
                            new_items.append({
                                'q': q_part.strip(),
                                'nodes': parse_node_id_text(n_part)
                            })
                    if new_items or edited.strip() != new_items_text.strip():
                        part['items'] = new_items
                        changed = True

            if st.button("🗑️ 删除", key=f"xp_del_{pi}"):
                del_indices.add(pi)
                changed = True

    if st.button("➕ 新增试卷"):
        papers.append({'name': '新试卷', 'parts': [{'name': '默认题型', 'items': []}]})
        changed = True

    if changed or del_indices:
        if st.button("💾 保存所有修改", type="primary", use_container_width=True):
            keep = [p for i, p in enumerate(papers) if i not in del_indices]
            data['papers'] = keep
            if save_yaml_file(file_path, data):
                st.success(f"✅ 保存{len(keep)}套试卷")
                st.cache_data.clear()
                st.rerun()

    with st.expander("✏️ 直接编辑 YAML", expanded=False):
        import yaml
        ed = st.text_area("YAML", value=yaml.dump(data, allow_unicode=True), height=400)
        if st.button("💾 直接保存", type="primary"):
            try:
                new_data = yaml.safe_load(ed)
                if save_yaml_file(file_path, new_data):
                    st.success("已保存")
                    st.cache_data.clear()
                    st.rerun()
            except Exception as e:
                st.error(f"YAML解析错误: {e}")


def render_clinical_editor(file_path: Path) -> None:
    """渲染临床场景编辑器"""
    data = load_yaml_file(file_path)
    scenarios = data.get('scenarios', [])

    st.info(f"🏥 共 {len(scenarios)} 个临床场景")

    del_indices = set()
    changed = False

    for si, sc in enumerate(scenarios):
        with st.expander(f"🏥 {sc['condition']} ({len(sc['nodes'])}个知识点)", expanded=False):
            new_name = st.text_input("场景名称", value=sc['condition'], key=f"cs_name_{si}")
            if new_name != sc['condition']:
                sc['condition'] = new_name
                changed = True

            new_tips = st.text_area("临床提示", value=sc.get('tips', ''), key=f"cs_tips_{si}", height=80)
            if new_tips != sc.get('tips', ''):
                sc['tips'] = new_tips
                changed = True

            st.markdown("**关联知识点**")
            new_nodes_text = ""
            for nd in sc.get('nodes', []):
                nid = nd.get('id', '')
                role = nd.get('role', '')
                new_nodes_text += f"{nid}, {role}\n"
            edited_text = st.text_area(
                "每行格式: KE_ID, 作用说明",
                value=new_nodes_text.strip(),
                key=f"cs_nodes_{si}",
                height=80
            )

            new_nodes = []
            for line in edited_text.strip().split('\n'):
                parts = line.strip().split(',', 1)
                if parts and parts[0].strip():
                    new_nodes.append({
                        'id': parts[0].strip(),
                        'role': parts[1].strip() if len(parts) > 1 else ''
                    })
            sc['nodes'] = new_nodes

            if st.button("🗑️ 删除此场景", key=f"cs_del_{si}"):
                del_indices.add(si)
                changed = True

    if st.button("➕ 新增场景", use_container_width=True):
        scenarios.append({'condition': '新临床场景', 'nodes': [], 'tips': ''})
        changed = True

    if changed or del_indices:
        if st.button("💾 保存所有修改", type="primary", use_container_width=True):
            keep = [sc for i, sc in enumerate(scenarios) if i not in del_indices]
            data['scenarios'] = keep
            if save_yaml_file(file_path, data):
                st.success(f"✅ 已保存 {len(keep)} 个临床场景！")
                st.cache_data.clear()
                st.rerun()

    with st.expander("✏️ 直接编辑 YAML（高级）", expanded=False):
        import yaml
        ed = st.text_area("YAML", value=yaml.dump(data, allow_unicode=True), height=400)
        if st.button("💾 直接保存", type="primary"):
            try:
                new_data = yaml.safe_load(ed)
                if save_yaml_file(file_path, new_data):
                    st.success("已保存")
                    st.cache_data.clear()
                    st.rerun()
            except Exception as e:
                st.error(f"YAML解析错误: {e}")


def render_simple_text_editor(filename: str, file_path: Path) -> None:
    """渲染简单文本编辑器"""
    if filename == "02-知识关系.yaml":
        render_edges_editor(file_path)
    elif filename == "03-试题映射.yaml":
        render_exam_editor(file_path)
    elif filename == "04-临床映射.yaml":
        render_clinical_editor(file_path)
    else:
        data = load_yaml_file(file_path)
        import yaml
        ed = st.text_area("编辑", value=yaml.dump(data, allow_unicode=True), height=500)
        if st.button("💾 保存", type="primary"):
            try:
                new_data = yaml.safe_load(ed)
                if save_yaml_file(file_path, new_data):
                    st.success("已保存")
                    st.cache_data.clear()
                    st.rerun()
            except Exception as e:
                st.error(f"YAML解析错误: {e}")


def render_yaml_editor() -> None:
    """渲染YAML编辑器"""
    st.markdown("## ✏️ 内容编辑器")
    sel = st.selectbox("选择文件", list(YAML_FILES.keys()), key="ye_sel")
    if not sel:
        return
    fp = YAML_FILES[sel]
    st.caption(f"📄 {sel} ({fp.stat().st_size/1024:.1f}KB)")
    if sel == "01-知识节点库_优化版.yaml":
        render_node_form_editor(fp)
    else:
        render_simple_text_editor(sel, fp)


def render_sync_tab_export_questions(qs: List) -> None:
    """渲染试题导出标签页"""
    st.markdown("将试题库按题型×章节导出为 Markdown 表格文件，方便打印或分享。")

    if not qs:
        st.warning("试题库为空，请先导入试题")
        return

    st.info(f"当前试题库共 {len(qs)} 道题")

    c1, c2 = st.columns(2)
    with c1:
        exp_type = st.selectbox("筛选题型（留空=全部）", ["全部"] + sorted(set(q.get('type', '') for q in qs)))
    with c2:
        exp_ch = st.selectbox("筛选章节（留空=全部）", ["全部"] + sorted(set(q.get('chapter', '') for q in qs if q.get('chapter'))))

    fd = [
        q for q in qs
        if (exp_type == "全部" or q.get('type') == exp_type)
        and (exp_ch == "全部" or q.get('chapter') == exp_ch)
    ]

    if fd:
        md_lines = generate_questions_markdown(fd, exp_type, exp_ch)
        export_md = '\n'.join(md_lines)

        st.download_button(
            "📥 下载试题总览.md",
            data=export_md,
            file_name=f"试题总览_{exp_ch or '全部'}.md",
            mime="text/markdown",
            use_container_width=True
        )

        with st.expander("📄 预览导出内容", expanded=False):
            st.markdown(export_md[:3000] + ("\n...(截断)" if len(export_md) > 3000 else ""))


def generate_questions_markdown(fd: List, exp_type: str, exp_ch: str) -> List[str]:
    """生成试题Markdown内容"""
    md_lines = [
        "# 运动学试题库总览",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"共 {len(fd)} 道题（筛选条件：题型={exp_type}, 章节={exp_ch}）",
        "",
    ]

    by_type = {}
    for q in fd:
        by_type.setdefault(q.get('type', '其他'), []).append(q)

    q_idx = 0
    for qt in TYPE_ORDER:
        if qt not in by_type:
            continue
        md_lines.append(f"## {qt}（{len(by_type[qt])}题）")
        md_lines.append("")
        md_lines.append("| # | 章节 | 题目 | 答案 | 难度 |")
        md_lines.append("|---|------|------|------|------|")
        for q in by_type[qt]:
            q_idx += 1
            ch = q.get('chapter', '')
            question = q.get('question', '')[:50]
            answer = q.get('answer', '')[:30]
            diff = '★' * q.get('difficulty', 3)
            md_lines.append(f"| {q_idx} | {ch} | {question} | {answer} | {diff} |")
        md_lines.append("")

    md_lines.extend(generate_chapter_statistics(fd))
    return md_lines


def generate_chapter_statistics(fd: List) -> List[str]:
    """生成章节统计"""
    lines = [
        "## 章节分布统计",
        "",
        "| 章节 | 单选题 | 填空题 | 名词解释 | 简答题 | 综合分析 | 合计 |",
        "|------|--------|--------|----------|--------|----------|------|",
    ]

    ch_count = {}
    for q in fd:
        ch = q.get('chapter', '')
        qt = q.get('type', '')
        ch_count.setdefault(ch, {'单项选择题': 0, '填空题': 0, '名词解释': 0, '简答题': 0, '综合分析题': 0})
        ch_count[ch][qt] += 1

    for ch, counts in sorted(ch_count.items()):
        total = sum(counts.values())
        lines.append(
            f"| {ch} | {counts['单项选择题']} | {counts['填空题']} | "
            f"{counts['名词解释']} | {counts['简答题']} | {counts['综合分析题']} | {total} |"
        )

    return lines


def render_sync_tab_paper_analysis(papers: List, nodes: List, by_id: Dict) -> None:
    """渲染试卷分析标签页"""
    st.markdown("从试卷映射数据生成阅卷分析报告，显示每套试卷的知识点覆盖和难度分布。")

    if not papers:
        st.warning("暂无试卷数据")
        return

    question_map = {q['id']: q for q in load_question_bank()}

    for paper in papers:
        q_count = sum(get_part_question_count(p) for p in paper.get('parts', []))
        if q_count == 0:
            continue

        tested_ids = []
        for part in paper.get('parts', []):
            for nid in get_part_node_ids(part, question_map):
                if nid not in tested_ids:
                    tested_ids.append(nid)

        report = generate_paper_analysis_report(paper, tested_ids, nodes, by_id)

        st.download_button(
            f"📥 下载 {paper['name']} 分析报告",
            data=report,
            file_name=f"{paper['name']}_阅卷分析.md",
            mime="text/markdown",
            use_container_width=True,
            key=f"dl_{paper['name']}"
        )

        with st.expander(f"📄 预览 {paper['name']}", expanded=False):
            st.markdown(report[:2000] + ("\n...(截断)" if len(report) > 2000 else ""))


def generate_paper_analysis_report(
    paper: Dict,
    tested_ids: List,
    nodes: List,
    by_id: Dict
) -> str:
    """生成试卷分析报告"""
    q_count = sum(get_part_question_count(p) for p in paper.get('parts', []))

    lines = [
        f"# 📊 {paper['name']} — 阅卷分析报告",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"共 {q_count} 道题，覆盖 {len(tested_ids)} 个知识点",
        "",
        "## 覆盖的知识点",
        "",
        "| ID | 知识点 | 模块 | 章节 | 重要性 | 难度 | 临床关联 |",
        "|----|--------|------|------|--------|------|----------|",
    ]

    imp_sum = 0
    diff_sum = 0
    mod_dist = {}

    for nid in tested_ids:
        node = by_id.get(nid)
        if node:
            name = node.get('name', '')
            mod = node.get('module', '')
            ch = node.get('chapter', '')
            imp = node.get('importance', 1)
            diff = node.get('difficulty', 1)
            clinical = node.get('clinical', '')[:20]
            imp_sum += imp
            diff_sum += diff
            mod_dist[mod] = mod_dist.get(mod, 0) + 1
            lines.append(
                f"| {nid} | {name} | {mod} | {ch} | {'⭐'*imp} | {'★'*diff} | {clinical} |"
            )

    lines.append("")
    lines.append("## 覆盖统计")
    lines.append(f"- 平均重要性：{imp_sum/max(len(tested_ids),1):.2f}/5")
    lines.append(f"- 平均难度：{diff_sum/max(len(tested_ids),1):.2f}/5")
    lines.append(f"- 模块分布：{', '.join(f'{k}({v})' for k,v in sorted(mod_dist.items()))}")

    all_high = [
        n for n in nodes
        if n.get('importance', 1) >= 4 and n['id'] not in tested_ids
    ]
    if all_high:
        lines.append("")
        lines.append("## ⚠️ 高重要性但未覆盖的知识点")
        all_high.sort(key=lambda x: -x.get('importance', 1))
        for n in all_high[:10]:
            star = '⭐' * n.get('importance', 1)
            lines.append(f"- **{n['id']}** {n['name']} (重要性{star})")

    return '\n'.join(lines)


def render_sync() -> None:
    """渲染同步管理页面"""
    st.markdown("## 🔄 同步管理与数据导出")

    st.markdown("### 📋 数据同步")
    st.markdown("`06-知识点总览.md` ↔ `01-知识节点库_优化版.yaml`")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("📄 MD → YAML", use_container_width=True):
            ok, out = run_sync_command("md2yaml")
            if ok:
                st.success("✅ 完成")
                st.code(out)
            else:
                st.error(out)
    with c2:
        if st.button("📄 YAML → MD", use_container_width=True):
            ok, out = run_sync_command("yaml2md")
            if ok:
                st.success("✅ 完成")
                st.code(out)
            else:
                st.error(out)

    st.markdown("---")
    st.markdown("### 📤 数据导出")

    tab1, tab2 = st.tabs(["📝 试题总览", "📊 试卷分析报告"])

    with tab1:
        qs = load_question_bank()
        render_sync_tab_export_questions(qs)

    with tab2:
        papers = load_exam_mapping()
        nodes = load_nodes()
        by_id, _, _, _, _ = build_index(nodes)
        render_sync_tab_paper_analysis(papers, nodes, by_id)


def render_analysis_tab_priority(ns_list: List, by_module: Dict) -> None:
    """渲染优先级分析标签页"""
    st.markdown("重要性×2 + 频率×3 + 难度×1")
    c1, c2 = st.columns(2)
    with c1:
        fm = st.selectbox("模块", ["全部"] + list(by_module.keys()), key="pr_m")
    with c2:
        nn = st.selectbox("显示", [20, 50, 100], index=1, key="pr_n")

    fd = [s for s in ns_list if fm == "全部" or s['module'] == fm]
    fd.sort(key=lambda x: -x['priority'])

    for s in fd[:nn]:
        stars = "⭐" * s['importance'] + "☆" * (5 - s['importance'])
        ftag = f"📝×{s['exam_count']}" if s['exam_count'] else ""
        st.markdown(f"**{s['id']}** {s['name']} {stars} {ftag}")
        st.progress(
            min(s['priority'] / 20, 1),
            f"优先级{s['priority']} | {'★'*s['difficulty']}{'☆'*(5-s['difficulty'])} | {s['module']}>{s['chapter']}"
        )
        st.caption(f"🏥 {s['clinical']}")


def render_analysis_tab_coverage(
    nodes: List,
    by_id: Dict,
    by_module: Dict,
    exams: List,
    active: List
) -> None:
    """渲染覆盖度分析标签页"""
    tested = set()
    tested_by_module = defaultdict(set)
    tested_by_diff = defaultdict(set)
    question_map = {q['id']: q for q in load_question_bank()}

    for paper in exams:
        if paper['name'] not in active:
            continue
        for part in paper.get('parts', []):
            for nid in get_part_node_ids(part, question_map):
                tested.add(nid)
                if nid in by_id:
                    n = by_id[nid]
                    mod = n.get('module', '')
                    diff = n.get('difficulty', 1)
                    tested_by_module[mod].add(nid)
                    tested_by_diff[diff].add(nid)

    st.info(f"📊 覆盖{len(tested)}/{len(nodes)}({len(tested)/len(nodes)*100:.0f}%)")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**模块覆盖**")
        for mod in sorted(by_module.keys()):
            total = len(by_module.get(mod, []))
            cnt = len(tested_by_module.get(mod, set()))
            st.markdown(f"{mod}:{cnt}/{total}")
            st.progress(min(cnt / max(total, 1), 1.0))
    with c2:
        st.markdown("**难度分布**")
        for d in range(1, 6):
            total = len([n for n in nodes if n.get('difficulty', 1) == d])
            cnt = len(tested_by_diff.get(d, set()))
            st.markdown(f"难度{d}:{cnt}/{total}")
            st.progress(min(cnt / max(total, 1), 1.0))

    st.markdown("#### ⚠️ 高重要性未考")
    ut = sorted(
        [n for n in nodes if n['id'] not in tested and n.get('importance', 1) >= 4],
        key=lambda x: -x.get('importance', 1)
    )
    for n in ut[:10]:
        st.markdown(f"- ⭐{'★'*n.get('importance', 1)} {n['id']} {n['name']}")


def render_analysis_tab_heatmap(nodes: List, exam_freq: Counter, ns_list: List) -> None:
    """渲染热力图标签页"""
    st.markdown("### 🔥 热力图分析")

    if not exam_freq:
        st.warning("⚠️ 暂无考试数据，请先在上方选择试卷或导入试卷")
        return

    st.markdown(f"**📊 统计：共 {len(nodes)} 个知识点，{len(exam_freq)} 个被考过**")

    chs = defaultdict(lambda: {'total': 0, 'tested': 0, 'freq': 0})
    for n in nodes:
        ch = n.get('chapter', '')
        if not ch:
            ch = '未分类'
        chs[ch]['total'] += 1
        chs[ch]['tested'] += 1 if n['id'] in exam_freq else 0
        chs[ch]['freq'] += exam_freq.get(n['id'], 0)

    ch_list = sorted(chs.items(), key=lambda x: -x[1]['freq'])

    st.markdown(f"**章节统计：{len(ch_list)} 个章节，总频次 {sum(s['freq'] for _, s in ch_list)}**")

    st.markdown("#### 📊 章节考试频次热力图")
    max_freq = max((s['freq'] for _, s in ch_list), default=1)
    for ch, stt in ch_list:
        heat = min(stt['freq'] / max_freq * 100, 100)
        st.markdown(
            f'<div style="background:linear-gradient(90deg,#ff6b6b {heat}%,#f0f0f0 {heat}%);'
            f'padding:8px 12px;border-radius:4px;margin:4px 0;border:1px solid #ddd">'
            f'<strong>{ch}</strong> — {stt["total"]}个知识点, {stt["tested"]}个已考({stt["tested"]/stt["total"]*100:.0f}%), {stt["freq"]}次</div>',
            unsafe_allow_html=True
        )

    st.markdown("#### 📈 章节覆盖度对比")
    for ch, stt in ch_list:
        st.markdown(f"**{ch}** — {stt['tested']}/{stt['total']} ({stt['tested']/stt['total']*100:.0f}%)")
        st.progress(min(stt['tested'] / max(stt['total'], 1), 1.0))

    st.markdown("#### 🔥 Top15 高频知识点")
    top15 = sorted([s for s in ns_list if s['exam_count'] > 0], key=lambda x: -x['exam_count'])[:15]
    if top15:
        for i, s in enumerate(top15, 1):
            st.markdown(f"**{i}.** {s['name']} ({s['id']}) — 📝×{s['exam_count']}")
    else:
        st.info("暂无高频考点数据")


def render_analysis_tab_suggestions(ns_list: List) -> None:
    """渲染建议标签页"""
    st.markdown("### 💡 出题建议")

    untested_important = [s for s in ns_list if s['exam_count'] == 0 and s['importance'] >= 4]

    if not untested_important:
        st.success("✅ 所有高重要性知识点都已被考过！")
        return

    st.markdown(f"#### ✅ 建议新出题（共 {len(untested_important)} 个高重要性未考知识点）")
    for s in sorted(untested_important, key=lambda x: -x['priority'])[:15]:
        st.markdown(f"- ⭐{'★'*s['importance']} {s['name']}({s['id']})")

    st.markdown("#### ⚡ 可加频率")
    for s in sorted(
        [s for s in ns_list if s['exam_count'] == 1 and s['importance'] >= 4],
        key=lambda x: -x['importance']
    )[:10]:
        st.markdown(f"- ⭐{'★'*s['importance']} {s['name']}({s['id']})")


def render_analysis(
    nodes: List,
    by_id: Dict,
    by_chapter: Dict,
    by_module: Dict
) -> None:
    """渲染教学数据分析页面"""
    st.markdown("## 📈 教学数据决策分析")
    exams = load_exam_mapping()
    all_pn = [p['name'] for p in exams]
    st.caption("数据来源: 03-试题映射.yaml")
    st.caption(f"已录{len(exams)}套: {', '.join(all_pn)}")

    if not exams:
        st.error("❌ 未加载到任何试卷数据！请检查 03-试题映射.yaml 文件")
        return

    total_items = sum(get_part_question_count(part) for p in exams for part in p.get('parts', []))
    st.caption(f"共 {total_items} 道题目")

    archive_dir = os.path.expanduser("~/Documents/教学与课程建设/运动学课程/运动学试卷归档/md 试卷集合")
    if os.path.isdir(archive_dir):
        md_files = [f for f in os.listdir(archive_dir) if f.endswith('.md') and not f.startswith('.')]
        avail = [os.path.splitext(f)[0] for f in md_files]
        newp = [p for p in avail if p not in set(all_pn)]
        if newp:
            with st.expander(f"📂 本地还有{len(newp)}套未导入"):
                cols = st.columns(3)
                for idx, pn in enumerate(newp[:30]):
                    if cols[idx % 3].button(pn, key=f"imp_{pn}"):
                        st.session_state['page'] = 'upload'
                        st.rerun()

    sp = st.multiselect("📋 选择试卷（留空=全部）", options=all_pn, default=all_pn, key="ap_sel")
    active = sp if sp else all_pn

    def calc(pns):
        freq = Counter()
        question_map = {q['id']: q for q in load_question_bank()}
        for paper in exams:
            if paper['name'] not in pns:
                continue
            for part in paper.get('parts', []):
                for nid in get_part_node_ids(part, question_map):
                    freq[nid] += 1
        return freq

    exam_freq = calc(active)

    st.markdown(f"**调试信息：** 选中 {len(active)} 套试卷，考频统计 {len(exam_freq)} 个知识点")
    if exam_freq:
        st.markdown(f"**高频知识点示例：** {list(exam_freq.most_common(5))}")

    ns_list = []
    for n in nodes:
        nid = n['id']
        imp = n.get('importance', 1)
        diff = n.get('difficulty', 1)
        freq = exam_freq.get(nid, 0)
        ns_list.append({
            'id': nid,
            'name': n.get('name', ''),
            'module': n.get('module', ''),
            'chapter': n.get('chapter', ''),
            'importance': imp,
            'difficulty': diff,
            'exam_count': freq,
            'priority': imp * 2 + freq * 3 + diff,
            'clinical': n.get('clinical', '')[:30]
        })

    t1, t2, t3, t4 = st.tabs(["🎯 优先级", "📊 覆盖度", "🔥 热力图", "💡 建议"])

    with t1:
        st.markdown("### 🎯 优先级分析")
        render_analysis_tab_priority(ns_list, by_module)

    with t2:
        st.markdown("### 📊 覆盖度分析")
        render_analysis_tab_coverage(nodes, by_id, by_module, exams, active)

    with t3:
        st.markdown("### 🔥 热力图分析")
        st.write(f"调试: exam_freq={len(exam_freq)}, ns_list={len(ns_list)}")
        try:
            render_analysis_tab_heatmap(nodes, exam_freq, ns_list)
        except Exception as e:
            st.error(f"热力图渲染错误: {e}")

    with t4:
        st.markdown("### 💡 出题建议")
        st.write(f"调试: ns_list={len(ns_list)}")
        try:
            render_analysis_tab_suggestions(ns_list)
        except Exception as e:
            st.error(f"建议渲染错误: {e}")


def render_exam_upload(by_id: Dict, by_name: Dict, nodes: List) -> None:
    """渲染试卷上传页面"""
    st.markdown("## 📤 试卷上传与解析")
    st.markdown("""
    **上传流程：**
    1. 上传试卷文件（支持 .md / .docx / .pdf）
    2. 确认解析出的试题
    3. 设置试卷信息和章节
    4. 保存 → 试题自动存入试题库，试卷存储试题ID引用
    """)

    if 'parsed_questions' not in st.session_state or st.session_state.get('upload_restart', False):
        st.session_state['upload_restart'] = False
        up = st.file_uploader("选择文件", type=["md", "docx", "pdf"])

        if not up:
            lp = st.text_input("本地路径", placeholder="~/Documents/.../xxx.md")
            if lp and st.button("📂 读取"):
                is_valid, path, error_msg = validate_path(lp)
                if is_valid and path:
                    up = type('O', (), {
                        'name': os.path.basename(path),
                        'read': lambda: open(path, 'rb').read()
                    })()
                else:
                    st.error(error_msg)

        if not up:
            return

        fname = up.name
        raw = up.read()
        ext = fname.rsplit('.', 1)[-1].lower() if '.' in fname else ''
        raw_text = ""

        with st.spinner(f"解析 {fname}..."):
            try:
                if ext == 'md':
                    raw_text = raw.decode('utf-8', errors='replace')
                elif ext == 'docx':
                    import io
                    import docx
                    doc = docx.Document(io.BytesIO(raw))
                    raw_text = '\n'.join([p.text for p in doc.paragraphs])
                elif ext == 'pdf':
                    import fitz
                    doc = fitz.open(stream=raw, filetype="pdf")
                    raw_text = ''.join([p.get_text() + '\n' for p in doc])
                else:
                    st.error(f"不支持{ext}")
                    return
            except Exception as e:
                st.error(f"解析失败: {e}")
                logger.error(f"文件解析失败: {e}")
                return

        st.success(f"✅ {len(raw_text)}字符")
        with st.expander("📄 原文"):
            st.text_area("", raw_text, height=300)

        questions = parse_exam_text(raw_text)

        if not questions:
            st.warning("未解析出题目")
            mt = st.text_area("手动输入（每行一题）", height=200)
            if mt:
                for i, line in enumerate(mt.strip().split('\n'), 1):
                    if line.strip():
                        questions.append({
                            'num': i,
                            'text': line.strip()[:60],
                            'full_text': line.strip(),
                            'q_type': '单项选择题',
                            'options': [],
                            'blank_count': 0
                        })

        if not questions:
            return

        st.session_state['parsed_questions'] = questions
        st.session_state['upload_fname'] = fname

    pq = st.session_state.get('parsed_questions', [])
    st.info(f"📝 共{len(pq)}题")

    to_del = []
    type_grp = {'单项选择题': [], '填空题': [], '名词解释': [], '简答题': [], '综合分析题': [], '其他': []}

    for i, q in enumerate(st.session_state['parsed_questions'][:80]):
        qt = normalize_question_type(q.get('q_type', '其他'))
        q['q_type'] = qt
        type_grp.setdefault(qt, []).append((i, q))

    for qt, items in type_grp.items():
        if not items:
            continue
        ic = QUESTION_ICONS.get(qt, '📝')
        st.markdown(f"**{ic} {qt}** ({len(items)}题)")
        for i, q in items:
            c1, c2 = st.columns([1, 10])
            with c1:
                if st.checkbox("", key=f"del_{q['num']}_{i}"):
                    to_del.append(i)
            with c2:
                txt = q.get('full_text') or q.get('text') or '(新题)'
                if qt == '单项选择题' and q.get('options'):
                    txt += ' [' + '|'.join(q['options'][:4]) + ']'
                st.text_input(
                    f"{ic}#{q['num']}",
                    value=txt[:70],
                    key=f"txt_{q['num']}_{i}",
                    label_visibility="collapsed"
                )

    b1, b2, b3 = st.columns(3)
    with b1:
        if st.button("🗑️ 删除选中", use_container_width=True):
            keep = [
                q for i, q in enumerate(st.session_state['parsed_questions'])
                if i not in to_del
            ]
            st.session_state['parsed_questions'] = keep
            st.rerun()
    with b2:
        if st.button("➕ 新增", use_container_width=True):
            mx = max([q.get('num', 0) for q in st.session_state['parsed_questions']] or [0])
            st.session_state['parsed_questions'].append({
                'num': mx + 1,
                'text': '',
                'full_text': '',
                'q_type': '单项选择题',
                'options': [],
                'blank_count': 0
            })
            st.rerun()
    with b3:
        if st.button("✅ 确认试题", type="primary", use_container_width=True):
            for i, q in enumerate(st.session_state['parsed_questions']):
                ed = st.session_state.get(f"txt_{q['num']}_{i}", '')
                if ed:
                    q['full_text'] = ed
                    q['text'] = ed[:60]
            st.session_state['questions_confirmed'] = True
            st.rerun()

    if not st.session_state.get('questions_confirmed', False):
        st.stop()

    questions = st.session_state.get('parsed_questions', [])
    if not questions:
        st.error("试题数据丢失，请重新上传")
        for key in ['parsed_questions', 'upload_fname', 'questions_confirmed', 'questions_confirmed_saved', 'upload_restart']:
            st.session_state.pop(key, None)
        st.stop()

    st.session_state['questions_confirmed_saved'] = True
    st.success(f"✅ 确认{len(questions)}题")

    st.markdown("---")
    st.markdown("### 📋 试卷信息设置")

    saved_fn = st.session_state.get('upload_fname', '试卷')
    default_name = saved_fn.rsplit('.', 1)[0] if '.' in saved_fn else saved_fn

    c1, c2 = st.columns(2)
    with c1:
        pn = st.text_input("试卷名称", value=default_name, key="up_pn")
    with c2:
        pd = st.date_input("考试日期", key="up_pd")

    default_chapter = ""
    if questions:
        first_q = questions[0].get('full_text', '')
        for node in nodes:
            if node.get('name', '') in first_q or node.get('chapter', '') in first_q:
                default_chapter = node.get('chapter', '')
                break

    chapter = st.text_input("默认章节（可选）", value=default_chapter, key="up_ch",
                           placeholder="如：肩关节肌动学")

    st.markdown("### 🔗 知识点关联（可选）")
    st.caption("为每道题关联知识点，便于后续分析")

    mappings = {}
    for i, q in enumerate(questions[:30]):
        ar = match_knowledge_points(q.get('full_text', q['text']), nodes)
        mids = [m[0] for m in ar]
        mnames = [f"{m[0]}—{by_id.get(m[0], {}).get('name', '?')}" for m in ar]

        c1, c2, c3 = st.columns([1, 4, 3])
        with c1:
            st.markdown(f"**{q['num']}**")
        with c2:
            st.caption(q.get('full_text', '')[:40] or '(空)')
        with c3:
            dv = ','.join(mids[:2]) if mids else ""
            mappings[q['num']] = st.text_input(
                "知识点ID",
                value=dv,
                key=f"qmap_{i}",
                label_visibility="collapsed",
                placeholder="KE_007,KE_008"
            )

    if st.button("💾 保存试卷和试题", type="primary", use_container_width=True):
        with st.spinner("保存中..."):
            questions_to_save = st.session_state.get('parsed_questions', [])
            logger.info(f"准备保存 {len(questions_to_save)} 道试题")

            if not questions_to_save:
                st.error("试题数据丢失，请重新上传")
                for key in ['parsed_questions', 'upload_fname', 'questions_confirmed', 'questions_confirmed_saved', 'upload_restart']:
                    st.session_state.pop(key, None)
                st.stop()

            existing_questions = load_question_bank()
            existing_ids = {q.get('id') for q in existing_questions}

            max_id = 0
            for qid in existing_ids:
                if isinstance(qid, str) and qid.startswith('Q'):
                    try:
                        num = int(qid[1:])
                        max_id = max(max_id, num)
                    except ValueError:
                        pass

            question_id_map = {}
            new_questions = []

            for q in questions_to_save:
                max_id += 1
                qid = f"Q{max_id:03d}"

                while qid in existing_ids:
                    max_id += 1
                    qid = f"Q{max_id:03d}"

                nids = mappings.get(q['num'], '').strip()
                node_list = []
                if nids:
                    node_list = [x.strip() for x in nids.replace('，', ',').split(',') if x.strip()]

                new_q = {
                    'id': qid,
                    'type': normalize_question_type(q.get('q_type', '单项选择题')),
                    'chapter': chapter,
                    'question': q.get('full_text', '')[:200],
                    'options': q.get('options', []),
                    'answer': '',
                    'difficulty': 3,
                    'nodes': node_list
                }

                new_questions.append(new_q)
                question_id_map[q['num']] = qid
                existing_ids.add(qid)
                logger.info(f"映射试题 {q['num']} -> {qid}")

            logger.info(f"question_id_map: {question_id_map}")

            all_questions = existing_questions + new_questions
            if not save_question_bank(all_questions):
                st.error("保存试题库失败")
                return

            parts_by_type = defaultdict(list)
            for q in questions_to_save:
                qt = normalize_question_type(q.get('q_type', '单项选择题'))
                if qt == '其他' or qt not in TYPE_ORDER:
                    qt = '单项选择题'
                qid = question_id_map.get(q['num'])
                logger.info(f"处理试题 {q['num']}, 类型={qt}, qid={qid}")
                if qid:
                    parts_by_type[qt].append(qid)

            logger.info(f"parts_by_type: {dict(parts_by_type)}")

            parts = []
            for qt in TYPE_ORDER:
                if qt in parts_by_type and parts_by_type[qt]:
                    parts.append({
                        'name': qt,
                        'question_ids': parts_by_type[qt]
                    })

            logger.info(f"最终 parts: {parts}")

            paper = {
                'name': pn,
                'date': str(pd),
                'parts': parts
            }

            if not add_paper(paper):
                st.error("保存试卷失败")
                return

            st.cache_data.clear()
            for key in ['parsed_questions', 'upload_fname', 'questions_confirmed', 'questions_confirmed_saved', 'upload_restart']:
                st.session_state.pop(key, None)

            st.success(f"✅ 已保存「{pn}」！")
            st.info(f"📊 新增 {len(new_questions)} 道试题到试题库")
            st.info("即将跳转到试卷库...")
            import time
            time.sleep(1.5)
            st.session_state['page'] = 'exam'
            st.rerun()


def render_question_bank(by_id: Dict) -> None:
    """渲染试题库页面"""
    st.markdown("## 📋 试题库")

    t1, t2, t3 = st.tabs(["📖 浏览题库", "✏️ 编辑试题", "📤 导入试题"])

    with t1:
        qs = load_question_bank()
        if not qs:
            st.info("题库为空，请导入或添加试题")
        else:
            st.info(f"📊 共 {len(qs)} 道试题")

            c1, c2, c3 = st.columns(3)
            with c1:
                tf = st.selectbox("题型", ["全部"] + TYPE_ORDER, key="qb_type")
            with c2:
                chs = sorted(set(q.get('chapter', '') for q in qs if q.get('chapter')))
                cf = st.selectbox("章节", ["全部"] + chs, key="qb_chapter")
            with c3:
                search_text = st.text_input("搜索", placeholder="关键词", key="qb_search")

            fd = [
                q for q in qs
                if (tf == "全部" or q.get('type') == tf)
                and (cf == "全部" or q.get('chapter') == cf)
                and (not search_text or search_text.lower() in q.get('question', '').lower())
            ]
            st.caption(f"匹配 {len(fd)} 题")

            for q in fd[:50]:
                ic = QUESTION_ICONS.get(q.get('type', ''), '📝')
                with st.expander(
                    f"{ic} {q.get('id', '?')} [{q.get('type', '')}] {q.get('chapter', '')} — {q.get('question', '')[:40]}",
                    expanded=False
                ):
                    st.markdown(f"**题目:** {q.get('question', '')}")

                    options = q.get('options', [])
                    if options:
                        st.markdown("**选项:**")
                        for opt in options:
                            st.markdown(f"- {opt}")

                    if q.get('answer'):
                        st.markdown(f"**答案:** {q['answer']}")

                    st.markdown(f"**难度:** {'⭐' * q.get('difficulty', 3)}{'☆' * (5 - q.get('difficulty', 3))}")

                    nodes = q.get('nodes', [])
                    if nodes:
                        st.markdown("**关联知识点:**")
                        for nid in nodes:
                            node = by_id.get(nid)
                            if node:
                                st.markdown(f"- ✅ {node.get('name', nid)} ({nid})")
                            else:
                                st.markdown(f"- ❌ {nid}")

    with t2:
        st.markdown("### ✏️ 编辑试题")

        edit_mode = st.radio("操作", ["添加新试题", "编辑现有试题", "删除试题"], horizontal=True)

        if edit_mode == "添加新试题":
            with st.form("add_question_form"):
                st.markdown("#### 添加新试题")

                c1, c2 = st.columns(2)
                with c1:
                    new_type = st.selectbox("题型", TYPE_ORDER, key="add_q_type")
                    new_difficulty = st.slider("难度", 1, 5, 3, key="add_q_diff")
                with c2:
                    new_chapter = st.text_input("章节", key="add_q_chapter", placeholder="如：肩关节肌动学")
                    new_nodes = st.text_input("关联知识点ID", key="add_q_nodes", placeholder="KE_007,KE_008")

                new_question = st.text_area("题目内容", height=100, key="add_q_question")

                new_options = st.text_area(
                    "选项（每行一个，仅单项选择题需要）",
                    height=80,
                    key="add_q_options",
                    placeholder="A. xxx\nB. xxx\nC. xxx\nD. xxx"
                )

                new_answer = st.text_input("答案", key="add_q_answer")

                if st.form_submit_button("➕ 添加试题", type="primary"):
                    if not new_question.strip():
                        st.error("请输入题目内容")
                    else:
                        options_list = []
                        if new_options.strip():
                            options_list = [opt.strip() for opt in new_options.strip().split('\n') if opt.strip()]

                        nodes_list = []
                        if new_nodes.strip():
                            nodes_list = [n.strip() for n in new_nodes.replace('，', ',').split(',') if n.strip()]

                        question_data = {
                            'type': new_type,
                            'chapter': new_chapter,
                            'question': new_question,
                            'options': options_list,
                            'answer': new_answer,
                            'difficulty': new_difficulty,
                            'nodes': nodes_list
                        }

                        qid = add_question_to_bank(question_data)
                        if qid:
                            st.success(f"✅ 已添加试题 {qid}")
                            st.cache_data.clear()
                            st.rerun()
                        else:
                            st.error("添加失败")

        elif edit_mode == "编辑现有试题":
            qs = load_question_bank()
            if not qs:
                st.info("题库为空")
            else:
                q_options = [f"{q['id']} - {q.get('question', '')[:30]}" for q in qs]
                selected_idx = st.selectbox("选择试题", range(len(q_options)), format_func=lambda x: q_options[x])

                if selected_idx is not None:
                    q = qs[selected_idx]

                    with st.form("edit_question_form"):
                        st.markdown(f"#### 编辑试题 {q['id']}")

                        c1, c2 = st.columns(2)
                        with c1:
                            current_type = normalize_question_type(q.get('type', TYPE_ORDER[0]))
                            edit_type = st.selectbox("题型", TYPE_ORDER,
                                                    index=TYPE_ORDER.index(current_type) if current_type in TYPE_ORDER else 0,
                                                    key=f"edit_q_type_{q['id']}")
                            edit_difficulty = st.slider("难度", 1, 5, q.get('difficulty', 3),
                                                       key=f"edit_q_diff_{q['id']}")
                        with c2:
                            edit_chapter = st.text_input("章节", value=q.get('chapter', ''),
                                                        key=f"edit_q_chapter_{q['id']}")
                            edit_nodes = st.text_input("关联知识点ID",
                                                      value=','.join(q.get('nodes', [])),
                                                      key=f"edit_q_nodes_{q['id']}")

                        edit_question = st.text_area("题目内容", value=q.get('question', ''),
                                                    height=100, key=f"edit_q_question_{q['id']}")

                        edit_options = st.text_area(
                            "选项（每行一个）",
                            value='\n'.join(q.get('options', [])),
                            height=80,
                            key=f"edit_q_options_{q['id']}"
                        )

                        edit_answer = st.text_input("答案", value=q.get('answer', ''),
                                                   key=f"edit_q_answer_{q['id']}")

                        if st.form_submit_button("� 保存修改", type="primary"):
                            options_list = []
                            if edit_options.strip():
                                options_list = [opt.strip() for opt in edit_options.strip().split('\n') if opt.strip()]

                            nodes_list = []
                            if edit_nodes.strip():
                                nodes_list = [n.strip() for n in edit_nodes.replace('，', ',').split(',') if n.strip()]

                            updates = {
                                'type': edit_type,
                                'chapter': edit_chapter,
                                'question': edit_question,
                                'options': options_list,
                                'answer': edit_answer,
                                'difficulty': edit_difficulty,
                                'nodes': nodes_list
                            }

                            if update_question_in_bank(q['id'], updates):
                                st.success(f"✅ 已更新试题 {q['id']}")
                                st.cache_data.clear()
                                st.rerun()
                            else:
                                st.error("更新失败")

        elif edit_mode == "删除试题":
            qs = load_question_bank()
            if not qs:
                st.info("题库为空")
            else:
                st.warning("⚠️ 删除试题将同时从所有试卷中移除该试题引用")

                q_options = [f"{q['id']} - {q.get('question', '')[:30]}" for q in qs]
                selected_idx = st.selectbox("选择要删除的试题", range(len(q_options)),
                                           format_func=lambda x: q_options[x])

                if selected_idx is not None:
                    q = qs[selected_idx]
                    st.markdown(f"**即将删除:** {q['id']}")
                    st.markdown(f"**题目:** {q.get('question', '')[:100]}")

                    if st.button("🗑️ 确认删除", type="primary"):
                        if delete_question_from_bank(q['id']):
                            st.success(f"✅ 已删除试题 {q['id']}")
                            st.cache_data.clear()
                            st.rerun()
                        else:
                            st.error("删除失败")

    with t3:
        st.markdown("### 📥 导入试题")
        st.markdown("""
        **导入格式说明：**
        - 每道题以数字开头，如 `1. 题目内容`
        - 选项以字母开头，如 `A. 选项内容`
        - 答案行以 `答案:` 开头
        - 难度行以 `难度:` 开头（1-5）
        """)

        TP = GRAPH_DIR / "试题导入模板.md"
        if TP.exists():
            with open(TP) as f:
                tc = f.read()
            st.download_button(
                "📄 下载模板",
                data=tc,
                file_name="试题导入模板.md",
                mime="text/markdown",
                use_container_width=True
            )

        import_text = st.text_area("粘贴试题内容", height=300, key="qb_import_text")

        if st.button("📥 导入试题", type="primary"):
            if not import_text.strip():
                st.error("请输入试题内容")
            else:
                questions = parse_exam_text(import_text)
                if not questions:
                    st.error("未解析出试题")
                else:
                    existing = load_question_bank()
                    existing_ids = {q['id'] for q in existing}

                    new_questions = []
                    for q in questions:
                        qid = get_next_question_id()
                        while qid in existing_ids:
                            num = int(qid[1:]) + 1
                            qid = f"Q{num:03d}"

                        new_q = {
                            'id': qid,
                            'type': normalize_question_type(q.get('q_type', '单项选择题')),
                            'chapter': '',
                            'question': q.get('full_text', '')[:200],
                            'options': q.get('options', []),
                            'answer': '',
                            'difficulty': 3,
                            'nodes': []
                        }
                        new_questions.append(new_q)
                        existing_ids.add(qid)

                    all_questions = existing + new_questions
                    if save_question_bank(all_questions):
                        st.success(f"✅ 导入 {len(new_questions)} 道试题")
                        st.cache_data.clear()
                        st.rerun()
                    else:
                        st.error("导入失败")


def render_dashboard(
    nodes: List,
    edges: List,
    by_module: Dict,
    by_chapter: Dict,
    by_id: Dict
) -> None:
    """渲染仪表盘"""
    qb_path = GRAPH_DIR / "05-试题库.yaml"
    qb_count = 0
    if qb_path.exists():
        data = load_yaml_file(qb_path)
        qb_count = len(data.get('questions', []))

    try:
        exam_count = len(load_exam_mapping())
    except:
        exam_count = 0

    st.markdown(
        f'''<div style="background:linear-gradient(135deg,#1a237e,#3949ab,#5c6bc0);
        border-radius:16px;padding:40px;margin-bottom:32px;color:white;">
        <div style="font-size:2rem;font-weight:700;">📚 运动学知识图谱</div>
        <div style="font-size:1.05rem;opacity:0.9;max-width:700px;margin-top:8px;">
        基于知识点的多媒体教学知识管理系统</div>
        <div style="margin-top:16px;font-size:0.85rem;opacity:0.7;">
        {len(nodes)}知识点 · {len(edges)}关系 · {len(by_module)}模块 · {len(by_chapter)}章</div></div>''',
        unsafe_allow_html=True
    )

    st.markdown("### 📊 核心数据")
    metrics = [
        ("知识点", len(nodes), "📌"),
        ("模块", len(by_module), "🗂️"),
        ("关系", len(edges), "🔗"),
        ("试卷", exam_count, "📄"),
        ("试题库", qb_count, "📝"),
        ("临床", len(load_clinical_scenarios()), "🏥")
    ]
    cols = st.columns(6)
    for i, (lb, val, ic) in enumerate(metrics):
        with cols[i]:
            st.markdown(
                f'<div style="background:#fff;border:1px solid #e8ecf1;border-radius:12px;'
                f'padding:20px 12px;text-align:center;box-shadow:0 2px 12px rgba(0,0,0,0.06);">'
                f'<div style="font-size:1.5rem;">{ic}</div>'
                f'<div style="font-size:2rem;font-weight:700;color:#1a237e;">{val}</div>'
                f'<div style="font-size:0.8rem;color:#7f8c8d;">{lb}</div></div>',
                unsafe_allow_html=True
            )

    st.markdown("### ⚡ 快捷入口")
    links = [
        ("📋 知识点概览", "overview", "按模块/章节浏览"),
        ("🔍 查询", "search", "按名称/ID搜索"),
        ("📈 分析", "analysis", "出卷决策·热力图"),
        ("📤 上传", "upload", "试卷解析映射"),
        ("📚 试卷库", "exam", "历年试卷管理"),
        ("📑 试题库", "question_bank", "结构化题库")
    ]
    ca, cb, cc = st.columns(3)
    for idx, (t, p, d) in enumerate(links):
        with [ca, cb, cc][idx % 3]:
            st.markdown(
                f'<div style="background:#fff;border:1px solid #e8ecf1;border-radius:10px;'
                f'padding:16px;margin-bottom:8px;box-shadow:0 2px 8px rgba(0,0,0,0.04);">'
                f'<div style="font-weight:600;color:#1a237e;">{t}</div>'
                f'<div style="font-size:0.82rem;color:#7f8c8d;">{d}</div></div>',
                unsafe_allow_html=True
            )
            if st.button("→ 进入", key=f"db_{p}", use_container_width=True):
                st.session_state['page'] = p
                st.rerun()

    st.markdown("### 📦 模块分布")
    colors = ['#4db6ac', '#ff8a65', '#ba68c8', '#90caf9', '#a5d6a7', '#ffe082']
    cols = st.columns(6)
    for i, mod in enumerate(MODULE_ORDER):
        cnt = len(by_module.get(mod, []))
        with cols[i]:
            st.markdown(
                f'<div style="background:#fff;border-top:3px solid {colors[i]};'
                f'border-radius:10px;padding:16px 8px;text-align:center;'
                f'box-shadow:0 2px 8px rgba(0,0,0,0.04);">'
                f'<div style="font-size:1.6rem;font-weight:700;color:{colors[i]};">{cnt}</div>'
                f'<div style="font-size:0.8rem;color:#7f8c8d;">{mod}</div></div>',
                unsafe_allow_html=True
            )


def main():
    """主函数"""
    with st.spinner("加载知识图谱数据..."):
        nodes = load_nodes()
        edges = load_edges()
        by_id, by_name, by_chapter, by_module, by_type = build_index(nodes)

    st.sidebar.markdown(
        '<div style="padding:16px 0;text-align:center;">'
        '<div style="font-size:1.3rem;font-weight:700;">📚 运动学知识图谱</div>'
        '<div style="font-size:0.72rem;opacity:0.5;">Knowledge Graph Studio</div></div>',
        unsafe_allow_html=True
    )
    st.sidebar.markdown("---")

    page = st.session_state.get('page', 'dashboard')
    nav_groups = {
        "🏠 首页": {'dashboard': '📊 仪表盘'},
        "📖 知识管理": {
            'overview': '📋 知识点概览',
            'search': '🔍 知识点查询',
            'graph': '🔗 知识关系图谱',
            'clinical': '🏥 临床场景'
        },
        "📝 试题管理": {
            'upload': '📤 试卷上传',
            'exam': '📚 试卷库',
            'question_bank': '📑 试题库'
        },
        "📈 教学分析": {'analysis': '📊 数据分析'},
        "🔧 工具": {
            'yaml_editor': '✏️ 内容编辑器',
            'sync': '🔄 同步管理'
        },
    }

    for gn, items in nav_groups.items():
        st.sidebar.markdown(
            f'<p style="font-size:0.7rem;text-transform:uppercase;letter-spacing:1px;'
            f'opacity:0.45;margin:12px 0 4px;padding-left:4px;">{gn}</p>',
            unsafe_allow_html=True
        )
        for key, label in items.items():
            tp = "primary" if page == key else "secondary"
            if st.sidebar.button(label, key=f"nav_{key}", use_container_width=True, type=tp):
                st.session_state['page'] = key
                st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.markdown(
        f'<p style="font-size:0.68rem;opacity:0.45;text-align:center;">'
        f'{len(nodes)}知识点 · {len(edges)}关系 · {len(by_module)}模块</p>',
        unsafe_allow_html=True
    )

    if page == 'dashboard':
        render_dashboard(nodes, edges, by_module, by_chapter, by_id)
    elif page == 'overview':
        render_overview(nodes, by_module, by_chapter)
    elif page == 'search':
        render_search(nodes, by_id, by_name, by_chapter, by_module, edges)
    elif page == 'analysis':
        render_analysis(nodes, by_id, by_chapter, by_module)
    elif page == 'graph':
        render_graph(nodes, by_id, edges)
    elif page == 'clinical':
        render_clinical(nodes, by_id, edges)
    elif page == 'exam':
        render_exam(nodes, by_id)
    elif page == 'detail':
        render_detail(nodes, by_id, edges)
    elif page == 'sync':
        render_sync()
    elif page == 'yaml_editor':
        render_yaml_editor()
    elif page == 'upload':
        render_exam_upload(by_id, by_name, nodes)
    elif page == 'question_bank':
        render_question_bank(by_id)


if __name__ == '__main__':
    try:
        import streamlit.runtime.scriptrunner
        main()
    except ImportError:
        print("请使用 'streamlit run 图谱查询_UI.py' 启动")
