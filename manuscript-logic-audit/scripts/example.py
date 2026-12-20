"""Build a small fictional tutorial to illustrate the review format."""
from pathlib import Path
import json
import sys


def write(path, obj):
    with path.open('x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def make(folder):
    folder.mkdir(parents=True, exist_ok=True)
    write(folder / 'paper.json', {
        'abstract': '延长存放时间会导致薄膜变脆。',
        'procedure': '仅观察两个不同批次，早期样本均为甲批，晚期样本均为乙批。',
        'results': '乙批样本的断裂伸长率低于甲批。'})
    write(folder / 'spec.json', {
        'case_id': 'fictional-film', 'facets': ['推理链', '方法', '原始记录'],
        'sources': [{'id': k, 'path': 'paper.json', 'pointer': '/' + k}
                    for k in ('abstract', 'procedure', 'results')]})
    # This record applies only to this built-in miniature text.
    from audit import inventory, loads
    ctx, _, blocks = inventory(loads((folder / 'spec.json').read_text(encoding='utf8')), folder)
    write(folder / 'notes.json', {
        'version': ctx['version'], 'read_chunks': [b['chunk'] for b in blocks],
        'anchors': {
            'a': {'source': 'abstract', 'role': '作者结论', 'quote': '延长存放时间会导致薄膜变脆。'},
            'm': {'source': 'procedure', 'role': '方法限制', 'quote': '早期样本均为甲批，晚期样本均为乙批。'},
            'r': {'source': 'results', 'role': '观察', 'quote': '乙批样本的断裂伸长率低于甲批。'}},
        'checks': [
            {'id': 'C1', 'facets': ['推理链', '方法'], 'status': 'issue',
             'claim': '存放时间有独立的因果效应', 'cross_section': True,
             'refs': ['a', 'm', 'r'], 'target': 'a', 'kind': 'insufficient', 'severity': 'major',
             'reason': '时间与批次完全重叠，现有比较无法分离二者。',
             'alternative': '批次差异仍可解释观测值。材料没有给出同批不同存放时间的数据。',
             'impact': '因果解释须撤回，但保留批次比较。',
             'revision': '将摘要首句改为实际观测，并注明无法识别时间效应。',
             'replacement': '晚期乙批的断裂伸长率低于早期甲批，现有比较无法分离批次与存放时间的影响。',
             'test': '核对批次与伸长率方向，并检查摘要已不再断言因果。'},
            {'id': 'C2', 'facets': ['原始记录'], 'status': 'review',
             'claim': '断裂伸长率方向与原始表是否相符', 'refs': ['r'],
             'reason': '只提供了结果叙述，不能独立核对方向。', 'next': '要求提供原始表和批次映射。'}]})


if __name__ == '__main__':
    make(Path(sys.argv[1]))
