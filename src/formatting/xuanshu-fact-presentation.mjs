import {dataText} from '../private-data.mjs'
/** Model-only legacy Taiyi number relations; provider facts/bytes stay stored. */
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const ptr=(p,k)=>p+'/'+String(k).replaceAll('~','~0').replaceAll('/','~1')
const names={zhu_dajiang:'主大将',zhu_canjiang:'主参将',ke_dajiang:'客大将',ke_canjiang:'客参将'}
const elements=new Set(['木','火','土','金','水'])
const generates={木:'火',火:'土',土:'金',金:'水',水:'木'}
const controls={木:'土',土:'水',水:'火',火:'金',金:'木'}
const legacyKeys=['dajiang_relation','canjiang_relation','jiang_men_relation','duanyu']
const legacyPath=p=>/\/jiang_wuxing\/(dajiang_relation|canjiang_relation|jiang_men_relation|duanyu)$/.test(p)
const parentPath=p=>p.includes('/chart')?p.slice(0,p.indexOf('/chart')):
  p.includes('/jiang_wuxing')?p.slice(0,p.indexOf('/jiang_wuxing')):''
const missing='这段旧数位关系未包含双方将数位、五行及实际部署上下文。读取完整原盘后，分别说明主方和客方的实际位置，再解释事项中的支持与制约。'

/** Keep local semantic conditions and citations, not rollout/audit catalogs. */
export const LIUYAO_ROLE_MEANING='六爻用神是按本次所问事项选取的爻，世应是本卦的主体与对应角色；八字用神指命局的制化取向。各自作用须结合本问取用或命局条件解释。'
export function professionalModelAnnotations(value,aggregate=true) {
  if(Array.isArray(value)) return value.map(child=>professionalModelAnnotations(child,false))
  if(!object(value)) return value
  const auditKeys=new Set(['reading_boundary','unreviewed_modifiers','resource_id','version','sha256',
    'reviewed_at','review_status','facsimile_reviewed','provider_revision_comparison','source_annotations','verification'])
  const result=Object.fromEntries(Object.entries(value).filter(([key])=>!auditKeys.has(key))
    .map(([key,child])=>[key,professionalModelAnnotations(child,false)]))
  if(Array.isArray(value.unreviewed_modifiers)) {
    const conditions=value.unreviewed_modifiers.filter(text=>typeof text==='string'&&!/认证|审查|书影|仅核/.test(text))
    if(conditions.length) result.interpretive_conditions=conditions
  }
  if(typeof value.reading_boundary==='string') {
    const conditions=value.reading_boundary.split('。').filter(text=>text.trim()&&!/产品|用户决定|研究性|认证|审批|审查/.test(text))
    if(conditions.length) result.reading_scope=conditions.join('。')+'。'
  }
  if(result.system==='liuyao') result.term_meanings=LIUYAO_ROLE_MEANING
  if(result.kind==='source_convention') {
    delete result.state
    result.statement='本盘采用：'+Object.entries(result.parameters??{}).map(([key,v])=>`${key}=${v}`).join('、')+
      (result.missing_fields?.length?`；当前结果缺少${result.missing_fields.join('、')}占法字段。`:'。')
  }
  if(Array.isArray(result.reading_notes)&&!String(result.code??'').includes('SCHEMA')) result.reading_notes=[
    '结合实际盘面解释所问事项；施受、主客、作用资格与适用时段看相邻事实。',
  ]
  if(aggregate) aggregateAdministration(result,'',[])
  return result
}

function positionProof(portable,chart,field,sourcePath) {
  if(portable?.system!=='taiyi'||portable.schema_version!=='taiyi_portable_chart_v1'
      || !Array.isArray(portable.calculation_trace)) return null
  const matches=portable.calculation_trace.map((trace,index)=>({trace,index})).filter(({trace})=>
    trace.trace_version==='taiyi_host_guest_trace_v1'&&trace.contract_version==='taiyi_trace_contract_v1'
    &&trace.field===field&&trace.result===chart.zhuke_suan[field]
    &&trace.calculation===portable.actual_input?.calculation&&trace.ruleset===portable.rules?.ruleset)
  if(matches.length!==1) return null
  const {trace,index}=matches[0]
  if(!Array.isArray(trace.steps)) return null
  const steps=trace.steps.filter(step=>step.result===trace.result&&['palace','center_no_general'].includes(step.intermediate?.position_status))
  if(steps.length!==1||(trace.result===5)!==(steps[0].intermediate.position_status==='center_no_general')) return null
  return {state:steps[0].intermediate.position_status,source_pointer:ptr(ptr(sourcePath,'calculation_trace'),index)}
}

