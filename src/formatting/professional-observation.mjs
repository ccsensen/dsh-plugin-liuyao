import {dataText, readingText} from '../private-data.mjs'
import {snapshotOf,calendarPresentation,standardClock} from './calendar-presentation.mjs'
/** Model-only semantic annotations. Provider results, storage and calculations stay unchanged. */
import {supportsCompactObservation, compactProfessionalObservation} from './compact-observation.mjs'
import {createHash} from 'node:crypto'
import {semanticPresentation,presentationAnnotations,producerPresentationMeta,presentationSchemaKnown,focusedPresentationSchemaKnown,presentationCanonical,knownLiuyaoReadabilityEngine} from './model-presentation.mjs'
import {professionalModelAnnotations,liuyaoReadabilityProjection,readableLiuyaoStageValue,LIUYAO_STAGE_GLOSSARY} from './xuanshu-fact-presentation.mjs'
const owns = (value, key) => Object.hasOwn(value, key)
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const pick = (value, keys) => Object.fromEntries(keys.filter(key => owns(value, key)).map(key => [key, value[key]]))
const pointer = (path, key) => `${path}/${String(key).replaceAll('~', '~0').replaceAll('/', '~1')}`
const elements = new Set(['木', '火', '土', '金', '水'])
const nonempty = value => typeof value === 'string' && value.trim().length > 0
const stringList = value => Array.isArray(value) && value.every(nonempty)
const liuyaoDirections = new Map([
  ['生', ['生', 'source', 'target']], ['受生', ['生', 'target', 'source']],
  ['克', ['克', 'source', 'target']], ['受克', ['克', 'target', 'source']],
  ['同行', ['同五行', null, null]],
])
const endpointText = endpoint => `${endpoint.label}（${endpoint.element}）`
function directedMeaning(source, target, direction, enums) {
  const rule = enums.get(direction)
  if (!rule || !elements.has(source.element) || !elements.has(target.element)) return {action: null, statement: null, status: 'unresolved'}
  const [kind, actor, recipient] = rule, endpoints = {source, target}
  return {action: {kind, actor, recipient}, status: 'provider_enum_expanded',
    statement: actor ? `${endpointText(endpoints[actor])}${kind}${endpointText(endpoints[recipient])}`
      : `${endpointText(source)}与${endpointText(target)}同五行`}
}

const commonNotes = [
  '字段旁的注释只展开原结果语义，不新增排盘或裁决。annotation_key 标识新增注释键，删除该键即可恢复全部原字段；paths 和 source_fields 的 JSON pointer 以原提供方结果为根。有 record_id 的存储服务包装不加 /result，可直接用于 xuanshu_read_result。',
  '盘面事实、作用资格、传统解释和现实推断分别说明；未决、未知、未匹配和空列表保留原意。规则编号、算数、条款数量不是概率；多体系一致也不产生概率或现实置信度。',
]
const observation = JSON.parse(dataText('annotations/observation.json'))
const systemNotes = {liuyao: observation.system_notes}

function liuyaoHiddenEffectiveness(node, path) {
  if (node.规则集 !== 'liuyao_zengshan_buyi_hidden_spirit_facts_v1'
      || !['mixed_unresolved','usable_recast_preferred','unusable','insufficient_evidence'].includes(node.状态)
      || !['有用事实','无用事实'].every(key => Array.isArray(node[key])
        && node[key].every(fact => object(fact) && ['规则','事实','出处'].every(field => nonempty(fact[field]))))) return null
  const facts = ['有用事实','无用事实'].flatMap(group => node[group].map((fact,index) => {
    const opposite = group === '有用事实' ? '无用事实' : '有用事实'
    const field = pointer(pointer(path,group),index)
    return {provider_group:group,index,rule:fact.规则,fact:fact.事实,source:fact.出处,
      statement:`本次提供方有效性「${group}」第${index+1}项：按规则「${fact.规则}」，「${fact.事实}」被列为${group}（来源「${fact.出处}」）。这是原结果分组，不得按事实字面改放到${opposite}；单项不能替代原状态「${node.状态}」。`,
      source_fields:{rule:pointer(field,'规则'),fact:pointer(field,'事实'),source:pointer(field,'出处')}}
  }))
  return {kind:'liuyao_hidden_spirit_effectiveness',provider_status:node.状态,provider_ruleset:node.规则集,
    facts,source_fields:{status:pointer(path,'状态'),ruleset:pointer(path,'规则集'),
      useful:pointer(path,'有用事实'),adverse:pointer(path,'无用事实')},
    interpretation_boundary:readingText('hints', 'boundary')}
}

function liuyaoQualificationSentence(fact) {
  const state = (label, value) => value === 'unresolved' ? `${label}尚未决`
    : value === undefined ? `${label}未提供` : `${label}原状态为「${value}」`
  return `本条${state('作用资格', fact.资格?.状态)}；${state('作用先后顺序', fact.顺序?.状态)}。`
}

