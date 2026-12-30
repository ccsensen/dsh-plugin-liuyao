import {randomUUID} from 'node:crypto'

function toArgs(value) {
  if (value && typeof value === 'object' && !Array.isArray(value)) return value
  if (typeof value !== 'string' || !value.trim()) return {}
  try { const parsed = JSON.parse(value); return parsed && typeof parsed === 'object' ? parsed : {} } catch { return {} }
}

function onTurnStopping(ctx,fn) {
  return ctx.on('agent/turn-stopping',payload=>fn(payload?.agent,Number(payload?.turn??0),payload?.signal))
}

async function steerContext(agent,text,plugin) {
  if(typeof agent.steer!=='function') return
  // Same user message shape as DSH createUserMessage, also when the host's
  // internal dsh-llm package is not installed in this plugin's node_modules.
  agent.steer({id:randomUUID(),role:'user',content:[{type:'text',text}],source:{kind:'plugin:'+plugin}})
}

const correction = 'hecrs-liuyao-cast-check'
const placeholder = value => typeof value === 'string' &&
  /^(?:pending(?:-chart)?|placeholder|unknown|null|none|undefined|x|待定|待生成|待起卦|未生成|占位符)$/iu.test(value.trim())

// Only reject literal stand-ins. Historical IDs must still be verified by the host.
export function guardChartId(args, spec) {
  if (spec.name === 'liuyao_analyze_v2' && placeholder(args.chart_id)) {
    throw new Error(JSON.stringify({ok:false,code:'CHART_NOT_FOUND',issues:[{
      message:'占位符不能解卦，停止重复提交。新问尚无盘先调用 liuyao_calculate_v2；已有盘只核对原 chart_id，分页读 /chart_id。'
    }]}))
  }
  return args
}

const numbers = /\d+(?:[\s、,，]+\d+){5,}/gu
const historyOrExample = /沿用|原卦|原盘|之前|上次|刚才|追问|复盘|举例|示例|六爻(?:的)?(?:教学|原理|术语|知识|概念|理论)|六爻.{0,6}(?:什么是|是什么意思|的含义)/u
const skip = /(?:不(?:要|用|必|需(?:要)?)?|无需|别)(?:再|重新)?(?:起卦|排盘|摇卦|用六爻)|梅花|塔罗|八字|奇门|六壬/u

// Give the model one opportunity to use the actual tools, never auto-cast on
// behalf of a user. Session events, not a process-wide flag, scope the retry.
export function installCastCheck(ctx) {
  onTurnStopping(ctx, async (agent, turn, signal) => {
    const session = agent?.session
    if (!session || session.header?.origin === 'subagent' || signal?.aborted) return
    const events = session.snapshotEvents?.() ?? session.events ?? []
    const start = events.findLastIndex(e => e.type === 'turn/start')
    if (start < 0 || events[start].data?.turn !== turn) return
    let question = '', invalidId = false
    for (const {type, data} of events.slice(start + 1)) {
      if (type === 'user/message') {
        if (data.source?.kind === 'plugin:' + correction) return
        if (data.source?.kind === 'user') question = typeof data.content === 'string' ? data.content : data.content?.find(b => b.type === 'text')?.text ?? ''
      }
      if (type !== 'tool/call') continue
      if (data.name === 'liuyao_analyze_v2' && placeholder(toArgs(data.arguments).chart_id)) invalidId = true
      else if (data.name?.startsWith('liuyao_') || data.name === 'xuanshu_read_result') return
    }
    const request = question.replace(/\s+/gu, '')
    if (!/(?:请|用|以|按)六爻|六爻.{0,30}(?:手工|随机|起卦|排盘)/u.test(request) ||
        historyOrExample.test(request) || skip.test(request)) return
    const values = question.match(numbers) ?? []
    const supplied = /自下而上|从下往上|从初爻到上爻/u.test(request) && values.length === 1 &&
      /^[6789](?:[\s、,，]+[6789]){5}$/u.test(values[0])
    if (!supplied && (!invalidId || values.length || /手工|爻值|自下而上|从下往上|不要随机|不用随机/u.test(request))) return
    const mode = supplied ? '手工起卦用 manual，按原话从初爻到上爻传六个 line_values，不得随机。'
      : '没有手工爻值且明确要求新占才可用 random，已有原盘不得重起。'
    await steerContext(agent, '前一份草稿未取得可核实的六爻原盘，不得据此解读。' + mode +
      '先调用 liuyao_calculate_v2，按用户指定或宿主本轮给定的时间传 datetime，填写 context.matter_scope 和实际事项 matter。' +
      '拿到真实 chart_id 后再调用 liuyao_analyze_v2。条件不足先澄清，仍失败就说明缺少依据。重新给出完整答复。', correction)
  })
}
