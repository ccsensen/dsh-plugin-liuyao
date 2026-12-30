import {readingText} from './private-data.mjs'
const relatives = ['父母','兄弟','子孙','妻财','官鬼']
export const relativeName = code => relatives.find(name => name === code || name[0] === code) ?? null
export const positionName = pos => Number.isInteger(pos) ? [null,'初爻','二爻','三爻','四爻','五爻','上爻'][pos] ?? null : null
const branches = {子:'水',丑:'土',寅:'木',卯:'木',辰:'土',巳:'火',午:'火',未:'土',申:'金',酉:'金',戌:'土',亥:'水'}

function labeled(line) {
  if (!line) return null
  const relative_name = relativeName(line.relative)
  const valid = relative_name && line.element && branches[line.branch] === line.element
  return {...line, relative_name, display_name:valid ? relative_name + line.branch + line.element : null}
}

export function hiddenView(line) {
  const flying = labeled(line.flying), hidden = labeled(line.hidden)
  // Rebuild derived labels on every read, including incomplete legacy snapshots.
  const {relation_text, element_relation, reading_summary, ...facts} = line
  const view = {...facts, flying, hidden}
  const pos = positionName(line.position)
  if (!pos || !flying?.display_name || !hidden?.display_name) return view
  const reverse = ['伏生飞','伏克飞'].includes(line.relation)
  const [a,b] = reverse ? [hidden,flying] : [flying,hidden]
  const elements = '木火土金水'
  const distance = (elements.indexOf(b.element) - elements.indexOf(a.element) + 5) % 5
  const verb = ['比和','生','克'][distance]
  const expected = distance === 0 ? '飞伏比和' : reverse ? '伏'+verb+'飞' : '飞'+verb+'伏'
  if (!verb || (line.relation !== expected && !(distance === 0 && line.relation === '比和'))) return view
  const left = (reverse ? '伏神' : '飞神') + a.display_name
  const right = (reverse ? '飞神' : '伏神') + b.display_name
  view.element_relation = distance ? a.element + verb + b.element : a.element + b.element + '比和'
  view.relation_text = pos + (distance ? left + verb + right : left + '与' + right + '比和')
  const flags = Array.isArray(flying.flags)
    ? flying.flags.filter(flag => ['旬空','月破','日冲'].includes(flag)) : []
  const limits = flags.length ? ['飞神' + flags.join('、')] : []
  if (line.status === 'conditional') {
    limits.push(line.relation === '飞生伏' ? readingText('hints', 'hidden_support') : readingText('hints', 'hidden_support_2'))
  } else if (typeof line.note === 'string' && /^[一-龥，、。]+$/u.test(line.note)) {
    limits.push(line.note.replace(/。$/, ''))
  } else {
    limits.push(readingText('hints', 'hidden_pending'))
  }
  view.reading_summary = view.relation_text + '，属于' + line.relation + '。' + limits.join('，') + '。'
  return view
}
