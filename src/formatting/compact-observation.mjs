/** Model-only reversible view codec. Storage and tool execution never use this projection. */
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const pointer = (path, key) => `${path}/${String(key).replaceAll('~','~0').replaceAll('/','~1')}`
const size = value => JSON.stringify(value).length
const shape = value => ({type: Array.isArray(value) ? 'array' : value === null ? 'null' : typeof value,
  count: Array.isArray(value) ? value.length : object(value) ? Object.keys(value).length : typeof value === 'string' ? [...value].length : 1})
const schemas = {
  qimen: new Set(['qimen_portable_chart_v1']),
  liuyao: new Set(['liuyao_portable_chart_v1','liuyao_advanced_relations_contract_v1','liuyao_advanced_relations_v1',
    'liuyao_basic_relations_contract_v1','liuyao_basic_relations_v1','liuyao_casting_trace_v1','liuyao_change_contract_v1',
    'liuyao_change_correspondence_v1','liuyao_chart_contract_v2','liuyao_static_plate_v1','liuyao_strength_chain_v1',
    'liuyao_use_candidates_v1','liuyao_use_protocol_v1']),
}
const analyses = {qimen:new Set(['palaces','patterns','symbols','relations']),
  liuyao:new Set(['hexagram','line_relations','use_candidates','strength_factors'])}

/** Inspection helpers for the current directory; legacy per-entry reads remain valid. */
export function observationReadRequest(rendered, entry) {
  if (entry.read) return structuredClone(entry.read)
  const template=rendered.observation?.read_template
  if(!template || typeof (entry.pointer??entry.source_pointer)!=='string') throw new Error('Stored-read template or source pointer missing')
  return {...structuredClone(template),arguments:{...template.arguments,pointer:entry.pointer??entry.source_pointer}}
}
export function expandProvenanceDirectory(rendered) {
  return (rendered.provenance_directory??[]).map(entry=>{
    const fields=Object.fromEntries(Object.entries(entry.fields).map(([key,paths])=>[key,
      object(paths)&&Object.keys(paths).length===1&&Number.isInteger(paths.shared_path_list)
        ?structuredClone(rendered.provenance_path_lists[paths.shared_path_list]):structuredClone(paths)]))
    return {...entry,fields,read:observationReadRequest(rendered,entry)}
  })
}

