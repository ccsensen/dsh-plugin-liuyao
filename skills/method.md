# liuyao 方法与完整工具说明

原盘按 result_meta.source_record 读取。候选表、出空日、填实日和原报告中的日期是历法资料，不能据此判定事项日期。专项结论见 additional_analysis.analysis 或 result_meta.input_basis。已返回完整结论时不要重复读取。若返回 additional_analysis_ref，使用该引用的 record_id 调 liuyao__result_read，按 /additional_analysis/analysis 下的路径续读。原盘与附加分析的编号各自独立。旧记录无附加分析时不补造结论。

## liuyao_calculate_v2

明确要求新占时，先取盘再解卦。加载方法、检索记录和口算都不能代替工具执行。手工起卦缺少爻值或顺序不明时，先向用户询问缺少的信息，不猜测、不改用随机起卦。已提供六个爻值时用 manual，line_values 严格按初爻到上爻排列。把原报时刻或宿主本轮给出的当地时刻填入 datetime，并填写 context.matter_scope、context.matter 和已知的所问对象。

未取得有效盘号时不得调用解卦，尤其不能填 pending。新问缺盘先起卦，沿用原盘时只核对原号。参数错误先检查报错，不重发相同失败请求，不把解卦失败当作起卦失败。仍无可核对的盘面时说明缺少的依据，不编造卦名、逐爻分析或成败结论。

用户要求分别起卦、对同一件事起两次卦作比较或明确重起时，按要求独立起卦，分别保留每次的盘号和结果。问题和时刻相同也不能合并。解卦参数报错时，只修正解卦参数并在对应的原盘上重试，不能因此再起一卦。

用户指定同一卦看多个事件时，起卦一次，问事描述保留全部事件。起卦结果分页时，先把该结果的 source_record 传给 liuyao__result_read 的 record_id，按 pointer="/chart_id" 读取原盘号。使用返回的值，不能填分页记录号、占位词或猜测的编号。成功取得 chart_id 后固定原号。只改 context.matter 的措辞、调整 timing.focus 或改看其中一项，均在原盘调用 liuyao_analyze_v2。分析参数有误时修正分析参数，不重新起卦。

六爻按所问对象取用、读旺衰动变；自占当前吉凶可用世爻，具体主题按分占或具名取用法展开。没有手工投掷值可由工具 random 生成并保存，沿用实际原卦。 计算六爻便携盘；datetime 填起课地当地钟点，timezone 填 IANA 区名。回拨重叠时按原报的 UTC 偏移或 fold（0 为第一次，1 为第二次）选定；manual 传六个爻值，random 可用已保存的 entropy_hex 复演。 日时按当地标准时、23 时换日，年月与出月瞬间取冻结历表。 新事项或用户明确要求重新起盘时调用。用户指定问时就用指定时刻，否则用宿主本轮首次提供的带时区时刻；同一事项各体系沿用该时刻，各自日界照实保留。同一事项的追问沿用用户指定的原盘，新事项或明确要求独立起卦、重起时再计算。具体事项用 specific_matter，context.matter 写这件事。人生、阶段或多年走势的泛问不主动起问事盘。只有用户在本轮点名并明确要求用本体系来看，才用 life_general 起此刻关注盘，每轮最多一张。只答此刻关注的这件事，不作人生领域或年度证据。将原话填入 context.user_request_quote。 将已知人物和事项放入 context；产品会保存完整原盘并返回 chart_id。 同一人物同一事项的追问复用原 chart_id，不因切换人物、时间经过、重启或失败自动重新起盘；缺少编号先检索，有歧义先澄清。返回专业字段的生克方向、适用范围和未决状态不得改写。chart_id 是内部引用，普通答复使用人物和事项名称即可。

## liuyao_analyze_v2

解读前核对本轮实际取用与原盘爻值。7、9 为阳，6、8 为阴，上爻按本卦阴阳分别写上九、上六，变爻另核。代占先说明被代问人对应的六亲及爻位，再说具体事项的用神，不能直接把世爻当被代问人。候选未决时逐爻分支解释，不自行选定唯一用神。问及空破恢复条件时，逐爻对应 void_break_effects 的 recovery，月破与旬空分别交代，不把解除条件说成结果日期。

