"""Small local rule and nearest-example classifier. Only literal replies can confirm.

A proposal to add devices needs a plain request: adding all (or the approved)
devices, in words from the lists below. Anything else gets help, advice or
cancel, and nothing is added without the literal reply 確認加入 / confirm add.
"""
import re
import unicodedata

_EXAMPLES = {
    "scan": (
        "掃描設備", "盤點家裡的裝置", "找尋新裝置", "有哪些裝置可以加入", "掃描家裡的機器",
        "scan home", "find devices", "scan devices", "what devices are available", "list discoveries",
    ),
    "connect": (
        "加入所有裝置", "自動加入已授權裝置", "連接所有設備", "全部連上", "全部加入",
        "add all devices", "add approved devices", "connect everything", "connect all devices",
        "把所有裝置都加進來", "全部配對", "所有設備都連上", "pair all devices", "set up every device", "add them all",
    ),
}
# Common Simplified forms, so that the patterns and examples below match them too.
_TRADITIONAL = str.maketrans(
    "别没删断设载关闭无须还复销绑严对连过错仅论缓开丢会该应扫备类个识区级搁维现状厂装点后说这样着迟头决暂弃罢险风担吗确动单问议么显帮进来请烦键权网们让题时机灯门锁视电线认话为几经给选项码统悬适处够较"
    "犹虑顾谱吓废终绕谁赶紧稳纠结记录灾试刚邻妈师书态败万两礼儿乱啰谈当边许马虚张却车热盖瘫痪挂溃骤学贱毕频册纪范拦买"
    "阵签驳领条摄独余卧划压轮东楼层厅厨间组谢办务发误审导从蓝俩将数里证测寻启并实体内络哟呗阳晓铃帘气顺侦纳",
    "別沒刪斷設載關閉無須還復銷綁嚴對連過錯僅論緩開丟會該應掃備類個識區級擱維現狀廠裝點後說這樣著遲頭決暫棄罷險風擔嗎確動單問議麼顯幫進來請煩鍵權網們讓題時機燈門鎖視電線認話為幾經給選項碼統懸適處夠較"
    "猶慮顧譜嚇廢終繞誰趕緊穩糾結記錄災試剛鄰媽師書態敗萬兩禮兒亂囉談當邊許馬虛張卻車熱蓋癱瘓掛潰驟學賤畢頻冊紀範攔買"
    "陣簽駁領條攝獨餘臥劃壓輪東樓層廳廚間組謝辦務發誤審導從藍倆將數裡證測尋啟並實體內絡喲唄陽曉鈴簾氣順偵納",
)
# English words are bounded by ASCII letters and digits only (re.ASCII), so
# that "don't连接" and "幫我connect" split where the script changes.
# A-not-A questions (能不能, 可不可以, 有沒有, but not 可能不能) and "no
# problem" or "no worries" do not negate the request. Other 沒 questions
# (加沒加, 連沒連上) ask about the past.
_HARMLESS = re.compile(r"(?<!可)([\u4e00-\u9fff]{1,2})不\1|(?<=有)(?<![所擁具還只]有)沒有|\bno (?:problem|worries)\b", re.ASCII)
# "Un-pair", "de-link" and "dis-connect" are read as unpair, delink and disconnect.
_PREFIX = re.compile(r"\b(un|de|dis|re|non)-(?=[a-z])", re.ASCII)
# Some negations are not refusals: having to (不得不), "not only", a
# suggestion ("why not add them all") or an unsure "not sure what".
_REPHRASE = tuple((re.compile(pattern, re.ASCII), replacement) for pattern, replacement in (
    (r"不得不", "必須"),
    (r"一[個台]不漏|一[個台]都不[漏少]|無一遺漏", "全部"),
    (r"(?:何|[幹干]嘛|[幹干]麼|怎麼|為什麼|為何)不(?=直接|[乾干]脆|一次|全部|幫|把)", "乾脆"),
    (r"\b(?:(?:i|we) )?(?:have |has )?no choice but to\b", "need to"),
    (r"\bwhy (?:not|do(?:n['’]?t| not) (?:you|we))\b", "let's"),
    (r"\b(?:shouldn['’]?t|should not) (i|we)\b", r"should \1"),
    (r"\bnot (?:sure|convinced)\b", "unsure"),
    (r"\b(?:don['’]?t|do not) know (what|which|where|if|whether)\b", r"unsure \1"),
    # "I don't know how to add all devices" (不知道怎麼全部加入) asks how.
    (r"不太?(?:會|懂|知道|曉得)(?:怎麼|怎樣|如何)(?=[^,;:!?.。、—–]*(?:全部|所有|通通|統統|全都))", "怎麼"),
    ((r"\b(?:i )?(?:don['’]?t|do not|can['’]?t|cannot) (?:know|figure out|remember) how\b"
      r"(?=[^,;:!?.。、—–]*(?:全部|所有|\ball\b|\bevery))"), "how"),
    ((r"\bwithout (?:asking(?: me)?|making me|me having to|having to|confirming|prompting)"
      r"(?: (?:me )?(?:to )?(?:select|choose|pick|confirm|approve|click|tap|check)(?: (?:each|every) (?:one|device|time)"
      r"| them(?: one by one| individually)?)?)?\b"), ""),
    # "Devices I haven't added" describes devices.
    (r"\b(?:have|has|are|is|were|was)(?:n['’]?t| not)(?: (?:been|yet))? (?:added|paired|connected|set up|linked|installed)\b",
     "unadded"),
    (r"(?:^|(?<=[,;:—–] ))not (?:one by one|one at a time|individually|manually|by hand)(?=$|[,;:!?.。、—–])", ""),
))
# A negation about the way: one by one, by hand, asking again, only one, or
# not knowing how. It does not refuse a request in another clause
# (不要一台一台加，全部加入), but refuses the one in its own clause
# (別自己把所有裝置加進來, "don't connect everything manually").
# The way words go with the negation (不用一個一個問, 不會手動設定), so that
# the rest of the clause cannot add 我自己慢慢選 or 都分開吧 unnoticed.
# 分開 is a way only before a verb; alone it means "separate".
_APART = r"分開(?=[加連配裝接設弄選勾處操問確來]|一[台個次]|逐|挨|手動|自己|親自|慢慢|個別|單獨)"
_MORE = (
    rf"(?:(?:再|一直|都|地)?(?:手動|自己|親自|一[台個]一?[台個]|一一|逐[台個一]?|挨[個家]?|分批|{_APART}|一次一[次台個]?|慢慢|"
    r"個別|單獨|跳出來?|詢問|問))*"
)
_AGAIN = r"(?:再|一直|每[台個次]都?)?"
_MANNER = re.compile(
    rf"不太?(?:是要|是|想|用|會|必|需要|需)?{_AGAIN}(?:手動|自己|親自|一[台個]一?[台個]|一一|逐[台個一]?|挨[個家]?|分批|{_APART}|"
    rf"一次一[次台個]?|慢慢|跳出來?|詢問|問){_MORE}|"
    rf"不要{_AGAIN}(?:手動|親自|一[台個]一?[台個]|一一|逐[台個一]?|挨[個家]?|分批|{_APART}|一次一[次台個]?|慢慢|跳出來?|詢問|問){_MORE}|"
    rf"不太?(?:會|懂|知道|曉得)(?:怎麼|怎樣|如何){_MORE}|不太?(?:會|懂|知道|曉得)(?=設定|操作|弄|配對|手動|自己){_MORE}|"
    rf"別{_AGAIN}(?:問|一[台個]一?[台個]?|逐[台個一]?|挨[個家]?|跳出來?|詢問|手動){_MORE}|"
    rf"沒有?(?:要|想|打算|需要|必要)(?:逐[台個一]?|一[台個]一?[台個]|手動|自己|親自|分批|挨[個家]?){_MORE}|"
    rf"沒辦法(?:自己|手動|一[台個]一?[台個]?|逐[台個一]?|親自){_MORE}|"
    rf"[無毋][須需](?:一[台個]一?[台個]?|逐[台個一]?|分批|{_APART}|手動|自己|親自|挨[個家]?){_MORE}|"
    r"\b(?:don['’]?t|do not|no need to) (?:have to |need to )?(?:keep )?(?=ask)|"
    r"\b(?:i )?(?:don['’]?t|do not|can['’]?t|cannot) (?:know|figure out|remember) how\b|"
    # "I can't set these up by hand": the way follows the verb and its object.
    r"\b(?:i |we )?(?:don['’]?t|do not|can['’]?t|cannot|won['’]?t|will not)(?: (?:want|have|need|like) to| wanna)?(?: keep)?"
    r"(?= (?:add|connect|pair|set|link|install|do|configur|enrol|onboard|includ|hook)\w*"
    r"(?: (?:them|these|those|it|all|everything|every|each|the|my|our|devices?|ones|up|one|of|things|stuff|this|that|setup)){0,5}"
    r" (?:manually|by hand|one by one|one at a time|myself|ourselves|on my own|on our own|individually|separately)\b)",
    re.ASCII,
)
# Any other 不 or 別 refuses, except in the words listed, and so do the
# refusals, deferrals and exclusions below. A request that uses another
# negation (我不想等) is refused too; the user asks again.
_NEGATIVE = re.compile(
    r"(?<!拿)不(?!同(?!意)|管|論|錯|但|過|然|如|妨|知道|曉得|確定|清楚|好意思|安全|太?放心)|"
    r"(?:(?<![特類分識區型性級差判])|(?<=部分))別(?![的人名])|"
    r"沒有?(?:要|想|打算|需要|必要|同意)|沒有? ?(?:叫|答應|點頭|批准|允許|授權|准|說要|講要|講說|說過|approve|agree)|"
    r"還沒(?!有?被?[加連設配裝接綁])|^(?:否|沒有|沒事)$|勿|甭|母湯|休想|免[了啦囉吧談]|門都沒有|"
    r"避免|禁止|嚴禁|阻止|防止|拒|反對|否決|[無毋][須需]|取消|"
    r"^停$|[暫先叫請喊快]停|(?:趕緊|馬上|立刻|給我)停|停(?:止|下|一下|掉|啦|喔|吧|$)|停(?=[,;!?。、\s])|"
    r"緩|擱|放著|[維保]持現狀|延後|延遲|推遲|推到|推後|等一下|等一等|稍等|待會|等下|等會|先等|[要得還]等|"
    r"等(?:我|你|他|她|到|師傅|爸媽)|等[^,;!?。、]{1,12}(?:再|才|之後|以後)|(?:[年天週周月後完了點下晚]|會兒?)再(?!問|一次|來一次)|"
    r"慢著|慢點|改天|明天|明日|下[週周]|下禮拜|下星期|下個?月|晚點|晚一點|下次|稍後|放棄|撤回|收回|撤[掉了下]|作罷|作廢|"
    r"廢[掉止除]|[之以]後再|回頭再|再說|再想|想想|考慮一下|先這樣|跳過|略過|忽略|除了|除外|扣除|扣掉|排除|以外|之外|繞過|避開|"
    r"只(?:連|加|配對|裝|接|要那|留)[^,;!?。、]{0,12}(?:就好|就行|即可)|"
    r"算[了啦囉吧]|打住|喊卡|叫停|住手|[中終]止|為止|切[忌莫]|莫(?![名非過])|反悔|當我沒說|改主意|改變主意|拉倒|放一[邊旁]|"
    r"擅自|偷偷|未經|誰(?:叫|讓|說|准|要你)|hold ?住|我(?:自己)?來(?:就好|處理|弄)?(?=$|[,;!?。、])|"
    r"留著|保留|只(?=加|連|配對|裝|接|留|挑|選)|太早|再等|慢慢來|沒(?:意義|用處?)|"
    # Leaving it for now, a limit, or doing it oneself (我會自己加, 我先確認,
    # but not the reason 我自己加太累了).
    r"不管(?:了|啦|囉|吧|它|他|這|那)|先不管|暫時不管|先沒關係|想一下(?!子)|想一想|想清楚|思考一下|只要|只有|只限|僅限|僅|(?<![無不權])限(?!時)|"
    r"最多|至多|上限|我(?:們)?(?:自己)?(?:會|來|先|再)(?:自己|手動|親自|先)?(?:加|連|配|裝|接|設|弄|處理|選|勾|確|搞|挑|批|核|想|決|考|看|問|研|評|商|討)|"
    r"我(?:們)?(?:還是|就|先|再|也)?(?:自己|手動|親自|慢慢|分批|分開|逐[台個一]?|一[台個]一?[台個]|一次一[次台個]?|個別|單獨)+(?:會|來|先|再|就|要|想)?(?:慢慢)?"
    r"(?:加|連|配|裝|接|設|弄|處理|選|勾|確|搞|挑|動手)(?![^,;!?。、()]*(?:太|很|好|超|有夠)?(?:慢|麻煩|累|煩|花時間|懶))|"
    r"我(?:們)?(?:會|要|想|可以|打算|準備|寧願|寧可)+(?:先)?(?:自己|手動|親自|分批|分開|逐|一[台個]一?[台個]|一次一[次台個]?|慢慢|個別|單獨)"
    r"(?![^,;!?。、()]*(?:太|很|好|超|有夠)?(?:慢|麻煩|累|煩|花時間|懶))|"
    # Deciding, approving or thinking first (我得先想好, 要先核准, 給我一下).
    r"(?:[得要想]|需要|必須|應該|該)(?:我|我們|讓我)?先(?:想|決定|確定|確認|核准|批准|授權|考慮|研究|評估|商量|討論|問|看|檢查)|"
    r"(?:得|必須)(?:我|我們|讓我)?先(?!掃描|探索)|先(?:幫我|給我|替我)?(?:確定|檢查|測試|看看)|"
    r"(?:得|需要|必須)再?(?:想好|想想|想清楚|決定|確定|確認|核准|批准|授權|考慮)|給我一下|給我(?:一點|一些|點)?時間|等我一下|"
    r"讓我(?:先)?(?:想|考慮|看看|決定|確認|確定)|給我(?:先)?(?:想|考慮|決定|確定)|請我(?:們)?(?:先)?(?:決定|確認|確定|核准|批准|同意|授權|想|考慮)|經過我|"
    # Someone's approval first (得我的批准, 先要我們的授權), or thinking first (先想好).
    r"(?:(?<![記覺值取獲懂曉贏使免省])得|要|必須|先要|先得|經過?|給)(?:我|我們|你|你們|管理員|大家)?的? ?(?:批准|核准|同意|授權|允許|許可|點頭)|"
    r"(?<![已被經])先(?:核准|批准|授權|同意|允許|點頭)(?![的過])|"
    r"(?:^|[,;!?。、 ]|然後|那就?)先(?:幫我|給我|替我)?(?:想|決定|考慮|研究|評估|商量|討論)|(?:決定|討論|商量|研究|評估|確定)一下|"
    r"經我(?:同意|確認|批准)|需要[^,;!?。、]{0,6}(?:批准|核准|同意|授權|允許)|等等(?=[喔啦欸呢吧啊哦唷囉嘛]*(?:$|[,;!?。、]))|"
    r"我(?:加|來|處理|弄)就(?:好|行|可以)|"
    # "Pass" refuses as a reply (pass, I'll pass, 先pass), not in "one pass".
    r"(?:^|先 ?|\bi(?:['’]ll| will)? |\blet['’]?s |\bhard )pass\b|\bpass on\b|"
    r"\b(?:no|not|never|nevermind|none|nothing|neither|nor|nope|nah|without|except|cannot|ban|banned|"
    r"later|tomorrow|tonight|next (?:time|week|month|year|weekend)|wait|leave|until|till|minus|after|"
    r"hold (?:off|on|up|it)|on hold|hang (?:on|tight)|freez\w*|(?:give|gives|gave|given|giving) up|"
    r"put(?:s|ting)?(?: [\w'-]+){0,3} off|(?:call|calls|called|calling)(?: [\w'-]+){0,3} off|rain ?check|circle back|"
    r"scratch (?:that|this|it)|strike (?:that|this|it)|out of the question|no way|off[- ]limits|other than|apart from|"
    r"aside from|(?:everything|anything|all) (?:but|else)|the rest|all (?:the )?others?|chang\w* (?:my|our) minds?|"
    r"second thoughts|stand down|back off|quit(?:s|ting)?|besides|only|unnecessary|needless|pointless|too (?:soon|early)|"
    r"hold your horses|(?:i['’]ll|i will|let me) (?:do|handle) (?:it|this|that)|"
    r"(?:i['’]ll|i will|let me) (?:do|handle|add|pair|connect|set|pick|choose)\w*(?: [\w'-]+){0,3} (?:myself|on my own|by hand|manually)|"
    r"(?:stop|cancel|abort|skip|ignor|exclud|reject|refus|declin|forbid|forbad|prohibit|prevent|disallow|block|deny|deni|"
    r"halt|pause|veto|refrain|avoid|postpon|defer|delay|revok|withdr[ae]w|retract|rescind|disregard|annul|nullif|ceas|shelv|"
    r"terminat|abandon)\w*|tak(?:e|es|ing|en)(?: [\w'-]+){0,3} back|keep(?:s|ing)?(?: [\w'-]+){0,4} out|"
    r"\w+n['’]t|(?:do|does|did|wo|ca|could|should|would|must|is|are|was|were|has|have|had)nt)\b",
    re.ASCII,
)
# The opposite of adding is never a request to add. "Unpaired" and
# "disconnected" describe devices; the commands still count.
_OPPOSITE = re.compile(
    r"移除|移走|移出|刪|反安裝|拿掉|去掉|丟掉|踢|斷(?:開|線|掉|了|網|電)|中斷|切斷|掐|解除|解綁|清除|清空|清掉|清光|清理|"
    r"重設|重置|重新設定|初始化|恢復原廠|出廠|還原|復原|卸載|卸除|停用|禁用|棄用|(?<![相有])關(?:了|掉|閉|上|起來)|撤銷|撤除|"
    r"退(?:掉|網|出|回|訂)|[註注]銷|拆|拉黑|拔|封鎖|剔|下線|抹|洗掉|到 ?off\b|"
    r"\b(?:(?:remov|delet|disconnect(?!ed\b)|unpair(?!ed\b)|forget|undo|(?<!all )clear|clean|wip|reset|eras|purg|uninstall|"
    r"disabl|deactivat|unregist|deregist|unlink|unenrol|detach|deauthori[sz]|offboard|unbind|revert|sever|discard|evict|"
    r"strip\b(?! light)|no problem devices\b|delink|deselect|unselect|uncheck|unplug|unmount|unshare|"
    r"blacklist|blocklist|isolat|retir|decommission|dismantl)\w*|unbound|factory|to off|get(?:s|ting)? rid|"
    r"roll(?:s|ed|ing)? ?back|tear(?:s|ing)? down|tore down|torn down|"
    r"(?:turn(?:s|ed|ing)?|switch(?:es|ed|ing)?|cut(?:s|ting)?|shut(?:s|ting)?|power(?:s|ed|ing)?|kick\w*)(?: [\w'-]+){0,6} (?:off|out|down)|"
    r"(?:take|takes|took|taken|taking|knock\w*)(?: [\w'-]+){0,4} offline|drop(?:s|ped|ping)?)\b",
    re.ASCII,
)
# A story, a past event, someone else, a status question, a quote, a button
# or setting, an opinion in the same clause (全部加入超讚), being able to
# connect (連得上) or joining a network names adding without asking for it.
_STORY = re.compile(
    # Reported ability or completion, including voice input without punctuation.
    r"還沒被加入的(?:設備|裝置)[^;。]{0,12}先(?:把|配對)|[?] *先把|你要幫我[^,;。]{0,10}喔$|"
    r"(?:加入|接入|連到|加到) *(?:ha|hass|home assistant) *了|都(?:可以|能)(?:加入|連上|配對|接入)(?:吧|嗎|了|喔|啦|囉|[,;!。]|$)|"
    r"(?:自動|(?:掃描到|發現|偵測到)(?:並且|而且|也)?(?:全部|都))(?:加|連|接)(?:到|進|入|上|進來|起來) *(?:ha|home assistant)? *[了囉啦耶]|"
    r"\ball (?:my |our |the )?devices (?:connect|pair|link) (?:automatically|now)\b|"
    # A discovery or approval count is not a scope for a later, narrower instruction.
    r"(?:找[到出]|掃到|授權|掃描到|發現|偵測到|\b(?:found|approved)\b)[^;!。]{0,35}"
    r"(?:先把|先幫我把|先配對|先加|這次就加|\bjust (?:add|connect|pair)\b)|"
    r"一次性 *(?:已經?)?被?(?:授權|核准|批准)的|"
    r"\bjust (?:add|pair|connect|link) (?:the |my |our |these |those )?(?:new|smart|unpaired|remaining new)\b|"
    r"上次|上回|上個?月|上[週周]|上禮拜|上星期|昨[天晚日]|前[天陣晚]|去年|之前|以前|剛[才剛](?!找到|發現|掃描到|掃到|偵測到)|那時|當時|曾經|早就|"
    r"已經(?!被?(?:授權|核准|允許|批准|掃描|偵測|發現|找到|探索))|試過|[點按]了|[點按]到|手滑|手快|手賤|(?<!掃描)(?<!探索)結果|後來|完畢|"
    r"鄰居|隔壁|朋友|同事|室友|網友|老王|阿伯|師傅|我[爸媽哥姐弟妹]|爸爸|媽媽|老公|老婆|太太|別人|大家|有人|"
    r"教學|影片|視頻|說明書|手冊|日[志誌]|[紀記]錄|官方|示範|進度|狀態|正常嗎|成功|失敗|卡住|卡在|進行中|正在|還在|顯示|寫著|"
    r"[「」“”\"]|(?<![現存所實自好])在(?:加|連|配對|裝|接)|得[上進]|"
    r"連(?:上|到|接)? ?(?:網路|網際網路|wi-?fi|無線|路由器|分享器|熱點)|按鈕|按鍵|選項|功能|圖示|頁面|畫面|選單|"
    r"(?:加入|連上|配對)[^,;!?。、]{0,4}(?:讚|方便|好用|厲害|魔法|棒|酷)|"
    # Someone else's home, offering to do it (幫你), asking what the
    # assistant wants (你要…, 要我…), a past 已 or 我配對好了, and a condition (想好了就).
    r"幫[你您]|替[你您]|[你您妳](?:們)?家|[你您](?:們)?的|[你您](?:們)?(?:是不是|是|真的|確定|決定)?(?:要|想)(?!幫)|[你您]確定|"
    r"[你您]是不是(?!可以|能)|[你您]是(?=幫|替|把|已|都|有|不)|要我(?!們)|[你您]就|我(?:們)?(?:批准|授權|核准|允許|同意)(?!的|過的)|"
    r"(?:^|[,;!?。、 ]|然後|然后|接著|接着|再來|之後|那)我(?:們(?![^,;!?。、]*吧))?(?:現在|直接|馬上|等等|等一下|待會|這次|這回|就|會|先|再|來|"
    r"幫忙|自己|親自|手動|慢慢|也|已經?|剛|全部|通通|統統|都|全|一次)*(?:把|將|加入|加進|加|連上|連|配對|配|裝|接上|接入|接|綁定|綁|設定|設)|"
    # Passive or done: 全部被加進來, 它們都會被加入, 全部都幫我加好了.
    r"(?<!沒)(?<!沒有)(?<!未)(?<!尚未)被(?:自動|直接|一次性|一起)?(?:加入|加|連上|連接|連|配對|安裝|裝|接上|接入|接|綁定|綁|設定)(?![^,;!?。、]{0,6}的)|"
    r"(?:都|幫我|替我|已經?)[^,;!?。、]{0,8}?(?:加入|加|連上|連|配對|配|裝|接上|接入|接|綁定|綁|設定|弄)(?:好|完)了(?!吧)|"
    r"[你您](?:們)?(?:已經?|都|剛剛?|有)?(?:幫|替)我[^,;!?。、]{0,12}?(?:加入|加|連上|連|配對|配|裝|接上|接入|接|綁定|綁|設定|弄)"
    r"(?:好|完|起來|進來|進去|上)?了(?!吧)|(?:想|決定|準備|確定|商量|討論|考慮|選|設定|弄)好就|"
    r"已(?!經|被?(?:授權|核准|允許|批准|掃描|偵測|發現|找到|探索))|(?<![你您])會[^,;!?。、]{0,4}自動|"
    r"(?<![幫替讓請給叫])我(?:們)?(?:全部|都|已經?|早就)?(?:加入|加|連上|連|配對|裝|接上|接入|綁定|綁|設定)(?:好|完)|了就|"
    r"\b(?:found|detected|discovered|saw|scanned|located)\b[^.!?;]*?\band set\b|"
    r"(?:^|[,;:.!?] ?)(?:now )?(?:adding|connecting|pairing|linking|installing|setting up)\b"
    r"(?![^,;:.!?]*\b(?:is|are|was|were|would|will|takes?|took|sounds?|seems?|feels?|gets?|be)\b)|"
    r"\b(?:yesterday|last (?:time|night|week|month|year|weekend)|ago|earlier|previously|before|(?<!at )once|used to|"
    r"already(?! (?:approved|authori[sz]ed|allowed|found|discovered|detected))|did|"
    r"(?:was|were)(?! (?:found|discovered|detected|approved))|had|tried|ended up|apparently|happened|"
    r"neighbou?rs?|sister|brother|cousin|friends?|wife|husband|partner|roommate|dad|mom|mum|father|mother|someone|somebody|"
    r"he|she|his|her|him|status|progress|still|currently|logs?|the manual|docs?|documentation|release notes|tutorial|video|"
    r"says|said|mentions?|looks like|seems|succeed\w*|success\w*|fail\w*|stuck|errors?|in the background|"
    r"(?:is|are|was|were|i['’]m|we['’]re|it['’]s) (?:currently |already |still |now )?(?:adding|connecting|pairing|setting up|installing|linking)|"
    r"button|option|feature|toggle|menu|screen|icon|gr[ae]yed|to (?:the |my )?(?:wi-?fi|network|internet|router)|"
    r"all (?:set|done|finished)|(?:are|is|got|been) (?:all )?(?:set up|added|connected|paired|linked|installed|hooked up))\b",
    re.ASCII,
)
# A finished state (都連上了, 配對完成) is not a request unless the sentence
# also says someone wants it (我要全部加入了, 不得不把所有裝置都加進來了).
_DONE = re.compile(
    r"(?:加入|加|連上|連接|連線|連|配對|配|安裝|裝|接上|接入|接|綁定|綁|設定|設置|設|弄)(?:好|完|起來|進來|進去|上)?"
    r"(?:(?:到|進)? ?(?:ha|hass|home ?assistant) ?)?了"
    r"(?=[吧啊嗎呢喔啦欸耶齁吼呀哦唷喲囉嘛唄]*(?:$|[,;!?。、~()]|謝|感恩|感謝|不錯|讚|太棒|太好|好棒))|完成"
)
_INTENT = re.compile(r"要|必須|得|想|該|準備|打算|可以|能|幫|請|麻煩|讓|拜託|\b(?:please|want|need|have to|must|gonna|going to|let's)\b", re.ASCII)
# Asking whether to add (要不要, 需要不需要, 加入不加入, 是否要) gets advice,
# not a proposal. Asking whether it can be done (能不能, 是否可以) is a request.
_WHETHER = re.compile(r"([要會需該應加連裝穩妥安配綁接設納添匯導併][\u4e00-\u9fff]?)不\1|是否(?![可能])|是不是(?!可以|能|可)")
# So do worry, doubt and asking for advice: 太危險, 擔心, 不確定, 我該…嗎,
# 會…嗎, "should I", "is it safe". A request that also voices worry gets
# advice too. Asking someone to do it (你會…嗎, 可以…嗎, 不知道能不能) asks.
_DOUBT = re.compile(
    # A trailing request for agreement asks for advice, even in a separate clause.
    r"(?:\b(?:ok|okay|right)\s*(?:嗎|吧|呢)|就好(?:了)?吧|就行了吧|好嗎[ ,]?(?:對嗎|對吧))$|"
    r"危險|風險|冒險|安全(?![感攝監系門鎖警設裝插燈帽])|擔心|害怕|怕(?!麻煩)|小心|不太?放心|不確定(?![能可你]|是否)|不清楚|"
    r"不(?:知道|曉得)(?![能可怎]|是否|如何)|確定嗎|真的要|拿不[準准定]|建議|推薦|妥當|妥嗎|合適|適合|好處|壞處|優點|缺點|比較好|"
    r"哪個好|哪一個|搞壞|弄壞|壞掉|會壞|壞了|出事|出問題|出狀況|亂掉|搞亂|弄亂|副作用|後果|會發生|會怎樣|怎麼辦|[扛撐]得住|受得了|"
    r"吃得消|救得回|來得及|有點懸|很懸|太懸|為什麼|為何|[幹干]嘛|[幹干]麼|(?<!管)(?<!管是)(?<!論)(?<!論是)什麼|多久|怎樣|"
    r"猶豫|顧慮|疑慮|沒底|心慌|心虛|打鼓|嚇人|可怕|恐怖|靠譜|靠不住|放心不下|焦慮|緊張|糾結|卻步|毛毛|[超很好]毛|(?<!發)抖(?!音)|"
    r"玄乎|[很太好]玄|翻車|踩雷|災情|當機|死機|卡死|過熱|萬一|假如|倘若|如果|要是|若是|一旦|蓋掉|覆蓋|炸(?:掉|了|開)|癱瘓|掛掉|掛了|崩潰|當掉|"
    r"請教|幾步|步驟|流程|沒事吧|沒問題吧|假設|(?:^|[,;!?。、 ]|請問|現在|目前|已經|這樣|那)是(?!否|不是)[^，,。；;]{0,20}嗎|"
    # "Don't know how to set it up" is not a question; the request follows.
    r"(?<!懂)(?<!知道)(?<!曉得)(?<!會)(?:怎麼|如何)|有必要[^，,。；;]{0,12}嗎|必要嗎|"
    r"(?:^|[，,；;?!。]|我|我們|咱們|請問|也|還|都)(?:到底|究竟|真的|是|現在|目前|這次|這回|今天|先|也|還|一次)*"
    r"(?:應該|應|該|需要|要|必須|得)[^，,。；;]{0,30}[嗎呢]|"
    r"(?<![你您])會[^，,。；;]{0,30}嗎|"
    r"\b(?:risk\w*|danger\w*|unsafe|safe(?:ly|ty)?|careful\w*|worr\w*|afraid|scar(?:y|ed)|fear\w*|nervous|"
    r"concern\w*|hesita\w*|unsure|doubt\w*|wise|(?:good|bad) idea|why|break\w*|downside\w*|side effects?|"
    r"consequence\w*|conflict\w*|recommend\w*|advis\w*|sketchy|on the fence|wary|anxi\w*|uneasy|overload\w*|crash\w*|"
    r"brick\w*|overwhelm\w*|overwrit\w*|overrid\w*|preserv\w*|los(?:e|es|ing)|lost|who|where|next step|steps?|procedure|"
    r"suppos\w*|imagine|hypothetical\w*|in theory)\b|"
    r"\b(?:bog\w*|slow\w*) down\b|\block(?:s|ed|ing)? (?:me|us) out\b|"
    r"\bwhat(?:['’]s| is| are| was| were| happens| next)\b|\bif (?:i|we)\b|"
    r"\bwill (?:my|it|this|that|the|they|everything|connecting|adding|pairing)\b|"
    r"^(?:could|would|will|does|is|are)\b(?! (?:you|u|we|it possible)\b)|"
    r"\bmess(?:es|ed|ing)? up\b|\bdo you think\b|"
    r"\bmakes? sense\b|\bworth it\b|\b(?:how|expos\w*|leak\w*(?! (?:detectors?|sensors?))|privacy|hack\w*|"
    r"secur\w*(?! (?:cameras?|cams?|lights?|systems?|sensors?|devices?|alarms?|locks?)))\b|"
    r"\b(?:should|shall|must) (?:i|we)\b|"
    r"\b(?:do|does|did|will|would) (?:i|we|you) (?:really |actually |even |still |also )?(?:need|have|want) to\b|\b(?:optional|necessary|required)\b|, right$|"
    r"\b(?:is|would) (?:it|that|this) (?:be )?(?:ok|okay|fine|necessary|better)\b|"
    r"\bwhat (?:if|happens|would happen|will happen)\b|\bam i supposed to\b",
    re.ASCII,
)
# A question about which devices can be added, or a list of them, is a scan.
_LOOKUP = re.compile(r"哪些|哪幾|列出|了嗎|了沒|\bwhich\b|(?:^|[,;:.!?] ?|\b(?:can|could|would|please) (?:you )?)list\b", re.ASCII)
# Polite words and particles do not change the request. They are left out
# when comparing with the examples, and each clause is compared on its own.
_FILLER = re.compile(
    r"[欸啦喔齁吧啊呢嘛耶哦呀唷囉蛤]|直接|[乾干]脆|一次性|一次|一鍵|通通|全都|麻煩|幫忙|幫我|請|你|我|把|的|了|就|好|一下|家裡|家中|家裏|"
    r"\b(?:please|just|now|for me|hey|ok|okay|the|my|go ahead and|kindly|let['’]?s|let us)\b",
    re.ASCII,
)
# Clause separators. They are kept when splitting, so that the text can be
# put back together.
_CLAUSE = re.compile(r"([,;:!?.。、—–()~]| - )")
# The one request is to add all eligible devices.
_ALL = re.compile(r"全部|所有|全都|通通|統統|全數|悉數|一律|每[台個一]|一切|全[加連配接裝選]|整批|都|一口氣|(?<![加連配接裝對入定上好次線])一次(?![一1次])(?!性 ?(?:被|已)?(?:授權|核准|允許|批准|開放)|性的)(?![啊呀啦喔哦呢齁吧]*(?:$|[,;!?。、]|謝))|\b(?:all|every\w*|the (?:whole )?(?:lot|batch))\b", re.ASCII)
# Only a sentence that names adding or connecting can ask to add. Past
# participles describe devices ("show connected devices"), and so do
# Chinese relative clauses (已經連上的燈, 剛剛加入的那批).
_ADD = re.compile(
    r"加(?!起來|總|班|油|價|熱|強|速|倍|密|工|減|快)|(?<!就)(?<!甚至)連(?!同|續|鎖|結|帶)|接上|接入|接(?=起來|進來|好)|增|添加|"
    r"配對|配(?=起來|上|好|完)|安裝|裝(?!置|飾|修)|納入|綁(?=定)|"
    r"\b(?:add(?:s|ing)?|connect(?:s|ing)?|enroll?(?:s|ing)?|includ(?:e|es)|install(?:s|ing)?|"
    r"pair(?:s|ing)?|onboard(?:s|ing)?|link(?:s|ing)?|set(?:s|ting)? ?up|set(?: [\w'-]+){1,3} up|hook(?:s|ing)?(?: [\w'-]+){0,3} up)\b",
    re.ASCII,
)
# Words that mean the same here are compared as one when measuring similarity.
_CANONICAL = tuple((re.compile(pattern, re.ASCII), replacement) for pattern, replacement in (
    (r"加進來|加進去|加上|加入|添加|接入|接上|連上|連接|連線|配對|安裝|綁定|納入|裝好|裝上", "加入"),
    (r"全部|所有|全都|通通|統統|全數|悉數|每一?[台個]|一切|全(?=[加連配接裝])", "全部"),
    (r"裝置|設備|機器|機台|東西", "裝置"),
    (r"已?(?:授權|核准|允許)過?", "已授權"),
))
# "Not only" (不只印表機, "don't just pair the speaker") adds to a request
# in another clause, but refuses one in its own clause ("you may not just
# add all devices").
_ALSO = re.compile(
    r"不(?:是|要)?只(?:是|有)?|不[光單僅止](?:是|有)?|(?<!do )(?<!does )\bnot (?:only|just)\b(?! yet\b)|\b(?:don['’]?t|do not) just\b",
    re.ASCII,
)
# A proposal needs a plain request: every word must come from the lists
# below. A room, a device type, a number, a time, a condition, a reason,
# another person or anything else unknown gets the help reply instead, so a
# refusal or a different request in words that no list foresaw never
# proposes. Device types count only after "including" (包括) or "not only".
_DEVICE = (
    r"(?:印表機|列印機|打印機|事務機|燈泡|電燈|燈具|燈條|燈|插座|插頭|延長線|開關|感測器|傳感器|感應器|偵測器|探測器|攝影機|攝像頭|攝像機|"
    r"監視器|鏡頭|門鎖|電子鎖|智慧鎖|智能鎖|鎖|門鈴|門禁|喇叭|音箱|音響|電視|機上盒|冰箱|冷氣|空調|暖氣|除濕機|清淨機|淨化器|風扇|電扇|"
    r"掃地機器人|掃地機|機器人|窗簾|路由器|分享器|網關|閘道器?|溫控器|熱水器|洗衣機|烘衣機|洗碗機|電鍋|微波爐|烤箱|咖啡機|"
    r"printers?|lights?|lamps?|bulbs?|light ?strips?|plugs?|outlets?|sockets?|switch(?:es)?|sensors?|detectors?|cameras?|cams?|"
    r"locks?|doorbells?|speakers?|tvs?|televisions?|thermostats?|fridges?|blinds?|curtains?|shades?|fans?|vacuums?|routers?|"
    r"hubs?|bridges?|gateways?|heaters?|air ?conditioners?|purifiers?|humidifiers?|dehumidifiers?|alarms?|sirens?|remotes?)"
)
# Only these words may describe an included device: a room, a kind, the, my.
_PLACE = (
    r"客廳|主臥|次臥|臥室|房間|書房|廚房|浴室|廁所|陽台|陽臺|車庫|門口|玄關|樓上|樓下|[一二三四五]樓|辦公室|走廊|餐廳|家裡|家中|家裏|"
    r"大門|前門|後門|側門|"
    r"living room|bedroom|kitchen|bathroom|garage|office|hallway|upstairs|downstairs|porch|attic|basement|yard|garden|patio"
)
# Kinds of device: 煙霧偵測器, "smoke and leak detectors".
_KIND = (
    r"煙霧|漏水|淹水|動作|移動|人體|門窗|溫濕度|溫度|濕度|空氣品質|空氣|一氧化碳|瓦斯|安全|保全|監控|吸頂|落地|電動|室外|室內|戶外|"
    r"security|smoke|leak|water|flood|motion|presence|occupancy|door|window|contact|temperature|humidity|air quality|air|"
    r"co2|gas|light|power|energy|ceiling|floor|desk|wall|table|strip|led|rgb|dimmer|video|front|back|side|outdoor|indoor|and"
)
_INCLUDING = re.compile(
    rf"(?:包括|包含|連同|甚至|就連|\bincluding|\bplus|\bas well as|\balong with|\btogether with|\beven)"
    rf"(?: ?(?:[、,跟和與及]|\band\b)? ?(?:(?:the|my|our|all|any|smart|new|wi-?fi|zigbee|z-?wave|matter|thread|bluetooth|"
    rf"esphome|{_PLACE}|{_KIND}) )*"
    rf"(?:{_PLACE}|{_KIND}|所有|全部|的|連|這些|智慧|智能|新|藍牙)*{_DEVICE})+(?:也都)?",
    re.ASCII,
)
_DEVICE_WORDS = re.compile(_DEVICE, re.ASCII)
_ALSO_WORDS = re.compile(
    r"客廳|主臥|次臥|臥室|房間|書房|廚房|浴室|廁所|陽台|陽臺|車庫|門口|玄關|樓上|樓下|[一二三四五]樓|辦公室|走廊|餐廳|"
    r"[這那]一?[台個顆支組]|一[台個顆支組]|這些|那些|加入|加|連接|連|配對|接|裝|綁|智慧|智能|新|藍牙|"
    r"的|啦|喔|欸|齁|呢|嘛|啊|吧|而已|有|是|要|"
    r"\b(?:living room|bedroom|kitchen|bathroom|garage|office|hallway|upstairs|downstairs|porch|attic|basement|yard|garden|"
    r"patio|the|my|our|a|an|this|that|these|those|one|smart|new|wi-?fi|zigbee|z-?wave|matter|thread|bluetooth|esphome|"
    r"add|connect|pair|link|set|up|install)\b",
    re.ASCII,
)
# "燈泡、插座等所有裝置" names examples of all devices; "燈泡、插座等" alone
# limits the request, and a closing "門鎖等等" may mean "wait".
_ENUMERATION = re.compile(rf"(?:{_DEVICE}[、跟和與及]?)+等等?(?:所有|全部|一切)的?(?:裝置|設備|東西|家電|電器)")
_PLAIN = re.compile(
    # Devices first, so that 裝置 is not read as 裝.
    r"(?:裝置|設備|東西)(?:太|很|好|超)多了?|裝置|設備|機器|機台|東西|家電|電器|"
    r"還沒有?被?(?:加入|連上|配對|加|連|裝)過?的|unpaired(?=(?: |的)?(?:devices?|裝置|設備))|"
    # Adding.
    r"(?:加到|加進|連到|接到|裝到|加入|連上|接入) ?(?:home assistant|hass|ha)\b|加一加|連一連|配一配|接一接|裝一裝|加進來|加進去|加上去|加上|加入|加|添加|新增|增加|接入|接上|接進來|接|連上|連接|連線|連進來|連起來|連|配對|安裝|裝上去|裝上|裝好|"
    r"裝進來|裝|綁定|納入|匯入|導入|設定好|設定|設置|設好|弄好|弄進來|搞定|處理|配上|配起來|配好|接起來|完|"
    # All, approved, discovered, devices. 那些 or 那批 may be some of them.
    r"全部|所有|全都|通通|統統|全數|悉數|一律|一切|每一?[台個]|整批|整個|全選|全|都|這批|這些|它們|已經?|被|授權|核准|允許|批准|開放|"
    r"發現|找到|偵測到|掃描到|掃到|可以加入|可加入|能加入|可用|新|智慧|智能|"
    r"(?:不同|各個?|每個|每一個)(?:房間|樓層|區域|角落|品牌|類型|種類)|"
    r"(?:不管|不論|無論)是?(?:什麼|哪個|哪種|哪一?[台個種]|哪)(?:品牌|牌子|型號|類型|種類|東西|裝置|設備)?|"
    r"(?:不管|不論|無論)是?(?:品牌|牌子|型號|類型|種類)|"
    r"(?:別的|其他的?|其餘的?)(?=[^,;!?。、]*也)|"
    # Asking politely, particles, now, at once. 麻煩 as a courtesy, not 好麻煩;
    # 就 before the request (就全部加入) or after adding (加進來就好), not in
    # 就要這批, 這些就好 or 想好了就.
    r"請問|請|(?<![好很太超就真夠多蠻滿挺會怕])麻煩(?![喔啦欸耶死唷囉齁吼])|"
    r"拜託|拜托|幫忙|幫我|幫|替我|給我|你|您|我們|咱們|我|把|將|(?<![置備西電器])的|了|地|吧|啊|呀|喔|哦|噢|啦|欸|誒|齁|吼|呢|嘛|耶|捏|兒|"
    r"唷|喲|囉|咯|蛤|嗯|嗎|唄|嘞|好了|好的|好啊|好喔|好啦|好吧|好|行|可以|可否|能夠|能|會|想要|想|要|需要|必須|得|該|應該|"
    r"(?<!了)就(?=全|所|都|把|將|幫|直接|乾脆|一次|一口氣|通通|統統|加|連|配|接|裝)|"
    r"(?:(?<=[加連裝接])|(?<=加入|連上|配對|接入|接上|裝上|裝好|加上)|(?<=加進來|加進去|連進來))就(?:好|行|可以)了?|"
    r"直接|乾脆|干脆|一次性(?!授權|核准|批准|允許)|一次|一鍵|一口氣|一起|同時|一併|順便|自動|現在|馬上|立刻|立即|趕快|趕緊|快點|快|先|也|進來|進去|上去|起來|一下|"
    r"家裡|家中|家裏|家|特別|特地|是(?!否)|確定|這次|這回|真的|這樣|決定|想好了|目前|(?:清單|列表|名單)上的?|並且|並|然後|"
    r"太好了|太棒了|讚|棒|謝謝|謝啦|感謝|多謝|感恩|不好意思|抱歉|沒問題|沒關[係系]|不錯|那就|那麼|那(?![些批台個])|對(?=[,;!?。、 ]|$)|對啊|對呀|沒錯|剛[才剛](?=找到|發現|掃描到|掃到|偵測到)|(?:^|(?<=[,;:!?.。、 欸啊]))不如|"
    r"是否(?=可以|能)|不(?:知道|曉得)(?=能|可以)|怕麻煩|"
    # A reason not to go one by one.
    r"(?:一[台個]一?[台個]|逐[台個一]|挨個|手動|自己)+(?:加|連|配對|設定|設置|配置|安裝|裝|弄|處理|操作)?(?:太|很|好|超|有夠)?"
    r"(?:慢|麻煩|累|煩|花時間)了?|"
    r"懶得再?(?:一[台個]一?[台個]|逐[台個一]?|挨個|手動|自己|慢慢|分批|分開)+(?:加|連|配對|設定|設置|配置|安裝|裝|弄|處理|操作|選|勾)?|"
    r"(?:one by one|one at a time|manually|individually) ?(?:太|很|好|超|有夠)?(?:慢|麻煩|累|煩|花時間)了?|"
    # English only in these words and phrases: "can", "to", "it", "that" or
    # "just" alone could start a different request.
    r"\b(?:in one (?:go|pass|shot|click)|all at once|at once|every (?:single )?one(?: of (?:them|em|these|those))?|"
    r"(?:the )?(?:whole )?(?:lot|batch)|is it possible to|(?:hey )?home assistant|(?:to|in|into) (?:home assistant|ha|hass)|"
    r"(?:can|could|would|will) (?:you|u|ya|we)|(?:i|we)(?: (?:want|need|would like)|['’]d like) (?:you )?to|(?:i|we) wanna|"
    r"(?:i|we) (?:must|have to|got to|gotta)|you (?:should|must|need to|have to)|remaining|"
    r"(?:want|need|would like|['’]d like|going|have|got) to|wanna|gonna|"
    r"go ahead(?: and)?|right (?:now|away)|for (?:me|us)|help (?:me|us)|let['’]?s|let us|so|and|now|asap|"
    r"just(?= (?:please )?(?:add|connect|pair|link|set|install|enrol|enroll|onboard|include|hook|bring|go ahead|want|need))|"
    r"please|pls|plz|kindly|hey|hi|ok|okay|alright|great|awesome|perfect|cool|nice|sure|yes|yeah|yep|yup|thanks|thank you|"
    r"thx|ty|cheers|add|adding|connect|connecting|pair|pairing|link|linking|set|setting|up|install|installing|enroll|enrol|"
    r"onboard|include|hook|bring (?:(?:them|em|everything|it|all|of) )*in|(?<= )in(?= ?(?:$|[,;:!?.]))|"
    r"(?:every|each) (?:single |last )?(?:device|one)|(?:that |which )?(?:you|u|we|it|ha|home assistant) (?:found|discovered|detected)|all(?: of)?(?: (?:these|those|them|em))?|every|everything|each(?: of)?|them|em|the|"
    r"my|our|(?:these|those) (?:devices|ones|things|gadgets)|approved|authori[sz]ed|allowed|"
    r"permitted|eligible|discovered|found|detected|available|new|unpaired(?= devices\b)|unadded(?= devices\b)|smart|"
    r"automatically|auto(?=[- ]?(?:add|connect|pair|link|enrol|install))|devices|ones|stuff|things|gadgets|together|quickly|"
    r"(?:one by one|one at a time|manually|individually)(?: is| takes)? (?:too )?(?:slow|tedious|long|forever))\b",
    re.ASCII,
)
# The only words in a clause that negates the way (不用一個一個問了,
# "I can't set these up by hand"). A description (手動設定的那些), a
# statement (我會自己加) or a device (這台) gets the help reply.
_WAY = re.compile(
    r"裝置|設備|機器|東西|重複|再|跳出來|跳出|詢問|問|意見|點|按|選|勾|確認|操作|弄|搞|設定|設置|配置|開來|開|設|[那這]麼|很|太|好|超|"
    r"累|麻煩|慢|煩|花時間|久|這些|那些|智慧|智能|家電|電器|真的|其實|實在|根本|完全|也|還|"
    r"加進來|加進去|加上|加入|加|添加|新增|接入|接上|接|連上|連接|連線|連|配對|安裝|裝|綁定|"
    r"我們|我|你|了|啦|喔|哦|吧|嘛|啊|呀|欸|誒|齁|吼|嗯|呢|耶|唷|囉|蛤|都|"
    r"\b(?:ask|asking|asked|again|keep|each|every|time|one|by|hand|manually|individually|separately|myself|ourselves|own|on|"
    r"prompt|prompting|confirm|confirming|click|clicking|select|selecting|choose|choosing|pick|picking|tap|tapping|how|know|"
    r"figure|out|remember|single|at|a|about|me|us|to|them|em|these|those|this|it|the|my|our|all|everything|devices?|ones|"
    r"things|stuff|smart|"
    r"add|adding|connect|connecting|pair|pairing|set|setting|setup|up|install|installing|link|linking|do|doing|please|anymore)\b",
    re.ASCII,
)
# An English request starts with its verb, or with words that ask for it
# ("please", "can you", "I want you to"). "All my devices connect now",
# "Home Assistant found them and set them up" or "all set up" describe.
_VERB = re.compile(
    r"\b(?:add|connect|pair|link|set|install|enrol|enroll|onboard|include|hook|bring)(?:s|es|ed|ing)?\b|\bsetting\b", re.ASCII
)
_BASE = frozenset(("add", "connect", "pair", "link", "set", "install", "enrol", "enroll", "onboard", "include", "hook", "bring"))
_LEAD = re.compile(
    r"(?:(?:please|pls|plz|kindly|just|now|ok|okay|so|then|and|also|first|hey|hi|yes|yeah|yep|sure|alright|actually|really|"
    r"simply|quickly|automatically|auto|go|go ahead|go ahead and|(?:can|could|would|will) (?:you|u|ya|we)|(?:you|u) (?:can|could|may)|"
    r"is it possible to|(?:i|we)(?: (?:want|need|would like)|['’]d like) (?:you )?to|(?:i|we) wanna|(?:i|we) (?:must|have to|got to|gotta)|"
    r"you (?:should|must|need to|have to)|(?:want|need|have|got) to|let['’]?s|let us|help (?:me|us)(?: to)?|right now|"
    r"(?:hey|ok|okay) home assistant|for (?:me|us)|how about|what about|(?:would|do) you mind)(?: |$))*",
    re.ASCII,
)
_GERUND = re.compile(r"(?:how about|what about|would you mind|do you mind)$", re.ASCII)
# "Add them all up" sums.
_SUM = re.compile(r"\badd(?:s|ed|ing)?(?: (?:them|em|it|these|those|all|everything|every|last|one|ones|new|remaining|rest|smart|of|my|our|the|devices?)){0,5} up\b", re.ASCII)
_ASKED = re.compile(r"[嗎呢][啊呀啦喔哦呢齁]*\s*$")
# A closing tag (對不對, 是吧, 齁, 蛤, 而已嘛), even after a comma, asks like 嗎.
_TAG = re.compile(r"(?<![,、 ])[,、 ]*(?:(?<!配)對(?:不對|吧|嗎)|是不是|是吧|沒錯吧|(?<![可但就還])是嗎|[齁吼蛤]|(?<=而已)嘛)(?=[啊呀啦喔哦呢]*\s*$)")
# The user doing it (你先全選，我把它們加進去; 配對我處理; 那些我弄) or a
# condition (我決定好你再加) is not a request, but 幫我加, 我要全部加入 and
# 我們全部加入吧 are.
_SELF = re.compile(
    r"(?<![幫給讓替叫請跟向要把將])(?<![^請]問)我(?!們[^,;!?。、]*吧)(?:們)?(?:可以|能夠?|會|來|就|直接|自己|親自|再|先|一次|都|全部|也|馬上|現在|"
    r"等下|等等|待會|一起|全|通通|統統|這次|這回|之後|然後|手動|慢慢)*(?:處理|搞定|搞|負責|弄|加|連|配|裝|接|設|選|勾|挑|按|點|把|將|"
    r"確認|動手|來(?=弄|處理|加|連|配|裝|接|設|選|勾|搞|做))(?![^,;!?。、]{0,3}的)|"
    r"(?<![幫給讓替叫請跟向要])(?<![^請]問)我(?:們)?(?:自己)?(?:可以|能|會)(?:的|啦|喔|吧|了|啊|呀|嘛)*(?=$|[,;!?。、 ])|"
    r"(?:想|決定|準備|確定|商量|討論|考慮)好(?![了啦喔囉吧嗎呢])|"
    # Telling the assistant not to do it itself (這些你不用自己配對).
    r"[你您](?:們)?(?:就|也|都|根本|其實|完全|真的|實在)*(?:不用|不必|別|不要|無須|無需|毋須|毋需|甭|不需要|不需)(?:再)?(?:自己|親自)"
)