// Only fields in these installed Taiyi evidence bundles share structured values.
// Unknown fields and differently typed endpoints remain in place, even if equal.
function taiyiTraceDictionary(raw) {
  const paths=new Map(), counts=new Map()
  if(raw?.schema_version!=='taiyi_portable_chart_v1'||raw.system!=='taiyi'
      ||!Array.isArray(raw.data?.portable_chart?.calculation_trace)) return {paths,counts}
  const bundles={relation_facts:['taiyi_relation_fact_bundle_v1','contract_version','taiyi_relation_fact_contract_v4','facts'],
    extension_facts:['taiyi_extension_fact_bundle_v1','contract_schema','taiyi_extension_contract_v4','facts'],
    patterns:['taiyi_pattern_bundle_v1','contract_version','taiyi_pattern_contract_v14','patterns'],
    traditional_interpretations:['taiyi_traditional_interpretation_bundle_v1','contract_version','taiyi_traditional_interpretation_contract_v1','interpretations'],
    content_bundles:['taiyi_content_bundle_v1','contract_version','taiyi_content_contract_v1','contents']}
  const scopes=['provider_status_scope','provider_payload_sha256_scope','interpretation_boundary',
    'classical_context','modern_mapping_status','outcome_status']
  const endpointFields=new Set(['zhu_suan','ke_suan','zhu_dajiang','zhu_canjiang','ke_dajiang','ke_canjiang',
    'taiyi_gong','wenchang','shiji','jishen','heshen'])
  const add=(value,path)=>{const signature=JSON.stringify(value);paths.set(path,signature);counts.set(signature,(counts.get(signature)??0)+1)}
  raw.data.portable_chart.calculation_trace.forEach((trace,ti)=>{
    if(trace?.kind!=='taiyi_analysis_evidence_v1'||!object(trace.data)) return
    for(const [key,[schema,versionKey,version,rowsKey]] of Object.entries(bundles)) {
      if(!Array.isArray(trace.data[key])) continue
      trace.data[key].forEach((bundle,bi)=>{
        if(!object(bundle)||bundle.schema!==schema||bundle[versionKey]!==version
            ||!['day','hour'].includes(bundle.calculation)
            ||!['classic_tongzong_v1','jinjing_shijing_v1'].includes(bundle.ruleset)
            ||!Array.isArray(bundle[rowsKey])) return
        const base=`/data/portable_chart/calculation_trace/${ti}/data/${key}/${bi}/${rowsKey}`
        bundle[rowsKey].forEach((row,ri)=>{
          if(!object(row)||row.calculation!==bundle.calculation||row.ruleset!==bundle.ruleset) return
          const path=pointer(base,ri)
          for(const field of ['source_refs','source_ids']) if(Array.isArray(row[field])
              &&row[field].length&&row[field].every(v=>typeof v==='string'&&v.length)) add(row[field],pointer(path,field))
          for(const field of scopes) if(typeof row[field]==='string') add(row[field],pointer(path,field))
          if(key!=='relation_facts'||!Array.isArray(row.participants)) return
          row.participants.forEach((participant,pi)=>{
            if(!object(participant)||Object.keys(participant).length!==4
                ||!['field','role','evidence_path'].every(k=>typeof participant[k]==='string'&&participant[k].length)
                ||!endpointFields.has(participant.field)||!['host','guest','neutral'].includes(participant.role)
                ||participant.evidence_path!==`trace[calculation=${bundle.calculation},field=${participant.field}].result`
                ||!Object.hasOwn(participant,'value')
                ||!['string','number'].includes(typeof participant.value)) return
            add(participant,pointer(pointer(path,'participants'),pi))
          })
        })
      })
    }
  })
  return {paths,counts}
}

export function supportsCompactObservation(system, value, options) {
  const raw = value?.result
  const eligible = options?.mode === 'compact' && options.readAvailable === true && ['qimen','liuyao'].includes(system)
    && value?.ok === true && value.system === system && /^(?:xq_[a-f0-9]{64}|lr_[a-f0-9]{32})$/.test(value.record_id ?? '')
    && raw?.ok === true && raw.system === system && raw.schema_version === `${system}_portable_chart_v1`
    && object(raw.actual_input) && object(raw.data)
    && (raw.capability === 'calculate' ? raw.data.portable_chart?.schema_version === raw.schema_version
      && raw.data.portable_chart.system === system && object(raw.data.portable_chart.chart)
      : raw.capability === 'analyze' && object(raw.data.analyses))
  if (!eligible) return false
  if (raw.capability === 'analyze' && !Object.keys(raw.data.analyses).every(name => analyses[system].has(name))) return false
  if (system === 'qimen' && raw.capability === 'calculate'
      && (raw.actual_input.method !== 'shijia' || raw.actual_input.ju_method !== 'chaibu')) return false
  const pending = [raw]
  while (pending.length) {
    const node = pending.pop()
    if (node !== null && typeof node === 'object') {
      if (Object.hasOwn(node,'schema_version') && !schemas[system].has(node.schema_version)) return false
      pending.push(...Object.values(node))
    }
  }
  return true
}