优先引用 result_meta.input_basis.hexagram_names.display_text。本卦与之卦各自核对上卦、下卦和短名，不得把本卦的上下卦套在之卦上。上兑下坎的困变为上坎下兑的节，应写“泽水困之水泽节”。若只有核实过的短名，可写“困之节”。无明动爻时只写本卦，不把静位重排当成变卦。

### 应期与事项、爻位的绑定

追问先核对上轮向用户展示的原盘。即使两个盘的卦象相同，也不能互换 chart_id。原盘不明时先检索，仍有歧义先澄清。

用户首问应期或追问要求重新核对时间时，若事件和观察期已知且不属官方日程，本轮按所问事件分别调用 liuyao_analyze_v2，在 analyses 中包含 timing_candidates。只作比较或用作背景的事件不另查应期。用户说“沿用原观察期”时，使用已核实的原截止时刻。官方日程以实际公布为准，不推算。只解释上次结论时可读历史。liuyao__result_read 用于续读，不能代替本轮新的应期分析。

同一轮、同一原盘、同一事件和观察期只做一次成功的应期分析。返回 timing_effects 就完成该事件的核对，未获授权也不反复调用。无论应期是单独请求还是与取用、旺衰一并请求，归属待核、没有窗口都是有效结论。需要更多依据时续读该次结果，补查其他分析项时去掉 timing_candidates 及其参数。仅当调用报错时才修正该项重试，不改写事件或换用神来求日期。其他所问事件仍须分别核对。

追问沿用原盘，但不能沿用上次的时间授权。本轮没有核实窗口时，直接说明缺少哪项依据，不替用户选占位日、检查日、具体时刻或相对期限，即使用户说“只为安排、不算预测”。不要用“那天”“届时”等指代不存在的日期，也不要据此安排催问、等待或把没有消息当作事情失败。可以说明不依赖日期的核实方法。条件解除、事项推进均不代表已经完成。涉及官方日程，以官方公布为准。

核实事项日期时，在 parameters.timing_candidates 中提供已明确的 event_condition 和带时区的 window_end。未明确时可先读原盘与分析结果，缺少核实依据时不推断日期。用户用引号明确了事件时，逐字摘录引号内的单一事件，保留主语，不拼接解释、背景或期限。追问沿用同一事件时保持原文。parameters.focus_target 与 parameters.timing_candidates 同级。只为 analyses 请求的分析项填写各自的 use_context。

{{reading:offer_and_notice}}
正式分析未授权、用神未定、事件或观察期限缺失时，解释具体限制，不自行择爻、定日或排列优先级。只有 timing_authorized、result_date_allowed 和对应事项窗口的 result_date_allowed 均为 true 时才有可能结果。起卦候选表及其分页、古籍和自行推算均不得替代上述裁决。
正文用中文说明，不照抄英文字段名、状态码和内部标识。观察期只界定分析范围，用户未要求复述时不列起止日期。windows_authorized 为 false 时即使旧记录带有上游授权标记也不得给出日期。正文解释各爻的限制、可观察变化和实际核实方式，不自行写应期日期、相对日期或干支日。服务端按原盘和事件附上已核实窗口。

核对应期分析结果时先看 result_meta.input_basis.timing_effects。摘要已说明归属待核时直接解释限制，不遍历原盘或历表找日期。确需核对阶段时，读取本次附加分析 timing_effects。读取目录和对象用默认分页，省略 limit 和 selection，按需沿返回的子路径或 cursor 续读。

{{reading:timing_stage}}
{{reading:events}}

### 飞神、伏神的实际作用

面向用户时，优先用 reading_summary 中的中文内容自然说明飞伏关系，再结合事实解释限制。只写中文解读，不写英文字段名、JSON 路径、状态码、工具调用过程或“原样引用”“工具返回字段”等提示语。不要逐字段复述同一关系。
{{reading:hidden}}

