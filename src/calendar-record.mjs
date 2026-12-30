import {isDeepStrictEqual} from 'node:util'
import {localCall} from './local-client.mjs'

export function withoutCalendar(result) {
  const omit=({calendar_snapshot,...input})=>input
  const copy={...result}
  if(result.actual_input)copy.actual_input=omit(result.actual_input)
  const chart=result.data?.portable_chart
  if(chart?.actual_input)copy.data={...result.data,
    portable_chart:{...chart,actual_input:omit(chart.actual_input)}}
  return copy
}

const paths=['/result/actual_input/calendar_snapshot',
  '/result/data/portable_chart/actual_input/calendar_snapshot']

// Old DSH pages omitted both calendar fields. Only restore them from the
// exact original local receipt after readResult has verified page ownership.
// A repaired view gets its own immutable page; the old one is never modified.
export async function restoreCalendar(raw,args,context) {
  if(raw?.tool!=='liuyao_calculate_v2' || !/^lr_[a-f0-9]{32}$/.test(raw.record_id)
    || !raw.chart_id || !raw.result?.actual_input || !raw.result.data?.portable_chart?.actual_input
    || Object.hasOwn(raw.result.actual_input,'calendar_snapshot')
    || Object.hasOwn(raw.result.data.portable_chart.actual_input,'calendar_snapshot'))return raw
  const pointers=args.pointers??[args.pointer??'']
  if(!pointers.some(p=>typeof p==='string' && paths.some(path=>
    p===path || p.startsWith(path+'/') || path.startsWith(p+'/'))))return raw
  let saved
  try {
    saved=await localCall('liuyao__result_read',{record_id:raw.record_id},context)
  } catch(error) {
    if(context.signal?.aborted)throw error
    return raw
  }
  if(!saved?.ok || saved.record_id!==raw.record_id || saved.chart_id!==raw.chart_id
    || saved.tool!==raw.tool || saved.conversation_id!==raw.conversation_id
    || !saved.result?.actual_input?.calendar_snapshot
    || !saved.result.data?.portable_chart?.actual_input?.calendar_snapshot
    || !isDeepStrictEqual(withoutCalendar(saved.result),raw.result))return raw
  return {...raw,result:saved.result,raw_hash:saved.raw_hash}
}
