import {hiddenView, positionName, relativeName} from './effect-labels.mjs'
// Only the event-bound analysis may supply dates. Provider candidates and the
// separate cast table are evidence, never independent grants of authorization.
const stages = new Set(['条件解除', '事项推进', '可能结果'])
const instant = s => typeof s === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(s) ? Date.parse(s) : NaN

function visibleEffects(effect, chartHash) {
  const groups = Array.isArray(effect.groups) ? effect.groups : []
  const selected = groups.filter(g => g.scope === 'event' && g.selected === true)
  const bound = effect.timing_authorized === true && effect.event && effect.matter &&
    effect.chart_sha256 && (!chartHash || chartHash === effect.chart_sha256) &&
    selected.length === 1 && selected[0].line_id && Number.isInteger(selected[0].position) &&
    selected[0].position >= 1 && selected[0].position <= 6
  const from = instant(effect.observation?.startAt)
  const until = instant(effect.observation?.endExclusive)
  function windowView(group, w) {
    const start = instant(w.start), end = instant(w.end_exclusive)
    const result = w.stage === '可能结果'
    const allowed = bound && group === selected[0] && stages.has(w.stage) &&
      from <= start && start < end && end <= until &&
      (result ? effect.result_date_allowed === true && w.result_date_allowed === true &&
        Array.isArray(w.recheck) && !w.recheck.length : w.result_date_allowed === false)
    // Preserve the original array positions for pointer reads, even when a
    // window is withheld. Never carry a legacy date alias or nested window.
    const facts = {position:group.position, position_name:positionName(group.position)}
    for (const key of ['rule','trigger','stage','release_candidate','recheck']) {
      if (Object.hasOwn(w,key)) facts[key] = w[key]
    }
    return {...facts,
      result_date_allowed:Boolean(allowed && result),
      ...(allowed ? {start:w.start, end_exclusive:w.end_exclusive} : {})}
  }
  const visible = groups.map(g => {
    const windows = Array.isArray(g.windows) ? g.windows : []
    const authorized = Boolean(bound && from < until && g === selected[0])
    const position_name = positionName(g.position) || '爻位待核'
    const relative_name = relativeName(g.role)
    const scope = g.scope === 'subject' ? '主体状态，不代表事项结果' : '事项归属或授权待核'
    const description = position_name + (relative_name ?? '') + '共' + windows.length + '个候选窗口，' +
      (authorized ? '已绑定事项，按各窗口授权核对' : scope + '，不得推断应期')
    // Keep pointer offsets and non-date checks, but omit triggers and provider references.
    return {...g, position_name, relative_name, description,
      event_binding_status:authorized ? 'bound' : 'unresolved',
      count:windows.length, window_count:windows.length,
      stages:[...new Set(windows.map(w => w.stage).filter(stage => stages.has(stage)))],
      windows:windows.map(w => authorized ? windowView(g,w) : {
        position:g.position ?? null, position_name, stage:w.stage ?? null, recheck:w.recheck ?? [], result_date_allowed:false
      })}
  })
  return {...effect, groups:visible,
    timing_authorized:Boolean(bound && from < until),
    result_date_allowed:visible.some(g => g.windows.some(w => w.result_date_allowed))}
}

function tableView(table) {
  if (table?.official_schedule !== undefined && !table.candidates?.length)
    return {headline:table.headline ?? '以官方公布为准', official_schedule:table.official_schedule,
      needs_official_schedule:table.needs_official_schedule ?? !table.official_schedule, candidates:[]}
  // A user's stated timeframe is a question constraint, not a prediction.
  const rows = Array.isArray(table?.candidates) ? table.candidates : []
  const candidates = rows.filter(row => row.rule_id === 'stated_timeframe').map(row => ({
    rule_id:row.rule_id, role:'求测人陈述', result_date_allowed:false,
    ...Object.fromEntries(['start','end','condition'].filter(k => typeof row[k] === 'string').map(k => [k,row[k]]))
  }))
  return {candidates, candidate_count:table?.candidate_count ?? rows.length - candidates.length,
    headline:'起卦候选未经事项核实，日期请以本次六爻分析的授权窗口为准。'}
}