// Validate the provider enum against its typed endpoints; do not select a use
// spirit or resolve whether this structural relation can act.
const liuyaoGenerationPairs = new Set(['木火','火土','土金','金水','水木'])
const liuyaoControlPairs = new Set(['木土','土水','水火','火金','金木'])
const liuyaoBranchPhases = {子:'水',丑:'土',寅:'木',卯:'木',辰:'土',巳:'火',午:'火',未:'土',申:'金',酉:'金',戌:'土',亥:'水'}
function liuyaoFlyingHiddenReadings(base, advanced, basePath, graphPath, add) {
  const branches=base?.地支, phases=base?.五行
  if(advanced?.schema_version!=='liuyao_advanced_relations_v1'
      ||!Array.isArray(branches)||branches.length!==6||!branches.every(b=>earthlyBranches.has(b))
      ||!Array.isArray(phases)||phases.length!==6||!phases.every(e=>elements.has(e))
      ||!branches.every((b,i)=>liuyaoBranchPhases[b]===phases[i])
      ||!Array.isArray(base.伏神列表)||!Array.isArray(advanced.关系图?.飞伏)) return
  for(const [i,fact] of advanced.关系图.飞伏.entries()) {
    if(!object(fact)||fact.来源规则!=='liuyao-flying-hidden-placement-001'||fact.类别!=='飞伏'||fact.关系!=='飞伏定位'
        ||!object(fact.条件)||fact.条件.状态!=='matched'||!Array.isArray(fact.触发字段)||!Array.isArray(fact.参与方))continue
    const indices=fact.触发字段.map(s=>typeof s==='string'?s.match(/^本卦\.伏神列表\[(\d+)\]$/):null).filter(Boolean)
    if(indices.length!==1)continue
    const index=Number(indices[0][1]),hidden=base.伏神列表[index],flying=hidden?.飞神,line=hidden?.爻位
    if(!Number.isInteger(line)||line<1||line>6||!object(flying)
        ||!earthlyBranches.has(hidden?.地支)||!elements.has(hidden?.五行)
        ||liuyaoBranchPhases[hidden.地支]!==hidden.五行
        ||flying.地支!==branches[line-1]||flying.五行!==phases[line-1]
        ||fact.条件.爻位!==line||fact.条件.飞神地支!==flying.地支||fact.条件.伏神地支!==hidden.地支
        ||fact.参与方.length!==2||fact.参与方[0]!==`飞神${line}爻`||fact.参与方[1]!==`伏神候选${index+1}`)continue
    const source={layer:'本卦',line,branch:flying.地支,element:flying.五行,label:`飞神本卦${line}爻${flying.地支}`,
      source_fields:{branch:pointer(pointer(basePath,'地支'),line-1),element:pointer(pointer(basePath,'五行'),line-1)}}
    const target={layer:'本卦伏神候选',index:index+1,line,branch:hidden.地支,element:hidden.五行,label:`伏神候选${index+1}${hidden.地支}`}
    const meaning=directedMeaning(source,target,fact.条件.飞对伏五行,liuyaoDirections)
    if(meaning.status==='unresolved')continue
    const endpoints={source,target},action=meaning.action
    if(action.kind==='同五行'?source.element!==target.element
        :!(action.kind==='生'?liuyaoGenerationPairs:liuyaoControlPairs).has(endpoints[action.actor].element+endpoints[action.recipient].element))continue
    const directionStatement=`${meaning.statement}；从${endpointText(source)}观察，原关系为${fact.条件.飞对伏五行}`
    const hiddenPath=pointer(pointer(basePath,'伏神列表'),index),factPath=pointer(graphPath,i)
    add({kind:'liuyao_binary_relation_reading',relation_scope:'飞伏',fact_id:fact.fact_id??null,
      ...meaning,statement:`${directionStatement}${readingText('hints', 'hidden_direction')}${liuyaoQualificationSentence(fact)}${readingText('hints', 'hidden_scope')}`,
      source,target,actor:action.actor?endpoints[action.actor]:null,recipient:action.recipient?endpoints[action.recipient]:null,
      direction_statement:directionStatement,provider_relation:fact.条件.飞对伏五行,
      condition:{...fact.条件,飞对伏五行:directionStatement},qualifier:pick(fact,['资格','顺序','冲突状态','认证状态']),
      source_fields:{fact:factPath,direction:pointer(pointer(factPath,'条件'),'飞对伏五行'),hidden:hiddenPath,flying:pointer(hiddenPath,'飞神')}},factPath)
  }
}

