"""Focused shared-tool tests; Remote MCP transport is exercised by test_agent_connection."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proposal_app import coach_mcp as mcp, skill_distribution


class TeachingToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, PROPOSAL_CLIENT_DIR=self.tmp.name)
        env.start()
        self.addCleanup(env.stop)
        with patch.object(skill_distribution, 'build_opener') as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = skill_distribution.bundle()
            skill = skill_distribution.install(self.tmp.name, 'http://localhost:8765')
        lessons = patch.dict(mcp.LESSONS, {'coach': skill / 'SKILL.md'})
        lessons.start()
        self.addCleanup(lessons.stop)
        self.client = mcp.Client(mcp.DEFAULT_SERVER, 'test-token', 'student')

    def test_relaunch_recovers_ambiguous_write_without_losing_identity_or_version(self):
        original = {'request_id': 'work-1', 'version': 4, 'requirement_version': 1,
                    'confirmed': True, 'data': {'reason': '我想知道哪条路线更准时'}}
        path = '/api/projects/1/progress'
        with patch.object(self.client, 'request', side_effect=mcp.Offline('断开')):
            with self.assertRaisesRegex(mcp.ToolError, 'work-1'):
                self.client.write(path, original)
        other = mcp.Client(mcp.DEFAULT_SERVER, 'different-token', 'student2')
        self.assertEqual(other.pending(), [])
        with self.assertRaises(mcp.ToolError):
            other.retry('work-1')
        recovered = mcp.Client(mcp.DEFAULT_SERVER, 'renewed-token', 'student')
        self.assertEqual(recovered.pending()[0]['request_id'], 'work-1')
        with self.assertRaisesRegex(mcp.ToolError, '另一份小结'):
            recovered.write(path, {**original, 'version': 5})
        with patch.object(recovered, 'request', return_value={'result_id': 'R9'}) as send:
            self.assertEqual(recovered.retry('work-1'), {'result_id': 'R9'})
            send.assert_called_once_with(path, original, research_session_id='')
        self.assertEqual(recovered.pending(), [])

    def test_unconfirmed_write_and_cross_project_file_are_blocked_before_transfer(self):
        args = {'request_id': 'n', 'project_id': 'P', 'step': 2, 'complete': True,
                'workflow_version': 'tanyue-v1', 'version': 1, 'requirement_version': 1,
                'confirmed': False, 'data': {}}
        with patch.object(mcp.Client, 'load', return_value=self.client):
            with self.assertRaisesRegex(mcp.ToolError, '导师只能保存草稿'):
                mcp.run_tool('proposal_submit', args)
            with patch.object(self.client, 'request', return_value={'files': []}) as read:
                with self.assertRaisesRegex(mcp.ToolError, '材料编号'):
                    mcp.run_tool('proposal_open_material', {'project_id': 'P', 'file_id': 'another'})
                read.assert_called_once_with('/api/projects/P')

    def test_bootstrap_rule_is_available_to_shared_tool_adapter(self):
        self.assertIn('连接 Bootstrap', mcp.run_tool('proposal_guide', {}))


if __name__ == '__main__':
    unittest.main()