def _ordered(text: str) -> bool:
    for clause in _CLAUSE.split(text)[::2]:
        verb = _VERB.search(clause)
        if not verb or re.search(r"[^\x00-\x7f]", clause[:verb.start()]):
            continue
        lead = " ".join(re.findall(r"[a-z'’]+", clause[:verb.start()]))
        # "Adding them one by one is slow" names it; "now adding" or "adds" reports.
        if verb.group() not in _BASE and (lead or not verb.group().endswith("ing")) and not _GERUND.search(lead):
            return False
        if lead and not _LEAD.fullmatch(lead):
            return False
    return True


_PUNCTUATION = re.compile(r"[\s,;:!?.。、—–'’\"“”~～…⋯()（）-]+")


def _covered(text: str, *patterns: re.Pattern[str]) -> bool:
    for pattern in patterns:
        text = pattern.sub(" ", text)
    return not _PUNCTUATION.sub("", text)
_DESCRIBED = re.compile(r"(?:加入|加|連上|連接|連線|連|接入|接上|配對|安裝|裝|綁定|綁)(?:好|了|上|進|過|完|起來|進來|進去|成功)?的")
# Devices not added yet, or ones that can be added, are what the request is
# about; any other description (能自動連上的, 手動配對的) limits it.
_UNADDED = re.compile(r"(?:還沒有?|尚未|未|沒有?)被?(?:加入|連上|連接|配對|加|連|裝|接)過?的|(?:可以|可|能)(?:加入|加|連上|連|配對)的")
# Without an "all" word, a request must name approved devices, or devices
# in English plural; 加入裝置 or "add my device" may mean one.
_PLURAL = re.compile(
    r"授權|核准|允許|批准|\b(?:devices|approved|authori[sz]ed|allowed|permitted|eligible|discovered|found|detected|available)\b",
    re.ASCII,
)
# A question that asks someone to add (可以…嗎, 幫我…？, "can you …?").
_ASKS = re.compile(
    r"可以|可否|能否|(?:^|請問) ?能|[你您](?:能|會)|幫|請(?!問)|麻煩|拜託|乾脆|何不|不如|"
    r"\b(?:(?:can|could|would|will) (?:you|u|ya|we)|is it possible|please|pls|plz|kindly|let['’]?s|let us|how about)\b",
    re.ASCII,
)
# "Don't ask me to add that one again" refuses; asking about each device is a way.
_ASKING = re.compile(r"問|詢問|\b(?:ask|asking|asked|prompt|prompting)\b", re.ASCII)
_EACH = re.compile(
    r"一[台個]|一一|逐|挨|每次|每一?[台個]|分批|分開|\b(?:each|every|one by one|one at a time|individually|separately)\b", re.ASCII
)


