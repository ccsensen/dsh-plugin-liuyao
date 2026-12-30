/** Model presentation only. Never used for ingestion, execution or source hashes. */
import {createHash} from 'node:crypto'
import {xuanshuFactPresentation} from './xuanshu-fact-presentation.mjs'

const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const owns=(v,k)=>Object.hasOwn(v,k)
export const PRESENTATION_VERSION='hecan.model-presentation.v2'
export const PRESENTATION_MAX_BYTES=32*1024
export const presentationCanonical=v=>JSON.stringify(v,(_key,n)=>object(n)
  ?Object.fromEntries(Object.keys(n).sort().map(k=>[k,n[k]])):n)
export const presentationBytes=v=>Buffer.byteLength(presentationCanonical(v),'utf8')
export const presentationHash=v=>createHash('sha256').update(presentationCanonical(v)).digest('hex')
const pointer=(p,k)=>p+'/'+String(k).replaceAll('~','~0').replaceAll('/','~1')
const kind=v=>v===null?'null':Array.isArray(v)?'array':typeof v
const codepointCompare=(a,b)=>{
  const x=Array.from(a,c=>c.codePointAt(0)),y=Array.from(b,c=>c.codePointAt(0))
  for(let i=0;i<Math.min(x.length,y.length);i++) if(x[i]!==y[i]) return x[i]-y[i]
  return x.length-y.length
}
const shortDirections=new Set(['生','受生','克','受克','同行'])
const knownSchemas=new Set(['liuyao_basic_relations_v1','liuyao_basic_relations_contract_v1',
  'liuyao_strength_chain_v1','liuyao_portable_chart_v1','liuyao_use_candidates_v1','liuyao_use_protocol_v1',
  'liuyao_advanced_relations_contract_v1','liuyao_advanced_relations_v1','liuyao_casting_trace_v1',
  'liuyao_change_contract_v1','liuyao_change_correspondence_v1','liuyao_chart_contract_v2','liuyao_static_plate_v1',
  'qimen_portable_chart_v1','qimen_cast_trace_v1','qimen_transfer_v1','liuren_portable_chart_v1','liuren_course_evidence_v1','taiyi_portable_chart_v1'])
const focusedVersions=new Map(Object.entries({
  // calendar_facts.v2 is the host time snapshot every rebuilt horary cast carries in actual_input.
  schema:['taiyi_content_bundle_v1','taiyi_relation_fact_bundle_v1','taiyi_extension_fact_bundle_v1',
    'taiyi_traditional_interpretation_bundle_v1','taiyi_pattern_bundle_v1','taiyi_frozen_cast_fingerprint_v1','calendar_facts.v2'],
  fact_schema:['liuyao_advanced_relations_v1','liuyao_basic_relations_v1'],
  correspondence_schema:['liuyao_change_correspondence_v1'],source_policy_schema:['liuyao_source_policy_v1'],
  contract_schema:['taiyi_extension_contract_v4'],palace_schema:['1.4.0'],
  contract_version:['taiyi_trace_contract_v1','taiyi_applicability_contract_v1','taiyi_relation_fact_contract_v4',
    'taiyi_traditional_interpretation_contract_v1','taiyi_pattern_contract_v14','taiyi_content_contract_v1'],
  trace_version:['taiyi_host_guest_trace_v1','taiyi_day_trace_v1','taiyi_hour_trace_v1','qimen_cast_trace_v1'],
  transfer_version:['qimen_transfer_v1'],
  pattern_version:['qimen_patterns_own_v1'],keying_version:['qimen_keying_own_v1'],
  adapter_version:['liuren_stateless_adapter_v1','liuyao_stateless_adapter_v1','qimen_stateless_adapter_v1','taiyi_stateless_adapter_v1'],
  engine_version:['0.5.0rc2','0.3.0a2','4.0.0'],
  rule_version:['liuyao_advanced_relation_graph_v1','liuyao_month_day_line_relations_v1','liuyao_moving_flip_primary_palace_relatives_v1'],
  algo_version:['v4.0'],algorithm_version:['v4.0'],provider_version:['1.1.0'],
}).map(([key,versions])=>[key,new Set(versions)]))
/** Installed Liuyao producers whose result shape the readability projection (dedupe, stage names) has been checked against. */
export const knownLiuyaoReadabilityEngine=value=>value?.system==='liuyao'&&typeof value.engine_version==='string'
  &&(value.engine_version==='3.1.9'||focusedVersions.get('engine_version').has(value.engine_version)
    ||(value.capability==='calculate'&&value.schema_version==='liuyao_portable_chart_v1'&&value.engine_version==='0.3.0a3'))
