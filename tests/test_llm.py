import json
import unittest
from unittest import mock

import requests

from app import llm
from app.audit import run_audit
from app.crawler import Crawler
from app.llm import LLMError, build_findings, build_prompt, client_from_env, make_action_plan, parse_actions, rule_based_actions
from app.metrics import evaluate_all
from app.scoring import overall_score
from tests.helpers import FakeFetcher, Resp, html, link, small_site


class FakeLLM:
    name, model = "fake", "test-1"

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.prompts = reply, error, []

    def complete(self, prompt):
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return self.reply


def messy_site():
    return small_site({
        "https://example.com/": Resp(body=html("t", False, "<h1>H</h1><h1>I</h1>" + link("/a", "/b", "/dead"))),
        "https://example.com/dead": Resp(404)})


def analyse(site=None):
    crawl = Crawler(FakeFetcher(site or messy_site()), delay=0).crawl("https://example.com/")
    metrics = evaluate_all(crawl)
    return metrics, overall_score(metrics)


def good_reply(**override):
    action = {"priority": 1, "metric": "broken_links", "action": "Fix the broken link on the home page.",
              "why": "Visitors land on an error page.", "effort": "low"}
    action.update(override)
    return json.dumps({"actions": [action]})


class ParseActionsTests(unittest.TestCase):
    def setUp(self):
        metrics, overall = analyse()
        self.findings = build_findings(metrics, overall)

    def test_valid_reply_is_accepted(self):
        out = parse_actions(good_reply(), self.findings)
        self.assertEqual(out[0]["metric"], "broken_links")
        self.assertEqual(out[0]["priority"], 1)

    def test_markdown_fenced_json_is_accepted(self):
        out = parse_actions("```json\n" + good_reply() + "\n```", self.findings)
        self.assertEqual(len(out), 1)

    def test_not_json_is_rejected(self):
        for raw in ["Sure! Here are some tips", "", None, "{not json", "[]", '{"actions": "x"}', '{"other": []}']:
            with self.subTest(raw=raw), self.assertRaises(LLMError):
                parse_actions(raw, self.findings)

    def test_unknown_metric_is_dropped(self):
        with self.assertRaises(LLMError):
            parse_actions(good_reply(metric="page_speed"), self.findings)

    def test_invented_number_is_dropped(self):
        with self.assertRaises(LLMError):
            parse_actions(good_reply(why="Fixing it will raise traffic by 47%."), self.findings)

    def test_numbers_that_appear_in_findings_are_allowed(self):
        thresholds = "Keep titles between 30 and 60 characters."
        self.assertEqual(len(parse_actions(good_reply(action=thresholds), self.findings)), 1)

    def test_h1_style_tokens_are_not_treated_as_numbers(self):
        self.assertEqual(len(parse_actions(good_reply(action="Use one H1 and an H2 per section."), self.findings)), 1)

    def test_301_redirect_advice_is_allowed(self):
        self.assertEqual(len(parse_actions(good_reply(action="Add a 301 redirect to the new page."), self.findings)), 1)

    def test_missing_text_fields_are_dropped(self):
        with self.assertRaises(LLMError):
            parse_actions(good_reply(action=""), self.findings)
        with self.assertRaises(LLMError):
            parse_actions(good_reply(why=None), self.findings)

    def test_bad_effort_defaults_to_medium(self):
        self.assertEqual(parse_actions(good_reply(effort="gigantic"), self.findings)[0]["effort"], "medium")

    def test_more_than_five_actions_are_trimmed_and_renumbered(self):
        many = {"actions": [{"priority": 10 - i, "metric": "headings", "action": f"Do thing {chr(97 + i)}",
                             "why": "reason", "effort": "low"} for i in range(8)]}
        out = parse_actions(json.dumps(many), self.findings)
        self.assertEqual([a["priority"] for a in out], [1, 2, 3, 4, 5])
        self.assertEqual(out[0]["action"], "Do thing h")          # lowest priority number was last in the list

    def test_non_dict_items_are_ignored(self):
        raw = json.dumps({"actions": ["text", 5, None, json.loads(good_reply())["actions"][0]]})
        self.assertEqual(len(parse_actions(raw, self.findings)), 1)