export function compactProfessionalObservation(system, value, observation, options = {}) {
  const focused = options.mode === 'focused'
  const raw = value.result, keys = new Set(), pending = [value]
  const stored = options.source ?? raw
  const sourceAt = path => {
    let node=stored
    for(const encoded of path.split('/').slice(1)) {
      const key=encoded.replaceAll('~1','/').replaceAll('~0','~')
      if(node===null||typeof node!=='object'||!Object.hasOwn(node,key)) return undefined
      node=node[key]
    }
    return node
  }
  const sourceHas = path => sourceAt(path)!==undefined
  const taiyiScope = {calculation:raw.actual_input?.calculation,
    ruleset:raw.ruleset_versions?.ruleset??raw.actual_input?.ruleset??raw.data?.portable_chart?.rules?.ruleset}
  const scopeConsistent = [raw.actual_input?.calculation,raw.data?.portable_chart?.actual_input?.calculation]
    .filter(v=>v!==undefined).every(v=>v===taiyiScope.calculation)
    &&[raw.ruleset_versions?.ruleset,raw.actual_input?.ruleset,raw.data?.portable_chart?.rules?.ruleset]
      .filter(v=>v!==undefined).every(v=>v===taiyiScope.ruleset)
  while (pending.length) {
    const node = pending.pop()
    if (node !== null && typeof node === 'object') for (const [key, child] of Object.entries(node)) {
      keys.add(key); pending.push(child)
    }
  }
  let marker = '__hecrs_view'
  while (keys.has(marker)) marker += '_'
  const omitted = [], compatibilityFields=[],traceMaterial=[],provenanceDirectory=[],meaningUnits=new Map(),meaningRefs=new Map()
  const defer = (node, path, reason) => {
    omitted.push({pointer:path, ...shape(node), reason,
      read:{tool:'xuanshu_read_result',arguments:{record_id:value.record_id,pointer:path,scope:'conversation'}}})
    return {[marker]:{kind:'deferred',...(focused ? {index:omitted.length-1} : {pointer:path})}}
  }
  // Legacy compact defers only these catalogs. Focused additionally exposes a
  // trace fact lane and explicitly recorded audit/repeated-value deferrals. Source identifiers,
  // evidence gaps, conflicts, applicability, qualifications and unknown fields
  // elsewhere stay in the visible facts. No question-dependent filtering.
  const deferredPaths = new Set(['/sources','/data/portable_chart/sources'])
  const table = (rows, path, rowKeys) => {
    // Generated wrappers represent arrays or deferred values, not source rows.
    // Re-tabling them changes the original container identity during recovery.
    if (rows.length < 3 || !rows.every(object) || rows.some(row=>Object.hasOwn(row,marker))) return null
    const columns = (focused ? [...new Set(rows.flatMap(row=>Object.keys(row)))] : Object.keys(rows[0])).sort()
    if (!columns.length || (!focused && !rows.every(row => JSON.stringify(Object.keys(row).sort()) === JSON.stringify(columns)))) return null
    const shared = Object.fromEntries(columns.filter(column => rows.every(row => Object.hasOwn(row,column) && JSON.stringify(row[column]) === JSON.stringify(rows[0][column])))
      .map(column => [column,rows[0][column]]))
    const varying = columns.filter(column => !Object.hasOwn(shared,column))
    return {[marker]:{kind:'table',pointer:path,type:rowKeys ? 'object' : 'array',
      ...(rowKeys ? {row_keys:rowKeys} : {}),shared,columns:varying,rows:rows.map(row=>varying.map(column=>row[column]??null)),...(focused ? {absent:rows.map(row=>varying.flatMap((column,index)=>Object.hasOwn(row,column)?[]:[index]))} : {})}}
  }
  const catalogKeys = new Set(['sources','source_locator','source_catalog','references','resource_catalog'])
  // Certification, provenance, scope, rule identity and condition qualifiers
  // remain facts. Only source catalogs and cryptographic audit values move out.
  const traceAuditKeys=new Set(['sources','source_locator','references','payload_sha256',
    'interpretation_bundle_sha256','pattern_bundle_sha256','extension_bundle_sha256',
    'relation_bundle_sha256','sha256'])
  function cleanTrace(n) {
    if(Array.isArray(n)) return n.map(cleanTrace)
    if(!object(n)) return n
    const pairs=[]
    for(const [key,v]of Object.entries(n)) {
      if(traceAuditKeys.has(key)) continue
      if(key==='知识解释'&&Array.isArray(v)&&v.every(card=>object(card)&&typeof card.id==='string')) {
        const refs=[]
        for(const card of v) {
          const clean=cleanTrace(card), signature=card.id+'\0'+JSON.stringify(clean)
          let ref=meaningRefs.get(signature)
          if(!ref) {
            ref=meaningUnits.has(card.id)?card.id+'#'+meaningUnits.size:card.id
            meaningRefs.set(signature,ref);meaningUnits.set(ref,{ref,...clean})
          }
          refs.push(ref)
        }
        pairs.push(['meaning_unit_refs',refs]);continue
      }
      pairs.push([key,cleanTrace(v)])
    }
    return Object.fromEntries(pairs)
  }
  const seen = new Map(), sharedValues=[], sharedIndex=new Map(),stringCounts=new Map(),traceSharedIndex=new Map()
  const traceDictionary=focused&&system==='taiyi'?taiyiTraceDictionary(raw):{paths:new Map(),counts:new Map()}
  function countStrings(v){if(typeof v==='string'&&v.length>80) stringCounts.set(v,(stringCounts.get(v)??0)+1);else if(v&&typeof v==='object')Object.values(v).forEach(countStrings)}
  if(focused)countStrings(raw)
  const auditKeys=new Set(['payload_sha256','source_locator',
    'interpretation_bundle_sha256','pattern_bundle_sha256','extension_bundle_sha256','relation_bundle_sha256'])
  function project(node, path) {
    if(focused && path==='/data/portable_chart/calculation_trace' && Array.isArray(node)) {
      // Every semantic field is retained once here. Only explicitly enumerated
      // source/audit fields leave the default view; the complete trace is stored.
      for(const [index,trace] of node.entries()) {
        const sourcePointer=pointer(path,index),clean=cleanTrace(trace)
        const material={value:clean,directory:[]}
        for(const entry of material.directory) provenanceDirectory.push({...entry,
          read:{tool:'xuanshu_read_result',arguments:{record_id:value.record_id,pointer:entry.source_pointer,scope:'conversation'}}})
        traceMaterial.push({source_pointer:sourcePointer,value:project(material.value,sourcePointer)})
      }
      return defer(node,path,'complete trace retained by the saved reader; trace_material carries substantive fields, provenance_directory locates stored identifiers and source paths')
    }
    const signature=traceDictionary.paths.get(path)
    if(signature!==undefined&&signature===JSON.stringify(node)&&traceDictionary.counts.get(signature)>1
        // Include the dictionary entry and references in the size comparison.
        &&size({[marker]:{kind:'shared',index:sharedValues.length}})+size(node)/traceDictionary.counts.get(signature)<size(node)) {
      let index=traceSharedIndex.get(signature)
      if(index===undefined) {index=sharedValues.length;traceSharedIndex.set(signature,index);sharedValues.push(structuredClone(node))}
      return {[marker]:{kind:'shared',index}}
    }
    if (focused && path && node !== null && sourceHas(path)) {
      const key=path.slice(path.lastIndexOf('/')+1), bytes=size(node)
      if (catalogKeys.has(key) && bytes > 180) return defer(node,path,'source/audit catalog; current conditions and rule identifiers remain visible')
      if (key==='detail' && typeof node==='string' && /一期|稳定认证/.test(node)
          && sourceAt(path.slice(0,path.lastIndexOf('/')))?.code==='ruleset_scope')
        return defer(node,path,'historical rollout prose; its code, status and qualification remain visible')
      if (object(node) && bytes > 400) {
        const signature=JSON.stringify(node)
        if(seen.has(signature)) return defer(node,path,'identical value already visible at '+seen.get(signature))
        seen.set(signature,path)
      }
    }
    if (deferredPaths.has(path) && sourceHas(path) && (Array.isArray(node) || object(node)) && size(node) > 300) {
      return defer(node,path,'source_catalog; source identifiers and local evidence qualifications remain visible')
    }
    if(focused && typeof node==='string' && node.length>80 && stringCounts.get(node)>1) {
      if(sharedIndex.has(node)) return {[marker]:{kind:'shared',index:sharedIndex.get(node)}}
      sharedIndex.set(node,sharedValues.length);sharedValues.push(node)
      return {[marker]:{kind:'shared',index:sharedValues.length-1}}
    }
    if (Array.isArray(node)) {
      const rows = node.map((child,index)=>project(child,pointer(path,index)))
      const compact = table(rows,path)
      return compact && size(compact) < size(rows) ? compact : rows
    }
    if (object(node)) {
      const fields=Object.keys(node).filter(key=>focused && auditKeys.has(key) && sourceHas(pointer(path,key)))
      const entries = Object.entries(node).filter(([key])=>!fields.includes(key)).map(([key,child])=>[key,project(child,pointer(path,key))])
      if(focused && system==='qimen' && path==='/data/portable_chart/chart') {
        for(const entry of entries) if(['地盤','天盤','星','門','神','格局识别','旬首','長生運'].includes(entry[0])) {
          const key=entry[0];let visible='legacy_compat_'+key
          while(Object.hasOwn(node,visible)||entries.some(([existing])=>existing===visible))visible+='_'
          entry[0]=visible
          compatibilityFields.push({path,key,visible,source_pointer:pointer(path,key),status:'compatibility_only',
            statement:key==='格局识别'?'原表伏吟按值符星复位登记；整盘星门复位读 calculation_views.pattern_layers。':'此表为兼容展示；本课主星与寄星、门的原宫与落宫读 calculation_views。'})
        }
      }
      if(fields.length) {
        omitted.push({pointer:path,fields,reason:'provider source/audit metadata',read:{tool:'xuanshu_read_result',arguments:{record_id:value.record_id,pointer:path,scope:'conversation'}}})
        entries.push([marker+'_audit',{[marker]:{kind:'metadata',index:omitted.length-1}}])
      }
      const projected = Object.fromEntries(entries)
      // Palace fields are a provider-defined map, not a list of interchangeable
      // people. Preserve original row keys and every value/status/basis cell.
      if (system === 'qimen' && /^\/data\/analyses\/palaces\/palaces\/[^/]+\/fields$/.test(path)) {
        const compact = table(entries.map(([,child])=>child),path,entries.map(([key])=>key))
        if (compact && size(compact) < size(projected)) return compact
      }
      return projected
    }
    return node
  }
  const facts = project(raw,'')
  // One current-record read contract replaces repeated administrative args.
  // Entries keep their exact pointer/shape/reason, never a claim of reading.
  const readTemplate={tool:'xuanshu_read_result',arguments:{record_id:value.record_id,pointer:'<entry source pointer>',scope:'conversation'}}
  const provenancePathLists=[],pathListIndex=new Map(),pathListCounts=new Map()
  if(focused) {
    for(const entry of [...omitted,...provenanceDirectory]) delete entry.read
    for(const entry of provenanceDirectory) for(const paths of Object.values(entry.fields)) {
      const signature=JSON.stringify(paths)
      if(Array.isArray(paths)&&paths.every(path=>typeof path==='string'))pathListCounts.set(signature,(pathListCounts.get(signature)??0)+1)
    }
    for(const entry of provenanceDirectory) for(const [key,paths] of Object.entries(entry.fields)) {
      const signature=JSON.stringify(paths),count=pathListCounts.get(signature)
      if(count>1&&size(paths)/count+size({shared_path_list:provenancePathLists.length})<size(paths)) {
        let index=pathListIndex.get(signature)
        if(index===undefined){index=provenancePathLists.length;pathListIndex.set(signature,index);provenancePathLists.push(paths)}
        entry.fields[key]={shared_path_list:index}
      }
    }
  }
  // A single authority-validated own-layer view complements, rather than
  // replaces, the complete fact projection. Legacy conflicts remain separate.
  const calculationViews = observation.anchors.filter(anchor => ['qimen_calculation_view','qimen_display_layer'].includes(anchor.kind))
  const notes = [
    ...(focused ? ['facts 保留本次盘面、已命中与未命中条件、未决及反证；reading_facts 是对应原盘的释义。shared_values 保存完全相同的文本或已识别太乙证据值，shared.index 指向该原类型值；deferred 明确收起来源审计或已出现的相同值，未宣称已阅读被收起的原件。原始 trace 和每个被收起字段均可按 omitted 的保存记录指针分页读取。'] : []),
    '紧凑视图保存当前模型呈现单元；字段投影与源摘要看model_presentation，原值须从保存服务读回。table 的 shared 对每一行分别适用，columns 按顺序对应 rows 的单元格。数组行号或 row_keys 保持原身份，不能把不同作用路径合并裁决。',
    'deferred 仅收起已列明的来源目录；omitted 给出原始类型、数量和读取参数。所有 pointer 以存储的原提供方结果为根（不加 /result）。需要细节时可自主读取，不要求固定调用顺序。',
    '原盘与分析结果仍按现有用户及会话范围保存；没有永久人物档案不代表没有问事记录。读取失败不影响已取得的有效事实。',
    ...observation.reading_notes.slice(1),
  ]
  return {observation:{schema_version:'hecrs_professional_observation_v3',system,status:'projected',mode:focused ? 'focused' : 'compact',
      marker_key:marker,reading_notes:focused ? [notes[0],'所有指针均以保存的提供方结果为根；raw_read 返回完整原件，省略单元未被宣称已阅读。'] : notes,omitted,
      ...(focused&&(omitted.length||provenanceDirectory.length)?{read_template:readTemplate,read_template_usage:'omitted每项用pointer、provenance_directory每项用source_pointer替换模板pointer；其他参数不变。fields中的shared_path_list按provenance_path_lists保序展开。'}:{}),
      ...(compatibilityFields.length?{compatibility_fields:compatibilityFields}:{}),
      raw_read:{tool:'xuanshu_read_result',arguments:{record_id:value.record_id,pointer:'',scope:'conversation'}}},
    identity:Object.fromEntries(Object.entries(value).filter(([key])=>key!=='result')),
    ...(calculationViews.length ? {calculation_views:calculationViews} : {}),
    ...(focused ? {reading_facts:observation.anchors.filter(a=>!['host_audited_reference','source_convention','qimen_calculation_view','qimen_display_layer','liuyao_element_relation'].includes(a.kind)),
      shared_values:sharedValues,trace_material:traceMaterial,meaning_units:[...meaningUnits.values()],
      ...(provenanceDirectory.length?{provenance_directory:provenanceDirectory}:{} ),
      ...(provenancePathLists.length?{provenance_path_lists:provenancePathLists}:{})} : {}),facts}
}