// These values describe publication workflow, not local application eligibility.
// Collapse them once; semantic statuses (unresolved/source_conflict/not_established)
// and every actual source condition remain beside their facts.
const administrativeStatuses=new Set(['provisional_mechanical_pending_owner_freeze',
  'pending_owner_source_freeze','local_applicability_contract_pending_owner_freeze'])
const administrativeKeys=new Set(['authority_status','source_state','review_status','认证状态'])
function aggregateAdministration(copy,base,changes) {
  const counts=new Map(),pending=[copy]
  while(pending.length) {
    const node=pending.pop()
    if(!object(node)&&!Array.isArray(node)) continue
    for(const [key,child] of Object.entries(node)) {
      if(administrativeKeys.has(key)&&administrativeStatuses.has(child)) {
        counts.set(child,(counts.get(child)??0)+1);delete node[key]
      } else pending.push(child)
    }
  }
  if(counts.size&&object(copy)) {
    copy.administrative_reading_note={
      statement:'这些材料含机械盘面事实及具名传统条件，尚未作现实成败验证；具体取用、作用资格、异读和缺项看各事实相邻字段。重复的发布流程标签在此合并；原始工具证据可按原source读取。',
      source_statuses:[...counts].map(([status,occurrences])=>({status,occurrences}))}
    changes.push({source_pointer:base,reason:'repeated_publication_status_aggregated',
      occurrences:[...counts.values()].reduce((a,b)=>a+b,0)})
  }
}

/** Liuyao readability projection (model copy only; source bytes and raw_hash stay untouched).
 * 1. strength_factors.candidates repeats use_candidates.candidates verbatim for the same chart and
 *    use scope: keep the first copy and point to it. The pointer plus the stored record restore it.
 * 2. Supplier project-stage codes (03C, 04B, Y-AGENT-0xx) become readable names; the shared table
 *    below lists each code once. */
export const LIUYAO_STAGE_GLOSSARY={
  '03A':{slug:'moving_change_facts',zh:'动变事实'},
  '03B':{slug:'basic_relations',zh:'月日爻基础关系'},
  '03C':{slug:'role_interaction_ruling',zh:'作用资格与先后顺序裁决'},
  '04A':{slug:'use_protocol',zh:'取用协议（主体与事项锚点）'},
  '04B':{slug:'use_selection',zh:'用神候选选定'},
  '04C':{slug:'strength_chain',zh:'旺衰与元忌仇作用链'},
  '04D':{slug:'timing_candidates',zh:'应期候选'},
  '05A':{slug:'job_application_scene',zh:'求职场景包'},
  '05B':{slug:'task_completion_scene',zh:'任务完成场景包'},
  '05C':{slug:'payment_trade_scene',zh:'回款交易场景包'},
  '05D':{slug:'relationship_communication_scene',zh:'关系沟通场景包'},
  '07A':{slug:'book_case_replay',zh:'古书例卦回放'},
  '07B':{slug:'holdout_replay',zh:'封存复测'},
  '07C':{slug:'pilot_audit',zh:'试点审计'},
}
const stageCode=/(Y-AGENT-)?(0[3-7][A-Da-d])(?![0-9A-Za-z])/g
const stageText=text=>text.replace(stageCode,(whole,agent,code,offset,all)=>{
  const entry=LIUYAO_STAGE_GLOSSARY[code.toUpperCase()]
  if(!entry) return whole
  const before=all[offset-1]??''
  // inside machine identifiers (…_until_03C, …_to_Y-AGENT-04B) keep an identifier-shaped replacement
  return /[A-Za-z_-]/.test(before)?entry.slug:'「'+entry.zh+'」环节'
})
const canonicalJson=value=>JSON.stringify(value,(_,v)=>object(v)?Object.fromEntries(Object.entries(v).sort(([a],[b])=>a<b?-1:a>b?1:0)):v)
function dedupeLiuyaoCandidates(copy,base,changes) {
  const pending=[{node:copy,path:''}]
  const share=(from,to,fromPointer,toPointer,key) => {
    const child=to[key]
    if(!(key in from)||object(child)&&child.shared_reference) return
    const text=canonicalJson(child)
    if(text.length<300||text!==canonicalJson(from[key])) return
    to[key]={shared_reference:{same_as:ptr(fromPointer,key),
      statement:'与 use_candidates 同名内容逐字相同，此处以指针引用代替复制；可按 same_as 读取，或由原保存记录还原。'}}
    changes.push({source_pointer:ptr(toPointer,key),reason:'liuyao_duplicate_candidates_by_reference',same_as:ptr(fromPointer,key)})
  }
  while(pending.length) {
    const {node,path}=pending.pop()
    if(Array.isArray(node)) {node.forEach((child,index)=>pending.push({node:child,path:ptr(path,index)}));continue}
    if(!object(node)) continue
    const useNode=node.use_candidates,strengthNode=node.strength_factors
    if(object(useNode)&&object(strengthNode)) {
      const useBase=ptr(base+path,'use_candidates'),strengthBase=ptr(base+path,'strength_factors')
      share(useNode,strengthNode,useBase,strengthBase,'protocol')
      if(object(useNode.candidates)&&object(strengthNode.candidates)) {
        const useCandidates=ptr(useBase,'candidates'),strengthCandidates=ptr(strengthBase,'candidates')
        for(const key of Object.keys(strengthNode.candidates)) share(useNode.candidates,strengthNode.candidates,useCandidates,strengthCandidates,key)
      }
    }
    for(const [key,child] of Object.entries(node)) if(child!==null&&typeof child==='object') pending.push({node:child,path:ptr(path,key)})
  }
}
function readableLiuyaoStages(copy,base,changes) {
  const pending=[{node:copy,path:''}]
  let occurrences=0
  while(pending.length) {
    const {node,path}=pending.pop()
    if(!object(node)&&!Array.isArray(node)) continue
    for(const [key,child] of Object.entries(node)) {
      if(typeof child==='string') {
        const text=stageText(child)
        if(text!==child) {node[key]=text;occurrences++}
      } else if(child!==null&&typeof child==='object') pending.push({node:child,path:ptr(path,key)})
    }
  }
  // One aggregate row: per-string rows would crowd the bounded presentation manifest.
  if(occurrences) changes.push({source_pointer:base,reason:'liuyao_internal_stage_code_readable',occurrences})
}
/** Annotation-side twin of the projection: host-built anchors repeat the same stage codes. */
export function readableLiuyaoStageValue(value) {
  if(typeof value==='string') return stageText(value)
  if(Array.isArray(value)) return value.map(readableLiuyaoStageValue)
  if(object(value)) return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,readableLiuyaoStageValue(v)]))
  return value
}
export function liuyaoReadabilityProjection(value,base='') {
  const copy=structuredClone(value),changes=[]
  dedupeLiuyaoCandidates(copy,base,changes)
  readableLiuyaoStages(copy,base,changes)
  return {value:copy,status:changes.length?'projected':'unchanged',changes}
}