class ActionPlanTests(unittest.TestCase):
    def setUp(self):
        self.metrics, self.overall = analyse()

    def test_llm_output_is_used_when_valid(self):
        plan = make_action_plan(self.metrics, self.overall, FakeLLM(good_reply()))
        self.assertEqual((plan["source"], plan["model"]), ("llm", "fake:test-1"))

    def test_no_client_falls_back_to_rules(self):
        plan = make_action_plan(self.metrics, self.overall, None)
        self.assertEqual(plan["source"], "rules")
        self.assertIn("No LLM configured", plan["note"])

    def test_use_llm_false_never_calls_the_client(self):
        fake = FakeLLM(good_reply())
        plan = make_action_plan(self.metrics, self.overall, fake, use_llm=False)
        self.assertEqual((plan["source"], fake.prompts), ("rules", []))

    def test_network_errors_fall_back(self):
        for error in [requests.exceptions.Timeout(), requests.exceptions.ConnectionError(),
                      requests.exceptions.HTTPError("429"), RuntimeError("unexpected crash"), KeyError("x")]:
            with self.subTest(error=type(error).__name__):
                plan = make_action_plan(self.metrics, self.overall, FakeLLM(error=error))
                self.assertEqual(plan["source"], "rules")

    def test_garbage_reply_falls_back(self):
        self.assertEqual(make_action_plan(self.metrics, self.overall, FakeLLM("lol")) ["source"], "rules")

    def test_rule_based_actions_are_prioritised_by_score_loss(self):
        actions = rule_based_actions(self.metrics)
        self.assertEqual([a["priority"] for a in actions], list(range(1, len(actions) + 1)))
        self.assertLessEqual(len(actions), 5)
        losses = {m.id: m.weight * (100 - (m.score or 0)) for m in self.metrics}
        ordered = [losses[a["metric"]] for a in actions]
        self.assertEqual(ordered, sorted(ordered, reverse=True))

    def test_healthy_site_gets_a_single_no_urgent_fixes_action(self):
        ld = '<script type="application/ld+json">{"@type":"Organization"}</script>'
        site = {"https://example.com/": Resp(body=html("A perfectly sized homepage title here", body="<h1>H</h1>", head=ld))}
        metrics, overall = analyse(site)
        actions = rule_based_actions(metrics)
        self.assertEqual(len(actions), 1)
        self.assertIn("No urgent fixes", actions[0]["action"])

    def test_prompt_contains_findings_but_no_raw_html(self):
        fake = FakeLLM(good_reply())
        make_action_plan(self.metrics, self.overall, fake)
        prompt = fake.prompts[0]
        self.assertIn("FINDINGS", prompt)
        self.assertNotIn("<html", prompt.lower())
        self.assertNotIn("<body", prompt.lower())


class ScoresNeverComeFromTheLlmTests(unittest.TestCase):
    """Requirement from the brief: metric values and the score must come from the crawler."""

    def numbers(self, result):
        return (result["overall"]["score"], [(m["id"], m["score"], m["status"]) for m in result["metrics"]])

    def test_scores_are_identical_with_no_llm_good_llm_and_lying_llm(self):
        def audit(client, use_llm):
            return run_audit("https://example.com/", FakeFetcher(messy_site()), llm_client=client,
                             use_llm=use_llm, delay=0)
        lie = json.dumps({"overall_score": 100, "metrics": [{"id": "title_meta", "score": 100}],
                          "actions": [{"priority": 1, "metric": "headings", "action": "x", "why": "y", "effort": "low"}]})
        baseline = self.numbers(audit(None, False))
        self.assertEqual(self.numbers(audit(FakeLLM(good_reply()), True)), baseline)
        self.assertEqual(self.numbers(audit(FakeLLM(lie), True)), baseline)
        self.assertEqual(self.numbers(audit(FakeLLM(error=RuntimeError("boom")), True)), baseline)

    def test_llm_is_called_after_scores_exist(self):
        seen = {}

        class Spy(FakeLLM):
            def complete(inner, prompt):
                seen["prompt"] = prompt
                return good_reply()
        result = run_audit("https://example.com/", FakeFetcher(messy_site()), llm_client=Spy(), delay=0)
        findings = json.loads(seen["prompt"].split("FINDINGS:\n")[1])
        self.assertEqual(findings["overall_score"], result["overall"]["score"])


class ProviderSelectionTests(unittest.TestCase):
    def test_no_keys_means_no_client(self):
        self.assertIsNone(client_from_env({}))

    def test_gemini_key_selects_gemini(self):
        self.assertEqual(client_from_env({"GEMINI_API_KEY": "k"}).name, "gemini")

    def test_groq_key_selects_groq(self):
        self.assertEqual(client_from_env({"GROQ_API_KEY": "k"}).name, "groq")

    def test_provider_none_disables(self):
        self.assertIsNone(client_from_env({"GEMINI_API_KEY": "k", "LLM_PROVIDER": "none"}))

    def test_ollama_needs_no_key(self):
        client = client_from_env({"LLM_PROVIDER": "ollama", "LLM_MODEL": "mistral"})
        self.assertEqual((client.name, client.model), ("ollama", "mistral"))

    def test_forced_provider_without_key_gives_none(self):
        self.assertIsNone(client_from_env({"LLM_PROVIDER": "groq"}))

    def test_gemini_client_parses_response_shape(self):
        fake = mock.Mock(status_code=200)
        fake.json.return_value = {"candidates": [{"content": {"parts": [{"text": "hello"}]}}]}
        with mock.patch.object(llm.requests, "post", return_value=fake) as post:
            self.assertEqual(llm.GeminiClient("k").complete("p"), "hello")
        self.assertIn("timeout", post.call_args.kwargs)

    def test_gemini_client_rejects_unexpected_shape(self):
        fake = mock.Mock()
        fake.json.return_value = {"error": "x"}
        with mock.patch.object(llm.requests, "post", return_value=fake):
            with self.assertRaises(LLMError):
                llm.GeminiClient("k").complete("p")


if __name__ == "__main__":
    unittest.main()