function liuyaoAnalyzeFlyingHidden(value, add) {
  // These siblings are produced in one pinned analyze call from this single
  // chart digest. No cross-call or merely similar-birth stitching is performed.
  const input=value.actual_input, a=value.data?.analyses, h=a?.hexagram, r=a?.line_relations
  if(value.ok!==true||value.system!=='liuyao'||value.capability!=='analyze'
      ||value.schema_version!=='liuyao_portable_chart_v1'||value.engine_version!=='3.1.9'
      ||!presentationSchemaKnown(value)||!object(input)||!/^[a-f0-9]{64}$/.test(input.chart_sha256??'')
      ||!Array.isArray(input.analyses)||!['hexagram','line_relations'].every(k=>input.analyses.includes(k))
      ||!object(h?.primary)||!object(r?.advanced)||!object(r?.basic)
      ||h.capability_contract?.advanced_relations_contract?.schema_version!=='liuyao_advanced_relations_contract_v1'
      ||h.capability_contract.advanced_relations_contract.fact_schema!=='liuyao_advanced_relations_v1'
      ||h.capability_contract.advanced_relations_contract.rule_version!=='liuyao_advanced_relation_graph_v1'
      ||r.advanced.rule_version!=='liuyao_advanced_relation_graph_v1'
      ||r.basic.schema_version!=='liuyao_basic_relations_v1'||r.basic.rule_version!=='liuyao_month_day_line_relations_v1'
      ||!Array.isArray(r.basic.爻)||r.basic.爻.length!==6) return
  for(const node of [h,r,h.primary,r.advanced,r.basic])
    if(owns(node,'chart_sha256')&&node.chart_sha256!==input.chart_sha256)return
  if(!r.basic.爻.every((row,i)=>object(row)&&row.爻位===i+1
      &&row.地支===h.primary.地支?.[i]&&row.五行===h.primary.五行?.[i]))return
  liuyaoFlyingHiddenReadings(h.primary,r.advanced,'/data/analyses/hexagram/primary','/data/analyses/line_relations/advanced/关系图/飞伏',add)
}

function liuyaoAdvancedReadings(chart, path, add, completeReadingsKnown) {
  const advanced=chart.高级关系事实, base=chart.本卦, changed=chart.之卦
  if(advanced?.schema_version!=='liuyao_advanced_relations_v1' || !object(advanced.关系图)
      || !Array.isArray(base?.地支) || !Array.isArray(base?.五行)) return
  const graphPath=pointer(pointer(path,'高级关系事实'),'关系图')
  const endpoint=(layer,index)=>{
    const plate=layer==='本卦'?base:changed
    if(!Number.isInteger(index)||index<0||index>5||!earthlyBranches.has(plate?.地支?.[index])||!elements.has(plate?.五行?.[index]))return null
    return {layer,line:index+1,branch:plate.地支[index],element:plate.五行[index],
      source_fields:{branch:pointer(pointer(pointer(path,layer),'地支'),index),element:pointer(pointer(pointer(path,layer),'五行'),index)}}
  }
  if(completeReadingsKnown)liuyaoFlyingHiddenReadings(base,advanced,pointer(path,'本卦'),pointer(graphPath,'飞伏'),add)
  for(const [i,fact] of (Array.isArray(advanced.关系图.墓绝)?advanced.关系图.墓绝:[]).entries()) {
    if(!object(fact)||!['入动墓','入日墓','日绝','化墓','化绝'].includes(fact.关系)||!object(fact.条件)||!Array.isArray(fact.触发字段))continue
    const field=fact.触发字段.map(s=>typeof s==='string'?s.match(/^本卦\.五行\[(\d+)\]$/):null).find(Boolean)
    const target=field?endpoint('本卦',Number(field[1])):null
    if(!target||target.element!==fact.条件.目标五行)continue
    const isTomb=['入动墓','入日墓','化墓'].includes(fact.关系),conditionBranch=isTomb?fact.条件.墓支:fact.条件.绝支
    let source,sourceStatement
    if(fact.关系==='入动墓') {
      source=endpoint('本卦',fact.条件.动墓爻-1)
      sourceStatement=source?`本卦${source.line}爻${source.branch}${source.element}为本条动墓源`:null
    } else if(['化墓','化绝'].includes(fact.关系)) {
      if(!fact.触发字段.includes(`之卦.地支[${target.line-1}]`))continue
      source=endpoint('之卦',target.line-1)
      sourceStatement=source?`之卦${source.line}爻${source.branch}${source.element}为本条变化端点`:null
    } else {
      const day=chart.基础关系事实?.日月?.日辰
      if(!fact.触发字段.includes('基础关系事实.日月.日辰.地支')||!earthlyBranches.has(day?.地支))continue
      source={kind:'day_branch',branch:day.地支,source_fields:{branch:pointer(pointer(pointer(pointer(path,'基础关系事实'),'日月'),'日辰'),'地支')}}
      sourceStatement=`日辰${source.branch}为本条日辰源`
    }
    if(!source||source.branch!==conditionBranch)continue
    const qualifier=pick(fact,['资格','顺序','冲突状态','认证状态'])
    add({kind:'liuyao_advanced_relation_reading',fact_id:fact.fact_id??null,provider_relation:fact.关系,target,
      phase_source:source,...(isTomb?{tomb_source:source}:{absolute_branch:fact.条件.绝支}),condition:fact.条件,qualifier,
      statement:`${target.layer}${target.line}爻${target.branch}${target.element}：${sourceStatement}，本条机械关系为${fact.关系}（${conditionBranch}）；条件状态${fact.条件.状态??'未提供'}。${liuyaoQualificationSentence(fact)}`,
      source_fields:{fact:pointer(pointer(graphPath,'墓绝'),i)}},pointer(pointer(graphPath,'墓绝'),i))
  }
  for(const [i,fact] of (Array.isArray(advanced.关系图.动变)?advanced.关系图.动变:[]).entries()) {
    if(!object(fact)||!Array.isArray(fact.参与方)||!object(fact.条件)||!nonempty(fact.关系))continue
    const original=fact.参与方.find(s=>typeof s==='string'&&/^本卦[1-6]爻$/.test(s)), transformed=fact.参与方.find(s=>typeof s==='string'&&/^之卦[1-6]爻$/.test(s))
    const target=original?endpoint('本卦',Number(original[2])-1):null,source=transformed?endpoint('之卦',Number(transformed[2])-1):null
    if(!target||!source||target.line!==source.line||target.branch!==fact.条件.原支||source.branch!==fact.条件.变支)continue
    const returnAction=completeReadingsKnown&&fact.参与方.length===2&&['回头生','回头克'].includes(fact.关系)
      ? `之卦${source.line}爻${source.branch}${source.element}${fact.关系.slice(-1)}本卦${target.line}爻${target.branch}${target.element}。` : ''
    add({kind:'liuyao_advanced_relation_reading',fact_id:fact.fact_id??null,provider_relation:fact.关系,target,transformed:source,
      condition:fact.条件,qualifier:pick(fact,['资格','顺序','冲突状态','认证状态']),
      statement:`本卦${target.line}爻${target.branch}${target.element}变为之卦${source.line}爻${source.branch}${source.element}；本条五行关系为${fact.关系}，条件状态${fact.条件.状态??'未提供'}。${returnAction}${liuyaoQualificationSentence(fact)}${readingText('hints', 'movement_scope')}`,
      source_fields:{fact:pointer(pointer(graphPath,'动变'),i)}},pointer(pointer(graphPath,'动变'),i))
  }
}