def _features(text: str) -> frozenset[str]:
    text = _FILLER.sub(" ", text)
    for pattern, replacement in _CANONICAL:
        text = pattern.sub(replacement, text)
    text = " ".join(text.split())
    return frozenset(text[i:i + 2] for i in range(len(text) - 1))


_MODEL = tuple((label, _features(example)) for label, group in _EXAMPLES.items() for example in group)


def _similar(text: str) -> tuple[float, str]:
    # Sørensen–Dice similarity over character bigrams works without a
    # segmenter. The whole text and each clause are compared.
    parts = [features for features in map(_features, {text, *_CLAUSE.split(text)}) if features]
    return max(
        ((2 * len(features & sample) / (len(features) + len(sample)), label)
         for features in parts for label, sample in _MODEL),
        default=(0.0, "help"),
    )


def classify(text: str) -> str:
    if not 1 <= len(text) <= 512:
        return "help"
    normal = _PREFIX.sub(r"\1", " ".join(unicodedata.normalize("NFKC", text).casefold().split()))
    if len(normal) > 512:
        return "help"
    phrase = normal.rstrip("!。?.")
    asked = "?" in normal[len(phrase):]
    # Literal replies below are matched on the text as typed.
    traditional = phrase.translate(_TRADITIONAL).replace("咱們", "我們").replace("咱", "我們")
    # Speech recognition can omit the comma between a rejected method
    # and an explicit request. Do not broaden arbitrary negated speech.
    traditional = re.sub(
        r"^(不要一台一台加|我不會手動設定)\s*((?:請)?(?:幫我)?(?:全部加入|加入所有裝置))$",
        r"\1,\2", traditional,
    )
    plain = _HARMLESS.sub(r"\1", _TAG.sub("嗎", traditional))
    for pattern, replacement in _REPHRASE:
        plain = pattern.sub(replacement, plain)
    # A clause that only negates the way, or says "not only", is set aside;
    # the rest of it is still checked. One that also names adding all refuses.
    parts = _CLAUSE.split(plain)
    ways: list[str] = []
    others: list[str] = []
    # A set-aside clause asked as a question (不是只要這台？), or a bare
    # "全部加入？" / "add all devices?" that asks back, never proposes.
    questioned = False
    whole: list[str] = []
    for index in range(0, len(parts), 2):
        clause = parts[index]
        if not clause.strip():
            continue
        # The punctuation up to the next words: "全部加入…？", "(add all)?".
        ends, later = "", index + 1
        while later < len(parts) and (later % 2 or not parts[later].strip()):
            ends += parts[later]
            later += 1
        question = "?" in ends or (later >= len(parts) and asked) or bool(_ASKED.search(clause))
        for pattern, kept in ((_ALSO, others), (_MANNER, ways)):
            if pattern.search(clause):
                if _ADD.search(clause) and _ALL.search(clause):
                    return "cancel"
                kept.append(pattern.sub(" ", clause))
                if pattern is _MANNER:
                    whole.append(clause)
                parts[index] = ""
                questioned = questioned or question
                break
        else:
            # 全部？, 全部加入嗎？ or "Add devices?" asks back; 可以全部加入嗎 asks.
            if question and (_ADD.search(clause) or _ALL.search(clause)) and not _ASKS.search(clause):
                questioned = True
    plain = "".join(parts)
    if _NEGATIVE.search(" ".join((plain, *ways, *others))):
        return "cancel"
    if _OPPOSITE.search(traditional):
        return "help"
    if phrase in {"配對 matter", "配對matter", "pair matter"}:
        return "matter"
    if phrase in {"配對 zigbee", "配對zigbee", "pair zigbee"}:
        return "zha"
    if phrase in {"配對藍牙", "配對 bluetooth", "pair bluetooth"}:
        return "bluetooth"
    if phrase in {"驗證設定", "verify setup"}:
        return "verify"
    if phrase in {"掃描並全部加入", "探索並全部加入", "discover and add all"}:
        return "help" if asked else "discover_add"
    if phrase in {"重新探索", "refresh discovery"}:
        return "refresh"
    if phrase in {"確認加入", "confirm add"}:
        # A question is not consent.
        return "help" if "?" in normal else "confirm"
    if "confirm" in phrase or "確認" in plain:
        return "help"
    request = _DESCRIBED.sub(" ", plain)
    if _LOOKUP.search(plain) and _ADD.search(plain):
        return "scan"
    score, intent = _similar(plain)
    adds = _ADD.search(request)
    if adds and (_ALL.search(request) or (intent == "connect" and score >= 0.4)):
        if (
            ("行不行" in traditional and not _ASKS.search(plain)) or _WHETHER.search(traditional) or _DOUBT.search(plain)
            or (asked and re.search(r"\b(?:ok|okay|right)$", phrase, re.ASCII))
        ):
            # Worry or a question about adding never proposes.
            return "advice"
        # Without "all", the request must name approved devices and nothing else.
        named = others or _INCLUDING.search(plain) or not _PLURAL.search(request)
        rather, told = plain.find("不如"), " ".join((plain, *ways, *others))
        if (
            # "All" must be said outside "including …" (先加這些，連同所有的燈).
            (named and not _ALL.search(_INCLUDING.sub(" ", request))) or questioned or _STORY.search(plain)
            or (_DONE.search(plain) and (asked or re.search("謝|感恩|感激|自動", plain) or not _INTENT.search(_UNADDED.sub(" ", plain))))
            or _DESCRIBED.search(_UNADDED.sub(" ", plain)) or _SUM.search(plain) or not _ordered(plain)
            or (rather > 0 and (_ADD.search(plain[:rather]) or (_ALL.search(plain[:rather]) and not _ALL.search(plain[rather:])))) or (re.search("這[些批]", told) and re.search("那[些批]", told))
            # The user does it, or a condition.
            or _SELF.search(" ".join((told, *whole)))
            or any(re.search(r"\b(?:those|this one)\b|分開(?:弄|設定|配置|操作)|(?:弄|搞|設)開來", way, re.ASCII) for way in whole)
            or not _covered(plain, _INCLUDING, _ENUMERATION, _PLAIN)
            or not all(_covered(way, _WAY) for way in ways)
            or any(_ASKING.search(way) and _ADD.search(way) and not _EACH.search(way) for way in whole)
            or not all(_covered(other, _DEVICE_WORDS, _ALSO_WORDS) for other in others)
        ):
            return "help"
        return "connect"
    return intent if score >= 0.4 and intent != "connect" else "help"
