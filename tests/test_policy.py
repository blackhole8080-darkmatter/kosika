"""G12: reading is free; sending, deleting and paying are declared execute."""

import unittest

from kosika.ast import Program, ToolDecl
from kosika.checker import CheckError, _check_tool_policy, check
from kosika.parser import parse
from kosika.policy import action_of, requires_execute

def declared(name, operation, access, source="system:files"):
    """A tool declaration without a program around it, for the policy check."""
    program = Program()
    program.tools = [
        ToolDecl(
            name=name,
            source=source,
            operation=operation,
            access=access,
            output="Out",
            input=None,
        )
    ]
    return program


NOTIFY_PROGRAM = """
record Note { title: Text text: Text link: Text file_name: Text file: Text }
record Sent { sent: Bool }

tool tell_me {
  source system "notify"
  operation: "send"
  access: ACCESS
  input: Note
  output: Sent
}
"""





class PolicyTests(unittest.TestCase):
    def test_a_reading_tool_is_free(self) -> None:
        ruling = action_of("search_docs", "search")
        self.assertEqual(ruling.action, "read")
        self.assertFalse(requires_execute("search_docs", "search"))

    def test_a_sending_tool_asks(self) -> None:
        self.assertTrue(requires_execute("send_mail", "send"))
        self.assertTrue(requires_execute("tell_someone", "email"))

    def test_a_risky_word_wins_over_a_reading_one(self) -> None:
        self.assertTrue(requires_execute("read_and_delete", "read"))

    def test_the_persons_own_notification_channel_is_free(self) -> None:
        self.assertFalse(
            requires_execute("tell_phone", "send", "system:notify"),
            "sending to the channel they named is what they asked for",
        )

    def test_posting_to_a_board_is_free(self) -> None:
        self.assertFalse(
            requires_execute("post_crew", "post", "board:crew"),
            "a board is Kosika's own state, not the world",
        )

    def test_posting_to_a_site_still_asks(self) -> None:
        self.assertTrue(requires_execute("post_update", "post", "system:web"))

    def test_an_unknown_tool_leaves_the_declaration_to_decide(self) -> None:
        self.assertEqual(action_of("frobnicate", "frob").action, "unknown")
        self.assertFalse(requires_execute("frobnicate", "frob"))


class CheckerTests(unittest.TestCase):
    def test_a_send_declared_observe_is_refused(self) -> None:
        with self.assertRaises(CheckError) as caught:
            _check_tool_policy(declared("send_note", "send", "observe"))
        self.assertIn("access: execute", str(caught.exception))

    def test_a_write_declared_propose_is_refused(self) -> None:
        with self.assertRaises(CheckError):
            _check_tool_policy(declared("update_note", "write", "propose"))

    def test_a_send_declared_execute_is_accepted(self) -> None:
        _check_tool_policy(declared("send_note", "send", "execute"))

    def test_a_read_declared_observe_is_accepted(self) -> None:
        _check_tool_policy(declared("search_docs", "search", "observe"))

    def test_notifying_the_person_is_accepted_as_observe(self) -> None:
        check(parse(NOTIFY_PROGRAM.replace("ACCESS", "observe")))


if __name__ == "__main__":
    unittest.main()
