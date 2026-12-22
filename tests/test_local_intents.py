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
            "cancel": ("不要加入裝置", "取消", "Don't connect all devices", "no"),
            "confirm": ("確認加入", "Confirm add!"),
            "help": ("開燈", "tell me a joke", "confirm add later", "x" * 5000),
        }.items():
            for sample in samples:
                with self.subTest(sample=sample):
                    self.assertEqual(classify(sample), label)
