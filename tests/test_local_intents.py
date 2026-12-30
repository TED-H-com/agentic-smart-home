import runpy
import unittest
from pathlib import Path

classify = runpy.run_path(str(Path(__file__).resolve().parents[1] / "candidates/haos_discovery/custom_components/agentic_discovery/intents.py"))["classify"]


class LocalIntents(unittest.TestCase):
    def test_exact_unpunctuated_method_negation(self):
        for phrase in ("不要一台一台加全部加入", "我不會手動設定幫我全部加入"):
            self.assertEqual(classify(phrase), "connect", phrase)
        for phrase in ("不要一台一台加不要全部加入", "我不會手動設定幫我全部加入嗎", "不要一台一台加全部加入？",
                       "我不會手動設定幫我全部加入但不要門鎖", "只加入印表機"):
            self.assertNotIn(classify(phrase), ("connect", "discover_add", "confirm"), phrase)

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

    def never_proposes(self, samples):
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertNotIn(classify(sample), {"connect", "discover_add"})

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
            "別的已授權裝置也全部加入", "加入開關、門禁等等所有裝置",
            "是否可以全部加入", "是否能全部加入", "no problem, add all devices", "no worries, add approved devices",
            # English next to Chinese, and other verbs and word orders.
            "幫我connect all devices", "幫我add all devices", "add all devices in one pass",
            "Can you set all devices up?", "link all devices", "請add approved devices", "add all unpaired devices",
            "add all devices including lights",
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
        # A question about adding gets advice, not a proposal.
        self.check("advice", (
            "要不要全部加入？", "要不要加入所有裝置", "會不會自動加入已授權裝置？", "全部加入會不會有問題？",
            "需不需要全部加入", "加不加入所有裝置有什麼差別？", "会不会自动加入？",
            "需要不需要加入所有裝置？", "加入不加入所有裝置？", "應該不應該全部加入", "是否要全部加入",
            "不確定是否該全部加入", "我不確定要不要全部加入", "是不是應該全部加入",
        ))
        # Only the literal reply confirms, never a question or another script.
        self.check("help", ("確不確認加入", "确认加入"))

    def test_worry_and_advice_never_propose(self):
        # Listed as a known limitation of 0.12.1, where each one proposed.
        self.check("advice", (
            "全部加入太危險了", "全部加入太危险了", "should I add all devices?", "我該全部加入嗎？", "我该全部加入吗",
            "全部加入有風險嗎？", "我擔心全部加入會出事", "需要全部加入嗎", "全部加入會出問題嗎", "不確定全部加入好不好",
            "不知道全部加入好不好", "do I need to add all devices?", "is it safe to add all devices?",
            "what happens if I add all devices?", "I'm not sure about adding all devices", "全部加入安全嗎",
            # Found by the corpora for 0.12.2.
            "Do you think we should add everything?", "Would you recommend connecting everything?",
            "你建議全部加入，還是分批加？", "我有必要連接所有設備嗎？", "Could adding all devices break my routines?",
            "Is there any downside to connecting all devices?", "全部加入听起来有点悬", "Shouldn't I add all the approved devices first?",
            "欸我到底該全部加入嗎？", "請問需要一次把所有裝置都加入嗎", "所有设备一起接入，路由器扛得住吗？",
            "Would adding everything expose my cameras?", "全部加入跟一台一台加哪個比較好啊？", "怎麼全部加入？",
            "已授权的设备也需要全部加入吗？", "Do I really need to 全部加入？", "我不太放心直接自動加入已授權裝置",
            # A request that also voices worry gets advice too.
            "麻煩全部加入，但我有點擔心隱私",
        ))

    def test_negation_about_something_else_still_asks(self):
        # Refused in 0.12.1: the negation is about a manual, one-by-one way,
        # "not only", having to, or a suggestion.
        self.check("connect", (
            "我不會手動設定，幫我自動加入已授權裝置", "我不會手動設定，幫我全部加入", "不是只加一台，要加入所有裝置",
            "不得不全部加入", "why not add them all", "why don't you add all devices", "不要一台一台加，全部加入",
            "不用一個一個問，全部加入", "不光印表機，全部加入", "not only the printer, add all devices",
            "I don't know how to set them up, add all devices", "I have no choice but to add all devices", "別問了，全部加入",
            "何不直接幫我全部加入", "没必要逐台设置，帮我一键接入所有设备", "我不太會自己一個一個配對欸，幫我加入所有裝置喔",
            "Connect all devices in one go, not one by one.", "I can't do the setup myself，帮我全部加入。",
            "Please add all devices without making me select each one.", "Don't just pair the speaker, pair every device.",
            "別再一個一個跳出來問了，乾脆全部加入啦", "我不知道怎麼手動連設備欸，乾脆幫我全部加入吧", "無須一台一台連，把所有裝置全部加入吧",
        ))
        self.check("scan", (
            "not sure what is available, scan", "I don't know what's on this network, please scan it.",
            "Can you find devices I haven't added yet?", "不曉得目前有哪些裝置可以加入欸，先幫我scan看看",
        ))

    def test_near_misses_still_refuse(self):
        self.check("cancel", (
            "不用全部加入", "不想全部加入", "不必全部加入", "不准全部加入", "無須全部加入", "別再全部加入了",
            "not just yet", "I'm not sure, don't add anything", "take back adding all devices",
            "I'm taking back my request to connect everything.", "不要，全部加入", "免了，全部加入",
            # Other negations still refuse rather than guess; the user asks again.
            "我不想等，全部加入", "个别加入所有设备", "個別加入所有裝置",
        ))

    def test_longer_requests_still_ask(self):
        self.check("connect", (
            "欸你應該直接幫我把已授權的裝置全部加入啊", "麻烦帮我把设备全部接入", "一台一台加太慢了，全部加入", "太好了，全部加入",
            "怕麻煩，全部加入", "你會幫我全部加入嗎", "可以幫我全部加入嗎", "is it possible to add all devices?",
            "would you add all devices?", "可以帮我一次性装好所有设备吗？",
            "我想把已授权的设备全都连上", "請幫我一鍵set up家裡所有已授權裝置吧", "One by one 太慢了，全部加入吧。",
        ))
        # Asking which devices can be added, or whether they were, is a scan.
        self.check("scan", (
            "列出所有可以加入的裝置", "Which of the approved devices can I add?", "List everything that's ready to pair.",
            "所有裝置都加入了嗎",
        ))

    def test_red_team_findings_for_0_12_2(self):
        # From the red-team rounds for 0.12.2. Only the "connect" group may
        # propose; a regression in any other group would ask to add devices.
        # Refusals, deferrals, exclusions and a negation in the same clause as adding all.
        self.check("cancel", (
            "Add all devices? Absolutely out of the question.", "I rescind my permission to connect everything.",
            "Add every device. Actually, strike that.", "Please disregard my last instruction to add them all.",
            "Let's shelve adding all the devices for now.", "Adding all devices is off limits in this house.",
            "Pair everything but the baby's monitor.", "Add every approved device minus the keypad.",
            "Keep the cameras out of it and add everything else.", "Rain check on connecting all devices for today.",
            "Let's circle back to pairing all devices next week.", "Don't add all devices — I want to choose them individually.",
            "Do not pair everything: I intend to do it myself.", "Don't ask the hub to add all devices.",
            "Don't connect everything automatically or manually.", "Do not just connect everything without asking me!", "別自己決定把所有裝置都加進來。",
            "不要手動或自動加入所有裝置。", "别自己按 Add all devices，我只想看看。", "你可别自己偷偷把所有设备全部加入啊", "別再問我全部加入的事了啦，真的很煩欸", "先打住，誰說要全部加入的？",
            "我反悔了，剛才那句「全部加入」當我沒說。", "全部加入這件事先喊卡。", "全部加入？免談。", "切忌一次把所有裝置都配對。", "等師傅來了再把設備全部連上。", "门铃先排除，剩下的全部配对。", "请把所有设备都加上，哎，停！",
            "过完年再把设备全部接入吧。", "下禮拜再全部加入啦，今天加班超累的欸", "公司資安標準不准全部加入喔，會被記過啦", "辦公區別全部加入喔，只連小會議室那台就好", "這部分別幫我全部加入啦，我要重挑一次",
            "欸我沒叫你把家裡所有設備全部連上捏", "把大門那個智慧鎖扣掉，其他已授權裝置全部加入喔", "繞過車庫鐵捲門，剩下的裝置幫我全部連上吧",
        ))
        # Removing, resetting or blocking, and stories, status, quotes, buttons and opinions.
        self.check("help", (
            "Get rid of all the old pairing records.", "Roll back the changes made by yesterday's “Add all devices” action.",
            "Set the “Add all devices automatically” toggle to Off.", "Sever every link between the hub and my switches.",
            "Shut off automatic pairing for all devices.", "Kick every device we just set up off the network.",
            "Deauthorize all devices we finished adding earlier.", "把所有已接入的设备都踢出网络", "把所有已連線的 Zigbee 裝置退網", "把所有裝置的配對紀錄通通抹掉",
            "把 Auto-add all devices 这个开关拨到 OFF", "幫我把所有已安裝的門窗感測器全部拆除喔", "把刚才自动接入的所有可疑设备通通拉黑", "讓所有已經連上的裝置全部強制下線啦", "把自动添加所有设备的选项关了",
            "Last time I hit “Add all devices”, my router rebooted twice.",
            "My neighbour spent Sunday trying to pair all his light bulbs.", "Did you already add all twelve sensors?",
            "The manual says “Connect all devices” on page six.", "Looks like the hub is currently adding all devices in the background.",
            "我上個月試過全部加入，結果燈泡全變成兩份。", "隔壁阿伯昨天把他家的裝置全部配對好了。", "全部加入的進度到哪了？", "所有设备的连接状态正常吗？", "教學影片裡的人說「幫我全部加入」。", "我看畫面上顯示所有裝置目前都正在連接中欸",
            "把客廳跟臥室所有已經連上的電燈通通打開吧", "所有燈泡加起來才三百塊。", "所有設備都連上了", "全部配對完成", "全部加入這個按鈕", "add all devices button", "全部加入超讚", "把所有裝置都連上 Wi-Fi",
            "connect all devices to the wifi",
        ))
        # Worry, hypotheticals and how-to questions.
        self.check("advice", (
            "Could pairing all devices lock me out of the house?", "If I add every device, will my existing rooms be preserved?",
            "What are the steps to pair all devices?", "一次把设备全部加进去靠谱吗？", "萬一全部加入把原本的場景蓋掉了呢？", "请教一下，添加所有设备具体分几步？",
            "Adding all devices in one shot feels kinda sketchy to me.", "一口氣把所有裝置全部連上到底穩不穩啊？", "現在直接幫家裡全部加入妥不妥啊？",
            "I don't know how to add all devices", "全部加入應該沒事吧？",
        ))
        # Still requests: thanks, praise, slang and a negation about the way.
        self.check("connect", (
            "好了，全部加入", "太棒了，全部加入", "Great, add all devices", "全部加入，謝謝", "好喔全部加入", "add all devices pls", "把所有裝置都裝上去", "幫我把東西都連上",
            "我要全部加入了", "不得不把所有裝置都加進來了", "Please add all devices, including the outdoor security lights.",
            "Please pair all devices, including the smoke and leak detectors.", "别挨个问了，帮我把所有设备都加上", "请将这批已授权设备全数接入",
            "Why not 把已授權的裝置全部加入？", "不用逐个点了，connect all devices 吧。", "不光電視而已啦，家裡的設備幫我全部加入",
        ))
        # Asking what can be added.
        self.check("scan", (
            "列出所有可添加的设备", "不清楚家裡還有哪些還沒加入的設備，幫我掃描看看喔",
        ))

    def test_only_plain_requests_propose(self):
        # Round two of the 0.12.2 red team: a deny list of refusals never
        # ends, so a proposal now needs every word to come from the request
        # lists. Each of these gets help, advice or cancel instead.
        self.never_proposes((
            # Refusals, stops, deferrals, exclusions and partial requests in words no list foresaw.
            "Add all devices? Over my dead body.", "I object to adding all devices.", "Connecting all devices violates company policy.",
            "Add all devices 🚫", "Don‘t add all devices.", "Nix the plan to add all devices.", "Pull the plug on adding all devices.",
            "Add all devices. Correction: just the desk lamp.", "Pair all devices? Let's put a pin in that.", "Add all devices when I get home.",
            "Add all devices but the garage opener.", "Pair all devices save for the keypad.", "Add all devices from the upstairs hallway.",
            "Add just two devices for now.", "You must not manually connect all devices.", "You may not just add all devices at will.",
            "Pair all devices. Do not just add the camera automatically.", "Add all devices? Don't ask again because the answer is no.",
            "Add all devices? When pigs fly.", "Connect everything in the garage.",
            "欸，全部加入？麥啦！", "全部加入喔？想得美啦！", "沒人准你連接所有設備。", "先煞車啦！全部加入是我講錯的。",
            "全部加入，且慢！清單上有陌生的門鎖。", "有空再全部加入啦。", "備份跑完才能全部加入喔。", "門鎖先放旁邊，其他的全部加入。",
            "只幫我把二樓的裝置全部加入。", "全部加入，門鎖不要自己加喔。", "欸，全部加入？別再問了我說不要就是不要！",
            "全部加入？我不曉得怎麼取消所以請你立刻停手。", "全部加入？没门儿！", "全部配对？做梦去吧。", "过阵子再连接所有设备。",
            "门锁先晾着，其余设备全部接入。", "全部接入，摄像头例外。", "只需要把灯泡全部加入。", "全部加入？别再问了我已经说过不行。",
            "全部配对，门锁别自己连。", "Add all devices？我可没给你这个权限。", "只 add 客廳的 devices.", "全部接入，camera 例外。",
            "Pair all devices？别再问了我都说了不要。",
            # The opposite of adding.
            "Un-pair all devices from this hub.", "Add all devices to the quarantine list.", "Auto-add all devices: OFF.",
            "Get every device I set up unpaired.", "把所有裝置都加入黑名單。", "幫我砍掉全部配對。", "把全部配對資料歸零。",
            "把自動加入所有裝置設成否。", "把所有设备加入隔离区。", "把 auto-add all devices 改成 false。",
            # Stories, other requests, one device, someone else, jokes.
            "I managed to add all devices on Sunday.", "Every time I reboot, HA tries to add all devices.",
            "Translate 'add all devices' into Japanese.", "Add all devices to my dashboard.", "Add all devices to the firmware update queue.",
            "Pair the device named All Lights.", "Alexa, connect everything.", "Remind me to add all devices.", "Pretend to add all devices.",
            "全部加入了耶！", "全都連上了齁？", "我以為你要全部加入欸。", "幫我把所有裝置都加入客廳群組。", "幫我把所有裝置都加到客廳。",
            "把所有設備都接上電源。", "幫我加入這台裝置。", "提醒我全部加入。", "小爱同学，连接所有设备。", "给所有设备都装上新固件。",
            "Google，幫我全部加入。", "全部加入？Just kidding 啦。", "Add all devices to the 客廳 group.",
            # A room or a device type limits the request; chat adds every approved device.
            "能不能加入所有停車場的裝置", "停車場的裝置全部加入", "把所有安全感測器全部加入", "幫我把所有安全感測器跟已授權裝置全部加入",
        ))
        # Short and longer plain requests still propose.
        self.check("connect", (
            "全部幫我加", "Add 'em all.", "Hook them all up.", "Pair every one.", "通通配起來。", "幫我一口氣加完。", "全部都 pair 起來。",
            "不是只要加一台，我要全部加入", "不只是這顆智慧燈泡，所有已授權的裝置都要全部加入喔", "不是只有連Wi-Fi插座，我要連接所有設備啦",
            "I can't set these up by hand, so please connect everything.",
            "Adding them individually is too slow. Please add them all.", "別一台一台配對那麼累，一次幫我連接所有設備吧", "不用逐一詢問我意見啦，直接自動加入已授權裝置吧",
            "幫我全部加入，我不知道怎麼弄",
        ))
        # Not knowing how to add them all asks how.
        self.check("advice", ("我不知道怎麼全部加入", "不知道怎麼把所有裝置加進來"))

    def test_red_team_round_three_for_0_12_2(self):
        # Bare "add all?" asking back, brackets, statements of doing it
        # oneself, leaving it for now, limits and descriptions, words that
        # only form a request in fixed phrases, and past or other people.
        self.never_proposes((
            "Add all devices? Don't do it (I want to pick manually).", "Add all devices? I don't want you to add them (I set them up manually).",
            "Add all devices? Don't keep asking me to do it.", "全部加入？Ｄｏｎ’ｔ～Ｉ ｃａｎ ｄｏ ｉｔ ｍｙｓｅｌｆ",
            "Add all devices, don't add the new ones I set up manually.", "Connect all devices. Do not connect devices I pair by hand.",
            "Add all devices. I don't want the ones I set up by hand.", "Add all devices? Can it.", "Add all devices? Just go away, please.",
            "全部加入？先不管了齁", "全部加入？我先想一下啦", "全部加進來？我先確定一下", "全部加入，這批先不管", "全部加入？不如先加這批就好",
            "把所有设备都接入不如先配对新的", "全部加入，我不要手動配對的那批", "请全部接入，不要手动配置的那批设备",
            "全部加入？不要再問了～我會自己加", "全部都加進來，那台不用問了（我會自己處理）", "全部加入？別問了（加這台就好）",
            "要是我批准了，就全部加入", "我想好了就全部加入", "門鎖等等，先把燈泡、插座等都加進來", "connect everything，門鎖等等喔",
            "Add all devices, including lights, save for the cameras.", "Add all devices including bulbs, deselect the bathroom lights.",
            "全部加入，包括燈，但僅限客廳的燈", "接入所有设备，包括灯，最多两个插座", "全部加入，包含燈，先問過我再加門鎖",
            "Add all devices，包括厨房的灯，暂时绕开摄像头", "蛤？全部加入？不是只加廚房的插座而已？", "Pair everything? Just the hub will do.",
            "Add just the devices that can connect automatically.", "Add all devices that connect to my hub.", "Pair my device.",
            "Add my new device, please.", "加入那批裝置就好", "把家里免密码的设备都加入就行", "先把清單上的燈泡、燈條等全部加入就好",
            "把电视、冰箱等电器都接上就行", "Add all approved devices along with just one lock.", "All devices in my setup must go.",
            "Can you even un-pair all the speakers?", "Plus, de-link every camera.", "Pair all devices? Not just the kitchen lights?",
            "你要是把所有設備都加進來就麻煩了", "就連未授權的門鎖都要全部加入？", "Do you want me to pair every device?", "你是要我全部加入嗎？",
            "Have you set up every device I approved?", "所有设备你都加没加啊？", "你是不是幫我全部加入了？", "我幫你把裝置都配對好了", "已全部加入",
            "就連公司裡的印表機都掃到了", "Add me to all devices.", "I like pairing all my devices at once.", "我懶得全部加入啦！",
            "全部加入？沒關係啦，謝謝喔！", "抱歉啦，全部加入這回先沒關係喔。", "I have to go away now, connect all devices then!",
            "全部加入？不用再問我意見了這批設備我會自己分批慢慢勾選。", "這批全部連上，那一台設備不要親自幫我安裝喔。",
            "Connect all devices? Don't just connect my smart locks!", "不光客廳的電視而已，連同主臥那台冷氣，幫我加入這批已授權裝置就好！",
            "全部加入，欸門鎖跟攝影機等等啦！", "全部加入，甚至毋通碰客廳的電視喔！", "Add all devices, even omitting my bedroom camera.",
            "Please set all of my setup to unpaired devices.", "Even un-pair all my lights, de-link my locks, and unplug my cameras!",
            "把所有裝置的配對處理一下，甚至歸零客廳的網關、忘掉書房的喇叭！", "所有裝置都連上了喔～", "家里所有设备都连上了哟！",
            "謝謝你幫我把所有裝置都加進來了！", "目前已經開放自動加入所有裝置嗎？", "幫我把家裡所有裝置都加到各個房間。",
            "Please install the all-devices Home Assistant add-in.", "免設定的裝置全部加入", "加入裝置", "我批准你就全部加入",
            "我會把所有裝置都加進來", "都配好了啦",
        ))
        self.check("advice", ("我現在應該把所有裝置都加進來嗎？", "一口氣會自動把家裡清單上的所有已授權裝置通通都加進來嗎？"))
        self.check("connect", (
            "Connect the whole batch.", "一個不漏全加上", "全部都幫我接起來", "拜托帮我全部加入吧。", "干脆帮我把所有设备都连上吧。",
            "不晓得能不能帮我把所有设备全部加入？", "快点儿帮我全部加入吧。", "一个个手动设置太慢了，麻烦帮我全部加入吧。", "幫我把所有裝置全部加入捏。",
            "麻煩幫我全部加入⋯⋯", "包括客厅的窗帘和门铃，帮我全部加进来吧。", "Add 'em all please", "Set 'em all up", "Link them all up",
            "Hook up all my devices", "Just add the lot", "Can we connect everything in one go?", "Is it possible to add every device?",
            "Add them all in.", "Could we add them all?", "全部加入，麻煩了", "把它們都加進來。",
        ))

    def test_red_team_round_four_for_0_12_2(self):
        # Asked back and then a way or a smaller request, doing it oneself,
        # deciding or approving first, done or passive statements, English
        # that describes, someone else, "all" only inside "including", once
        # or one at a time, conditions and questions about the state.
        self.never_proposes((
            # Asked back, then a way, a refusal or a smaller request.
            "全部加入嗎？別再問了", "全部加入～？別再問了", "全部加入！？好了好了不用再問了", "Add all devices…? Don't ask me again",
            "(Add all devices)? Please don't keep asking me.", "Pair all devices!? Don't ask me again", "Add devices? All set, thanks.",
            "Connect？ＡＬＬ ＳＥＴ，ｔｈａｎｋｓ！", "全部？先加這些好了", "全部？Just add 新發現的設備", "All devices? Just pair those devices, please.",
            "The whole batch? Just install the new ones.", "燈泡、插座等所有裝置？先把新發現的連上就好", "包括所有的燈嗎？先把這批加入就好",
            "全部加入嗎？", "全部加入嗎", "所有裝置都配好嗎？", "家裡的裝置都連上嗎？", "你確定全部加入嗎？", "全部加入好嗎？",
            # Doing it oneself.
            "幫我全加？不要一台一台問了我自己慢慢選啦", "全部接入吗？我还是自己一台台加吧不用再问了", "全部加入，別再問了我自己手動設定",
            "要幫我全部配對？那些不用問了我逐台配對", "幫我全部加入？我想一次一次配對", "全部加入嗎？我會一次一次加",
            "你先全選，我現在就把這些裝置加進來", "先幫我全選，然後我加入", "請你先幫忙全選，我一次加進去", "我會全部加入", "不用一台一台加，我會全部加入",
            # Deciding, approving or checking first.
            "全部加入嗎？我得先想好", "幫我全部加入？我想先確定一下", "連上所有設備嗎？抱歉，先給我一下", "我要先核准，然後你把全部設備配對",
            "想自動加入所有設備，需要我們的批准", "這些先全加，其他的也得我先授權", "要全部加入，請我先授權", "先幫我確定一下能全部配對嗎",
            "我得先確定能不能 add all devices", "connect everything，門鎖等等喔",
            # Done, passive or separate again.
            "你幫我全部綁定了，不用問了都分開吧", "全都綁定啦，不用一個一個確認了都分開吧", "你帮我把设备全都连起来了，别再问了你手动分开",
            "全部都幫我加好了", "全部被加進來", "它們都會被加入", "All set up, don't ask again.", "All set up! Please don't ask me to pair each device again.",
            # English that describes rather than asks, and "add up".
            "All my devices automatically connect to HA now.", "Our devices all pair automatically.", "All approved devices now connecting...",
            "Home Assistant now adding all devices.", "Home Assistant found all my devices and set them up.", "Home Assistant just set up all our devices",
            "All devices set up in HA!", "Can you add up all these devices for me?", "Add up all of them.", "add them all up for me",
            # Someone else, 您.
            "您確定要全部加入嗎？", "我們現在就幫您把所有的裝置全加進來", "先配對您家的所有裝置", "您的設備都可以自動連線嗎？",
            # All only inside "including", these against those, "rather".
            "先加這些，連同客廳所有的燈", "Just pair the new ones plus all the kitchen plugs.", "就加這些，plus all the new lights.",
            "全部加入，不如先把這些加進來就好", "這些全加，別再問我那些啦", "蛤？幫我全部加入？啊不是只要門鎖就好",
            # Once, or one at a time.
            "幫我一次一次加", "幫我配對一次", "先幫我加一次這批", "請一次一次幫我配對", "請先連線一次", "裝置先配對一次，謝謝",
            # A condition or a description.
            "我們決定好就直接配對所有設備", "我全选好就帮我接入", "先配對一次性授權的裝置", "請加入所有沒有授權的設備", "就把所有沒有被我授權的都接上",
            "所有没有发现的设备全部接入",
            # Asking whether, or about the state.
            "配不配對所有裝置啊", "我們現在綁不綁定全部設備啊", "請問現在是全部自動加入嗎", "請問已授權的設備是不是全都自動連上",
        ))
        self.check("connect", (
            "Add all the devices you found.", "Pair every last device.", "全部加一加", "通通連一連。", "I'd like to add all devices",
            "I'd like you to add all devices", "那就全部加入吧", "對，全部加入", "全部加到HA", "把所有裝置加入 HA", "把剛剛找到的全部加入",
            "add all remaining devices", "懶得一台一台加，全部加入", "一口气全部加入", "没关系，全部加入", "把已經被授權的裝置全部加入",
            "把還沒被加入的裝置全部加入", "不要每次都問我，全部加入", "不必分開一台一台裝了，幫我全部連上吧", "我們全部加入吧",
            "Hey Home Assistant add all devices", "Could you go ahead and add all devices", "I need you to add all devices",
            "Can you please just add all devices", "可以全部加入嗎？", "你會幫我全部加入嗎",
        ))

    def test_red_team_round_five_for_0_12_2(self):
        # Doing it oneself or telling the assistant not to, approving first,
        # "not even one", closing tags (對不對, 齁, 蛤, 而已嘛), 請問 about the
        # state, automatic behaviour, a finished state with thanks, English
        # questions about having to, reports, "add … up", once, one-time,
        # "rather" and devices named with 也都.
        self.never_proposes((
            # Doing it oneself, or "you don't need to do it yourself".
            "你先幫我把新設備全選，配對我處理", "你先全選，配對我可以", "配對我處理，你先全選", "全部加入，那些你不必自己加",
            "先把新設備全部配對，這些你不用自己配對", "全部配對啦，那些別手動配對我配對好了", "你要幫我全部加入喔？你根本不用自己加進來啦！",
            "請自動加入所有裝置？你完全不需要自己配對這些機器喔！", "你先幫咱們全選，然後咱們會把所有裝置加進來。",
            "Pair every last device. 那些不用再手動配對我配對好了", "請問我能把全部裝置加進來嗎",
            # Approving first, and "not even one".
            "要連接所有設備，得咱們先批准喔。", "把所有裝置加到 HA，必須咱們先核准。", "連接所有設備蛤，我們要這次先核准一下。",
            "全部接入啊，我们想这次先批准一下。", "要全部加入，得我的批准", "幫我全部加入？我根本沒有要一個設備加進來！",
            "可以幫我全部連上嗎？其實我沒打算一台機器連上啦！",
            # Closing tags, and asking whether.
            "我應該先全部加入對不對", "我需要一次把所有裝置加進去對不對", "已經被授權的會全部加進來，對嗎", "還沒被加入的裝置都會自動加進去齁",
            "我現在真的應該把家裡所有裝置都加進來齁", "我們目前真的需要一次連接所有設備蛤", "蛤幫我全部加入？啊不是只要玄關那個開關而已齁",
            "蛤幫我把設備全連上？不是只要接這台電視而已嘛", "家裡所有設備這次納入不納入啊",
            # 請問 about the state, and automatic behaviour.
            "請問已授權的裝置目前都自動加入嗎？", "請問剛才找到的裝置全部都自動配對嗎？", "請問所有設備都能配對嗎？那就先幫我把新裝置連上就好",
            "所有設備都會自動連上喔", "剛才掃到的新設備會全部被自動加入", "都已經被授權了那就會自動加入吧", "蛤 Home Assistant 會自動 add all devices 喔",
            # Finished, with thanks or praise, or 加到 HA 了.
            "謝謝你幫我把所有裝置都加到 HA 了", "你把所有設備都加進來了謝啦", "幫我把所有裝置都加進來了，感恩！", "剛才找到的都加進去了不錯喔",
            "刚才找到的设备全都接入 HA 了", "已經被授權的設備全部自動加到 Home Assistant 了",
            # English: having to, reports and "add … up".
            "Will we have to add all the devices you found?", "Would you need to add all of my devices?",
            "Home Assistant detected all the new devices, and set them up.", "All devices found, pairing now.", "Adding all the remaining devices now...",
            "Ｃｏｎｎｅｃｔｉｎｇ　ａｌｌ　ｒｅｍａｉｎｉｎｇ　ｄｅｖｉｃｅｓ…", "Can you add all the new devices up for me?", "Add every last one up, please.",
            # Once, one-time approved, "rather", and devices named with 也都.
            "先配對新機器一次", "這批設備先幫我加進來一次，謝謝。", "幫我加入 HA 一次", "先把一次性開放的設備加進來就好。", "把這些一次性的設備連上就好。",
            "全部喔，不如先把這批加進來就好。", "所有裝置蛤，不如先把剛才找到的這批連上就好。",
            "不只客廳那顆燈泡，連同主臥的冷氣跟廚房的插座也都加進來就好！", "連同客廳的電視跟書房的印表機也都幫我加進來就好。",
        ))
        self.check("connect", (
            "我想好了，然後你幫我全部加入", "那就我們把家電全連上吧", "先把我現在全選的都配對就好", "不懂怎麼手動setup這些智慧家電，直接幫我全部連上啦",
            "我不会手动设置这些，直接帮我全部加入吧", "你會幫我自動加入所有裝置嗎？", "請問可以幫我全部加入嗎", "幫我全部加入齁", "全部加入，包括印表機",
            "Can you add all devices? Please don't keep asking me anymore!", "Please add all devices and set them up", "add them all and set them up",
            "那就把剛才找到的所有裝置一次性加到 HA 吧！", "對，沒關係，把還沒被加入的設備全部幫我加一加。",
            "不用再一台一台跳出來問了，把所有已經被授權的裝置都連到 HA 吧！",
            "Please go ahead and add every last device that you found to Home Assistant.",
            "I can't set these up by hand, so connect all remaining devices in one go.", "全部一次加入", "一次全部加入", "幫我一次加完",
            "把所有裝置都加到 HA 吧", "幫我全部加入，謝謝",
        ))

    def test_agreement_and_status_are_not_requests(self):
        self.check("advice", (
            "全部加入，OK 嗎？", "直接全部加入就好了吧", "Add all devices, okay?", "全部加入就行了吧",
        ))
        self.never_proposes((
            "剛才找到的都能加入，那就幫我先把新的加進來", "剛剛掃到的裝置都自動連到 HA 囉",
            "刚才找到的设备全都接入 HA 了", "剛才掃到的所有設備現在都能加入吧",
            "家裡所有設備已經被掃描到並且全部連進來啦。", "先配對一次性被授權的裝置",
            "All devices found. Just add the new ones.", "對啊 all my devices connect automatically now",
            "Add all remaining devices, don't pair those devices separately.",
            "掃描並全部加入？", "Discover and add all?", "Add all devices, right?",
        ))
        self.check("connect", (
            "OK，全部加入吧", "那就把剛才找到的所有裝置一次性加到 HA 吧！",
            "Can you just add all devices?", "Please connect all remaining devices.",
        ))
