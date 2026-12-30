"""Source-backed reading structures, separate from the supplier's frozen chart.

Only literal plate relations are computed. Traditional meanings stay named,
conditional model readings; these structures do not produce a total verdict.
"""

from liuyao.assets import load_json
from copy import deepcopy

STEMS = '甲乙丙丁戊己庚辛壬癸'
BRANCHES = '子丑寅卯辰巳午未申酉戌亥'
STEM_PHASE = dict(zip(STEMS, '木木火火土土金金水水'))
GENERATES = {'木':'火','火':'土','土':'金','金':'水','水':'木'}
CONTROLS = {'木':'土','土':'水','水':'火','火':'金','金':'木'}
_READINGS = load_json("knowledge/traditional-readings.json")
LIUYAO_SOURCE = _READINGS["source"]


def relationship(a, b):
    if a is None or b is None:
        return None
    if a == b:
        return '比和'
    if GENERATES.get(a) == b:
        return '生'
    if GENERATES.get(b) == a:
        return '受生'
    if CONTROLS.get(a) == b:
        return '克'
    if CONTROLS.get(b) == a:
        return '受克'
    return None


def liuyao_branches(chart, selections):
    """Preserve authoritative selection; expose conditional candidate facts."""
    from .liuyao_strength_chain import _normalized_lines, _environment
    from .liuyao_judgment import _effectiveness_facts
    lines = _normalized_lines(chart)
    advanced=chart.get('高级关系事实',{})
    changed_branches=chart.get('之卦',{}).get('地支',[])
    month, day, void = _environment(chart)
    branches=[]
    for row in selections:
        selection=deepcopy(row.get('selection') or {})
        for target in selection.get('目标') or []:
            for candidate in target.get('候选') or []:
                position=candidate.get('爻位')
                layer=candidate.get('来源层','')
                branch={'role':row.get('role'),'candidate':deepcopy(candidate),
                    'original_selection_status':target.get('状态'),
                    'application_condition':'此具体候选被当前模型按具名两现/取用口径选用时；不改变原自动选择或声称已唯一裁定',
                    'authoritative_selection_changed':False}
                if type(position) is int and ('本卦' in layer or '明现' in layer):
                    conditional=deepcopy(target)
                    conditional['选定爻位']=[position]
                    branch['conditional_role_facts']=_effectiveness_facts(
                        {'目标':[conditional]},lines,changed_branches,month,day,void,advanced)
                else:
                    branch['layer_facts']={
                        'primary':deepcopy(chart.get('本卦')),
                        'changed':deepcopy(chart.get('之卦')),
                        'flying_hidden':deepcopy(advanced.get('关系图',{}).get('飞伏',[])),
                        'statement':_READINGS["branch_statement"]}
                branches.append(branch)
    return {'reading_edition':'traditional-liuyao-20261011.1','source':LIUYAO_SOURCE,
            'branches':branches,
            'methods':deepcopy(_READINGS['methods']),
            'knowledge_card_ids':['liuyao.classical.self','liuyao.classical.multiple','liuyao.classical.framing','liuyao.classical.far-near'],
            'timing_scope':_READINGS["timing_scope"]}
