import runpy
import unittest
from pathlib import Path

classify = runpy.run_path(str(Path(__file__).resolve().parents[1] / "candidates/haos_discovery/custom_components/agentic_discovery/intents.py"))["classify"]


class LocalIntents(unittest.TestCase):
    def test_household_requests(self):
        for label, samples in {
            "scan": ("家裡有哪些裝置可以加入？", "幫我掃描家裡的設備", "Scan my devices", "what devices are available?"),
            "refresh": ("重新探索", "Refresh discovery"),
            "discover_add": ("掃描並全部加入", "Discover and add all"),
            "verify": ("驗證設定", "Verify setup"),
            "matter": ("配對 Matter", "Pair Matter"),
            "zha": ("配對 Zigbee", "Pair Zigbee"),
            "bluetooth": ("配對藍牙", "Pair Bluetooth"),
            "connect": ("把已授權的裝置全部加入", "連接所有裝置", "Please add approved devices", "connect everything"),
            "cancel": (
                "不要加入裝置", "取消", "Don't connect all devices", "no",
                "請勿全部加入", "別加入所有裝置", "先不用全部加入", "skip adding all devices",
                "do not add all devices", "I won't add approved devices", "add nothing",
                # A deferral is not consent either.
                "confirm add later",
            ),
            "confirm": ("確認加入", "Confirm add!", "確認加入。"),
            "help": (
                "開燈", "tell me a joke", "x" * 5000,
                "confirm add?", "確認加入？", "確認加入嗎", "disconnect everything",
                "remove all devices", "移除所有裝置", "刪除全部裝置",
            ),
        }.items():
            for sample in samples:
                with self.subTest(sample=sample):
                    self.assertEqual(classify(sample), label)

    def check(self, label, samples):
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertEqual(classify(sample), label)

    def test_refusals_never_propose(self):
        self.check("cancel", (
            # Reported against 0.12.0, where each one proposed again.
            "不允許全部加入", "禁止全部加入", "forbid adding all devices",
            "不能全部加入", "不許連接所有設備", "不得加入所有裝置", "嚴禁自動加入已授權裝置", "不同意全部加入",
            "不打算全部加入", "不讓它全部加入", "我不會全部加入", "不是要全部加入", "沒有要加入", "還沒要加入",
            "所以不可以全部加入", "能不能先不要全部加入", "可不可以別全部加入", "可能不能全部加入",
            "千萬別直接連接所有設備", "別急著全部加入", "你別全部加入", "甭全部加入", "母湯喔，全部加入會亂掉",
            "免了", "免啦，所有裝置我自己設", "避免全部加入", "拒絕全部加入", "反對全部加入", "忽略所有裝置",
            "除了藍牙以外全部加入", "不", "否", "沒事",
            # Deferring is refusing for now.
            "改天再全部加入", "晚點再連接所有設備", "之後再全部加入", "等一下再全部加入", "先等等",
            "先緩緩，全部加入太快了", "暫時擱置全部加入", "所有裝置都先放著", "所有裝置維持現狀",
            # Simplified forms.
            "不允许全部加入", "别全部加入", "千万别全部加入", "暂停全部加入", "暂缓全部加入", "没有要加入", "能不能别全部加入",
            "prohibit connecting all devices", "disallow adding all devices", "deny adding all devices",
            "adding all devices is forbidden", "permission to connect everything denied",
            "refrain from adding all devices", "avoid connecting all devices", "hold off on adding all devices",
            "postpone adding all devices", "add all devices later", "leave all devices alone", "nevermind",
            "you mustn't add all devices", "dont add all devices", "add all devices except the lock",
            "why not wait to add all devices", "no problem, don't add all devices", "pass",
            # Found in review.
            "這個別加，其他全部加入", "这个别加，其他全部加入", "我没有同意连接所有设备", "我沒同意全部加入",
            "阻止连接所有设备", "防止全部加入", "prevent adding all devices", "preventing all devices from being added",
            "don't连接所有设备", "don’t連接所有設備", "還沒，等一下", "先pass", "先 pass", "I'll pass",
            "pass on adding all devices", "全部加入？ＮＯ啦", "put off adding all devices", "put it off",
            "停", "停！", "先停一下", "停止加入", "停下來", "叫停",
            # Deferring to another day, giving up and taking back.
            "明天再全部加入", "add all devices tomorrow", "下週再全部加入", "下周再全部加入", "明日再加入所有裝置",
            "add all devices next time", "放棄加入所有裝置", "放弃加入所有设备", "give up adding all devices",
            "I gave up adding all devices", "撤回加入所有裝置", "revoke adding all devices", "收回全部加入", "作罷",
            "withdraw the request to add all devices", "retract adding all devices",
        ))

    def test_opposite_actions_are_not_requests(self):
        self.check("help", (
            "清除所有裝置", "clear all devices", "清空已授權裝置", "清掉所有裝置", "移走所有裝置", "重設所有設備",
            "重置所有裝置", "卸載所有裝置", "反安裝所有設備", "暫時停用所有設備", "禁用所有裝置", "關閉自動加入",
            "還原所有裝置", "恢復原廠設定所有裝置", "移除所有已加入的裝置", "解除安裝所有裝置",
            "删除所有设备", "断开所有设备", "关闭自动加入",
            "wipe all devices", "purge approved devices", "erase everything", "factory reset all devices",
            "uninstall everything", "disable approved devices", "deactivate all devices", "turn off auto add",
            # Other actions on all devices are not adding either.
            "turn off all devices", "show all devices", "打開所有裝置", "直接顯示所有裝置",
            # Found in review.
            "切断全部连接", "切斷所有裝置", "turn auto-add off for all devices", "switch the discovery off",
            "show all connected devices", "list connected devices", "unpair all devices", "disconnect all devices",
            "unlink all devices", "請reset all connected devices", "停用所有裝置", "list all devices including lights",
        ))

    def test_requests_that_contain_negation_characters(self):
        self.check("connect", (
            # A-not-A questions ask for the positive.
            "能不能幫我全部加入", "可不可以加入所有裝置", "可不可以幫我全部加入？", "可以不可以全部加入",
            "請問可不可以全部加入", "幫我全部加入，行不行？", "幫我全部加入好不好", "能不能帮我全部加入",
            "不知道能不能幫我全部加入",
            # These words do not negate.
            "不好意思，幫我全部加入", "不錯，全部加入", "沒問題，全部加入", "沒關係，連接所有設備",
            "不如全部加入", "不同房間的裝置全部加入", "不管是什麼品牌，全部加入", "不止印表機，全部加入", "特別把已授權裝置全部加入",
            "別的已授權裝置也全部加入", "加入開關、門禁等等所有裝置", "免設定的裝置全部加入",
            "是否可以全部加入", "是否能全部加入", "no problem, add all devices", "no worries, add approved devices",
            # English next to Chinese, and other verbs and word orders.
            "幫我connect all devices", "幫我add all devices", "add all devices in one pass",
            "Can you set all devices up?", "link all devices", "請add approved devices", "add all unpaired devices",
            "能不能加入所有停車場的裝置", "停車場的裝置全部加入", "add all devices including lights",
        ))
        self.check("scan", (
            "有沒有可以加入的裝置", "不知道有哪些裝置可以加入", "可不可以掃描設備？", "扫描设备",
            "會不會漏掉哪些裝置可以加入", "需不需要先掃描設備",
            # Not sure what exists is a reason to scan.
            "不確定有哪些裝置，幫我掃描", "不確定有哪些裝置可以加入", "不清楚有哪些裝置可以加入",
            # Describing devices is not removing or refusing them.
            "有哪些裝置還沒加入？", "scan for unpaired devices", "find disconnected devices",
        ))

    def test_asking_whether_to_add_is_not_a_request(self):
        # A question about adding gets help, not a proposal.
        self.check("help", (
            "要不要全部加入？", "要不要加入所有裝置", "會不會自動加入已授權裝置？", "全部加入會不會有問題？",
            "需不需要全部加入", "加不加入所有裝置有什麼差別？", "会不会自动加入？",
            "需要不需要加入所有裝置？", "加入不加入所有裝置？", "應該不應該全部加入", "是否要全部加入",
            "不確定是否該全部加入", "我不確定要不要全部加入",
            # Only the literal reply confirms, never a question or another script.
            "確不確認加入", "确认加入",
        ))

    def test_other_negations_refuse_rather_than_guess(self):
        # Pinned conservative misses: the request is refused and the user asks again.
        self.check("cancel", (
            "我不會手動設定，幫我自動加入已授權裝置", "不是只加一台，要加入所有裝置", "不得不全部加入",
            "why not add them all", "not sure what is available, scan",
            # 個別 refuses so that 這個別加 does.
            "个别加入所有设备", "個別加入所有裝置",
        ))
