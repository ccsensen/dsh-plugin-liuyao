export function conversation(exec) {
  const session = exec.agent?.session
  const events = session?.snapshotEvents?.() ?? session?.events ?? []
  const user = events.findLast(e => e.type === 'user/message' && e.data?.source?.kind === 'user')
  const content = user?.data.content
  const source = Array.isArray(content)
    ? content.filter(part => part.type === 'text').map(part => part.text).join(' ')
    : typeof content === 'string' ? content : ''
  const header = session?.header
  const sessionId = header?.origin === 'subagent' && header.parentSession
    ? header.parentSession : session?.id ?? exec.agent?.id
  if (!sessionId) throw new Error('无法识别会话，已停止访问本地卦盘。')
  return {
    profile: 'dsh/' + (process.env.LIUYAO_PROFILE || sessionId),
    turn: [sessionId, user?.seq ?? user?.data?.id ?? events.lastIndexOf(user)],
    source, callId:exec.callId ?? exec.id, agent: exec.agent, signal: exec.signal,
  }
}