// The installed day/hour producers share this concrete trace contract. Admit
// the hour revision only with its own eight-field scope and complete step
// metadata; this does not certify or recalculate any result.
const hourFields=new Set(['accumulated','ju','ganzhi','taiyi_gong','wenchang','jishen','heshen','shiji'])
const traceStatuses=new Set(['calculated','not_applicable','not_certified','missing_input','source_conflict','compatibility_only','experimental'])
const stepKinds=new Set(['input','formula','modulo','table','branch','result'])
function knownTaiyiHourTrace(node,root) {
  if(node.contract_version!=='taiyi_trace_contract_v1'||node.calculation!=='hour'
    ||!['classic_tongzong_v1','jinjing_shijing_v1'].includes(node.ruleset)
    ||!hourFields.has(node.field)||!traceStatuses.has(node.status)
    ||typeof node.trace_id!=='string'||!node.trace_id
    ||!owns(node,'result')||!Array.isArray(node.source_refs)||!node.source_refs.length
    ||!Array.isArray(node.conflicts)||!Array.isArray(node.steps)||!node.steps.length
    ||(node.status==='source_conflict'&&!node.conflicts.length)) return false
  const inputs=[root.actual_input,root.data?.portable_chart?.actual_input]
  if((root.system==='taiyi'||root.schema_version==='taiyi_portable_chart_v1')
    &&!inputs.some(input=>object(input)&&input.calculation==='hour')) return false
  for(const input of inputs)
    if(object(input)&&owns(input,'calculation')&&input.calculation!=='hour') return false
  return node.steps.every(step=>object(step)&&stepKinds.has(step.kind)
    &&typeof step.rule_id==='string'&&step.rule_id.length&&owns(step,'result')
    &&(step.kind!=='table'||(typeof step.table_id==='string'&&step.table_id.length&&step.index!=null))
    &&(step.kind!=='modulo'||(step.modulus!=null&&step.index_basis&&step.zero_remainder_policy)))
}
// This known split analyze producer has one chart digest, two requested views,
// and the same primary/basic/advanced contracts as calculate. Other selected
// analyses or conflicting coordinates do not receive this version exception.
export function knownLiuyaoFocusedAnalyze(value) {
  const input=value?.actual_input,a=value?.data?.analyses,h=a?.hexagram,r=a?.line_relations
  const lanes=['三合','动变','反吟伏吟','合住冲开','合冲刑害','墓绝','飞伏']
  if(value?.ok!==true||value.system!=='liuyao'||value.capability!=='analyze'||value.engine_version!=='3.1.9'
    ||value.schema_version!=='liuyao_portable_chart_v1'||!presentationSchemaKnown(value)
    ||!object(input)||!/^[a-f0-9]{64}$/.test(input.chart_sha256??'')||!object(a)
    ||Object.keys(a).length!==2||!['hexagram','line_relations'].every(k=>owns(a,k))
    ||!Array.isArray(input.analyses)||input.analyses.length!==2||!['hexagram','line_relations'].every(k=>input.analyses.includes(k))
    ||!object(h?.primary)||!object(r?.basic)||!object(r?.advanced)
    ||h.capability_contract?.advanced_relations_contract?.schema_version!=='liuyao_advanced_relations_contract_v1'
    ||h.capability_contract.advanced_relations_contract.fact_schema!=='liuyao_advanced_relations_v1'
    ||h.capability_contract.advanced_relations_contract.rule_version!=='liuyao_advanced_relation_graph_v1'
    ||r.advanced.schema_version!=='liuyao_advanced_relations_v1'||r.advanced.rule_version!=='liuyao_advanced_relation_graph_v1'
    ||!object(r.advanced.关系图)||Object.keys(r.advanced.关系图).length!==lanes.length
    ||!lanes.every(key=>Array.isArray(r.advanced.关系图[key]))
    ||r.basic.schema_version!=='liuyao_basic_relations_v1'||r.basic.rule_version!=='liuyao_month_day_line_relations_v1'
    ||!Array.isArray(r.basic.爻)||r.basic.爻.length!==6
    ||!Array.isArray(h.primary.地支)||h.primary.地支.length!==6||!Array.isArray(h.primary.五行)||h.primary.五行.length!==6)return false
  for(const node of [h,r,h.primary,r.basic,r.advanced])if(owns(node,'chart_sha256')&&node.chart_sha256!==input.chart_sha256)return false
  const phases={子:'水',丑:'土',寅:'木',卯:'木',辰:'土',巳:'火',午:'火',未:'土',申:'金',酉:'金',戌:'土',亥:'水'}
  return r.basic.爻.every((row,i)=>object(row)&&row.爻位===i+1&&row.地支===h.primary.地支[i]
    &&row.五行===h.primary.五行[i]&&phases[row.地支]===row.五行)
}
export function focusedPresentationSchemaKnown(value) {
  if(!presentationSchemaKnown(value)) return false
  const pending=[value]
  while(pending.length) {
    const node=pending.pop()
    if(node===null||typeof node!=='object') continue
    if(node.trace_version==='taiyi_hour_trace_v1'&&!knownTaiyiHourTrace(node,value)) return false
    for(const [key,v]of Object.entries(node)) {
      // This installed stateless analyze result uses its pinned chart engine revision,
      // while calculate reports the package version. Other systems/nested engines stay strict.
      const knownQimenAnalyzeEngine=node===value&&value.system==='qimen'
        &&value.capability==='analyze'&&value.schema_version==='qimen_portable_chart_v1'
        &&key==='engine_version'&&v==='e6680ac+hko2024-2028.5'
      const knownLiuyaoAnalyzeEngine=node===value&&key==='engine_version'&&knownLiuyaoFocusedAnalyze(value)
      if((key==='schema'||key.endsWith('_schema')||key.endsWith('_version'))&&key!=='schema_version'
        &&!knownQimenAnalyzeEngine&&!knownLiuyaoAnalyzeEngine&&(!focusedVersions.has(key)||!focusedVersions.get(key).has(v))) return false
      pending.push(v)
    }
  }
  return true
}
export function presentationSchemaKnown(value) {
  const pending=[value]
  while(pending.length) {
    const n=pending.pop()
    if(!object(n)&&!Array.isArray(n)) continue
    if(object(n)&&owns(n,'schema_version')&&!knownSchemas.has(n.schema_version)) return false
    pending.push(...Object.values(n))
  }
  return true
}
function at(root,path) {
  let n=root
  for(const encoded of path.split('/').slice(1)) {
    const k=encoded.replaceAll('~1','/').replaceAll('~0','~')
    if(n===null||typeof n!=='object'||!owns(n,k)) return undefined
    n=n[k]
  }
  return n
}
const missingDirection='施受未建立：本次未读到完整源/目标端点及可解释关系；读取实际父对象，不按方向缩写猜施受。'
const missingDoor='落门口径未建立：本次只读字段值，缺少自有层/兼容层/静态布局资格；读取实际父对象，不作为本课实际门。'