function liuyaoRowLayer(node) {
  if(!object(node)||!Number.isInteger(node.爻位)||node.爻位<1||node.爻位>6||!elements.has(node.五行)) return null
  const index=node.爻位-1
  const hasTrigger=(fact,rule,field)=>object(fact)&&fact.来源规则===rule
    &&Array.isArray(fact.触发字段)&&fact.触发字段.includes(field)
  if(node.来源规则==='liuyao-transformed-line-environment-001')
    return !owns(node,'爻值')&&!owns(node,'动静')
      &&hasTrigger(node,'liuyao-transformed-line-environment-001',`之卦.地支[${index}]`)
      &&node.触发字段.includes(`之卦.五行[${index}]`) ? '之卦' : null
  // Original rows carry the actual casting value and its declared moving state,
  // plus their own basic-rule coordinates. A bare casting value is not a row.
  if(owns(node,'来源规则')||![6,7,8,9].includes(node.爻值)
    ||node.动静!==([6,9].includes(node.爻值)?'moving':'static')
    ||!hasTrigger(node.日冲,'liuyao-day-clash-opposition-001',`本卦.地支[${index}]`)
    ||!hasTrigger(node.旺衰,'liuyao-month-command-five-state-001',`本卦.五行[${index}]`)) return null
  for(const [key,label] of [['日辰作用','日辰'],['月建作用','月建']]) {
    const edge=node[key]
    if(!object(edge)||edge.来源规则!=='liuyao-five-elements-directional-001'
      ||!Array.isArray(edge.参与方)||edge.参与方[0]!==label||edge.参与方[1]!==`${node.爻位}爻`
      ||!elements.has(edge.源五行)||edge.目标五行!==node.五行) return null
  }
  return '本卦'
}

