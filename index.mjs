import {dataText, expandMethod} from './src/private-data.mjs'
import {installCastCheck} from './src/cast-check.mjs'
import {readFileSync} from 'node:fs'
import {timingView} from './src/timing-filter.mjs'
import {hexagramNames} from './src/reading-labels.mjs'
import {installTools} from './src/tools.mjs'

export const name='professional-liuyao'
export const inject=['tools','skills']
const specs=JSON.parse(readFileSync(new URL('./tools.json',import.meta.url),'utf8'))
for (const spec of specs) {
  if (typeof spec.description === 'string') spec.description=expandMethod(spec.description)
}
const {guidance} = JSON.parse(dataText('annotations/implementation-notes.json'))
const method=expandMethod(readFileSync(new URL('./skills/method.md',import.meta.url),'utf8'))
  .replace(/\{\{citation:(\d+)\}\}/g, (_, index) => {
    if (!guidance[index]) throw new Error('Missing method reference')
    return guidance[index]
  })
const inputBasis = (_args, _spec, original, extra) => {
  const source={...extra?.analysis,...original}
  const raw = timingView(source)
  const names=hexagramNames(raw.result?.data)
  if (!names && !raw.candidate_comparisons?.length && !raw.role_effects?.length && !raw.void_break_effects?.length
      && !raw.day_clash_effects?.length && !raw.moving_effects?.length && !raw.hidden_effects?.length && !raw.timing_effects) return raw.focus_decision
  const basis = {...raw.focus_decision}
  if (names) basis.hexagram_names=names
  if (raw.candidate_comparisons?.length) basis.candidate_comparisons = raw.candidate_comparisons
  if (raw.timing_effects && raw.context?.timing?.schedule_type !== 'official_release') {
    const {chart_sha256 = null, matter = null, event = null, groups = [], note = null, observation = null, status = null, reasons = [],
      result_date_allowed} = raw.timing_effects
    basis.timing_effects = {chart_sha256, matter, event, note, observation, status, reasons,
      // Preserve the provider flag for old records. Only the filtered view grants access.
      timing_authorized: source.timing_effects.timing_authorized === true,
      windows_authorized: raw.timing_effects.timing_authorized,
      result_date_allowed: result_date_allowed === true,
      groups: groups.map(({scope = null, role = null, position = null, layer = null, selected = false, restrictions = [], count, stages,
        position_name, relative_name, window_count, description, event_binding_status}) =>
        ({scope, role, position, layer, selected, restrictions, count, stages,
          position_name, relative_name, window_count, description, event_binding_status}))}
  }
  if (raw.hidden_effects?.length) {
    basis.hidden_effects = raw.hidden_effects.map(line => ({
      scope: line.scope ?? null, role: line.role ?? null, position: line.position ?? null, relation: line.relation ?? null,
      reading_summary: line.reading_summary ?? null,
      relation_text: line.relation_text ?? null, element_relation: line.element_relation ?? null,
      hidden: line.hidden, flying: line.flying, status: line.status ?? null, note: line.note ?? null,
      support: (line.support ?? []).map(f => f.规则), constraints: (line.constraints ?? []).map(f => f.规则),
      checks: line.checks ?? null
    }))
  }
  if (raw.moving_effects?.length) {
    basis.moving_effects = raw.moving_effects.map(line => ({
      position: line.position, original: line.original, changed: line.changed,
      return_effect: line.return_effect, progression: line.progression, other: line.other,
      status: line.status, checks: line.checks
    }))
  }
  if (raw.day_clash_effects?.length) {
    basis.day_clash_rule = '逐爻以 day_clash_effects.status 为准，原盘标记只供核对。pending 只说明日冲和待核条件，正文、总结、追问都不能断为日破或暗动。'
    basis.day_clash_effects = raw.day_clash_effects.map(({position, branch = null, strength = null, status,
      note = null, pending = [], actions = []}) => ({position, branch, strength, status, note, pending, actions}))
  }
  if (raw.role_effects?.length) {
    basis.role_effects = raw.role_effects.map(({scope, role, position, conditional, dark_actions = [], absent = [], lines}) => ({
      scope, role, position, conditional, dark_actions, absent,
      lines: lines.map(line => [line.role + line.position + '爻', line.strength, line.activity, line.note]
        .filter(Boolean).join('·')),
      // Keep the per-path verdict even when the full analysis is paged out.
      line_paths: lines.map(({role, position, branch = null, element = null, qualification = null, status = null, paths}) => ({
        role, position, branch, element, qualification, status,
        paths: (paths ?? []).map(({target = null, relation = null, status = null}) => ({target, relation, status}))
      }))
    }))
  }
  if (raw.void_break_effects?.length) {
    basis.void_break_effects = raw.void_break_effects.map(line => ({
      layer: line.layer, position: line.position, flags: line.flags, note: line.note,
      recovery: line.recovery.map(r => [r.flag, ...r.checks, ...r.recheck])
    }))
  }
  return basis
}

export const plugin = {specs, method, inputBasis}
export function apply(ctx) {
  installCastCheck(ctx)
  installTools(ctx, plugin)
}