// 出空 and 填实 are calendar candidates for individual lines. Even a bound
// event cannot authorize dates here. Only visibleEffects can expose a window.
function lineFactsView(facts) {
  const view = {...facts}
  for (const key of ['爻','变爻']) {
    if (!Array.isArray(facts[key])) continue
    view[key] = facts[key].map(line => {
      if (!line?.出空 && !line?.填实) return line
      const visible = {...line}
      if (line.出空 && typeof line.出空 === 'object') {
        const {下一旬边界日期, ...release} = line.出空
        visible.出空 = release
      }
      if (line.填实 && typeof line.填实 === 'object') {
        const {候选日期, 候选日支, ...fill} = line.填实
        visible.填实 = fill
      }
      return visible
    })
  }
  return view
}

// Used before rendering and before resolving any single/batch pointer, including
// old snapshots. Do not change the stored provider response or the user input.
export function timingView(raw) {
  if (!raw || typeof raw !== 'object') return raw
  if (Array.isArray(raw.candidates)) return tableView(raw)
  const data = raw.result?.data
  const chart = data?.portable_chart?.chart
  const analyses = data?.analyses
  const relations = analyses?.line_relations
  const filterAnalysis = relations?.basic || analyses?.timing_candidates || analyses?.frontend?.timing
  if (!raw.hidden_effects?.length && !raw.timing_effects && !raw.timing_candidates &&
      !chart?.基础关系事实 && !filterAnalysis) return raw
  const view = {...raw}
  if (Array.isArray(raw.hidden_effects)) view.hidden_effects = raw.hidden_effects.map(hiddenView)
  if (raw.timing_effects) {
    if (raw.context?.timing?.schedule_type === 'official_release') delete view.timing_effects
    else view.timing_effects = visibleEffects(raw.timing_effects, raw.result?.actual_input?.chart_sha256)
  }
  if (raw.timing_candidates) view.timing_candidates = tableView(raw.timing_candidates)
  if (chart?.基础关系事实 || filterAnalysis) view.result = {...raw.result, data:{...data}}
  if (chart?.基础关系事实) {
    view.result.data.portable_chart = {...data.portable_chart,
      chart:{...chart, 基础关系事实:lineFactsView(chart.基础关系事实)}}
  }
  if (filterAnalysis) {
    const safe = {...analyses}
    if (relations?.basic) safe.line_relations = {...relations, basic:lineFactsView(relations.basic)}
    if (analyses.timing_candidates) safe.timing_candidates = tableView(analyses.timing_candidates.timing ?? analyses.timing_candidates)
    if (analyses.frontend?.timing) {
      const {timing, ...frontend} = analyses.frontend
      safe.frontend = frontend
    }
    view.result.data.analyses = safe
  }
  return view
}

// Only the new interpretation layer is filtered. A provider calendar, line
// facts and frontend timing remain at their original pointers, including dates.
export function liuyaoReadSource(raw) {
  if(!raw?.timing_effects && !raw?.hidden_effects?.length)return raw
  const {timing_effects,hidden_effects,...original}=raw
  const view=timingView(raw)
  return {...original,...(view.timing_effects?{timing_effects:view.timing_effects}:{}),
    ...(view.hidden_effects?{hidden_effects:view.hidden_effects}:{})}
}

export function liuyaoPagePolicy(raw,{pointer}={}) {
  if(Array.isArray(raw?.candidates))return {auditNote:{scope:'liuyao_cast_calendar',result_date_allowed:false}}
  if(raw?.result && !pointer?.startsWith('/timing_effects'))
    return {auditNote:{scope:'liuyao_original',result_date_allowed:false}}
  return {}
}

export function liuyaoSupplement(additional,source) {
  if(!additional?.analysis)return additional
  const {timing_effects,hidden_effects,...rest}=additional.analysis
  const facts=liuyaoReadSource({timing_effects,hidden_effects,context:source.context,result:source.result})
  return {...additional,analysis:{...rest,
    ...(facts.timing_effects?{timing_effects:facts.timing_effects}:{}),
    ...(facts.hidden_effects?{hidden_effects:facts.hidden_effects}:{})}}
}