function liuyaoEnvironment(value, scope, consultation, lineContext) {
  const parties = Array.isArray(value.参与方) ? value.参与方 : []
  const source = {label: typeof parties[0] === 'string' ? parties[0] : '源', element: value.源五行}
  const target = {label: typeof parties[1] === 'string' ? parties[1] : '目标', element: value.目标五行}
  // The provider's changed-line trigger fields still name 本卦. Resolve the
  // layer only from a complete known basic-relations row, never that shorthand.
  if(lineContext && target.label===`${lineContext.line}爻` && target.element===lineContext.element) {
    target.label=`${lineContext.layer}${target.label}`
    target.layer=lineContext.layer
    target.line=lineContext.line
  }
  const meaning = directedMeaning(source, target, value.关系, liuyaoDirections)
  const effects = {'生':'receives_generation','受生':'generates_source','克':'receives_restriction','受克':'restricts_source','同行':'same_element'}
  const targetEffect = {'生':'受生','受生':'泄气','克':'受克','受克':'克制源方','同行':'同五行'}
  const actor = meaning.action?.actor ? {source,target}[meaning.action.actor] : null
  const recipient = meaning.action?.recipient ? {source,target}[meaning.action.recipient] : null
  const completeStatement = actor ? `${endpointText(actor)}${meaning.action.kind}${endpointText(recipient)}；相对于目标${endpointText(target)}，目标${targetEffect[value.关系] ?? '作用未决'}。` : meaning.action?.kind === '同五行' ? `${endpointText(source)}与${endpointText(target)}同五行，无施受方向。` : '实际施受方向未决。'
  return {kind: 'liuyao_element_relation', scope: scope ?? 'unknown', consultation, source, target, provider_relation: value.关系,
    actor_label: meaning.action?.actor ? {source,target}[meaning.action.actor].label : null,
    recipient_label: meaning.action?.recipient ? {source,target}[meaning.action.recipient].label : null,
    recipient_statement: `取用${consultation}、范围${scope ?? 'unknown'}：${completeStatement} 字段source/target是提供方观察端点，不等于施受角色。这只展开五行关系，不证明作用资格。`,
    relation_sentence: completeStatement,
    directed_edge: meaning.action?.actor ? {source: {source,target}[meaning.action.actor], target: {source,target}[meaning.action.recipient], kind: meaning.action.kind} : null,
    effect_on_subject: {status: 'subject_identity_not_established_by_environment_edge',
      target_label: target.label, effect_on_target: meaning.status === 'unresolved' ? 'unknown' : effects[value.关系],
      statement: `取用${consultation}、范围${scope ?? 'unknown'}：${meaning.statement ?? '方向未决'}；相对于目标${endpointText(target)}的关系为${effects[value.关系] ?? 'unknown'}。${readingText('hints', 'target_scope')}`},
    ...directedMeaning(source, target, value.关系, liuyaoDirections),
    qualifier: {effectiveness: owns(value, '作用资格') ? value.作用资格 : 'not_established_by_element_relation'},
    provenance: pick(value, ['来源规则', '认证状态', '冲突状态', '触发字段', '方向']),
  }
}
const earthlyBranches = new Set([... '子丑寅卯辰巳午未申酉戌亥'])
/** Annotations refer to exact provider nodes; they never replace or mutate them. */
export function professionalObservation(system, value, sourceNotes = {}) {
  const anchors = [], deduplicated = new Map()
  function add(anchor, path) {
    const signature = JSON.stringify(anchor)
    const previous = deduplicated.get(signature)
    if (previous) previous.paths.push(path)
    // Returned anchors cannot expose cached source resources or provider objects.
    else { const entry = {...structuredClone(anchor), paths: [path]}; anchors.push(entry); deduplicated.set(signature, entry) }
  }
  // Iterative traversal keeps deeply nested, otherwise valid JSON available.
  const consultations = new Set()
  const contexts = [value]
  while (contexts.length) {
    const node = contexts.pop()
    if (!object(node) && !Array.isArray(node)) continue
    if (object(node) && ['self','proxy'].includes(node.consultation)) consultations.add(node.consultation)
    contexts.push(...Object.values(node))
  }
  const consultation = consultations.size === 1 ? [...consultations][0] : 'unknown'
  const lineSchemasKnown=system==='liuyao'&&presentationSchemaKnown(value)
  const completeReadingsKnown=focusedPresentationSchemaKnown(value)
  if(system==='liuyao')liuyaoAnalyzeFlyingHidden(value,add)
  const pending = [{value, path: '', scope: null, lineLayer: null, lineContext: null}]
  while (pending.length) {
    const {value: node, path, scope, lineLayer, lineContext: inheritedLineContext} = pending.pop()
    if (node === null || typeof node !== 'object') continue
    // A complete changed row retains its own provider rule when a source page
    // omits the basic-relations parent. Nested legacy triggers still say 本卦.
    const rowLayer=lineSchemasKnown ? liuyaoRowLayer(node) : null
    const resolvedLayer=lineLayer&&rowLayer&&lineLayer!==rowLayer ? null : lineLayer??rowLayer
    const lineContext=system==='liuyao' && object(node) && resolvedLayer
      && Number.isInteger(node.爻位) && node.爻位>=1 && node.爻位<=6 && ['木','火','土','金','水'].includes(node.五行)
      ? {layer:resolvedLayer,line:node.爻位,element:node.五行} : inheritedLineContext
    if (object(node)) {
      if (system === 'liuyao') {
        if(object(node.高级关系事实)) liuyaoAdvancedReadings(node,path,add,completeReadingsKnown)
        const effectiveness = liuyaoHiddenEffectiveness(node, path)
        if (effectiveness) add(effectiveness, path)
        if (owns(node, '源五行') && owns(node, '目标五行') && owns(node, '关系')) add(liuyaoEnvironment(node, scope, consultation, lineContext), path)
        if (node.schema_version === 'liuyao_strength_chain_v1') {
          for (const section of ['subject', 'event'].filter(key => owns(node, key))) add({kind: 'liuyao_scope', scope: section,
            entry_count: Array.isArray(node[section]) ? node[section].length : null,
            provider_status: node.status ?? null, source_state: node.source_state ?? null,
            meaning: section === 'subject' ? readingText('hints', 'subject') : readingText('hints', 'subject_2'),
          }, pointer(path, section))
        }
        if (owns(node, '作用资格')) add({kind: 'liuyao_qualification', scope,
          participant: pick(node, ['爻位', '角色', '五行', '参与爻', '方向']), qualifier: node.作用资格,
          provenance: pick(node, ['来源规则', '认证状态', '证据状态']),
        }, path)
        if (scope && owns(node, '源') && owns(node, '目标') && owns(node, '关系') && owns(node, '状态')) {
          add({kind: 'liuyao_action_path', scope, source: node.源, target: node.目标, provider_relation: node.关系,
            qualifier: pick(node, ['状态', '前提', '中断点', '结构条件']), provenance: pick(node, ['出处', '规则集']),
          }, path)
        }
      }
      if (node.system === system && node.schema_version === `${system}_portable_chart_v1` && object(node.chart)) {
        const input = object(node.actual_input) ? node.actual_input : {}
        const required = {qimen:['method','ju_method','day_boundary'], liuren:['course','nobleman_method','day_boundary'], liuyao:['mode','day_boundary','ruleset'], taiyi:['calculation','ruleset','day_boundary']}[system] ?? []
        const parameters = pick(input, required)
        const sourceFields = Object.fromEntries(required.filter(key => nonempty(input[key]))
          .map(key => [key, pointer(pointer(path, 'actual_input'), key)]))
        const declaredRuleset = object(node.rules) ? node.rules.ruleset : undefined
        const conflicts = []
        if (required.includes('ruleset') && nonempty(declaredRuleset)) {
          if (nonempty(input.ruleset) && input.ruleset !== declaredRuleset) conflicts.push({field: 'ruleset',
            actual_input: input.ruleset, rules: declaredRuleset,
            source_fields: [pointer(pointer(path, 'actual_input'), 'ruleset'), pointer(pointer(path, 'rules'), 'ruleset')]})
          if (!nonempty(input.ruleset)) {
            parameters.ruleset = declaredRuleset
            sourceFields.ruleset = pointer(pointer(path, 'rules'), 'ruleset')
          }
        }
        const missing = required.filter(key => !nonempty(parameters[key]))
        add({kind:'source_convention', state:conflicts.length ? 'convention_conflict' : missing.length ? 'convention_unknown' : 'producer_declared',
          parameters, source_fields:sourceFields, conflicts, engine:node.engine ?? null, rules:node.rules ?? null, missing_fields:missing,
          verification:'implementation_declaration_only',
          statement:`${system}口径${conflicts.length ? '声明互相冲突（convention_conflict）' : missing.length ? '缺失（convention_unknown）' : '由提供方具名声明'}；缺项${missing.join('、') || '无'}。方法声明不等于原典核验、古法共识或现实有效。`,
        },path)
      }
    }
    for (const [key, child] of Object.entries(node).reverse()) pending.push({value: child, path: pointer(path, key),
      lineLayer:system==='liuyao' && node.schema_version==='liuyao_basic_relations_v1' && ['爻','变爻'].includes(key)
        ? (key==='爻'?'本卦':'之卦') : lineLayer,
      lineContext,
      scope: system === 'liuyao' && node.schema_version === 'liuyao_strength_chain_v1' && ['subject', 'event'].includes(key) ? key : scope})
  }
  return {schema_version: 'hecrs_professional_observation_v2', system, status: 'annotated',
    ...(system==='liuyao' && consultation==='proxy' ? {viewpoint_conversion:{state:'viewpoint_conversion_unproven',
      statement:observation.viewpoint}} : {}),
    interpretation_contract:{layers:['deterministic_calculation','traditional_rule','model_inference'], probability:'not_established', independent_corroboration:'not_implied_by_agreement'},
    reading_notes: [...commonNotes, ...(systemNotes[system] ?? [])], anchors,
  }
}
const stageGlossaryView=()=>({statement:'供应商内部环节编号已在正文中换成中文名；下表列出原编号与名称，仅供对照，编号不是盘面事实。',
  stages:Object.fromEntries(Object.entries(LIUYAO_STAGE_GLOSSARY).map(([code,entry])=>[entry.slug,{original_code:code,name:entry.zh}]))})
