"""The GitHub reads and the merge call, with GitHub faked at the HTTP boundary.

The token is a visibly fake value. Every error is checked not to hold it.
"""
from __future__ import annotations

import asyncio
import json
from unittest import TestCase, mock

import httpx

from workspaces import github
from workspaces.github import (
    GitHubError, HeadMoved, MergeOutcomeUnknown, NotMergeable,
)

TOKEN = 'ghp_FAKE0123456789'
SHA = 'a' * 40


class _Base(TestCase):
    def setUp(self):
        self.requests = []
        self.reply = lambda request: httpx.Response(200, json={})

        def handler(request):
            self.requests.append(request)
            return self.reply(request)

        def client():
            return httpx.AsyncClient(transport=httpx.MockTransport(handler),
                                     follow_redirects=True)

        patch = mock.patch('workflow_backend.httpclient.shared_client', client)
        patch.start()
        self.addCleanup(patch.stop)

    def answer(self, *args, **kwargs):
        self.reply = lambda request: httpx.Response(*args, **kwargs)

    def fail_with(self, exc_type):
        def reply(request):
            raise exc_type(f'boom {TOKEN}', request=request)
        self.reply = reply

    def run_(self, coro):
        return asyncio.run(coro)

    def refused(self, coro, kind=GitHubError):
        with self.assertRaises(kind) as caught:
            self.run_(coro)
        self.assertNotIn(TOKEN, str(caught.exception))
        return str(caught.exception)


def _pull(**over):
    data = {
        'state': 'open', 'merged': False, 'merge_commit_sha': 'b' * 40,
        'head': {'sha': SHA, 'ref': 'feature/x'},
        'base': {'sha': 'c' * 40, 'ref': 'main'},
        'mergeable': None, 'mergeable_state': 'unknown',
        'html_url': 'https://github.com/acme/api/pull/3',
    }
    data.update(over)
    return data