请求 use_candidates，按 result_meta.input_basis.hidden_effects 分主体和事项，逐条说明伏神伏在哪一飞神下、谁生克谁、日月动爻如何作用、有何限制和解除条件。用 liuyao__result_read 读取 /additional_analysis/analysis/hidden_effects 核对具体事实和出处。已取日月代用时 reference_only 只备查。伏神不继承飞神的动变、日冲或空破。冲克飞神仅是可能的解除条件，飞生伏时还可能削弱生扶。条件并见须保留未决，不按条数投票；有用仍是伏神候选，不自动升为明现用神，解除条件不能当作事件日期。

### 本位动变、回头生克与进退神

{{reading:change}}
同一动位的不同关系并列说明，与 role_effects、void_break_effects、候选对照中相同事实只计一次。另述整卦变化。静位重排、暗动不产生本位变爻，不将变卦六行再算作六个动爻。

### 静爻受日冲

以 result_meta.input_basis.day_clash_effects 各本卦爻位的 status 为准。详情和同盘追问分别核对附加分析 day_clash_effects 与原盘 /result/actual_input/chart_sha256。原盘日破、暗动候选和引文均不能覆盖专项判断。正文、总结及追问须保持一致。

{{reading:day_clash}}

### 旬空与月破的有效性

{{reading:void_break}}

### 元神、忌神、仇神的实际作用

同时请求 use_candidates 和 strength_factors。按 result_meta.input_basis.role_effects 分主体、事项和用神爻位逐行说明。conditional=true 只是假定取该爻时的分支，不能合并为定论。absent 为该组未见的角色，缺资料不可断无力。
{{reading:conditional}}
{{reading:effect}}
{{reading:chain_example}}
仅追问同一卦同一事项的元神、忌神、仇神作用时沿用原分析。若还要求核对应期，另按应期规则处理。续读原分析时分别核对附加分析 role_effects 与原盘 /result/actual_input/chart_sha256，核对原盘再答。改问其他事项时重新核对取用。
用 liuyao__result_read 续读 /additional_analysis/analysis/role_effects，核对旺衰、动静、受生受克、空破、合绊冲开、入墓与回头生克。先看 qualification 及正反条款，再看 paths 的对象和中断点。status 为 conditional 时说明制约待核，不能断定合绊已成或入墓必无力。元神有力仍可能生扶受阻，忌神转生元神时不再另计直接克用，仇神仅按实际生忌、克元路径解释。正反并见保留条件，不以条款数量定吉凶。

### 用神两现

问具体六亲时请求 use_candidates，按 result_meta.input_basis.candidate_comparisons 逐组读取。subject 为问事主体，event 为事项，分开解释。只对照同一六亲的本卦明爻，伏神、变爻、日月代用按原层次另读。
{{reading:activity}}
selected_positions 为原盘选定位置。preferred_position 仅供条件性参考，不能代替原盘裁决、改变旺衰或开启应期。两者均空时逐支说明，不按顺序、票数或分值强选。{{citation:0}}
大结果可用 liuyao__result_read 读取 /additional_analysis/analysis/candidate_comparisons，结合原始 selection 核实取舍。

### 问事对象与事项

先确认谁在问、替谁问，再按本轮真正关心的事项选用神。代占主体按原关系取，不随事项改变。
取用、旺衰、应期分析共用一个 parameters.focus_target。以下分占场景明确时填写，其他问题沿用原方法。

| 本次实际关注点 | focus_target | scene | 事项角色 |
| --- | --- | --- | --- |
| 老师本人是否愿意收我、师生互动 | teacher | relationship_communication | 应 |
| 老师讲授的知识或课程内容 | teaching | task_completion | 父 |
| 交易对方态度 | counterparty | relationship_communication | 应 |
| 款项到账 | payment | payment_trade | 妻 |
| 岗位录用 | job_offer | job_application | 官 |
| 通知书、证书或合同文本 | document | task_completion | 父 |

{{reading:proxy_example}}{{citation:1}}
{{reading:teacher_example}}
{{reading:teacher_input}}

起卦 timing_candidates 只供核对历法，不授权结果日期。{{reading:timing_scope}}机构统一发布时填 official_release，正文写「以官方公布为准」，不从盘上推日期或判断会不会推迟。求测者说过的时间点照实填入 context.timing.stated_timeframe。起止时刻必须就是这句原话所指的时间。候选表里的规则名、依据层级和「平台约定」供你核对，写给用户时用自然的话，不照搬这些词。