// Only the legacy projection needs this scope information.
const LEGACY_SCOPE_MARK='〔适用语境：'
let legacyDuanyuScopes
function scopeRule(key,text) {
  legacyDuanyuScopes ??= JSON.parse(dataText('annotations/legacy-scopes.json'))
    .map(({id, key, scope, match}) => ({id, key, scope, test:new RegExp(match)}))
  return legacyDuanyuScopes.find(rule=>rule.key===key||rule.test.test(text))
}
function annotateLegacyTaiyiScope(copy,base,changes) {
  const pending=[{node:copy,path:''}]
  while(pending.length) {
    const {node,path}=pending.pop()
    if(!object(node)&&!Array.isArray(node)) continue
    for(const [key,child] of Object.entries(node)) {
      if(typeof child==='string') {
        if(child.length>400||child.startsWith('原典')||child.includes(LEGACY_SCOPE_MARK)) continue
        if(/\/(traditional_readings|named_readings|reading_text|source_text)(\/|$)/.test(base+path)) continue
        const hit=scopeRule(key,child)
        if(!hit) continue
        node[key]=child+LEGACY_SCOPE_MARK+hit.scope+'〕'
        changes.push({source_pointer:ptr(base+path,key),reason:'taiyi_legacy_duanyu_scope_context',rule:hit.id})
      } else pending.push({node:child,path:ptr(path,key)})
    }
  }
}

