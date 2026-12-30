import {withoutCalendar} from './calendar-record.mjs'
import {guardChartId} from './cast-check.mjs'
import {dshSchema,publishSnapshot,readSnapshot} from './pages/adapter.mjs'
import {callWithHistory} from './host-history.mjs'
import {localCall} from './local-client.mjs'
import {conversation} from './events.mjs'
import {pageSpec, readPage} from './result-read.mjs'
import {readingLabels} from './reading-labels.mjs'
import {timingView} from './timing-filter.mjs'

const chart_id = {type:'string', pattern:'^ly_[0-9a-f]{32}$'}
const record_id = pageSpec.inputSchema.properties.record_id
const schema = (properties, required = []) => ({type:'object',additionalProperties:false,properties,required})
const history = {
  name:'liuyao__history', description:'查询本地原盘。传入 chart_id 时列出该卦起卦和分析快照，按最近保存时间倒序。',
  inputSchema:schema({chart_id,limit:{type:'integer',minimum:1,maximum:50}}),
}
const evidence = {
  name:'liuyao__evidence', description:'按原盘编号和问题检索本地六爻方法资料。资料本身不授权应期。',
  inputSchema:schema({chart_id,query:{type:'string',minLength:1,maxLength:300},
    domain:{type:'string',enum:['chart','use_selection','relations','strength_chain','change','timing','governance']}},
    ['chart_id','query']),
}
const review = {
  name:'liuyao__check_reply', description:'按本次分析快照校对拟回复的卦名、爻位、作用关系和应期，返回修订文本。仅覆盖已识别的表达。',
  inputSchema:schema({record_id,text:{type:'string',minLength:1,maxLength:20000}},['record_id','text']),
}

export function specsFor(plugin) {
  return [...plugin.specs, pageSpec, history, evidence, review]
}

// Keep the first MCP response compact. A caller reading an owned record
// explicitly can still inspect the complete provider calendar on demand.
export function modelView(raw, {includeCalendar=false}={}) {
  const safe = timingView(raw)
  const result = includeCalendar ? {...safe.result} : withoutCalendar(safe.result)
  const data = {...result.data}
  if (data.analyses) {
    const {frontend, ...analyses} = data.analyses
    data.analyses = analyses
  }
  // Apply the same date and line filtering to direct and nested reads.
  const publicRow={...safe,result:{...result,data}}
  if (safe.additional_analysis?.analysis) {
    const analysis={...safe.additional_analysis.analysis}
    for (const field of ['timing_effects','hidden_effects']) {
      if (safe[field]) analysis[field]=safe[field]
      else delete analysis[field]
    }
    publicRow.additional_analysis={...safe.additional_analysis,analysis}
  }
  return publicRow
}

function initialView(safe,basis) {
  const {chart_id,record_id,context,kind,tool,result,timing_candidates} = safe
  const {portable_chart,analyses} = result.data
  const chart = portable_chart?.chart
  const paths = Object.keys(safe).filter(k => typeof safe[k]==='object' && safe[k]).map(k => '/'+k)
  if (analyses) paths.push(...Object.keys(analyses).map(k=>'/result/data/analyses/'+k))
  if (chart) paths.push(...Object.keys(chart).map(k=>'/result/data/portable_chart/chart/'+k))
  const out = {ok:true,tool,kind,chart_id,record_id,context,timing_candidates,
    result_meta:{source_record:record_id,input_basis:basis},available_pointers:paths}
  if (chart) out.chart = {本卦:chart.本卦,之卦:chart.之卦,动爻:chart.动爻,爻值:chart.爻值}
  if (analyses?.hexagram) out.hexagram = analyses.hexagram
  const {additional_analysis,...legacy}=safe
  if (Buffer.byteLength(JSON.stringify(legacy)) <= 16384) out.result = result
  if (additional_analysis) {
    if (Buffer.byteLength(JSON.stringify([out,additional_analysis]))<=16384) out.additional_analysis=additional_analysis
    else out.additional_analysis_ref={record_id,pointer:'/additional_analysis'}
  }
  return out
}

export async function executeTool(plugin, spec, args, context) {
  const native=context.profile.startsWith('dsh/')
  if(native && spec.name===pageSpec.name && args.record_id?.startsWith('rp_'))
    return readSnapshot(plugin,args,context)
  const raw = await callWithHistory(localCall,spec.name, guardChartId(args,spec), context)
  if (!raw.ok || !['liuyao_calculate_v2','liuyao_analyze_v2',pageSpec.name].includes(spec.name)) return raw
  if(native && spec.name!==pageSpec.name) return publishSnapshot(plugin,spec,args,context,raw)
  const safe = modelView(raw,{includeCalendar:spec.name===pageSpec.name})
  if (spec.name===pageSpec.name) return readingLabels(readPage(safe,args))
  return initialView(safe,plugin.inputBasis(args,spec,raw))
}

export function installTools(ctx, plugin) {
  ctx.effect(() => ctx.skills.register({name:'liuyao-method', source:'bundled',
    description:'六爻起卦、取用、作用关系和应期判断。', content:plugin.method}))
  for (const spec of specsFor(plugin)) {
    ctx.effect(() => ctx.tools.register({
      name:spec.name, description:spec.description, parameters:dshSchema(spec),
      timeoutMs:100000, isConcurrencySafe:() => false,
      output:{schema:{type:'object',additionalProperties:true},
        render:(_args,value) => [{type:'text',text:JSON.stringify(value)}]},
      async execute(args, exec) {
        const result = await executeTool(plugin, spec, args, conversation(exec))
        if (!result.ok) throw new Error(JSON.stringify(result))
        // Match the JSON sent over stdio and omit absent optional fields.
        return JSON.parse(JSON.stringify(result))
      },
    }))
  }
}
