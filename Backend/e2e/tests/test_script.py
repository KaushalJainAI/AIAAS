"""`e2e/script.py` decides a reply from the request alone. These tests pin
that decision table: the phrases the flow specs type (`PHRASES`), the side
calls told apart by system prompt, the worker roles told apart by the
`[e2e:<role>]` brief marker, and the slow replies the flows watch.
"""
import json

from django.test import SimpleTestCase

from llm.testing import ScriptedRequest

from e2e import script


def request(messages, *, tools=(), tool_choice=None):
    return ScriptedRequest(
        index=1, provider='openrouter', model='deepseek/deepseek-v4.1-flash',
        stream=True, messages=messages, tools=list(tools),
        tool_choice=tool_choice, effort=None, api_key='e2e', body={},
    )


def system(text):
    return {'role': 'system', 'content': text}


def user(text):
    return {'role': 'user', 'content': text}


def tool_result(call_id, content, *, name):
    """A tool result as it arrives on the wire: a result is never last,
    because the handlers append the continuation nudge as a trailing user
    turn (`chat/turn/prompts.py`). The script must see through it."""
    return [
        {'role': 'assistant', 'content': '', 'tool_calls': [
            {'id': call_id, 'type': 'function',
             'function': {'name': name, 'arguments': '{}'}}]},
        {'role': 'tool', 'tool_call_id': call_id, 'content': content},
        {'role': 'user', 'content': (
            'Continue from the tool results above. Call another tool only if '
            'you still need information; otherwise give your final answer.')},
    ]


def names(reply):
    return [c.name for c in reply.calls]


class ChatPhraseTests(SimpleTestCase):
    def test_greeting_answers_with_the_fixed_reply_and_priced_usage(self):
        reply = script.respond(request([system('chat'), user('Please say hello.')]))
        self.assertIn('scripted model', reply.content)
        self.assertEqual(reply.usage, script.CHAT_USAGE)

    def test_delegate_starts_with_search_agents(self):
        reply = script.respond(request([system('chat'), user('ask the researcher please')]))
        self.assertEqual(names(reply), ['search_agents'])

    def test_delegate_then_runs_the_found_agent(self):
        # The real `search_agents` summary shape (`_agent_summary`): the id
        # key is `agent_id`, not `id`, and `updated_at` sits between the id
        # and the name (A1). A fixture without `updated_at` passed through
        # the regex fallback alone, which is how the parser bug reached CI:
        # `agent.get('agent_id', agent['id'])` evaluates `agent['id']`
        # eagerly, raising KeyError on the real shape.
        result = json.dumps({'agents': [{
            'agent_id': 41,
            'updated_at': '2026-12-11T07:28:36.426961+00:00',
            'name': 'Researcher',
            'description': 'Researches a topic.',
            'tags': [], 'status': 'active',
            'granted_tools': [], 'autonomy': 'full',
            'runs': 3, 'last_run': None,
        }], 'count': 1})
        reply = script.respond(request(
            [system('chat'), user('ask the researcher please'),
             *tool_result('c1', result, name='search_agents')]))
        self.assertEqual(names(reply), ['run_agent'])
        self.assertEqual(reply.calls[0].arguments['agent_id'], 41)
        self.assertIn('wait_seconds', reply.calls[0].arguments)

    def test_delegate_with_agent_missing_from_results_says_so(self):
        reply = script.respond(request(
            [system('chat'), user('ask the messenger please'),
             *tool_result('c1', '{"agents": []}', name='search_agents')]))
        self.assertEqual(reply.calls, ())
        self.assertIn('could not find', reply.content.lower())

    def test_run_agent_result_is_reported_back(self):
        reply = script.respond(request(
            [system('chat'), user('ask the researcher please'),
             *tool_result('c1', 'Research done. Goal I worked on: x', name='run_agent')]))
        self.assertIn('Research done', reply.content)

    def test_remember_calls_the_memory_tool_then_confirms(self):
        first = script.respond(request([system('chat'), user('remember that I prefer tea')]))
        self.assertEqual(names(first), ['remember_about_user'])
        second = script.respond(request(
            [system('chat'), user('remember that I prefer tea'),
             *tool_result('c1', 'saved', name='remember_about_user')]))
        self.assertIn('prefer tea', second.content)

    def test_clock_calls_then_answers_at_length(self):
        first = script.respond(request([system('chat'), user('what time is it?')]))
        self.assertEqual(names(first), ['get_current_time'])
        second = script.respond(request(
            [system('chat'), user('what time is it?'),
             *tool_result('c1', '12:00', name='get_current_time')]))
        self.assertGreater(len(second.content), 100)

    def test_invoice_quotes_the_scanned_text_when_present(self):
        reply = script.respond(request([
            system('chat'), user('what does the invoice say?'),
            {'role': 'user', 'content': script.INVOICE_TEXT},
        ]))
        self.assertIn('4471', reply.content)

    def test_invoice_without_text_says_it_could_not_read(self):
        reply = script.respond(request([system('chat'), user('what does the invoice say?')]))
        self.assertIn('could not read', reply.content.lower())

    def test_unknown_message_gets_ok(self):
        reply = script.respond(request([system('chat'), user('something else entirely')]))
        self.assertEqual(reply.content, 'OK.')


