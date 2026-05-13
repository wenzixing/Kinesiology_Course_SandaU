#!/usr/bin/env python3
"""运动学知识图谱工具模块"""

import re
import yaml
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from collections import defaultdict, Counter

from config import (
    GRAPH_DIR, ALLOWED_DIRECTORIES, EDGE_STYLES, TYPE_LABELS,
    QUESTION_TYPES, SKIP_PATTERNS
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

SECTION_PATTERN = re.compile(r'^[一二三四五六七八九十]+[、.．]\s*(.+?)(?:\（.*?\）)?$')
QUESTION_NUMBER_PATTERN = re.compile(r'^(\d+)\s*[.、）\)]\s*(.+)')
OPTION_PATTERN = re.compile(r'^([A-Ea-e])[.、）\)]\s*(.+)')
BLANK_PATTERN = re.compile(r'[＿_]{2,}')
QUESTION_TYPE_ALIASES = {
    '选择题': '单项选择题',
    '单选题': '单项选择题',
}


def validate_path(path_str: str) -> Tuple[bool, Optional[Path], str]:
    """
    验证路径是否在允许的目录范围内
    
    Args:
        path_str: 用户输入的路径字符串
        
    Returns:
        (是否有效, Path对象或None, 错误消息)
    """
    try:
        path = Path(path_str).expanduser().resolve()
        
        for allowed_dir in ALLOWED_DIRECTORIES:
            try:
                path.relative_to(allowed_dir.resolve())
                if path.exists() and path.is_file():
                    return True, path, ""
            except ValueError:
                continue
        
        return False, None, f"路径不在允许的目录范围内: {', '.join(str(d) for d in ALLOWED_DIRECTORIES)}"
    except Exception as e:
        logger.error(f"路径验证失败: {e}")
        return False, None, f"路径验证失败: {str(e)}"


def load_yaml_file(file_path: Path) -> Dict[str, Any]:
    """
    安全加载YAML文件
    
    Args:
        file_path: YAML文件路径
        
    Returns:
        解析后的字典
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        logger.error(f"YAML解析错误 {file_path}: {e}")
        return {}
    except FileNotFoundError:
        logger.warning(f"文件不存在: {file_path}")
        return {}
    except Exception as e:
        logger.error(f"加载文件失败 {file_path}: {e}")
        return {}


def save_yaml_file(file_path: Path, data: Dict[str, Any]) -> bool:
    """
    保存数据到YAML文件
    
    Args:
        file_path: 目标文件路径
        data: 要保存的数据
        
    Returns:
        是否保存成功
    """
    try:
        logger.info(f"正在保存YAML文件: {file_path}")
        with open(file_path, 'w', encoding='utf-8') as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
        logger.info(f"YAML文件保存成功: {file_path}")
        return True
    except PermissionError as e:
        logger.error(f"权限不足，无法保存文件 {file_path}: {e}")
        return False
    except Exception as e:
        logger.error(f"保存YAML文件失败 {file_path}: {e}")
        return False


def load_nodes() -> List[Dict[str, Any]]:
    """加载知识节点"""
    file_path = GRAPH_DIR / '01-知识节点库_优化版.yaml'
    data = load_yaml_file(file_path)
    
    if not data or 'nodes' not in data:
        logger.warning("知识节点库为空或格式错误")
        return []
    
    nodes = []
    for node in data.get('nodes', []):
        if 'id' in node:
            node.setdefault('difficulty', 1)
            node.setdefault('importance', 1)
            node.setdefault('exercises', [])
            node.setdefault('exams', [])
            nodes.append(node)
    
    logger.info(f"加载了 {len(nodes)} 个知识节点")
    return nodes


def load_edges() -> List[Dict[str, str]]:
    """加载知识关系"""
    file_path = GRAPH_DIR / '02-知识关系.yaml'
    data = load_yaml_file(file_path)
    
    if not data or 'edges' not in data:
        logger.warning("知识关系库为空或格式错误")
        return []
    
    edges = []
    for edge in data.get('edges', []):
        if all(k in edge for k in ['source', 'target', 'type']):
            edge.setdefault('note', '')
            edges.append(edge)
    
    logger.info(f"加载了 {len(edges)} 条知识关系")
    return edges


def load_clinical_scenarios() -> List[Dict[str, Any]]:
    """加载临床场景"""
    file_path = GRAPH_DIR / '04-临床映射.yaml'
    data = load_yaml_file(file_path)
    
    if not data:
        logger.warning("临床映射库为空或格式错误")
        return []
    
    scenarios = data.get('scenarios') or data.get('clinical_scenarios') or []
    
    result = []
    for scenario in scenarios:
        if 'condition' in scenario:
            scenario.setdefault('nodes', scenario.get('related_nodes', []))
            scenario.setdefault('tips', scenario.get('clinical_tips', ''))
            result.append(scenario)
    
    logger.info(f"加载了 {len(result)} 个临床场景")
    return result


def load_exam_mapping() -> List[Dict[str, Any]]:
    """加载试卷映射"""
    file_path = GRAPH_DIR / '03-试题映射.yaml'
    data = load_yaml_file(file_path)
    
    if not data:
        return []
    
    papers = data.get('papers') or data.get('exams') or []
    
    result = []
    for paper in papers:
        if 'name' in paper:
            paper.setdefault('date', '')
            paper.setdefault('parts', [])
            result.append(paper)
    
    logger.info(f"加载了 {len(result)} 套试卷")
    return result


def save_exam_mapping(papers: List[Dict[str, Any]]) -> bool:
    """保存试卷映射"""
    file_path = GRAPH_DIR / '03-试题映射.yaml'
    data = {'papers': papers}
    return save_yaml_file(file_path, data)


def add_paper(paper: Dict[str, Any]) -> bool:
    """添加试卷"""
    papers = load_exam_mapping()
    papers.append(paper)
    logger.info(f"正在添加试卷: {paper.get('name', '未知')}")
    result = save_exam_mapping(papers)
    if result:
        logger.info(f"试卷添加成功")
    else:
        logger.error(f"试卷添加失败")
    return result


def delete_paper(paper_name: str) -> bool:
    """删除试卷"""
    papers = load_exam_mapping()
    papers = [p for p in papers if p.get('name') != paper_name]
    return save_exam_mapping(papers)


def load_question_bank() -> List[Dict[str, Any]]:
    """加载试题库"""
    file_path = GRAPH_DIR / '05-试题库.yaml'
    data = load_yaml_file(file_path)
    
    if not data:
        return []
    
    questions = data.get('questions') or data.get('items') or []
    
    result = []
    for q in questions:
        if 'id' in q or 'question' in q:
            q.setdefault('id', f"Q{len(result)+1:03d}")
            q['type'] = QUESTION_TYPE_ALIASES.get(q.get('type'), q.get('type', '单项选择题'))
            q.setdefault('chapter', '')
            q.setdefault('question', '')
            q.setdefault('options', [])
            q.setdefault('answer', '')
            q.setdefault('difficulty', 3)
            q.setdefault('nodes', [])
            result.append(q)
    
    logger.info(f"加载了 {len(result)} 道试题")
    return result


def save_question_bank(questions: List[Dict[str, Any]]) -> bool:
    """保存试题库"""
    file_path = GRAPH_DIR / '05-试题库.yaml'
    for question in questions:
        question['type'] = QUESTION_TYPE_ALIASES.get(question.get('type'), question.get('type', '单项选择题'))
    data = {'questions': questions}
    logger.info(f"正在保存试题库到 {file_path}，共 {len(questions)} 道试题")
    result = save_yaml_file(file_path, data)
    if result:
        logger.info(f"试题库保存成功")
    else:
        logger.error(f"试题库保存失败")
    return result


def get_next_question_id() -> str:
    """获取下一个试题ID"""
    questions = load_question_bank()
    if not questions:
        return "Q001"
    
    max_id = 0
    for q in questions:
        qid = q.get('id', 'Q000')
        if isinstance(qid, str) and qid.startswith('Q'):
            try:
                num = int(qid[1:])
                max_id = max(max_id, num)
            except ValueError:
                pass
    
    return f"Q{max_id + 1:03d}"


def add_question_to_bank(question: Dict[str, Any]) -> str:
    """添加试题到试题库，返回试题ID"""
    questions = load_question_bank()
    
    qid = question.get('id') or get_next_question_id()
    question['id'] = qid
    
    question['type'] = QUESTION_TYPE_ALIASES.get(question.get('type'), question.get('type', '单项选择题'))
    question.setdefault('chapter', '')
    question.setdefault('question', '')
    question.setdefault('options', [])
    question.setdefault('answer', '')
    question.setdefault('difficulty', 3)
    question.setdefault('nodes', [])
    
    questions.append(question)
    
    if save_question_bank(questions):
        logger.info(f"添加试题 {qid}")
        return qid
    
    return ""


def update_question_in_bank(qid, updates: Dict[str, Any]) -> bool:
    """更新试题库中的试题"""
    questions = load_question_bank()
    
    qid_str = str(qid)
    
    for i, q in enumerate(questions):
        if str(q.get('id')) == qid_str:
            questions[i].update(updates)
            logger.info(f"更新试题 {qid}")
            return save_question_bank(questions)
    
    logger.warning(f"未找到试题 {qid}")
    return False


def delete_question_from_bank(qid) -> bool:
    """从试题库删除试题"""
    questions = load_question_bank()
    qid_str = str(qid)
    questions = [q for q in questions if str(q.get('id')) != qid_str]
    logger.info(f"删除试题 {qid}")
    return save_question_bank(questions)


def build_index(nodes: List[Dict[str, Any]]) -> Tuple[
    Dict[str, Dict],
    Dict[str, Dict],
    Dict[str, List],
    Dict[str, List],
    Dict[str, List]
]:
    """
    构建知识节点索引
    
    Args:
        nodes: 知识节点列表
        
    Returns:
        (by_id, by_name, by_chapter, by_module, by_type)
    """
    by_id = {}
    by_name = {}
    by_chapter = defaultdict(list)
    by_module = defaultdict(list)
    by_type = defaultdict(list)
    
    for node in nodes:
        nid = node.get('id')
        if nid:
            by_id[nid] = node
            
        name = node.get('name', '')
        if name:
            by_name[name] = node
            
        chapter = node.get('chapter', '')
        if chapter:
            by_chapter[chapter].append(node)
            
        module = node.get('module', '')
        if module:
            by_module[module].append(node)
            
        node_type = node.get('type', '')
        if node_type:
            by_type[node_type].append(node)
    
    return by_id, by_name, by_chapter, by_module, by_type


def parse_exam_text(text: str) -> List[Dict[str, Any]]:
    """
    解析试卷文本，提取题目
    
    Args:
        text: 试卷文本内容
        
    Returns:
        解析出的题目列表
    """
    lines = text.split('\n')
    questions = []
    current_section = '单项选择题'
    current_question = None
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        section_match = SECTION_PATTERN.match(line)
        if section_match:
            section_title = section_match.group(1)
            for kw, qtype in QUESTION_TYPES.items():
                if kw in section_title:
                    current_section = qtype
                    break
            if current_question:
                questions.append(current_question)
                current_question = None
            continue
        
        if any(re.match(p, line) for p in SKIP_PATTERNS):
            continue
        
        option_match = OPTION_PATTERN.match(line)
        if option_match and current_question:
            current_question.setdefault('options', []).append(
                f"{option_match.group(1).upper()}. {option_match.group(2).strip()}"
            )
            continue
        
        q_match = QUESTION_NUMBER_PATTERN.match(line)
        if q_match:
            if current_question:
                questions.append(current_question)
            
            q_num = int(q_match.group(1))
            q_text = q_match.group(2).strip()
            blank_count = len(BLANK_PATTERN.findall(line))
            
            current_question = {
                'num': q_num,
                'text': q_text,
                'full_text': q_text,
                'q_type': current_section,
                'options': [],
                'blank_count': blank_count
            }
        elif current_question and len(line) > 5:
            if not OPTION_PATTERN.match(line):
                current_question['full_text'] += line
    
    if current_question:
        questions.append(current_question)
    
    seen = set()
    unique_questions = []
    for q in questions:
        key = q['full_text'][:30]
        if key not in seen and len(q['full_text']) > 8:
            seen.add(key)
            unique_questions.append(q)
    
    logger.info(f"解析出 {len(unique_questions)} 道题目")
    return unique_questions


def match_knowledge_points(
    text: str,
    nodes: List[Dict[str, Any]],
    top_n: int = 3
) -> List[Tuple[str, int]]:
    """
    匹配知识点
    
    Args:
        text: 题目文本
        nodes: 知识节点列表
        top_n: 返回前N个匹配
        
    Returns:
        [(知识点ID, 匹配分数), ...]
    """
    kw_index = defaultdict(list)
    
    for node in nodes:
        keywords = re.findall(
            r'[\u4e00-\u9fff\w]{2,}',
            f"{node.get('name', '')} {node.get('desc', '')} {node.get('chapter', '')} {node.get('clinical', '')}"
        )
        for kw in keywords:
            kw_index[kw].append(node['id'])
    
    scores = Counter()
    text_keywords = re.findall(r'[\u4e00-\u9fff\w]{2,}', text)
    
    for kw in text_keywords:
        for nid in kw_index.get(kw, []):
            scores[nid] += 1
    
    ranked = scores.most_common()
    if ranked:
        threshold = max(ranked[0][1] * 0.5, 1)
        ranked = [(nid, s) for nid, s in ranked if s >= threshold]
    
    return ranked[:top_n]


def get_edge_style(edge_type: str) -> Dict[str, Any]:
    """获取边的样式"""
    return EDGE_STYLES.get(edge_type, {'color': '#999', 'width': 1})


def get_type_label(edge_type: str) -> str:
    """获取关系类型的中文标签"""
    return TYPE_LABELS.get(edge_type, edge_type)
