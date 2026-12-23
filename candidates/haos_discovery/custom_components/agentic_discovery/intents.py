"""Small local nearest-example classifier. Only literal replies can confirm."""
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
    ),
}
# Common Simplified forms, so that the patterns and examples below match them too.
_TRADITIONAL = str.maketrans(
    "别没删断设载关闭无须还复销绑严对连过错仅论缓开丢会该应扫备类个识区级搁维现状厂装点后说这样着迟头决暂弃罢",
    "別沒刪斷設載關閉無須還復銷綁嚴對連過錯僅論緩開丟會該應掃備類個識區級擱維現狀廠裝點後說這樣著遲頭決暫棄罷",
)
# English words are bounded by ASCII letters and digits only (re.ASCII), so
# that "don't连接" and "幫我connect" split where the script changes.
# A-not-A questions (能不能, 可不可以, 有沒有, but not 可能不能) and "no
# problem" or "no worries" do not negate the request.
_HARMLESS = re.compile(r"(?<!可)([\u4e00-\u9fff]{1,2})[不沒]\1|\bno (?:problem|worries)\b", re.ASCII)
# Any other 不 or 別 refuses, except in the words listed. A request that
# uses another negation (我不會手動設定) is refused too; the user asks again.
_NEGATIVE = re.compile(
    r"不(?!同(?!意)|管|論|錯|只|止|僅|但|過|然|如|妨|知道|確定|清楚|好意思)|(?<![特類分識區型性級差判])別(?![的人名])|"
    r"沒有?(?:要|想|打算|需要|必要|同意)|還沒(?![加連設配裝接綁])|^(?:否|沒有|沒事)$|勿|甭|母湯|休想|免[了啦囉吧]|"
    r"避免|禁止|嚴禁|阻止|防止|拒|反對|否決|"
    r"無須|無需|毋須|毋需|取消|^停$|[暫先叫請]停|停(?:止|下|一下|掉)|緩|擱置|放著|[維保]持現狀|延後|延遲|等一下|先等|慢著|慢點|"
    r"改天|明天|明日|下[週周]|晚點|晚一點|下次|稍後|放棄|撤回|收回|作罷|[之以]後再|回頭再|再說|先這樣|跳過|略過|忽略|除了|除外|算了|"
    # "Pass" refuses as a reply (pass, I'll pass, 先pass), not in "one pass".
    r"(?:^|先 ?|\bi(?:['’]ll| will)? |\blet['’]?s )pass\b|\bpass on\b|"
    r"\b(?:no|not|never|nevermind|none|nothing|neither|nor|nope|nah|without|except|cannot|ban|banned|"
    r"later|tomorrow|next time|wait|leave|hold (?:off|on)|(?:give|gives|gave|given|giving) up|"
    r"put(?:s|ting)?(?: [\w'-]+){0,3} off|(?:stop|cancel|abort|skip|ignor|exclud|reject|refus|declin|forbid|forbad|"
    r"prohibit|prevent|disallow|block|deny|deni|halt|pause|veto|refrain|avoid|postpon|defer|delay|revok|withdr[ae]w|retract)\w*|"
    r"\w+n['’]t|(?:do|does|did|wo|ca|could|should|would|must|is|are|was|were|has|have|had)nt)\b",
    re.ASCII,
)
# The opposite of adding is never a request to add. "Unpaired" and
# "disconnected" describe devices; the commands still count.
_OPPOSITE = re.compile(
    r"移除|移走|刪|反安裝|拿掉|去掉|丟掉|踢掉|斷開|斷線|中斷|切斷|解除|解綁|清除|清空|清掉|清光|清理|"
    r"重設|重置|重新設定|初始化|恢復原廠|還原|復原|卸載|卸除|停用|禁用|關閉|關掉|撤銷|撤除|"
    r"\b(?:(?:remov|delet|disconnect(?!ed\b)|unpair(?!ed\b)|forget|undo|clear|clean|wip|reset|eras|purg|uninstall|"
    r"disabl|deactivat|unregist|unlink|unenrol|detach)\w*|"
    r"(?:turn(?:s|ed|ing)?|switch(?:es|ed|ing)?)(?: [\w'-]+){0,4} off|drop(?:s|ped|ping)?)\b",
    re.ASCII,
)
# Asking whether to add (要不要, 需要不需要, 加入不加入, 是否要) gets help, not
# a proposal. Asking whether it can be done (能不能, 是否可以) is a request.
_WHETHER = re.compile(r"([要會需該應加連][\u4e00-\u9fff]?)不\1|是否(?![可能])")
# Only a sentence that names adding or connecting can ask to add. Past
# participles describe devices ("show connected devices").
_ADD = re.compile(
    r"加|連|接上|接入|增|配對|安裝|納入|綁|"
    r"\b(?:add(?:s|ing)?|connect(?:s|ing)?|enroll?(?:s|ing)?|includ(?:e|es)|install(?:s|ing)?|"
    r"pair(?:s|ing)?|onboard(?:s|ing)?|link(?:s|ing)?|set(?:s|ting)? ?up|set(?: [\w'-]+){1,3} up)\b",
    re.ASCII,
)


def _features(text: str) -> frozenset[str]:
    return frozenset(text[i:i + 2] for i in range(len(text) - 1))


_MODEL = tuple((label, _features(example)) for label, group in _EXAMPLES.items() for example in group)


def classify(text: str) -> str:
    if not 1 <= len(text) <= 512:
        return "help"
    normal = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    phrase = normal.rstrip("!。?.")
    # Literal replies below are matched on the text as typed.
    traditional = phrase.translate(_TRADITIONAL)
    plain = _HARMLESS.sub(r"\1", traditional)
    if _NEGATIVE.search(plain):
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
        return "discover_add"
    if phrase in {"重新探索", "refresh discovery"}:
        return "refresh"
    if phrase in {"確認加入", "confirm add"}:
        # A question is not consent.
        return "help" if "?" in normal else "confirm"
    if "confirm" in phrase or "確認" in phrase:
        return "help"
    features = _features(plain)
    # Sørensen–Dice similarity over character bigrams works without a segmenter.
    score, intent = max(
        (2 * len(features & sample) / (len(features) + len(sample)), label)
        for label, sample in _MODEL
    )
    if score < 0.4:
        return "help"
    if intent == "connect" and (_WHETHER.search(traditional) or not _ADD.search(plain)):
        return "help"
    return intent
