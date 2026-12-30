import test from 'node:test'
import assert from 'node:assert/strict'
import {timingView} from '../src/timing-filter.mjs'
const start='2026-12-17T23:00:00+08:00', end='2026-12-18T23:00:00+08:00'
const observation={startAt:'2026-12-16T10:52:00+08:00',endExclusive:'2027-01-20T18:00:00+08:00'}
function sample(authorized=false){
  const windows=['条件解除','事项推进','可能结果'].map(stage=>({stage,start,end_exclusive:end,
    result_date_allowed:stage==='可能结果',recheck:[]}))
  return {ok:true,system:'liuyao',tool:'liuyao_analyze_v2',timing_effects:{matter:'求职',event:'录用',
    chart_sha256:'abc',timing_authorized:authorized,result_date_allowed:authorized,observation,
    groups:[{scope:'event',selected:true,line_id:'abc:line:4',position:4,role:'官',windows}]},
    result:{actual_input:{chart_sha256:'abc'},data:{analyses:{
      timing_candidates:{timing:{candidates:[{window_start:start}]}},frontend:{timing:{windows:{w:{startAt:start}}}}
    }}}}
}
const hidden=value=>assert.doesNotMatch(JSON.stringify(value),/2026-12-1[78]/)
test('only bound windows within observation survive; unresolved outcomes are withheld',()=>{
  const raw=sample(true), group=raw.timing_effects.groups[0]
  const view=()=>timingView(raw).timing_effects.groups[0].windows.map(w=>w.start)
  assert.deepEqual(view(),[start,start,start])
  group.windows[2].recheck=['月破']
  assert.deepEqual(view(),[start,start,undefined])
  group.windows[2].recheck=[]
  raw.timing_effects.result_date_allowed=false
  assert.deepEqual(view(),[start,start,undefined])
  raw.timing_effects.groups.push({...group})
  hidden(timingView(raw))
  raw.timing_effects.groups.pop()
  group.windows[0].start='2026-12-01T00:00:00+08:00'
  assert.deepEqual(view(),[undefined,start,undefined])
  raw.result.actual_input.chart_sha256='other'
  hidden(timingView(raw))
  assert.equal(group.windows[1].start,start)
})
test('legacy missing flags, line reference or observation cannot authorize windows',()=>{
  for(const key of ['timing_authorized','observation','event','chart_sha256','matter']){
    const row=sample(true)
    delete row.timing_effects[key]
    hidden(timingView(row))
  }
  const row=sample(true)
  row.timing_effects.groups[0].line_id=null
  hidden(timingView(row))
  assert.deepEqual(timingView(row).timing_effects.observation,observation)
})

const pair = {scope:'event',role:'妻',position:2,relation:'飞生伏',status:'conditional',
  flying:{relative:'子',branch:'亥',element:'水',flags:['旬空']},
  hidden:{relative:'妻',branch:'寅',element:'木'},note:'待核',support:[],constraints:[],checks:[]}

test('LY7 names both parties in the validated direction and keeps restrictions separate',()=>{
  for(const [relation,branch,element,expected,phrase] of [
    ['飞生伏','寅','木','水生木','飞神子孙亥水生伏神妻财寅木'],
    ['伏生飞','申','金','金生水','伏神妻财申金生飞神子孙亥水'],
    ['飞克伏','午','火','水克火','飞神子孙亥水克伏神妻财午火'],
    ['伏克飞','辰','土','土克水','伏神妻财辰土克飞神子孙亥水'],
    ['飞伏比和','子','水','水水比和','飞神子孙亥水与伏神妻财子水比和']
  ]){
    const item={...pair,relation,hidden:{relative:'妻财',branch,element}}
    const [row]=timingView({hidden_effects:[item]}).hidden_effects
    assert.equal(row.relation_text,'二爻'+phrase)
    assert.equal(row.element_relation,expected)
    assert.ok(row.reading_summary.startsWith(row.relation_text+'，属于'+relation+'。飞神旬空'))
    assert.match(row.reading_summary,/待核实/)
    assert.doesNotMatch(row.reading_summary,/[a-z_]|伏神旬空/i)
    assert.deepEqual(timingView({hidden_effects:[row]}).hidden_effects[0],row)
    assert.deepEqual(row.flying.flags,['旬空'])
    assert.equal(row.hidden.flags,undefined)
    assert.equal(row.status,'conditional')
    assert.equal(item.flying.display_name,undefined)
  }
  for(const hidden of [null,{branch:'寅'},{...pair.hidden,branch:'申'},{relative:'父',branch:'申',element:'金'}]){
    const [row]=timingView({hidden_effects:[{...pair,hidden,reading_summary:'旧摘要'}]}).hidden_effects
    assert.equal(row.relation_text,undefined)
    assert.equal(row.reading_summary,undefined)
  }
})

test('LY8 groups windows by actual position and never exposes candidate indexes',()=>{
  const raw=sample(true), group=raw.timing_effects.groups[0]
  group.windows[0].window_id='timing.candidates/6'
  raw.timing_effects.groups.push({...group,scope:'subject',role:'兄',position:1,line_id:'abc:line:1'})
  const view=timingView(raw)
  const [event,subject]=view.timing_effects.groups
  assert.equal(event.event_binding_status,'bound')
  assert.equal(event.windows[0].start,start)
  assert.equal(event.windows[0].position_name,'四爻')
  assert.equal(subject.relative_name,'兄弟')
  assert.equal(subject.event_binding_status,'unresolved')
  assert.equal(subject.windows[0].position_name,'初爻')
  hidden(subject)
  assert.doesNotMatch(JSON.stringify(view),/window_id|timing\.candidates/)
  assert.deepEqual(timingView(view),view)
})

test('LY8 hides independent line dates even without timing analysis and alongside an authorized window',()=>{
  const raw=sample(true)
  const data=raw.result.data
  data.analyses.line_relations={basic:lineFacts(2)}
  data.portable_chart={chart:{基础关系事实:lineFacts(6)}}
  raw.context={timing:{stated_timeframe:{start:observation.startAt,end:observation.endExclusive}}}
  const original=structuredClone(raw)
  const view=timingView(raw)
  assert.deepEqual(raw,original)
  assert.deepEqual(timingView(view),view)
  assert.equal(view.timing_effects.groups[0].windows[2].start,start)
  assert.deepEqual(view.context,raw.context)
  assert.doesNotMatch(JSON.stringify(view),/2026-12-(19|20)|候选日期|候选日支|下一旬边界日期/)
  const {line_relations}=data.analyses
  const onlyLines=timingView({result:{data:{analyses:{line_relations}}}})
  const basic=onlyLines.result.data.analyses.line_relations.basic
  assert.equal(basic.日月.干支日期,'2026-12-16')
  assert.deepEqual(basic.爻[1],{爻位:2,地支:'丑',旬空:{成立:true},
    出空:{状态:'candidate',说明:'日粒度资格边界'},填实:{状态:'candidate',来源规则:'fill'}})
  assert.deepEqual(basic.变爻[0],basic.爻[1])
})

function lineFacts(position) {
  const lines=Array.from({length:6},(_,i)=>({爻位:i+1}))
  lines[position-1]={爻位:position,地支:'丑',旬空:{成立:true},
    出空:{状态:'candidate',下一旬边界日期:'2026-12-19',说明:'日粒度资格边界'},
    填实:{状态:'candidate',候选日支:'丑',候选日期:'2026-12-20',来源规则:'fill'}}
  return {日月:{干支日期:'2026-12-16'},爻:lines,变爻:[{...lines[position-1]}]}
}
