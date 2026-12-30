import {readingText} from '../src/private-data.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {mkdtemp,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {Client} from '@modelcontextprotocol/sdk/client/index.js'
import {StdioClientTransport} from '@modelcontextprotocol/sdk/client/stdio.js'

const entry = fileURLToPath(new URL('../mcp.mjs', import.meta.url))
const matter = '我能否被录用'
const cast = (line_values, timing) => ({mode:'manual', line_values,datetime:'2026-12-22T12:00:00+08:00',
  timezone:'Asia/Shanghai',context:{matter,matter_scope:'specific_matter',timing}, user_text:matter})
const analysis = chart_id => ({chart_id,
  analyses:['hexagram','line_relations','use_candidates','strength_factors','timing_candidates'],
  parameters:{focus_target:'job_offer',timing_candidates:{
    event_condition:'确认录用',window_end:'2027-01-21T12:00:00+08:00',
    use_context:{professional:{subject:{consultation:'self'},scene_details:{scene:'job_application'}}}}}})
const calculate='liuyao_calculate_v2', analyze='liuyao_analyze_v2', read='liuyao__result_read'

async function connect(t,dir,profile='one') {
  const client = new Client({name:'local-test',version:'1.0.0'})
  const env = {LIUYAO_DATA_DIR:dir,LIUYAO_PROFILE:profile,PATH:process.env.PATH}
  if (process.env.MCP_DATA_ROOT) env.MCP_DATA_ROOT = process.env.MCP_DATA_ROOT
  if (process.env.LIUYAO_PYTHON) env.LIUYAO_PYTHON = process.env.LIUYAO_PYTHON
  await client.connect(new StdioClientTransport({command:process.execPath,args:[entry],env}))
  t.after(()=>client.close())
  const call = async (name,args,error=false) => {
    const out=await client.callTool({name,arguments:args})
    const text=out.content[0].text
    assert.equal(Boolean(out.isError),error,text.slice(0,300))
    return error ? text : JSON.parse(text)
  }
  return {client,call}
}

test('standalone MCP',async t=>{
  const dir=await mkdtemp(join(tmpdir(),'six-lines-'))
  t.after(()=>rm(dir,{recursive:true,force:true}))
  const {client,call}=await connect(t,dir)
  assert.equal((await client.listTools()).tools.length,6)
  await t.test('legacy timing block accepts omitted or null event_condition',async()=>{
    const {chart_id}=await call(calculate,cast([7,7,6,8,6,6]))
    for(const event_condition of [undefined,null]){
      const args=analysis(chart_id)
      delete args.parameters.focus_target
      args.analyses=['timing_candidates']
      args.parameters.timing_candidates.event_condition=event_condition
      const {record_id}=await call(analyze,args)
      assert.equal((await call(read,{record_id,pointer:'/chart_id'})).value,chart_id)
      const part=await call(read,{record_id,pointer:'/chart_id',selection:{kind:'range',start:0,end:3}})
      assert.equal(part.value,'ly_')
    }
  })
  await t.test('legacy focus_target absent, null or empty keeps the original analysis',async()=>{
    const {chart_id}=await call(calculate,cast([7,7,6,8,6,6]))
    let original
    for(const parameters of [{},{focus_target:null},{focus_target:''}]){
      const {record_id}=await call(analyze,{chart_id,analyses:['hexagram'],parameters})
      const row=await call(read,{record_id,pointer:'/result/data/analyses/hexagram'})
      assert.ok(row.value)
      original??=row.value
      assert.deepEqual(row.value,original)
    }
    await call(analyze,{chart_id,analyses:['hexagram'],parameters:{focus_target:'invalid'}},true)
  })
  for(const [values,allowed,outcome] of [
    [[7,8,9,6,8,7],false,false],[[6,8,6,7,6,6],true,false],[[7,7,6,8,6,6],true,true]
  ]) await t.test('timing '+values.join(''),async()=>{
    const a=await call(calculate,cast(values))
    assert.equal(a.timing_candidates.candidates.length,0)
    const b=await call(analyze,analysis(a.chart_id))
    assert.equal(b.chart_id,a.chart_id)
    const effects=b.result_meta.input_basis.timing_effects
    assert.equal(effects.windows_authorized,allowed)
    assert.equal(effects.result_date_allowed,outcome)
    const {results}=await call(read,{record_id:b.record_id,pointers:['/timing_effects/groups','/result/actual_input/chart_sha256']})
    assert.equal(results[1].value,effects.chart_sha256)
    const groups=results[0].value ?? (await call(read,{record_id:b.record_id,pointer:'/timing_effects/groups'})).value
    const windows=groups.flatMap(g=>g.windows)
    assert.equal(windows.some(w=>!!w.start),allowed)
    assert.equal(windows.some(w=>w.stage==='可能结果' && !!w.start),outcome)
    assert.doesNotMatch(JSON.stringify([a,b,groups]),/下一旬边界日期|候选日期|候选日支/)
    const lines=await call(read,{record_id:a.record_id,pointer:'/result/data/portable_chart/chart/基础关系事实/爻/0'})
    assert.doesNotMatch(JSON.stringify(lines),/下一旬边界日期|候选日期|候选日支/)
    const review=await call('liuyao__check_reply',{record_id:b.record_id,text:'用神的'+readingText('hints', 'hidden_support_2')+'。',user_text:matter})
    assert.equal(review.chart_id,a.chart_id)
    assert.ok(review.text)
  })
  await t.test('random retry, restart, local evidence, profile isolation',async()=>{
    const args={mode:'random',context:{matter,matter_scope:'specific_matter'},turn_id:'same-message'}
    const a=await call(calculate,args)
    assert.equal((await call(calculate,args)).chart_id,a.chart_id)
    const {call:reopen}=await connect(t,dir)
    const paths=['/result/actual_input/calendar_snapshot',
      '/result/data/portable_chart/actual_input/calendar_snapshot']
    const dates=await reopen(read,{record_id:a.record_id,pointers:paths.map(p=>p+'/resolved/civil')})
    assert.ok(dates.results[0].value)
    assert.equal(dates.results[0].value,dates.results[1].value)
    assert.ok((await reopen(read,{record_id:a.record_id,pointer:paths[0]})).found)
    const key={chart_id:a.chart_id}
    assert.equal((await reopen('liuyao__history',key)).records.length,1)
    const page=await reopen(read,{record_id:a.record_id,pointer:'/result/data/portable_chart/chart/本卦'})
    assert.equal(page.reading_facts.short_name,page.value.卦)
    const e=await reopen('liuyao__evidence',{...key,query:'用神'})
    assert.ok(e.evidence.counts.rule_cards>0)
    const {call:other}=await connect(t,dir,'other')
    assert.match(await other(read,{record_id:a.record_id},true),/RECORD_NOT_FOUND/)
  })
  await t.test('official schedule and static cast',async()=>{
    const a=await call(calculate,cast([7,7,7,7,7,7],{schedule_type:'official_release'}))
    assert.equal(a.result_meta.input_basis.hexagram_names.display_text,'乾为天')
    const b=await call(analyze,analysis(a.chart_id))
    assert.equal(b.result_meta?.input_basis?.timing_effects,undefined)
    await call(read,{record_id:b.record_id,pointer:'/timing_effects'},true)
    assert.match(JSON.stringify(a.timing_candidates),/以官方公布为准/)
  })
  await t.test('reject invalid casts and unbound requests',async()=>{
    await call(calculate,cast([7,7]),true)
    await call(calculate,{mode:'random',context:{matter_scope:'life_general',user_request_quote:'用六爻看'}},true)
    await call(analyze,analysis('missing'),true)
  })
})
