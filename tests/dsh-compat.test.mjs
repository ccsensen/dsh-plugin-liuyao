import assert from 'node:assert/strict'
import {mkdtemp,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import test from 'node:test'
import {plugin} from '../index.mjs'
import {loadResult,saveResult} from '../src/pages/index.mjs'
import {localCall} from '../src/local-client.mjs'
import {executeTool,specsFor} from '../src/tools.mjs'
import {renderProfessionalObservation} from '../src/formatting/professional-observation.mjs'

test('DSH retries reuse a receipt, separate calls with identical arguments keep independent charts', async t=>{
  const dir=await mkdtemp(join(tmpdir(),'liuyao-host-'))
  const previous=process.env.LIUYAO_DATA_DIR
  process.env.LIUYAO_DATA_DIR=dir
  t.after(async()=>{
    if(previous===undefined)delete process.env.LIUYAO_DATA_DIR
    else process.env.LIUYAO_DATA_DIR=previous
    await rm(dir,{recursive:true,force:true})
  })
  const source='请用六爻为面试是否通过分别起两卦。'
  const context={profile:'dsh/a',turn:['session1',1],source}
  const calculate='liuyao_calculate_v2',analyze='liuyao_analyze_v2'
  const args={mode:'random',datetime:'2026-12-22T12:00:00+08:00',timezone:'Asia/Shanghai',
    context:{matter:source,matter_scope:'specific_matter'}}
  const run=(name,input,callId)=>executeTool(plugin,specsFor(plugin).find(s=>s.name===name),
    input,{...context,callId})
  const a=await run(calculate,args,'call1')
  const retry=await run(calculate,args,'call1')
  const b=await run(calculate,args,'call2')
  assert.ok(a.ok && b.ok)
  assert.equal(a.result_meta.source_record,retry.result_meta.source_record)
  assert.notEqual(a.chart_id,b.chart_id)
  const paths=['/result/actual_input/calendar_snapshot',
    '/result/data/portable_chart/actual_input/calendar_snapshot']
  const read=(record_id,options)=>run('liuyao__result_read',{record_id,...options})
  const owner={cwd:dir,ownerSessionId:context.profile}
  const id=a.result_meta.source_record
  const full=await loadResult(owner,'liuyao',id)
  const calendar=full.result.actual_input.calendar_snapshot
  assert.ok(calendar.resolved.civil)
  const build=calendar.build
  for(const field of ['revision','time_revision','platform_revision'])assert.ok(build[field]?.length)
  for(const field of ['id','original_wheel_sha256','patched_wheel_sha256','package_sha256','archive_sha256'])
    assert.match(build[field],/^[0-9a-f]{64}$/)
  for(const pointer of ['/chart_build',...paths.map(p=>p+'/build'),'/result/data/portable_chart/engine/build']){
    const page=await read(id,{pointer})
    assert.equal(page.found,true)
    assert.deepEqual(page.value,build)
  }
  for(const pointer of paths){
    const page=await read(id,{pointer})
    assert.equal(page.found,true)
    assert.equal(page.source_record,id)
    assert.equal((await read(id,{pointer:pointer+'/resolved/civil'})).value,calendar.resolved.civil)
  }
  const pointers=paths.map(p=>p+'/resolved/civil')
  const pair=await read(id,{pointers})
  assert.deepEqual(pair.results.map(r=>r.value),[calendar.resolved.civil,calendar.resolved.civil])
  const legacy=structuredClone(full)
  delete legacy.result.actual_input.calendar_snapshot
  delete legacy.result.data.portable_chart.actual_input.calendar_snapshot
  const oldId=await saveResult(owner,'liuyao',legacy)
  const recovered=await read(oldId,{pointers})
  assert.deepEqual(recovered.results,pair.results)
  assert.equal(recovered.source_record,id)
  assert.deepEqual(await loadResult(owner,'liuyao',oldId),legacy)
  const mismatch=await saveResult(owner,'liuyao',{...legacy,chart_id:b.chart_id})
  assert.equal((await read(mismatch,{pointer:paths[0]})).found,false)
  const missing=await saveResult(owner,'liuyao',{...legacy,record_id:'lr_'+'0'.repeat(32)})
  assert.equal((await read(missing,{pointer:paths[0]})).found,false)
  const other=await saveResult({...owner,ownerSessionId:'dsh/other'},'liuyao',legacy)
  await assert.rejects(executeTool(plugin,specsFor(plugin).find(s=>s.name==='liuyao__result_read'),
    {record_id:id,pointer:paths[0]},{...context,profile:'dsh/other'}),/RESULT_NOT_FOUND/)
  const foreign=await executeTool(plugin,specsFor(plugin).find(s=>s.name==='liuyao__result_read'),
    {record_id:other,pointer:paths[0]},{...context,profile:'dsh/other'})
  assert.equal(foreign.found,false)
  const conflict=await run(calculate,{...args,datetime:'2026-12-22T12:01:00+08:00'},'call1')
  assert.equal(conflict.code,'CALL_CONFLICT')
  const request={chart_id:a.chart_id,analyses:['hexagram'],parameters:{}}
  const view=await run(analyze,request,'analyze1')
  assert.ok(view.ok)
  assert.equal((await run(analyze,request,'analyze1')).record_id,view.record_id)
  const raw=await localCall(analyze,request,{...context,callId:'analyze1'})
  assert.equal(raw.conversation_id,'session1')
  const projected=JSON.parse(renderProfessionalObservation('liuyao',raw,undefined,
    {mode:'focused',readAvailable:true}))
  assert.equal(projected.observation.status,'annotated')
  assert.ok(projected.provider_result)
  const page=await run('liuyao__result_read',{record_id:view.result_meta.source_record,pointer:'/chart_id'})
  assert.equal(page.value,a.chart_id)
  await assert.rejects(run(analyze,{...request,chart_id:'pending'},'bad'),/CHART_NOT_FOUND/)
})

test('timing flags and official dates preserve the original evidence paths',async t=>{
  const keys=['HECRS_HORARY_TIMING_CANDIDATES','HECRS_LIUYAO_TIMING','HECRS_LIUYAO_TIMING_ENABLED',
    'LOCAL_HORARY_TIMING_CANDIDATES','LOCAL_LIUYAO_TIMING','LOCAL_LIUYAO_TIMING_ENABLED']
  const saved=[...keys,'LIUYAO_DATA_DIR'].map(k=>[k,process.env[k]])
  const dir=await mkdtemp(join(tmpdir(),'liuyao-flags-'))
  t.after(async()=>{
    for(const [key,value] of saved){
      if(value===undefined)delete process.env[key]
      else process.env[key]=value
    }
    await rm(dir,{recursive:true,force:true})
  })
  process.env.LIUYAO_DATA_DIR=dir
  const source='我能否被录用？'
  const input={mode:'manual',line_values:[7,7,6,8,6,6],datetime:'2026-12-22T12:00:00+08:00',
    timezone:'Asia/Shanghai',context:{matter:source,matter_scope:'specific_matter'}}
  for(const [i,key] of [...keys,null].entries()){
    for(const k of keys)delete process.env[k]
    if(key)process.env[key]='0'
    const context={profile:'dsh/flags',turn:['session',i],source,callId:'cast'}
    if(!key)input.context.timing={schedule_type:'official_release'}
    const cast=await localCall('liuyao_calculate_v2',input,context)
    assert.ok(cast.ok)
    if(key?.endsWith('TIMING_CANDIDATES'))assert.equal(Object.hasOwn(cast,'timing_candidates'),false)
    else assert.deepEqual(cast.timing_candidates.candidates,[])
    if(key)continue
    const result=await localCall('liuyao_analyze_v2',{chart_id:cast.chart_id,
      analyses:['hexagram','timing_candidates'],parameters:{}},{...context,callId:'analyze'})
    const data=result.result.data.analyses
    assert.equal(data.timing_candidates.headline,'以官方公布为准')
    assert.deepEqual(data.timing_candidates.candidates,[])
    assert.ok(data.frontend.basis.citationIdsByEvidenceId['timing.basis.calendar']?.length)
    assert.match(data.hexagram.mutual_observation.说明,/不套用梅花体用/)
  }
})