/** Complete source units only; source pointers and all unmodified qualifications stay exact. */
export function semanticPresentation(system,value,observation={},base='',{onlyFlyingHidden=false,aggregatePublicationStatus=false,liuyaoReadability=false}={}) {
  if(!['liuyao','qimen','taiyi'].includes(system)||!presentationSchemaKnown(value))
    return {value:structuredClone(value),status:'uninterpreted',changes:[]}
  const knowledge={value:structuredClone(value),changes:[]}
  const facts=onlyFlyingHidden?knowledge:xuanshuFactPresentation(system,knowledge.value,base,{aggregatePublicationStatus,liuyaoReadability})
  const copy=facts.value,changes=[...knowledge.changes,...facts.changes]
  const projectedFields=new Set()
  let parentRead=facts.parent_read??knowledge.parent_read
  if(system==='qimen'&&focusedPresentationSchemaKnown(value)) for(const anchor of observation.anchors??[]) {
    if(anchor.kind!=='qimen_current_keying'||anchor.status!=='declared_own_layer'||anchor.rows?.length!==8) continue
    const path=anchor.source_fields?.compatibility,original=typeof path==='string'?at(value,path):null
    const cleaned=typeof path==='string'?at(copy,path):null,transfer=at(value,anchor.source_fields?.transfer??'')
    if(!Array.isArray(original)||original.length!==9||!Array.isArray(cleaned)||cleaned.length!==9
      ||transfer?.transfer_version!=='qimen_transfer_v1'||new Set(anchor.rows.map(r=>r.index)).size!==8
      ||!anchor.rows.every(row=>Number.isInteger(row.index)&&original[row.index]?.宫===row.palace
        &&original[row.index]?.天盘===row.heaven_stem&&original[row.index]?.地盘===row.earth_stem
        &&transfer.palaces?.[row.palace]?.heaven_stem===row.heaven_stem
        &&transfer.palaces?.[row.palace]?.earth_stem===row.earth_stem)) continue
    const parent=path.slice(0,path.lastIndexOf('/')),key=path.slice(path.lastIndexOf('/')+1)
    at(copy,parent)[key]={status:'current_own_layer',statement:anchor.statement,
      current_keying:anchor.rows.map(row=>cleaned[row.index]),
      compatibility_source:{status:'compatibility_only',source_pointer:base+path,
        statement:'原兼容九宫表保留在此来源；含中五原位项。当前干格采用本处已核八宫，不由中宫原位表推成寄宫同宫格。'}}
    // The omitted compatibility row has no current knowledge binding. Its
    // original fields and prose remain available at the exact source pointer.
    const currentIndices=new Set(anchor.rows.map(row=>row.index))
    for(let i=changes.length-1;i>=0;i--) {
      const changed=changes[i].source_pointer
      if(changed?.startsWith(base+path+'/')) {
        const index=Number(changed.slice((base+path+'/').length).split('/')[0])
        if(!currentIndices.has(index)) changes.splice(i,1)
      }
    }
    changes.unshift({source_pointer:base+path,reason:'current_eight_palace_keying_with_compatibility_source_reference'})
    const description=anchor.description_source_pointer
    if(typeof description==='string'&&typeof at(value,description)==='string') {
      const p=description.slice(0,description.lastIndexOf('/')),k=description.slice(description.lastIndexOf('/')+1)
      at(copy,p)[k]='当前十干克应取本次已声明移布层的八宫天盘干加地盘干；知识卡解释绑定这些实际端点及其自然条件。原兼容表与中五原位项另读 compatibility_source。'
      for(let i=changes.length-1;i>=0;i--) if(changes[i].source_pointer===base+description) changes.splice(i,1)
      changes.push({source_pointer:base+description,reason:'current_keying_scope_separate_from_compatibility'})
    }
  }
  const change=(path,key,text,reason)=>{
    const n=at(copy,path)
    const sourcePointer=pointer(base+path,key)
    if(!object(n)||!owns(n,key)||n[key]===text||projectedFields.has(sourcePointer)) return
    projectedFields.add(sourcePointer)
    n[key]=text;changes.push({source_pointer:sourcePointer,reason})
  }
  // Scalar reads have no sibling evidence. They never expand a short enum.
  if(system==='liuyao'&&typeof copy==='string'&&base.endsWith('/关系')&&shortDirections.has(copy))
    return {value:missingDirection,status:'projected',changes:[{source_pointer:base,reason:'complete_endpoints_not_read'}],parent_read:base.slice(0,base.lastIndexOf('/'))}
  if(system==='liuyao'&&typeof copy==='string'&&base.endsWith('/方向'))
    return {value:missingDirection,status:'projected',changes:[{source_pointer:base,reason:'source_orientation_without_relation_endpoints'}],parent_read:base.slice(0,base.lastIndexOf('/'))}
  if(system==='qimen'&&typeof copy==='string'&&['/fields/door/value','/fields/native_door/value'].some(p=>base.endsWith(p)))
    return {value:missingDoor,status:'projected',changes:[{source_pointer:base,reason:'field_authority_not_read'}],parent_read:base.slice(0,base.lastIndexOf('/'))}
  for(const a of observation.anchors??[]) {
    if(system==='liuyao'&&a.kind==='liuyao_binary_relation_reading'&&a.relation_scope==='飞伏'
        &&a.status==='provider_enum_expanded'&&typeof a.direction_statement==='string'
        &&typeof a.source_fields?.direction==='string') {
      const field=a.source_fields.direction, parent=field.slice(0,field.lastIndexOf('/'))
      if(at(copy,field)===a.provider_relation)
        change(parent,'飞对伏五行',a.direction_statement,'complete_flying_hidden_actor_recipient_statement')
    }
    if(system!=='liuyao'||a.kind!=='liuyao_element_relation'||a.status!=='provider_enum_expanded'
      ||typeof a.recipient_statement!=='string') continue
    for(const path of a.paths??[]) {
      change(path,'关系',a.recipient_statement,'complete_recipient_statement')
      change(path,'方向',a.relation_sentence,'actual_actor_recipient_sentence')
    }
  }
  if(onlyFlyingHidden)return {value:copy,status:changes.length?'projected':'unchanged',changes}
  const pending=[{node:copy,path:''}]
  while(pending.length) {
    const {node:n,path}=pending.pop()
    if(!object(n)&&!Array.isArray(n)) continue
    if(system==='liuyao'&&object(n)&&shortDirections.has(n.关系)) {
      change(path,'关系',missingDirection,'complete_endpoints_not_read')
      change(path,'方向','施受未建立；原观察端点不证明实际施受。','complete_endpoints_not_read')
      if(path===''&&base) parentRead=base.slice(0,base.lastIndexOf('/'))
    }
    if(system==='qimen'&&object(n)) {
      const full=base+path
      const door=(parent,key,actual)=>{
        const f=at(copy,pointer(parent,key))
        if(!object(f)||typeof f.value!=='string') return
        if(actual&&f.status==='authoritative'&&f.basis?.kind==='own_layer')
          change(pointer(parent,key),'value',`本课实际落门=${f.value}；这是本次已返回的自有层落门，不是本宫静态常位门。`,'qimen_current_door')
        else if(!actual&&f.status==='premise'&&f.basis?.kind==='layout_constant')
          change(pointer(parent,key),'value',`静态常位门=${f.value}；固定布局参照，不能作为本课实际落门。实际落门另读同一fields.door。`,'qimen_static_door')
        else if(actual)
          change(pointer(parent,key),'value',`未认证落门展示=${f.value}；本字段不具备已返回自有层资格，不能认定本课实际门。`,'qimen_door_not_certified')
      }
      if(object(n.fields)) {door(pointer(path,'fields'),'door',true);door(pointer(path,'fields'),'native_door',false)}
      // The selected field object itself may be the read root.
      if(full.endsWith('/fields/door')&&n.status==='authoritative'&&n.basis?.kind==='own_layer'&&typeof n.value==='string')
        change(path,'value',`本课实际落门=${n.value}；本次自有层已返回，不是静态常位门。`,'qimen_current_door')
      if(full.endsWith('/fields/native_door')&&n.status==='premise'&&n.basis?.kind==='layout_constant'&&typeof n.value==='string')
        change(path,'value',`静态常位门=${n.value}；固定布局参照，不能作为本课实际落门。`,'qimen_static_door')
      if(full.endsWith('/fields/door')&&typeof n.value==='string'&&!(n.status==='authoritative'&&n.basis?.kind==='own_layer'))
        change(path,'value',`未认证落门展示=${n.value}；当前口径不足以认定本课实际门。`,'qimen_door_not_certified')
    }
    for(const [k,v] of Object.entries(n)) pending.push({node:v,path:pointer(path,k)})
  }
  return {value:copy,status:changes.length?'projected':'unchanged',changes,...(parentRead!==undefined?{parent_read:parentRead}:{})}
}

