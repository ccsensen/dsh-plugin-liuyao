// Keep the host protocol in storage. Render clocks using its declared standard offset,
// including for dates at which the civil clock observes daylight saving time.
export const standardClock=(milliseconds,offset)=>new Date(milliseconds+offset*1000).toISOString().slice(0,19)
const seconds=value=>value?.replace(/\.\d+(?=[+-]|$)/,'').replace(/\+00:00$/,'Z')
function duration(us) {
  // Inside the last minute before or after a term the minute count would read as zero.
  if(us<60000000)return `${Math.floor(us/1000000)}秒`
  const minutes=Math.floor(us/60000000)
  return `${Math.floor(minutes/1440)}天${Math.floor(minutes/60)%24}小时${minutes%60}分`
}
const candidateFields=new Set(['year_pillar','month_pillar','day_pillar','hour_pillar','hour_branch','month_general',
  'day_base','lunar_base','lunar','term','jie','zhongqi'])
export function calendarFacts(snapshot) {
  const {resolved,projection}=snapshot??{}
  if(!resolved||!projection?.policy||!Array.isArray(projection.candidates))return undefined
  const {policy,candidates,divergent=[]}=projection
  const complete=f=>f&&Number.isFinite(f.standard_offset_s)&&Array.isArray(f.hour_window?.utc_intervals)&&f.hour_window.utc_intervals.every(
    pair=>Array.isArray(pair)&&pair.length===2&&pair.every(Number.isSafeInteger))
    &&['utc_us','next_utc_us','since_us','until_us'].every(key=>Number.isSafeInteger(f.absolute?.jie?.[key]))
  if(!resolved.place?.timezone||projection.facts&&!complete(projection.facts)||!Array.isArray(divergent)||!candidates.every(c=>complete(c?.facts)))return undefined
  const summarize=f=>{
    const local=us=>standardClock(Math.floor(us/1000),f.standard_offset_s)
    const jie=f.absolute.jie,window=f.hour_window
    return {当地钟面:seconds(f.civil),时区:resolved.place.timezone==='+00:00'?'UTC':resolved.place.timezone,夏令时:f.dst_s!==0,拨快秒数:f.dst_s,
      当地标准时:seconds(f.standard),...(policy.clock==='apparent'?{真太阳时:seconds(f.apparent),真太阳时差秒:f.apparent_minus_standard_us/1000000}:{}),
      换日口径:{late:'子初23点',midnight:'零点'}[policy.day_rollover],所取日期:f.day_base,时辰:f.hour_branch,
      时辰起止:window.utc_intervals.map(([start,end])=>[local(start),local(end)]),
      当前节:jie.name,中气:f.zhongqi,交节标准时:local(jie.utc_us),下一节:jie.next_name,下一节标准时:local(jie.next_utc_us),
      距上一节:duration(jie.since_us),距下一节:duration(jie.until_us),农历:f.lunar}
  }
  const primary=projection.facts??(candidates.length===1?candidates[0].facts:null)
  const facts=primary?summarize(primary):{}
  if(['explicit_offset','asker_offset'].includes(snapshot.clock_source)){
    facts.夏令时='无法判断'
    facts.拨快秒数='无法判断'
    facts.说明='只提供了 UTC 偏移，未提供时区，无法判断是否处于夏令时；如当地当时实行夏令时，请提供所在城市或时区'
  }else if(snapshot.clock_source==='default_beijing')facts.说明='未提供所在地，按北京时间'
  const differences=divergent.filter(key=>candidateFields.has(key))
  if(candidates.length>1||divergent.length)facts.候选=candidates.map(({reason,facts:f})=>({
    原因:({reported:'所报钟点',hour_boundary:'时辰临界',reported_range:'所报钟点范围或钟点两读',declared_hour:'另报时辰'})[reason]??reason,
    ...(primary?{当地钟面:seconds(f.civil)}:summarize(f)),...Object.fromEntries(differences.map(key=>[key,f[key]]))}))
  return facts
}

const instantFields=new Set(['term_start','next_start','change_instants','start','end','group_started_at','next_boundary_at'])
const digestMetadata=new Set(['projection_digest_algorithm','projected_digest_scope','source_selected_value_json_bytes',
  'source_value_json_bytes_js','projected_value_json_bytes_js'])
const machineFields=new Set(['chart_sha256','source_sha256','sha256','raw_hash','source_raw_hash','source_selected_value_sha256',
  'source_value_digest_js','projected_value_digest_js','下一交节UTC微秒'])