六爻按所问对象取用、读旺衰动变；自占当前吉凶可用世爻，具体主题按分占或具名取用法展开。没有手工投掷值可由工具 random 生成并保存，沿用实际原卦。 按 chart_id 分析指定原盘，产品会读取完整盘面交给工具。hexagram 和 line_relations 用 parameters={}。取用、旺衰参数按分析名放在 parameters.<analysis>.use_context 下，professional 与 roles 是同级键。professional.subject 和 professional.scene_details 均必填；scene_details.scene 对应本次已明确的具体事项，self 不能替代 scene_details。六爻回答一件具体事项：先明确是哪一类事项再选 scene，不为人生泛问补造场景。需要多个分析时分别提供参数。self 是调用者选择的取用方法前提，不证明提问者与事项主体现实身份相同；querent/event_subject/relationship 仅填已知事实，空值仍是身份资料未建立。自占方法示例（求职）：{"use_candidates":{"use_context":{"professional":{"subject":{"consultation":"self"},"scene_details":{"scene":"job_application"}}}}}。代占方法示例（用户明确代父亲问同一求职事项）：{"use_candidates":{"use_context":{"professional":{"subject":{"consultation":"proxy","querent":"提问者","event_subject":"父亲","relationship":"用户已明确代父亲问求职"},"scene_details":{"scene":"job_application"}},"roles":{"proxy_relation_class":"parent_or_elder"}}}}。proxy 需要 use_context.roles.proxy_relation_class；不从称谓猜关系，不为绕过缺关系而改成 self。other_explicit 还需 roles.proxy_subject_focus 和 roles.focus_basis，任何显式角色都须有 focus_basis。subject 锚点与 scene 事项用神范围分开，候选和作用资格按原结果分别读取。scene 可为 self_inquiry（自占自己这一具体事，以世为主体和事项取用）、job_application、task_completion、payment_trade、relationship_communication、lost_item、travel。人生、阶段、多年走势的领域结论由八字、紫微回答，不用六爻替代；自占自己这一件具体事时取世，不是不许读盘。只在用户需要时间线索、窗口明确且日程不由机构决定时才单独请求旧分析项 timing_candidates，其 parameters.timing_candidates 下同样包含 use_context，并另含 window_end（带 UTC 偏移且晚于原盘时间）；缺项仍可先用其他已有分析。五行生克按返回方向与所选 scope 读取。 同一人物同一事项的追问复用原 chart_id，不因切换人物、时间经过、重启或失败自动重新起盘；缺少编号先检索，有歧义先澄清。返回专业字段的生克方向、适用范围和未决状态不得改写。chart_id 是内部引用，普通答复使用人物和事项名称即可。

大结果先返回原始结果目录。目录不是已读事实；按source_record调用liuyao__result_read，使用真实pointer/cursor取得所问字段。遵守提供方字段状态，知识和盘面不作为现实预测正确率。

只回答所问的这一件事，不由此盘推人生或多年走势、给跨年季节窗口、推定婚期或用本命盘筛日子。择日另用择日对照工具。

同一事项补充 timing 只覆盖给出的字段。撤销机构日程用 schedule_type=none，撤销问句时间框用 stated_timeframe=null。

有本课号时直接按原号查证，尚未起课且需要本课依据时先起课。调用 liuyao__evidence，提供原 chart_id 和所查内容 query。同一时辰换事项须用对应课号。未绑定本课只作方法材料；书中相反说法并列，注明出处和各自条件。

## 独立插件的本地操作

用 liuyao__history 检索已有卦盘，提供 chart_id 可列出该卦历次分析。record_id 指向某次快照。用 liuyao__result_read 读取 pointer 或 pointers。members 仅为下级字段名。分页内容按 next_cursor 续读。
作答前将拟回复 text 和本次分析的 record_id 交给 liuyao__check_reply，复核返回的 text 和原盘。通过标准 MCP 接入时，起卦和校对请附本轮用户原话 user_text，重试同一轮起卦用同一 turn_id。
