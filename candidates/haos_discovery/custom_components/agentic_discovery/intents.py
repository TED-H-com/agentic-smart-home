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
_NEGATIVE = re.compile(r"不要|先別|不加|取消|停止|不確認|別連|\b(no|not|never|stop|cancel|don['’]?t)\b")


def _features(text: str) -> frozenset[str]:
    return frozenset(text[i:i + 2] for i in range(len(text) - 1))


_MODEL = tuple((label, _features(example)) for label, group in _EXAMPLES.items() for example in group)


def classify(text: str) -> str:
    if not 1 <= len(text) <= 512:
        return "help"
    phrase = " ".join(unicodedata.normalize("NFKC", text).casefold().split()).rstrip("!。?.")
    if _NEGATIVE.search(phrase):
        return "cancel"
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
        return "confirm"
    if "confirm" in phrase or "確認" in phrase:
        return "help"
    features = _features(phrase)
    # Sørensen–Dice similarity over character bigrams works without a segmenter.
    score, intent = max(
        (2 * len(features & sample) / (len(features) + len(sample)), label)
        for label, sample in _MODEL
    )
    return intent if score >= 0.4 else "help"