export function snapshotOf(value) {
  return value?.actual_input?.calendar_snapshot??value?.data?.portable_chart?.actual_input?.calendar_snapshot
}
export function calendarPresentation(value,snapshot,changes=[],path='') {
  if(Array.isArray(value))return value.map((item,i)=>calendarPresentation(item,snapshot,changes,path+'/'+i))
  if(!value||typeof value!=='object') {
    if(typeof value==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?\+00:00$/.test(value)
      &&Number.isFinite(Date.parse(value))&&instantFields.has(path.split('/').filter(k=>!/^\d+$/.test(k)).at(-1))&&Number.isFinite(snapshot.resolved?.standard_offset_s)){
      changes.push({source_pointer:path,reason:'utc_instant_as_local_standard_time'})
      return standardClock(Date.parse(value),snapshot.resolved.standard_offset_s)
    }
    // A civil clock on the Greenwich meridian still needs an explicit zero offset.
    if(typeof value==='string'&&['effective_datetime','engine_datetime','civil_time','statement'].includes(path.split('/').at(-1))){
      const civil=value.replace(/(\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?)\+00:00/g,'$1Z')
      if(civil!==value)changes.push({source_pointer:path,reason:'civil_clock_zero_offset_as_z'})
      return civil
    }
    return value
  }
  const result={}
  for(const [key,item] of Object.entries(value)){
    const child=path+'/'+key.replaceAll('~','~0').replaceAll('/','~1')
    if(key==='calendar_snapshot'&&path.endsWith('/actual_input')){
      result.time_facts=calendarFacts(item)
      changes.push({source_pointer:path,reason:'host_calendar_as_local_time_facts'})
    }else if(key==='civil_time'&&typeof item==='string'&&/^\d{4}-/.test(item)&&snapshot.projection?.facts){
      result.local_standard_time=seconds(item)
      changes.push({source_pointer:child,reason:'trace_clock_is_local_standard_time'})
    }else if(path.endsWith('/model_presentation')&&digestMetadata.has(key)){
      continue
    }else if(machineFields.has(key)||key==='build'&&path.endsWith('/engine')||
      ['trace_id','locator'].includes(key)&&/[a-f0-9]{64}/i.test(item)){
      changes.push({source_pointer:child,reason:'machine_provenance_in_saved_source'})
    }else result[key]=calendarPresentation(item,snapshot,changes,child)
  }
  return result
}

export function meihuaTimeFacts(input){
  const f=input?.calendar_facts,basis=input?.time_basis
  if(!f||!basis)return
  const neighbors=input.hour_candidates??[]
  const place=basis.place
  const timezone=place?.timezone??input.clock_basis?.utc_offset
  const candidates=[{reason:'reported',facts:f},...neighbors]
  const divergent=[...candidateFields].filter(key=>neighbors.some(c=>JSON.stringify(c.facts[key])!==JSON.stringify(f[key])))
  const facts=calendarFacts({resolved:{place:{timezone}},clock_source:basis.input_timezone_source,
    projection:{policy:{day_rollover:'late'},facts:f,candidates,divergent}})
  if(!facts)return
  const next=f.absolute.jie.until_us<f.absolute.jie.since_us
  const span=next?facts.距下一节:facts.距上一节
  const side=Math.min(f.absolute.jie.until_us,f.absolute.jie.since_us)===0?'恰在交点':('在交点'+(next?'前 ':'后 ')+span)
  const nearest='最近交节为'+(next?facts.下一节:facts.当前节)+'（当地标准时 '+(next?facts.下一节标准时:facts.交节标准时)+'），本次起卦'+side+'。交节改变体卦旺衰所依的月令。'
  return {...facts,最近交节:nearest,取数农历换日:basis.lunar_rollover==='day_base'?'子初23点':'午夜',
    ...(input.method==='time'?{取数依据:{年支数:'农历年支（'+f.lunar_year_branch+'），子为一',月数:'农历.month',日数:'农历.day',时数:'时辰序数（'+f.hour_number+'）'}}:{})}
}

// Keep precise endpoints in the saved table. Format every displayed instant,
// including stacked rules and user-supplied windows, against the chart clock.
export function timingPresentation(table){
  const offset=table?.standard_offset_seconds
  if(!Number.isFinite(offset))return table
  const local=value=>standardClock(Date.parse(value),offset)
  function row(item){
    const {start_utc,end_utc,...shown}=item
    shown.start=local(start_utc??item.start)
    shown.end=local(end_utc??item.end)
    if(item.state){
      shown.state={...item.state}
      for(const key of ['交节时刻','出月','出原旬'])if(typeof item.state[key]==='string'&&Number.isFinite(Date.parse(item.state[key])))shown.state[key]=local(item.state[key])
    }
    if(item.stacked)shown.stacked=item.stacked.map(row)
    return shown
  }
  const {standard_offset_seconds,...shown}=table
  return {...shown,candidates:table.candidates.map(row),...(table.additional_windows?{additional_windows:table.additional_windows.map(row)}:{})}
}