export function xuanshuFactPresentation(system,value,base='',{aggregatePublicationStatus=false,liuyaoReadability=false}={}) {
  const copy=structuredClone(value),changes=[]
  if(aggregatePublicationStatus&&['liuyao','qimen','taiyi'].includes(system)) aggregateAdministration(copy,base,changes)
  if(system==='liuyao'&&liuyaoReadability) {
    if(typeof copy==='string') {
      const text=stageText(copy)
      if(text!==copy) return {value:text,status:'projected',changes:[{source_pointer:base,reason:'liuyao_internal_stage_code_readable'}]}
    } else {
      dedupeLiuyaoCandidates(copy,base,changes)
      readableLiuyaoStages(copy,base,changes)
    }
  }
  if(system!=='taiyi') return {value:copy,status:changes.length?'projected':'unchanged',changes}
  if(typeof copy==='string'&&legacyPath(base)) return {value:missing,status:'projected',
    changes:[{source_pointer:base,reason:'taiyi_legacy_number_relation_context_missing'}],parent_read:parentPath(base)}
  if(typeof copy==='string') {
    const hit=copy.length<=400&&!copy.startsWith('原典')&&!copy.includes(LEGACY_SCOPE_MARK)
      &&!/\/(traditional_readings|named_readings|reading_text|source_text)(\/|$)/.test(base)
      ?scopeRule(base.slice(base.lastIndexOf('/')+1),copy):null
    if(hit) return {value:copy+LEGACY_SCOPE_MARK+hit.scope+'〕',status:'projected',
      changes:[{source_pointer:base,reason:'taiyi_legacy_duanyu_scope_context',rule:hit.id}]}
  }
  let parentRead
  const change=(node,path,key,text,reason)=>{
    if(typeof node[key]!=='string'||node[key]===text) return
    node[key]=text;changes.push({source_pointer:ptr(base+path,key),reason})
  }
  const pending=[{node:copy,path:'',portable:null,portablePath:''}]
  while(pending.length) {
    const entry=pending.pop(),{node,path}=entry
    if(!object(node)&&!Array.isArray(node)) continue
    const portable=node.system==='taiyi'&&node.schema_version==='taiyi_portable_chart_v1'?node:entry.portable
    const portablePath=portable===node?base+path:entry.portablePath
    if(object(node.jiang_wuxing)) {
      const previousChanges=changes.length
      const relations=node.jiang_wuxing,counts=node.zhuke_suan,relationPath=ptr(path,'jiang_wuxing')
      const complete=object(counts)&&Object.keys(names).every(key=>Number.isInteger(counts[key])&&counts[key]>=1&&counts[key]<=9
        &&elements.has(relations[key+'_wuxing']))
      if(complete) {
        const proofs=Object.fromEntries(Object.keys(names).map(key=>[key,positionProof(portable,node,key,portablePath)]))
        const deployment=key=>`${names[key]}数值${counts[key]}（${relations[key+'_wuxing']}）`+(proofs[key]
          ?proofs[key].state==='center_no_general'?'，本口径为中五未出':`，原trace列在${counts[key]}宫`
          :'，当前读取未带该将出将资格')
        for(const kind of ['dajiang','canjiang']) {
          const guest='ke_'+kind,host='zhu_'+kind,g=relations[guest+'_wuxing'],h=relations[host+'_wuxing']
          const relation=g===h?'同为'+g:generates[g]===h?g+'生'+h:controls[g]===h?g+'克'+h:
            generates[h]===g?h+'生'+g:h+'克'+g
          change(relations,relationPath,kind+'_relation',`数位五行：${deployment(guest)}；${deployment(host)}；数位之间为${relation}。这不是已出将之间助力或制约的作用结论。`,'taiyi_number_relation_not_general_action')
        }
        const countStatement=Number.isInteger(counts.zhu_suan)&&Number.isInteger(counts.ke_suan)
          ?`主算${counts.zhu_suan}、客算${counts.ke_suan}，仅陈述本局实际算数多少。`:''
        change(relations,relationPath,'duanyu',countStatement+Object.keys(names).map(deployment).join('；')+'。数位五行本项比较盘内将位；主客对应现实人物需要本问的角色依据，实际准备程度、已有行动及其成效另由事项资料核对。','taiyi_no_legacy_overall_advantage')
        if(Object.values(proofs).some(proof=>proof===null)) parentRead??=parentPath(base+relationPath)
      } else {
        for(const key of ['dajiang_relation','canjiang_relation','duanyu']) change(relations,relationPath,key,missing,'taiyi_legacy_number_relation_context_missing')
        parentRead??=parentPath(base+relationPath)
      }
      change(relations,relationPath,'jiang_men_relation','门与将的数位关系在本旧字段中未同时给出具体门、受体将和实际部署资格；按原盘对应门将逐项解释，不据这段旧句认定某方已受制。','taiyi_legacy_door_general_endpoints_missing')
      if(changes.length>previousChanges&&portable&&typeof portable.chart_sha256==='string') {
        portable.chart_sha256_scope='original_stored_provider_chart_before_model_presentation'
        if(!changes.some(row=>row.source_pointer===ptr(portablePath,'chart_sha256_scope')))
          changes.push({source_pointer:ptr(portablePath,'chart_sha256_scope'),reason:'provider_chart_hash_scope'})
      }
    } else if(object(node)&&/\/jiang_wuxing$/.test(base+path)) {
      for(const key of legacyKeys) change(node,path,key,missing,'taiyi_legacy_number_relation_context_missing')
      parentRead??=parentPath(base+path)
    }
    for(const [key,child] of Object.entries(node)) {
      if(key==='jiang_wuxing'&&object(node.jiang_wuxing)) continue
      pending.push({node:child,path:ptr(path,key),portable,portablePath})
    }
  }
  annotateLegacyTaiyiScope(copy,base,changes)
  return {value:copy,status:changes.length?'projected':'unchanged',changes,...(parentRead!==undefined?{parent_read:parentRead}:{})}
}
