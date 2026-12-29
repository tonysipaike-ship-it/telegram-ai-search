import unittest
from datetime import datetime, timezone

from index import MessageIndex, message_link


class MessageLinkTest(unittest.TestCase):
    def test_public_group(self):
        self.assertEqual(message_link(-100123, "mychan", 42),
                         "https://t.me/mychan/42")

    def test_private_supergroup(self):
        self.assertEqual(message_link(-1001234567890, None, 42),
                         "https://t.me/c/1234567890/42")


class MessageIndexTest(unittest.TestCase):
    def setUp(self):
        self.index = MessageIndex(":memory:")

    def tearDown(self):
        self.index.close()

    def add(self, chat_id=-100111, title="资源群", username=None,
            message_id=1, text="曼联比赛集锦 https://t.me/example", day=1):
        return self.index.add(
            chat_id, title, username, message_id, text,
            date=datetime(2026, 12, day, tzinfo=timezone.utc),
        )

    def test_add_and_search_across_groups(self):
        self.add()
        self.add(chat_id=-100222, title="足球群", message_id=5,
                 text="今晚曼联对桑德兰", day=2)
        self.add(chat_id=-100222, title="足球群", message_id=6,
                 text="完全无关的内容", day=3)

        results = self.index.search("曼联")
        self.assertEqual(len(results), 2)
        # Newer first within the same tier.
        self.assertEqual(results[0].chat_title, "足球群")
        self.assertEqual(results[0].link, "https://t.me/c/222/5")

    def test_phrase_matches_rank_first(self):
        self.add(message_id=1, text="曼联 和 桑德兰 分开出现", day=3)
        self.add(message_id=2, text="曼联对桑德兰全场回放", day=1)
        results = self.index.search("曼联对桑德兰")
        self.assertEqual(results[0].message_id, 2)

    def test_empty_text_not_indexed(self):
        self.assertFalse(self.add(text="   "))
        self.assertEqual(self.index.stats(), (0, 0))

    def test_reindexing_same_message_updates(self):
        self.add(text="旧内容 曼联")
        self.add(text="新内容 阿森纳")
        self.assertEqual(self.index.stats(), (1, 1))
        self.assertEqual(len(self.index.search("阿森纳")), 1)
        self.assertEqual(len(self.index.search("曼联")), 0)

    def test_stats(self):
        self.add()
        self.add(chat_id=-100222, title="另一个群", message_id=9)
        self.assertEqual(self.index.stats(), (2, 2))

    def test_no_match(self):
        self.add()
        self.assertEqual(self.index.search("不存在的词"), [])

    def test_chats_lists_groups_with_counts(self):
        self.add()
        self.add(chat_id=-100222, title="足球群", username="football",
                 message_id=5, day=2)
        chats = self.index.chats()
        self.assertEqual([c.title for c in chats], ["足球群", "资源群"])
        self.assertEqual(chats[0].username, "football")
        self.assertEqual(chats[0].message_count, 1)

    def test_remember_chat_without_messages(self):
        self.index.remember_chat(-100333, "新群", None)
        chats = self.index.chats()
        self.assertEqual(len(chats), 1)
        self.assertEqual(chats[0].message_count, 0)

    def test_forget_chat_keeps_indexed_messages(self):
        self.add()
        self.index.forget_chat(-100111)
        self.assertEqual(self.index.chats(), [])
        self.assertEqual(len(self.index.search("曼联")), 1)


if __name__ == "__main__":
    unittest.main()
