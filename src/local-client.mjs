import {execFile} from 'node:child_process'
import {createHash} from 'node:crypto'
import {existsSync} from 'node:fs'
import {fileURLToPath} from 'node:url'

const runtime = fileURLToPath(new URL('../runtime/', import.meta.url))
const bridge = fileURLToPath(new URL('../runtime/bridge.py', import.meta.url))
const venv = fileURLToPath(new URL(process.platform === 'win32'
  ? '../.venv/Scripts/python.exe' : '../.venv/bin/python', import.meta.url))

export async function localCall(operation, args, context) {
  const python = process.env.LIUYAO_PYTHON || (existsSync(venv) ? venv : 'python3')
  const message = 'msg_' + createHash('sha256').update(JSON.stringify(context.turn)).digest('hex').slice(0, 32)
  const payload = JSON.stringify({name:operation, args, turn:message, profile: context.profile, source: context.source,
    session_id:context.profile.startsWith('dsh/') ? context.turn?.[0] : null, call_id:context.callId})
  if (Buffer.byteLength(payload) > 256 * 1024) throw new Error('本轮请求过长，请缩短输入。')
  const env = {}
  for (const key of ['MCP_DATA_ROOT','PATH','HOME','USERPROFILE','SYSTEMROOT','WINDIR','TMP','TEMP','TMPDIR','LANG','LC_ALL',
    'LIUYAO_DATA_DIR']) {
    if (process.env[key]) env[key] = process.env[key]
  }
  for (const key of ['HECRS_HORARY_TIMING_CANDIDATES','HECRS_LIUYAO_TIMING','HECRS_LIUYAO_TIMING_ENABLED',
    'LOCAL_HORARY_TIMING_CANDIDATES','LOCAL_LIUYAO_TIMING','LOCAL_LIUYAO_TIMING_ENABLED']) {
    if (process.env[key] !== undefined) env[key] = process.env[key]
  }
  return new Promise((resolve, reject) => {
    const child = execFile(python, ['-I','-B','-X','utf8',bridge], {
      env, cwd: runtime, timeout: 90000, maxBuffer: 16 * 1024 * 1024,
      signal: context.signal, windowsHide: true, encoding: 'utf8',
    }, (error, output) => {
      if (error) return reject(new Error('无法完成本地计算，请检查 MCP_DATA_ROOT、LIUYAO_PYTHON 和运行环境。'))
      try {
        resolve(JSON.parse(output))
      } catch {
        reject(new Error('本地计算未返回有效 JSON。'))
      }
    })
    child.stdin.on('error', () => reject(new Error('无法写入本地计算进程。')))
    child.stdin.end(payload)
  })
}