/** Inspection-only inverse; omitted values must be supplied by the stored reader. */
export function restoreCompactObservation(rendered, read) {
  const marker = rendered.observation.marker_key
  function restore(node) {
    if (Array.isArray(node)) return node.map(restore)
    if (!object(node)) return node
    const view = node[marker]
    if (view?.kind === 'shared') return structuredClone(rendered.shared_values[view.index])
    if (view?.kind === 'deferred') {
      if (typeof read !== 'function') throw new Error('Stored-result reader is required for deferred facts')
      const entry=rendered.observation.omitted[view.index]
      return read(rendered.observation.mode==='focused'?observationReadRequest(rendered,entry).arguments
        :{record_id:rendered.identity.record_id,pointer:view.pointer??entry.pointer})
    }
    if (view?.kind === 'table') {
      // Metadata represents original fields of the row, not a value of its
      // generated audit column. Reassemble the row before restoring children.
      const rows = view.rows.map((cells,rowIndex)=>restore(Object.fromEntries([
        ...Object.entries(view.shared),
        ...view.columns.flatMap((key,index)=>(view.absent?.[rowIndex]??[]).includes(index)?[]:[[key,cells[index]]]),
      ])))
      return view.type === 'object' ? Object.fromEntries(view.row_keys.map((key,index)=>[key,rows[index]])) : rows
    }
    const pairs=[]
    for(const [key,value] of Object.entries(node)) {
      if(value?.[marker]?.kind==='metadata') {
        if(typeof read!=='function') throw new Error('Stored-result reader is required for deferred metadata')
        const entry=rendered.observation.omitted[value[marker].index],source=read(rendered.observation.mode==='focused'?observationReadRequest(rendered,entry).arguments
          :{record_id:rendered.identity.record_id,pointer:entry.pointer})
        for(const field of entry.fields) pairs.push([field,source[field]])
      } else pairs.push([key,restore(value)])
    }
    return Object.fromEntries(pairs)
  }
  const result=restore(rendered.facts)
  for(const field of rendered.observation.compatibility_fields??[]) {
    const parent=field.path.split('/').slice(1).reduce((node,key)=>node[key.replaceAll('~1','/').replaceAll('~0','~')],result)
    parent[field.key]=parent[field.visible];delete parent[field.visible]
  }
  return {...rendered.identity,result}
}