class GetPullTests(_Base):
    def get(self):
        return github.get_pull(TOKEN, 'acme', 'api', 3)

    def test_returns_the_fields_and_a_null_mergeable_without_polling(self):
        self.answer(200, json=_pull())
        self.assertEqual(self.run_(self.get()), {
            'state': 'open', 'merged': False, 'merged_sha': None,
            'head_sha': SHA, 'head_ref': 'feature/x', 'base_ref': 'main',
            'base_sha': 'c' * 40, 'mergeable': None, 'mergeable_state': 'unknown',
            'url': 'https://github.com/acme/api/pull/3',
        })
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0].headers['authorization'], f'Bearer {TOKEN}')

    def test_merged_sha_is_given_only_when_merged(self):
        self.answer(200, json=_pull(merged=True, state='closed'))
        self.assertEqual(self.run_(self.get())['merged_sha'], 'b' * 40)

    def test_an_answer_without_a_head_is_refused(self):
        self.answer(200, json=_pull(head=None))
        self.refused(self.get())

    def test_a_refusal_is_redacted(self):
        self.answer(403, json={'message': f'bad token {TOKEN}'})
        self.assertIn('403', self.refused(self.get()))

    def test_an_unreachable_github(self):
        self.fail_with(httpx.ConnectError)
        self.assertIn('could not be reached', self.refused(self.get()))

    def test_a_token_that_cannot_be_sent_is_not_quoted(self):
        with self.assertRaises(GitHubError) as caught:
            self.run_(github.get_pull('ghp_FAKE\u00e9', 'acme', 'api', 3))
        self.assertNotIn('ghp_FAKE', str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    def test_a_bad_number_sends_nothing(self):
        for number in [0, -1, '3', True, '3/../..']:
            self.refused(github.get_pull(TOKEN, 'acme', 'api', number))
        self.assertEqual(self.requests, [])


class CompareTests(_Base):
    def compare(self, base='main', head=SHA):
        return github.compare(TOKEN, 'acme', 'api', base, head)

    def test_returns_the_diff(self):
        self.answer(200, content=b'diff --git a/x b/x\r\n')
        self.assertEqual(self.run_(self.compare('release/1')), 'diff --git a/x b/x\r\n')
        request = self.requests[0]
        self.assertEqual(request.headers['accept'], 'application/vnd.github.diff')
        self.assertEqual(request.url.path, f'/repos/acme/api/compare/release/1...{SHA}')

    def test_the_cap_is_exact_and_nothing_is_truncated(self):
        self.answer(200, content=b'x' * github.MAX_DIFF_BYTES)
        self.assertEqual(len(self.run_(self.compare())), github.MAX_DIFF_BYTES)
        self.answer(200, content=b'x' * (github.MAX_DIFF_BYTES + 1))
        self.assertIn('too large', self.refused(self.compare()))

    def test_a_redirect_is_not_followed(self):
        self.answer(302, headers={'location': 'https://evil.example/diff'})
        self.refused(self.compare())
        self.assertEqual([r.url.host for r in self.requests], ['api.github.com'])

    def test_a_refusal_is_redacted(self):
        self.answer(406, json={'message': f'diff too big {TOKEN}'})
        self.assertIn('406', self.refused(self.compare()))

    def test_hostile_refs_send_nothing(self):
        for ref in ['', 'a..b', '../x', 'a//b', '.']:
            self.refused(self.compare(base=ref))
        self.assertEqual(self.requests, [])


class ReadFileTests(_Base):
    def read(self, path='src/a b#?.py', ref=SHA):
        return github.read_file(TOKEN, 'acme', 'api', path, ref)

    def test_reads_raw_content_at_the_sha_with_quoted_segments(self):
        self.answer(200, content='h\u00e9\n'.encode(),
                    headers={'content-type': 'application/vnd.github.raw+json'})
        self.assertEqual(self.run_(self.read()), 'h\u00e9\n')
        url = str(self.requests[0].url)
        self.assertIn('/contents/src/a%20b%23%3F.py?ref=' + SHA, url)

    def test_missing_is_none(self):
        self.answer(404, json={'message': 'Not Found'})
        self.assertIsNone(self.run_(self.read()))

    def test_too_large_not_utf8_and_a_folder_are_refused(self):
        self.answer(200, content=b'x' * (github.MAX_FILE_BYTES + 1))
        self.assertIn('too large', self.refused(self.read()))
        self.answer(200, content=b'\xff\xfe\x00')
        self.assertIn('UTF-8', self.refused(self.read()))
        self.answer(200, json=[{'name': 'x'}])
        self.assertIn('not a file', self.refused(self.read()))

    def test_other_statuses_are_errors(self):
        self.answer(500, json={'message': TOKEN})
        self.refused(self.read())

    def test_hostile_paths_and_refs_send_nothing(self):
        for path in ['../secrets', 'a/../../b', 'a/..', '..', './a', '/a', 'a//b', '']:
            self.refused(self.read(path=path))
        self.refused(self.read(ref='main'))
        self.assertEqual(self.requests, [])


class MergeTests(_Base):
    def merge(self, sha=SHA):
        return github.merge_pull(TOKEN, 'acme', 'api', 3, sha=sha, title='Add x')

    def test_squashes_at_the_reviewed_sha(self):
        self.answer(200, json={'merged': True, 'sha': 'd' * 40})
        self.assertEqual(self.run_(self.merge()), {'merged_sha': 'd' * 40})
        request = self.requests[0]
        self.assertEqual(request.method, 'PUT')
        self.assertEqual(request.url.path, '/repos/acme/api/pulls/3/merge')
        self.assertEqual(json.loads(request.content), {
            'sha': SHA, 'merge_method': 'squash', 'commit_title': 'Add x'})

    def test_a_moved_head(self):
        self.answer(409, json={'message': 'Head branch was modified'})
        self.refused(self.merge(), HeadMoved)

    def test_not_mergeable_carries_githubs_words(self):
        self.answer(405, json={'message': f'Required check missing {TOKEN}'})
        self.assertIn('Required check missing', self.refused(self.merge(), NotMergeable))

    def test_errors_after_sending_are_unknown_and_not_retried(self):
        for exc in [httpx.ReadTimeout, httpx.ReadError, httpx.WriteTimeout,
                    httpx.RemoteProtocolError]:
            self.requests.clear()
            self.fail_with(exc)
            message = self.refused(self.merge(), MergeOutcomeUnknown)
            self.assertIn('Check the pull request', message)
            self.assertEqual(len(self.requests), 1)

    def test_a_server_error_or_an_empty_success_is_unknown(self):
        for status, body in [(502, {}), (200, {}), (200, {'merged': False, 'sha': SHA})]:
            self.answer(status, json=body)
            self.refused(self.merge(), MergeOutcomeUnknown)

    def test_no_connection_is_a_plain_error(self):
        self.fail_with(httpx.ConnectError)
        with self.assertRaises(GitHubError) as caught:
            self.run_(self.merge())
        self.assertNotIsInstance(caught.exception, MergeOutcomeUnknown)

    def test_another_refusal_is_a_plain_error(self):
        self.answer(403, json={'message': TOKEN})
        self.assertIn('403', self.refused(self.merge()))

    def test_the_sha_must_be_forty_hex(self):
        for sha in ['', None, 'main', 'a' * 39, 'a' * 41, 'g' * 40, SHA + '\n']:
            self.refused(self.merge(sha=sha))
        self.assertEqual(self.requests, [])
