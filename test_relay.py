import unittest

from index import KnownChat
from relay import format_chats, is_owner, owner_user_id, parse_send_text, resolve_chat

CHATS = [
    KnownChat(-100111, "资源群", None, 12, "2026-12-29T00:00:00+00:00"),
    KnownChat(-100222, "足球群", "football", 3, "2026-12-28T00:00:00+00:00"),
]


class OwnerTest(unittest.TestCase):
    def test_owner_parsing(self):
        self.assertEqual(owner_user_id({"OWNER_USER_ID": " 12345 "}), 12345)
        self.assertIsNone(owner_user_id({}))
        self.assertIsNone(owner_user_id({"OWNER_USER_ID": "@someone"}))

    def test_only_owner_passes(self):
        env = {"OWNER_USER_ID": "12345"}
        self.assertTrue(is_owner(12345, env))
        self.assertFalse(is_owner(99999, env))
        self.assertFalse(is_owner(12345, {}))  # relay disabled until set


class ParseSendTest(unittest.TestCase):
    def test_number_and_body(self):
        self.assertEqual(parse_send_text("/send 2 大家好 今晚有球"),
                         ("2", "大家好 今晚有球"))

    def test_body_keeps_line_breaks(self):
        self.assertEqual(parse_send_text("/send @football 第一行\n第二行"),
                         ("@football", "第一行\n第二行"))

    def test_bot_suffix_command(self):
        self.assertEqual(parse_send_text("/send@AIJisou_Search_Bot 1 hi"),
                         ("1", "hi"))

    def test_incomplete(self):
        self.assertIsNone(parse_send_text("/send"))
        self.assertIsNone(parse_send_text("/send 2"))
        self.assertIsNone(parse_send_text("hello"))


class ResolveChatTest(unittest.TestCase):
    def test_by_number(self):
        self.assertEqual(resolve_chat("1", CHATS).title, "资源群")
        self.assertIsNone(resolve_chat("3", CHATS))
        self.assertIsNone(resolve_chat("0", CHATS))

    def test_by_username_case_insensitive(self):
        self.assertEqual(resolve_chat("@Football", CHATS).title, "足球群")
        self.assertIsNone(resolve_chat("@nope", CHATS))

    def test_by_exact_title(self):
        self.assertEqual(resolve_chat("资源群", CHATS).chat_id, -100111)


class FormatChatsTest(unittest.TestCase):
    def test_numbered_list(self):
        text = format_chats(CHATS)
        self.assertIn("1. 资源群", text)
        self.assertIn("2. 足球群 @football", text)

    def test_empty_explains_how_to_register(self):
        self.assertIn("拉进群", format_chats([]))


if __name__ == "__main__":
    unittest.main()
