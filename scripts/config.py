#!/usr/bin/env python3
"""运动学知识图谱配置模块"""

from pathlib import Path
from typing import Dict, List

GRAPH_DIR = Path(__file__).resolve().parent.parent
SYNC_SCRIPT = GRAPH_DIR / "scripts" / "同步知识库.py"

YAML_FILES = {
    "01-知识节点库_优化版.yaml": GRAPH_DIR / "01-知识节点库_优化版.yaml",
    "02-知识关系.yaml": GRAPH_DIR / "02-知识关系.yaml",
    "03-试题映射.yaml": GRAPH_DIR / "03-试题映射.yaml",
    "04-临床映射.yaml": GRAPH_DIR / "04-临床映射.yaml",
    "05-试题库.yaml": GRAPH_DIR / "05-试题库.yaml",
}

ALLOWED_DIRECTORIES = [
    Path.home() / "Documents",
    Path.home() / "Downloads",
    GRAPH_DIR,
]

MODULE_COLORS: Dict[str, str] = {
    '绪论': '#4db6ac',
    '上肢': '#ff8a65',
    '躯干': '#ba68c8',
    '下肢': '#90caf9',
    '步态': '#a5d6a7',
    '综合': '#ffe082',
}

EDGE_STYLES: Dict[str, Dict[str, any]] = {
    'prerequisite': {'color': '#aaa', 'width': 1, 'dashes': True},
    'extends': {'color': '#1976d2', 'width': 2},
    'applies': {'color': '#388e3c', 'width': 2},
    'applies_to': {'color': '#388e3c', 'width': 2},
    'compares': {'color': '#f57c00', 'width': 1, 'dashes': True},
    'relates_to': {'color': '#f57c00', 'width': 1.5},
    'contains': {'color': '#d81b60', 'width': 1.5},
    'causes': {'color': '#e53935', 'width': 2.5},
    'clinical': {'color': '#e53935', 'width': 2.5},
}

TYPE_LABELS: Dict[str, str] = {
    'prerequisite': '前驱',
    'extends': '延伸',
    'applies': '应用',
    'applies_to': '应用',
    'compares': '对比',
    'relates_to': '相关',
    'contains': '包含',
    'causes': '因果',
    'clinical': '临床',
}

QUESTION_TYPES: Dict[str, str] = {
    '单项选择题': '单项选择题',
    '填空题': '填空题',
    '名词解释': '名词解释',
    '简答题': '简答题',
    '综合分析题': '综合分析题',
}

QUESTION_ICONS: Dict[str, str] = {
    '单项选择题': '🔘',
    '填空题': '＿＿',
    '名词解释': '📖',
    '简答题': '✍️',
    '综合分析题': '🔗',
    '其他': '📝',
}

MODULE_ORDER: List[str] = ['绪论', '上肢', '躯干', '下肢', '步态', '综合']

TYPE_ORDER: List[str] = ['单项选择题', '填空题', '名词解释', '简答题', '综合分析题']

NETWORK_OPTIONS = """
{
  "physics": {
    "forceAtlas2Based": {"gravitationalConstant": -80, "centralGravity": 0.01, "springLength": 120, "springConstant": 0.08},
    "maxVelocity": 30, "solver": "forceAtlas2Based", "timestep": 0.35,
    "stabilization": {"iterations": 200}
  },
  "interaction": {"hover": true, "tooltipDelay": 100, "navigationButtons": true, "keyboard": true},
  "edges": {"smooth": {"type": "continuous", "forceDirection": "none"}}
}
"""

SKIP_PATTERNS = [
    r'^得分$',
    r'^阅卷',
    r'^我承诺',
    r'^签名',
    r'^专业.*班级.*姓名',
    r'^题号',
    r'^总分',
    r'^上海杉达',
    r'^课程名称',
    r'^\d+\s*分',
    r'^注意事项',
    r'^考试',
    r'^日期',
    r'^时间',
    r'^闭卷',
    r'^开卷',
    r'^共\s*\d+\s*页',
    r'^\d+\s*/\s*\d+',
]