class SideCallTests(SimpleTestCase):
    def test_scanned_page_reader_gets_the_invoice_text(self):
        reply = script.respond(request([
            system('You transcribe scanned document pages into text.'),
            user('page image'),
        ]))
        self.assertEqual(reply.content, script.INVOICE_TEXT)

    def test_follow_up_questions_get_three_questions(self):
        reply = script.respond(request([
            system('You generate follow-up questions for the user.'),
            user('answer'),
        ]))
        follow_ups = json.loads(reply.content)['follow_ups']
        self.assertEqual(len(follow_ups), 3)

    def test_context_fold_gets_a_summary(self):
        reply = script.respond(request([
            system('You are writing the running checkpoint summary.'),
            user('history'),
        ]))
        self.assertIn('Summary', reply.content)


class WorkerRoleTests(SimpleTestCase):
    def test_researcher_reports_the_goal_it_was_given(self):
        reply = script.respond(request([
            system('[e2e:researcher] You research.'), user('Find facts about wind.')]))
        self.assertIn('Find facts about wind.', reply.content)

    def test_messenger_sends_then_confirms(self):
        first = script.respond(request([
            system('[e2e:messenger] You send updates.'), user('tell the team')]))
        self.assertEqual(names(first), ['message_send'])
        self.assertEqual(first.calls[0].arguments['body'], script.SEND_BODY)
        second = script.respond(request([
            system('[e2e:messenger] You send updates.'), user('tell the team'),
            *tool_result('c1', 'queued', name='message_send')]))
        self.assertIn('#launch', second.content)

    def test_approver_writes_the_summary_file(self):
        reply = script.respond(request([
            system('[e2e:approver] You write summaries.'), user('write it')]))
        self.assertEqual(names(reply), ['write_file'])
        self.assertEqual(reply.calls[0].arguments['path'], 'notes/weekly-summary.md')


class DelayTests(SimpleTestCase):
    def test_slow_worker_is_slow(self):
        body = {'messages': [system('[e2e:slow] You research slowly.'), user('go')]}
        self.assertEqual(script.delay_for(body), script.SLOW_WORKER_SECONDS)

    def test_messenger_is_busy_after_its_send_queues(self):
        body = {'messages': [
            system('[e2e:messenger] You send updates.'), user('go'),
            *tool_result('c1', 'queued', name='message_send')]}
        self.assertEqual(script.delay_for(body), script.BUSY_AFTER_SEND_SECONDS)

    def test_cost_turn_second_pass_is_slow(self):
        body = {'messages': [
            system('chat'), user('what time is it?'),
            *tool_result('c1', '12:00', name='get_current_time')]}
        self.assertEqual(script.delay_for(body), script.COST_TURN_SECONDS)

    def test_plain_calls_are_not_slow(self):
        body = {'messages': [system('chat'), user('say hello')]}
        self.assertEqual(script.delay_for(body), 0.0)
