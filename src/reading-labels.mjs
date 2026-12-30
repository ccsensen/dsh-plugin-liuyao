import {dataText} from './private-data.mjs'

const {reference: trigramReference} = JSON.parse(dataText('literature/trigram-reference.json'))
/** Display labels derived only from the already-read provider fields. */
const images={乾:'天',坎:'水',艮:'山',震:'雷',巽:'风',離:'火',离:'火',坤:'地',兌:'泽',兑:'泽'}
function label(value,scope) {
  if(!value||typeof value.卦!=='string'||!value.卦||value.卦.length>2||
    !Object.hasOwn(images,value.上卦)||!Object.hasOwn(images,value.下卦))return
  const full=value.上卦===value.下卦&&value.卦===value.上卦
    ?value.上卦+'为'+images[value.上卦]:images[value.上卦]+images[value.下卦]+value.卦
  return {scope,short_name:value.卦,display_name:full,upper_trigram:value.上卦,lower_trigram:value.下卦}
}

// Normalize only the suggested prose. Preserve the supplier's short names and trigram fields.
const simplified=Object.fromEntries([... '兌離節風澤訟師謙隨蠱臨觀賁剝復無頤過恆遯壯晉損漸歸豐渙濟']
  .map((c,i)=>[c,'兑离节风泽讼师谦随蛊临观贲剥复无颐过恒遁壮晋损渐归丰涣济'[i]]))
const displayText=name=>[...name].map(c=>simplified[c]??c).join('')
export function hexagramNames(data) {
  const chart=data?.portable_chart?.chart
  const analysis=data?.analyses?.hexagram
  const original=label(chart?.本卦??analysis?.primary,'本卦')
  if(!original)return
  const changed=label(chart?.之卦??analysis?.changed,'之卦')
  // Static casts may carry an identical reordered plate in 之卦.
  if(!changed||changed.short_name===original.short_name||chart?.动爻?.length===0)
    return {original,display_text:displayText(original.display_name)}
  return {original,changed,display_text:displayText(original.display_name+'之'+changed.display_name)}
}

export function readingLabels(page) {
  if(Array.isArray(page.results))return {...page,results:page.results.map(readingLabels)}
  if(Array.isArray(page.inlined)){
    const inlined=page.inlined.map(row=>{
      const labelled=readingLabels({...row,found:true,coverage:{exhaustive:true}})
      return labelled.reading_facts?{...row,reading_facts:labelled.reading_facts}:row
    })
    const value=Object.fromEntries(['卦','上卦','下卦'].flatMap(key=>{
      const row=inlined.find(row=>row.pointer===page.pointer+'/'+key)
      return row&&Object.hasOwn(row,'value')?[[key,row.value]]:[]
    }))
    const labelled=readingLabels({found:true,pointer:page.pointer,value,coverage:{exhaustive:true}})
    return {...page,inlined,...(labelled.reading_facts?{reading_facts:labelled.reading_facts}:{})}
  }
  if(page.found!==true||page.coverage?.exhaustive!==true||
    !/^\/result\/data\/portable_chart\/chart\/(本卦|之卦)$/.test(page.pointer??''))return page
  const facts=label(page.value,page.pointer.endsWith('/本卦')?'本卦':'之卦')
  if(!facts)return page
  return {...page,reading_facts:{...facts,
    derivation:'显示名仅由已读上卦/下卦的象名加原卦短名组成，不重排卦，不替换原value或source hash。',
    reference:trigramReference}}
}