export function renderProfessionalObservation(system, value, annotate = professionalObservation, options = {}) {
  const snapshot=snapshotOf(value?.result)??snapshotOf(value)
  const rendered=renderObservation(system,value,annotate,options,snapshot)
  return snapshot?JSON.stringify(calendarPresentation(JSON.parse(rendered),snapshot)):rendered
}

function renderObservation(system,value,annotate,options,calendar) {
  function localProjection(projection) {
    if(!calendar)return projection
    const changes=[]
    const value=calendarPresentation(projection.value,calendar,changes)
    return {value,status:'projected',changes:[...changes,...projection.changes]}
  }
  // Keep a complete fallback before optional annotation work. Only the annotated
  // projection is emitted on success, never a second copy of the provider body.
  const wrapped = value?.ok === true && value.system === system
    && /^(?:xq_[a-f0-9]{64}|lr_[a-f0-9]{32})$/.test(value.record_id ?? '') && object(value.result)
  const source=wrapped?value.result:value
  const fallbackProjection=localProjection({value:source,status:'unchanged',changes:[]})
  const fallbackValue=wrapped?{...value,result:fallbackProjection.value}:fallbackProjection.value
  const raw = JSON.stringify(fallbackValue)
  try {
    const compactEnabled=supportsCompactObservation(system,value,options)
    const focusedEnabled=options.mode==='focused' && options.readAvailable===true && wrapped
      && ['liuren','liuyao','qimen','taiyi'].includes(system) && source.ok===true && source.system===system
      && source.schema_version===`${system}_portable_chart_v1` && object(source.actual_input)
      && object(source.data) && focusedPresentationSchemaKnown(source)
      && (source.capability==='calculate' && source.data.portable_chart?.system===system
        && source.data.portable_chart.schema_version===source.schema_version && object(source.data.portable_chart.chart)
        || source.capability==='analyze' && object(source.data.analyses))
    const active=options.mode==='semantic'||compactEnabled||focusedEnabled
    const sourceObservation=active&&!presentationSchemaKnown(source)
      ?{schema_version:'hecrs_professional_observation_v2',system,status:'unavailable',code:'SELECTED_SCHEMA_UNSUPPORTED',
        anchors:[],reading_notes:['源schema未识别；原值保留为未解释来源，不借未知子对象认证兄弟的取用、范围或施受。']}
      :annotate(system,source)
    const fallbackFlyingKnown=!active&&options.mode==='focused'&&system==='liuyao'&&source.capability==='analyze'
      &&sourceObservation.anchors.some(a=>a.kind==='liuyao_binary_relation_reading'&&a.relation_scope==='飞伏')
    const baseProjection=active?semanticPresentation(system,source,sourceObservation,'',{aggregatePublicationStatus:true,liuyaoReadability:true})
      :fallbackFlyingKnown?semanticPresentation(system,source,{anchors:sourceObservation.anchors.filter(a=>a.kind==='liuyao_binary_relation_reading'&&a.relation_scope==='飞伏')},'',{onlyFlyingHidden:true})
      :{value:source,status:'unchanged',changes:[]}
    // Liuyao analyses outside the compact shape would otherwise reach the model as the raw supplier body:
    // collapse the verbatim strength_factors/use_candidates repeat and make stage codes readable.
    let projection=baseProjection
    if(system==='liuyao'&&!active&&options.mode==='focused'&&presentationSchemaKnown(source)&&knownLiuyaoReadabilityEngine(source)) {
      const readable=liuyaoReadabilityProjection(baseProjection.value)
      if(readable.changes.length) projection={value:readable.value,status:'projected',changes:[...baseProjection.changes,...readable.changes]}
    }
    projection=localProjection(projection)
    const removedReferences=projection.changes.filter(change=>change.reason==='liuyao_duplicate_candidates_by_reference').map(change=>change.source_pointer)
    if(removedReferences.length) sourceObservation.anchors=sourceObservation.anchors.map(anchor=>({...anchor,
      paths:anchor.paths.filter(path=>!removedReferences.some(prefix=>path===prefix||path.startsWith(prefix+'/')))})).filter(anchor=>anchor.paths.length)
    const usesStageGlossary=system==='liuyao'&&options.mode==='focused'
      &&(active||projection.changes.some(change=>change.reason==='liuyao_internal_stage_code_readable'))
    if(usesStageGlossary) sourceObservation.anchors=readableLiuyaoStageValue(sourceObservation.anchors)
    const projectedValue=wrapped?{...value,result:projection.value}:projection.value
    const visibleObservation=active||fallbackFlyingKnown?professionalModelAnnotations(presentationAnnotations(sourceObservation)):sourceObservation
    if (compactEnabled || focusedEnabled) {
      // Anchors and their source paths use the stored provider root, not the
      // service response envelope. Every reader pointer follows that same root.
      const compact=compactProfessionalObservation(system,projectedValue,visibleObservation,{...options,source})
      if(usesStageGlossary&&object(compact.observation)) compact.observation.stage_glossary=stageGlossaryView()
      compact.model_presentation={...producerPresentationMeta(system,source,{...projection,value:focusedEnabled ? compact : compact.facts},
        {recordId:value.record_id,wrapped:true,rawHash:value.raw_hash??null}),projected_digest_scope:focusedEnabled ? 'complete_focused_envelope_before_model_presentation_metadata' : 'rendered_facts_codec'}
      return JSON.stringify(compact)
    }
    if(options.mode==='focused'&&!focusedEnabled) visibleObservation.focused_fallback={code:'FOCUSED_SOURCE_UNSUPPORTED',statement:'当前返回形状或schema未纳入聚焦呈现；完整值保留，未缩减或认定未知字段。'}
    // Only the known stored-service envelope changes the pointer root. An
    // ordinary provider field named result keeps its own original location.
    const {anchors, ...observation} = visibleObservation, snapshot = structuredClone(projectedValue)
    if(usesStageGlossary) observation.stage_glossary=stageGlossaryView()
    const nodes = new Map(), keys = new Set(), pending = [{node: snapshot, path: ''}]
    while (pending.length) {
      const {node, path} = pending.pop()
      nodes.set(path, node)
      if (node !== null && typeof node === 'object') for (const [key, child] of Object.entries(node)) {
        keys.add(key); pending.push({node: child, path: pointer(path, key)})
      }
    }
    let annotationKey = '__hecrs_observation'
    while (keys.has(annotationKey)) annotationKey += '_'
    const notes = new WeakMap()
    const providerNode = path => nodes.get(`${wrapped ? '/result' : ''}${path}`)
    for (const anchor of anchors) for (const path of anchor.paths) {
      if (!nodes.has(`${wrapped ? '/result' : ''}${path}`)) throw new Error('Observation refers to a missing provider node')
      let adjacent = path
      while (!object(providerNode(adjacent)) && adjacent !== '') adjacent = adjacent.slice(0, adjacent.lastIndexOf('/'))
      const node = providerNode(adjacent)
      if (!object(node)) continue
      if (!notes.has(node)) notes.set(node, [])
      notes.get(node).push({...anchor, paths: [path]})
    }
    const compatibilityFields = []
    if (options.mode === 'semantic') {
      // Only declared legacy chart layers are renamed in the model projection.
      // Exact source pointers and persisted results continue to use original keys.
      for (const [path,node] of nodes) if (object(node)) {
        const chart = system === 'qimen' && path.endsWith('/portable_chart/chart')
        const keys = chart ? ['地盤','天盤','星','門','神'] : system === 'taiyi' ? ['ding_suan','yanpo', ...(path.endsWith('/zhuke_suan') ? ['qiangru'] : [])] : []
        for (const key of keys) if (owns(node,key)) {
          let visible = `legacy_compat_${key}`
          while (owns(node,visible)) visible += '_'
          node[visible] = node[key]; delete node[key]
          compatibilityFields.push({path,key,visible,status:'compatibility_only',instruction:'勿用于自有层推断；通过原始pointer读取可核对机器通道。'})
        }
      }
    }
    const projected = JSON.stringify(snapshot, (_key, node) => notes.has(node)
      ? Object.fromEntries([[annotationKey, notes.get(node)], ...Object.entries(node)]) : node)
    const modelPresentation=active||projection.changes.length?producerPresentationMeta(system,source,{...projection,value:JSON.parse(projected)},
      {recordId:value.record_id??null,wrapped,rawHash:value.raw_hash??null}):null
    return `{"observation":${JSON.stringify({...observation, annotation_key: annotationKey,
      compatibility_fields:compatibilityFields,
      calculation_views:anchors.filter(anchor=>['qimen_calculation_view','qimen_palace_void','taiyi_host_guest_positions'].includes(anchor.kind)),
      convention_views:anchors.filter(anchor=>anchor.kind==='source_convention')})},"provider_result":${projected}${modelPresentation?`,"model_presentation":${JSON.stringify({...modelPresentation,projected_digest_scope:'rendered_provider_result'})}`:''}}`
  } catch (error) {
    const observation = {status: 'unavailable', code: 'PROFESSIONAL_OBSERVATION_FAILED',
      error_type: error?.name ?? 'Error', note: '语义标注未完成；provider_result 是本次模型呈现，已替换知识看 model_presentation。原始结果仍保存在服务中，须通过原始记录读取核对。'}
    const metadata=fallbackProjection.changes.length?producerPresentationMeta(system,source,fallbackProjection,
      {recordId:value.record_id??null,wrapped,rawHash:value.raw_hash??null}):null
    return `{"observation":${JSON.stringify(observation)},"provider_result":${raw}${metadata?`,"model_presentation":${JSON.stringify(metadata)}`:''}}`
  }
}
