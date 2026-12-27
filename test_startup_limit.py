import unittest
from unittest.mock import patch

from startup_limit import check_restarts, events


class RestartLimitTests(unittest.TestCase):
    @patch('startup_limit.Path.write_text')
    @patch.object(events, 'EvtNext')
    @patch.object(events, 'EvtQuery')
    def test_sixth_exit_blocks_only_the_affected_role(self, query, read, write):
        read.side_effect = [[1, 2], [3, 4, 5, 6], [1, 2, 3, 4, 5], []]
        with self.assertRaises(SystemExit) as stopped:
            check_restarts('Gateway', '.')
        self.assertEqual(stopped.exception.code, 75)
        check_restarts('Router', '.')
        gateway, router = (c.args[2] for c in query.call_args_list)
        self.assertIn("StartGateway'", gateway)
        self.assertIn("ResultCode']='0'", gateway)
        self.assertIn("StartRouter'", router)
        self.assertNotIn("ResultCode']='0'", router)
        for expression in gateway, router:
            self.assertIn('4294967295', expression)
            self.assertNotIn('2147943691', expression)
            self.assertNotIn("ResultCode']='75'", expression)
        write.assert_called_once()

    @patch('startup_limit.Path.write_text')
    @patch.object(events, 'EvtQuery', side_effect=events.error(15007, 'EvtQuery', 'Channel not found'))
    def test_unavailable_event_log_does_not_disable_logon(self, query, write):
        check_restarts('Gateway', '.')
        write.assert_called_once()
