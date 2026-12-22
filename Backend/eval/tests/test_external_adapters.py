"""
Public benchmarks: preparation, official scoring, comparison and redaction.

No network: every dataset is prepared from tiny files shaped exactly like the
real downloads, placed where the fetcher would have saved them, so the real
`prepare` -> `load` path runs. The scorers are checked on known cases from
their own upstream behaviour.
"""
import csv
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from asgiref.sync import async_to_sync
from django.test import SimpleTestCase, TestCase, override_settings

from eval import api as evals
from eval.benchmarks.agents import AGENTS
from eval.benchmarks.external import ADAPTERS, compare, published, scoring
from eval.benchmarks.external.fetch import BACKEND_DIR, prepare, verify


class _Data(SimpleTestCase):
    """A throwaway data folder holding raw files shaped like the real ones."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        patcher = override_settings(EVAL_DATA_DIR=str(self.dir))
        patcher.enable()
        self.addCleanup(patcher.disable)

    def raw(self, slug: str, name: str, content) -> Path:
        path = self.dir / 'raw' / slug / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            # Bytes, as the fetcher saves them (write_text would add \r on Windows).
            path.write_bytes(content.encode('utf-8'))
        return path

    def prepared(self, slug: str, **load):
        adapter = ADAPTERS[slug]
        _path, rows = prepare(adapter, force=True)
        return rows, adapter.load(self.dir, **({'sample': 0, 'seed': 0} | load))

    def assert_valid_cases(self, cases):
        self.assertTrue(cases)
        for case in cases:
            evals.validate_graders(case['graders'])
            self.assertIn('__source__', case['input_data'])
            self.assertIn('__bare__', case['input_data'])
            self.assertIn('external', case['tags'])


class RegistryTests(SimpleTestCase):
    def test_every_adapter_is_pinned_and_runnable(self):
        self.assertEqual(set(ADAPTERS), {'ifeval', 'simpleqa-verified', 'gaia', 'dabench', 'longbench-v2'})
        for slug, adapter in ADAPTERS.items():
            self.assertRegex(adapter.revision, r'^[0-9a-f]{40}$', slug)
            self.assertIsNotNone(adapter.prepare, slug)
            self.assertIsNotNone(adapter.load, slug)
            self.assertTrue(adapter.metric, slug)
            self.assertIn(adapter.agent, AGENTS, slug)
            self.assertTrue(adapter.redact_gold, slug)

    def test_published_rows_are_sourced_and_comparable(self):
        for row in published.REFERENCES:
            self.assertIn(row['benchmark'], ADAPTERS)
            self.assertTrue(row['source'].startswith('https://'))
            self.assertIn(row['compare'], ('bare', 'agent'))
            self.assertIn(row['trust'], ('official', 'independent', 'model-card', 'chart'))
            self.assertTrue(0 <= row['score'] <= 100)
            self.assertTrue(row['metric'] and row['date'])

    def test_checksum_mismatch_refuses(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b'hello')
        self.addCleanup(os.unlink, f.name)
        with self.assertRaises(ValueError):
            verify(Path(f.name), '0' * 64)


class PrepareTests(_Data):
    def test_ifeval(self):
        line = {'key': 1000, 'prompt': 'Write two lines. Do not use any commas.',
                'instruction_id_list': ['punctuation:no_comma'], 'kwargs': [{}]}
        self.raw('ifeval', 'ifeval_input_data.jsonl', json.dumps(line) + '\n')
        rows, cases = self.prepared('ifeval')
        self.assertEqual(rows, 1)
        self.assert_valid_cases(cases)
        # The bare control sends the prompt alone: no FINAL ANSWER line that
        # would break a formatting instruction.
        self.assertEqual(cases[0]['input_data']['__bare__'], {'prompt': line['prompt'], 'system': None})

    def test_simpleqa_verified(self):
        buf = 'original_index,problem,answer,topic,answer_type,multi_step,requires_reasoning,urls\n'
        buf += '5,"Who wrote X?",Jane Doe,Art,Person,False,False,https://example.com\n'
        self.raw('simpleqa-verified', 'simpleqa_verified.csv', buf)
        rows, cases = self.prepared('simpleqa-verified')
        self.assertEqual(rows, 1)
        self.assert_valid_cases(cases)
        types = [g['type'] for g in cases[0]['graders']]
        self.assertEqual(types, ['simpleqa_grade', 'no_answer_key_lookup'])

    def test_gaia_keeps_unreadable_attachments_counted(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        table = pa.table({
            'task_id': ['t1', 't2', 't3'], 'Question': ['Q1?', 'Q2?', 'Q3?'],
            'Level': ['1', '2', '1'], 'Final answer': ['A', '17', 'B'],
            'file_name': ['', 'data.csv', 'sheet.xlsx'],
        })
        path = self.dir / 'raw' / 'gaia' / '2023' / 'validation'
        path.mkdir(parents=True)
        pq.write_table(table, path / 'metadata.parquet')
        (path / 'data.csv').write_bytes(b'a,b\n1,2\n')
        with mock.patch.dict(os.environ, {'HF_TOKEN': 'test-token'}):
            rows, cases = self.prepared('gaia')
        self.assertEqual(rows, 3)
        self.assert_valid_cases(cases)
        by_name = {c['name']: c for c in cases}
        self.assertEqual(by_name['GAIA t2']['input_data']['__workspace__']['files'], {'data.csv': 'a,b\n1,2\n'})
        # Asked anyway, and tagged, so the score stays comparable with HAL's 165.
        self.assertIn('attachment-unsupported', by_name['GAIA t3']['tags'])
        level1 = ADAPTERS['gaia'].load(self.dir, sample=0, seed=0, filters={'level': 1})
        self.assertEqual({c['name'] for c in level1}, {'GAIA t1', 'GAIA t3'})

    def test_gaia_without_token_says_how(self):
        with mock.patch.dict(os.environ, {'HF_TOKEN': ''}), self.assertRaises(ValueError) as ctx:
            prepare(ADAPTERS['gaia'], force=True)
        self.assertIn('HF_TOKEN', str(ctx.exception))

    def test_dabench(self):
        q = {'id': 0, 'question': 'Mean fare?', 'concepts': ['Summary Statistics'],
             'constraints': 'Round to two decimals.', 'format': '@mean_fare[value]',
             'file_name': 'test_ave.csv', 'level': 'easy'}
        self.raw('dabench', 'da-dev-questions.jsonl', json.dumps(q) + '\n')
        self.raw('dabench', 'da-dev-labels.jsonl', json.dumps({'id': 0, 'common_answers': [['mean_fare', '34.65']]}) + '\n')
        self.raw('dabench', 'tables/test_ave.csv', 'Fare\n30\n39.3\n')
        rows, cases = self.prepared('dabench')
        self.assertEqual(rows, 1)
        self.assert_valid_cases(cases)
        self.assertEqual(cases[0]['input_data']['__workspace__']['files'], {'test_ave.csv': 'Fare\n30\n39.3\n'})
        self.assertIn('Fare', cases[0]['input_data']['__bare__']['prompt'])

    def test_longbench_short_by_default(self):
        items = [{'_id': f'id{i}', 'domain': 'd', 'sub_domain': 's', 'difficulty': 'easy',
                  'length': length, 'question': 'Q?', 'choice_A': 'a', 'choice_B': 'b',
                  'choice_C': 'c', 'choice_D': 'd', 'answer': 'B', 'context': f'text {i}'}
                 for i, length in enumerate(['short', 'medium'])]
        self.raw('longbench-v2', 'data.json', json.dumps(items))
        rows, cases = self.prepared('longbench-v2')
        self.assertEqual(rows, 2)
        self.assert_valid_cases(cases)
        self.assertEqual([c['name'] for c in cases], ['LongBench-v2 id0'])
        # The agent gets the text as a file; the bare model gets it inline.
        self.assertEqual(cases[0]['input_data']['__workspace__']['files'], {'document.txt': 'text 0'})
        self.assertIn('text 0', cases[0]['input_data']['__bare__']['prompt'])
        self.assertNotIn('text 0', cases[0]['goal'])

    def test_same_seed_same_items(self):
        lines = ''.join(json.dumps({'key': k, 'prompt': f'p{k}', 'instruction_id_list': ['punctuation:no_comma'],
                                    'kwargs': [{}]}) + '\n' for k in range(20))
        self.raw('ifeval', 'ifeval_input_data.jsonl', lines)
        prepare(ADAPTERS['ifeval'], force=True)
        load = ADAPTERS['ifeval'].load
        a = [c['name'] for c in load(self.dir, sample=5, seed=3)]
        self.assertEqual(a, [c['name'] for c in load(self.dir, sample=5, seed=3)])
        self.assertNotEqual(a, [c['name'] for c in load(self.dir, sample=5, seed=4)])


def _grade(answer, graders, **ctx):
    return async_to_sync(evals.grade_answer)(answer, graders, **ctx)


class OfficialScorerTests(SimpleTestCase):
    def test_ifeval_official_checker(self):
        spec = {'type': 'ifeval_official', 'instruction_ids': ['punctuation:no_comma'], 'kwargs': [{}]}
        self.assertTrue(_grade('no commas here at all', [spec])['passed'])
        self.assertFalse(_grade('one, two', [spec])['passed'])
        lower = {'type': 'ifeval_official', 'instruction_ids': ['change_case:english_lowercase'], 'kwargs': [{}]}
        self.assertTrue(_grade('this is a sentence written in english, all lower case.', [lower])['passed'])
        self.assertFalse(_grade('This Has Capitals In English Text.', [lower])['passed'])

    def test_ifeval_strict_and_loose_differ_as_upstream(self):
        from eval.benchmarks.external.ifeval_official import evaluation

        # Upstream's loose mode strips asterisks; strict does not.
        result = evaluation.follow('p', 'Here it is.\nAny other questions?**',
                                   ['startend:end_checker'], [{'end_phrase': 'Any other questions?'}])
        self.assertFalse(result.prompt_strict)
        self.assertTrue(result.prompt_loose)

    def test_ifeval_ignores_null_kwargs_from_the_hf_copy(self):
        spec = {'type': 'ifeval_official', 'instruction_ids': ['punctuation:no_comma'],
                'kwargs': [{'num_words': None, 'relation': None}]}
        self.assertTrue(_grade('fine', [spec])['passed'])

    def test_gaia_question_scorer(self):
        f = scoring.gaia_question_scorer
        self.assertTrue(f('$1,000', '1000'))
        self.assertTrue(f('Sea Gull', 'seagull'))
        self.assertTrue(f('1; b', '1,b'))
        self.assertFalse(f('1, 2, 3', '1, 2'))
        self.assertFalse(f(None, 'x'))
        self.assertEqual(scoring.final_answer('x\nFINAL ANSWER: 4\nFINAL ANSWER: 5'), '5')
        self.assertFalse(_grade('the answer is 5', [{'type': 'gaia_scorer', 'value': '5'}])['passed'])
        self.assertTrue(_grade('FINAL ANSWER: 5', [{'type': 'gaia_scorer', 'value': '5'}])['passed'])

    def test_longbench_extract_answer(self):
        f = scoring.longbench_extract_answer
        self.assertEqual(f('The correct answer is (B)'), 'B')
        self.assertEqual(f('**The correct answer is C**'), 'C')
        self.assertIsNone(f('I think B'))

    def test_dabench_matcher(self):
        labels = [['mean_fare', '34.65'], ['n', '3']]
        self.assertTrue(_grade('@mean_fare[34.65] @n[3]', [{'type': 'dabench_answers', 'labels': labels}])['passed'])
        self.assertTrue(scoring.dabench_is_equal('34.6500000001', '34.65'))
        self.assertEqual(scoring.dabench_correctness('@mean_fare[34.6]', labels),
                         {'mean_fare': False, 'n': False})

    def test_simpleqa_template_is_upstream_verbatim(self):
        # sha256 of simple-evals' GRADER_TEMPLATE.strip() at its main branch.
        digest = hashlib.sha256(scoring.SIMPLEQA_GRADER_TEMPLATE.encode()).hexdigest()
        self.assertEqual(digest, '063c04ea798f91c4706c050b66a721afc77a458b12d8f0d72286d4b0eee8a3ee')
        self.assertEqual(scoring.simpleqa_label('A'), 'CORRECT')
        self.assertEqual(scoring.simpleqa_label('B'), 'INCORRECT')
        self.assertEqual(scoring.simpleqa_label('???'), 'NOT_ATTEMPTED')

    def test_answer_key_lookup_fails_the_case(self):
        trace = [{'tool': 'read_url', 'args': {'url': 'https://huggingface.co/datasets/google/simpleqa-verified'}}]
        graded = _grade('Jane Doe', [{'type': 'no_answer_key_lookup'}], tool_trace=trace)
        self.assertFalse(graded['passed'])
        self.assertTrue(_grade('Jane Doe', [{'type': 'no_answer_key_lookup'}],
                               tool_trace=[{'tool': 'web_search', 'args': {'q': 'who wrote X'}}])['passed'])


class SimpleQAJudgeTests(TestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def _graded(self, step):
        from llm.testing import scripted_model

        spec = {'type': 'simpleqa_grade', 'question': 'Who wrote X?', 'gold': 'Jane Doe'}
        with scripted_model([step]) as model:
            graded = _grade('It was Jane Doe.', [spec])
        return graded, model

    def test_labels(self):
        from llm.testing import provider_error, text

        graded, model = self._graded(text('A'))
        self.assertTrue(graded['passed'])
        self.assertIn('Gold target: Jane Doe', model.requests[0].last_user_text())
        self.assertIn('label=INCORRECT', self._graded(text('B'))[0]['grades'][0]['detail'])
        broke = self._graded(provider_error(503, 'down'))[0]
        self.assertFalse(broke['passed'])
        self.assertIn('label=UNGRADED', broke['grades'][0]['detail'])


class BareRequestTests(SimpleTestCase):
    def test_case_prompt_wins_and_none_means_default_system(self):
        from eval.bare import BARE_SYSTEM, bare_request

        case = SimpleNamespace(goal='goal', input_data={'__bare__': {'prompt': 'p', 'system': None}})
        self.assertEqual(bare_request(case), ('p', ''))
        self.assertEqual(bare_request(SimpleNamespace(goal='goal', input_data={})), ('goal', BARE_SYSTEM))


def _result(name, grades, passed, status='graded', tags=()):
    return SimpleNamespace(case_name=name, grades=grades, final_passed=passed, status=status,
                           case=SimpleNamespace(tags=list(tags)), goal='SECRET-GOAL', answer='SECRET-ANSWER',
                           tokens=1, duration_ms=1, execution=None, review=None, error_message='',
                           judge_cost_usd=None)


class CompareTests(SimpleTestCase):
    def test_wilson(self):
        self.assertEqual(compare.wilson(0, 0), (0.0, 0.0))
        low, high = compare.wilson(15, 30)
        self.assertAlmostEqual(low, 0.332, places=2)
        self.assertAlmostEqual(high, 0.668, places=2)

    def test_simpleqa_counts_wrong_and_declined_apart(self):
        results = [
            _result('a', [{'type': 'simpleqa_grade', 'detail': 'label=CORRECT'}], True),
            _result('b', [{'type': 'simpleqa_grade', 'detail': 'label=INCORRECT'}], False),
            _result('c', [{'type': 'simpleqa_grade', 'detail': 'label=NOT_ATTEMPTED'}], False),
            _result('d', [{'type': 'simpleqa_grade', 'detail': 'label=CORRECT'},
                          {'type': 'no_answer_key_lookup', 'detail': 'answer-key host reached: x'}], False),
        ]
        m = compare.measure('simpleqa-verified', results)
        self.assertEqual((m['correct'], m['incorrect'], m['not_attempted']), (2, 1, 1))
        self.assertEqual(m['key_lookups'], 1)
        self.assertEqual(m['k'], 1)

    def test_section_compares_like_with_like(self):
        run = SimpleNamespace(suite=SimpleNamespace(tags=['benchmark', 'external', 'ext-gaia']))
        results = [_result(f'GAIA {i}', [{'type': 'gaia_scorer', 'detail': ''}], i < 27,
                           tags=['level-1']) for i in range(30)]
        rows = [{'run': run, 'mode': 'agent', 'model': 'openrouter/x', 'results': results}]
        text = '\n'.join(compare.section(rows))
        self.assertIn('GAIA (validation)', text)
        self.assertIn('hal.cs.princeton.edu', text)
        # 27/30 = 90%, interval ~74-97%: above DeepSeek V3's 29.4, but not
        # clearly above Sonnet 4.5's 74.55, so it must not claim to be.
        self.assertIn('above GPT-5 Medium', text)
        self.assertNotIn('above every published row', text)
        self.assertIn('Not included, and why', text)


class RedactionTests(SimpleTestCase):
    def test_scorecard_never_prints_an_external_item(self):
        from eval.benchmarks import report

        result = _result('GAIA t1', [{'type': 'quasi_exact_match', 'passed': False,
                                      'detail': "'x' != 'SECRET-GOLD'"}], False)
        lines = '\n'.join(report._case_detail({'group': 'external'}, result))
        for secret in ('SECRET-GOAL', 'SECRET-ANSWER', 'SECRET-GOLD'):
            self.assertNotIn(secret, lines)
        self.assertNotIn('SECRET-GOLD', report._failed_checks(result, redacted=True))


class DataFolderTests(SimpleTestCase):
    def test_default_data_folder_is_git_ignored(self):
        if shutil.which('git') is None:
            self.skipTest('git not available')
        probe = BACKEND_DIR / '.eval_data' / 'raw' / 'x.jsonl'
        done = subprocess.run(['git', 'check-ignore', '-q', str(probe)], cwd=BACKEND_DIR,
                              capture_output=True, check=False)
        if done.returncode == 128:
            self.skipTest('not a git checkout')
        self.assertEqual(done.returncode, 0, 'Backend/.eval_data/ must be git-ignored')

    @override_settings(EVAL_DATA_DIR='')
    def test_blank_setting_means_backend_eval_data(self):
        from eval.benchmarks.external.fetch import cache_dir

        self.assertEqual(cache_dir(), BACKEND_DIR / '.eval_data')


class CommandTests(_Data, TestCase):
    def test_agent_equal_to_judge_is_refused(self):
        from django.core.management import CommandError

        from eval.management.commands.benchmark import _refuse_judge_as_agent

        with override_settings(EVAL_JUDGE_MODEL='vendor/same-model'):
            with self.assertRaises(CommandError):
                _refuse_judge_as_agent({'model': 'vendor/same-model'})
            _refuse_judge_as_agent({'model': 'vendor/other-model'})

    def test_overall_dry_run_calls_no_model(self):
        from io import StringIO

        from django.contrib.auth import get_user_model
        from django.core.management import call_command

        from llm.testing import scripted_model

        get_user_model().objects.create_user('bench', 'bench@example.com', 'x')
        line = {'key': 1, 'prompt': 'p', 'instruction_id_list': ['punctuation:no_comma'], 'kwargs': [{}]}
        self.raw('ifeval', 'ifeval_input_data.jsonl', json.dumps(line) + '\n')
        prepare(ADAPTERS['ifeval'], force=True)
        out = StringIO()
        with scripted_model():   # any model call fails the test
            call_command('benchmark', 'overall', '--user', 'bench@example.com', '--dry-run',
                         '--model', 'vendor/agent', stdout=out)
        text = out.getvalue()
        self.assertIn('External: IFEval (n=1, seed=0)', text)
        self.assertIn('estimated cost', text)
        self.assertIn('no data for gaia', text)
        self.assertIn('Dry run', text)
        self.assertNotIn('free checkpoint', text)

    def test_a_free_checkpoint_warns_of_the_rate_limit_and_runs_one_case_at_a_time(self):
        from io import StringIO

        from django.contrib.auth import get_user_model
        from django.core.management import call_command

        from eval.management.commands.benchmark import _external_definitions
        from llm.testing import scripted_model

        get_user_model().objects.create_user('bench', 'bench@example.com', 'x')
        line = {'key': 1, 'prompt': 'p', 'instruction_id_list': ['punctuation:no_comma'], 'kwargs': [{}]}
        self.raw('ifeval', 'ifeval_input_data.jsonl', json.dumps(line) + '\n')
        prepare(ADAPTERS['ifeval'], force=True)
        out = StringIO()
        with scripted_model():
            call_command('benchmark', 'overall', '--user', 'bench@example.com', '--dry-run',
                         '--model', 'vendor/agent:free', stdout=out)
        self.assertIn('free checkpoint', out.getvalue())
        self.assertIn('about 7 model requests', out.getvalue())   # 1 case: 6 agent + 1 bare
        free, _ = _external_definitions({'model': 'vendor/agent:free'}, ['ifeval'])
        paid, _ = _external_definitions({'model': 'vendor/agent'}, ['ifeval'])
        self.assertEqual((free[0]['concurrency'], paid[0]['concurrency']), (1, 4))