/** Short source enums are audit references, not a second contradictory model readout. */
export function presentationAnnotations(value) {
  if(Array.isArray(value)) return value.map(presentationAnnotations)
  if(!object(value)) return value
  const result=Object.fromEntries(Object.entries(value).filter(([k])=>k!=='provider_relation')
    .map(([k,v])=>[k,presentationAnnotations(v)]))
  if(value.kind==='liuyao_element_relation'&&object(result.provenance)&&owns(result.provenance,'方向'))
    result.provenance.方向='源端点审计字段；实际施受只读完整关系句。'
  if(result.schema_version==='hecrs_professional_observation_v2'&&result.status==='annotated') {
    // These global audit declarations remain on the saved observation. The
    // model needs the actual relation qualifications below, not a repeated
    // boilerplate paragraph that it can mistake for the requested report.
    delete result.interpretation_contract
    result.reading_notes=[
      '围绕用户原问形成判断，把改变结论的盘面连成解释。正文先讲判断及其理由，按主题串联各体系；需详细推演时在分析之后附关键计算。关系施受、取用和适用条件读取相邻事实。',
      ...(result.reading_notes??[]).slice(2),
    ]
  }
  return result
}

export function producerPresentationMeta(system,source,projection,{recordId=null,wrapped=false,rawHash=null}={}) {
  const data={selected_value_sha256:null,selected_value_json_bytes:null,raw_hash:rawHash,
    pointer_root:wrapped?'stored_provider_result':'original_producer_result'}
  return {...manifest(data,projection.status,projection.changes),system,
    source_record_id:recordId,source_envelope_kind:wrapped?'stored_service_envelope':'provider_body',
    ...(wrapped?{source_storage:'xuanshu_records.result_json'}:{}),
    source_value_digest_js:presentationHash(source),source_value_json_bytes_js:presentationBytes(source),
    projected_value_digest_js:presentationHash(projection.value),projected_value_json_bytes_js:presentationBytes(projection.value)}
}

function manifest(data,status,changes) {
  const rows=[]
  for(const c of changes) {
    if(presentationBytes(rows.concat(c))>4096) break
    rows.push(c)
  }
  return {schema_version:PRESENTATION_VERSION,status,source_raw_hash:data.raw_hash??null,
    source_selected_value_sha256:data.selected_value_sha256??null,
    source_selected_value_json_bytes:data.selected_value_json_bytes??null,
    source_pointer_root:data.pointer_root??data.source?.pointer_root??'original_producer_result',
    projection_digest_algorithm:'sha256(json.sorted-object-keys.js.v1)',
    cursor_coordinate:'original_source_member_index_or_unicode_character_index',
    changed_field_count:changes.length,changes:rows,omitted_change_count:changes.length-rows.length,
    statement:'模型呈现副本；源结果及raw_hash未修改。呈现摘要只对应实际呈现值/页；未读全量投影时不生成全量摘要。施受句不认证作用资格或现实人物。'}
}
