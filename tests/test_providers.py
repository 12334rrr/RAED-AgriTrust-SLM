"""Tests for the optional provider layer.

Every network call is mocked: these tests never touch the internet, never read
the real .env, and never see a real credential. The point is the contract - that
credentials stay out of errors, that batching preserves order, that the teacher
refuses to generate while disabled, and that a silent .env fails loudly.
"""

import unittest
from unittest import mock

from raed_agritrust import providers
from raed_agritrust.providers import (
    DeepSeekClient,
    ProviderError,
    SiliconFlowEmbedder,
    TavilyClient,
    load_env,
    require_env,
)

SECRET = "sk-test-credential-not-real"


class LoadEnvTests(unittest.TestCase):
    def write(self, text):
        import tempfile
        from pathlib import Path

        scratch = Path(__file__).resolve().parents[1] / ".cache/test-tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile("w", suffix=".env", dir=scratch,
                                             delete=False, encoding="utf-8", newline="\n")
        handle.write(text)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return Path(handle.name)

    def test_parses_comments_blank_lines_and_quotes(self):
        values = load_env(self.write(
            "# comment\n"
            "\n"
            "A=1\n"
            "export B=two words\n"
            'C="quoted value"\n'
            "D='single'\n"
            "E=\n"
        ))
        self.assertEqual(values, {"A": "1", "B": "two words", "C": "quoted value",
                                  "D": "single", "E": ""})

    def test_line_without_equals_is_rejected(self):
        with self.assertRaises(ProviderError):
            load_env(self.write("JUST_A_NAME\n"))

    def test_empty_name_is_rejected(self):
        with self.assertRaises(ProviderError):
            load_env(self.write("=value\n"))

    def test_missing_variable_has_an_actionable_error(self):
        with self.assertRaises(ProviderError) as context:
            require_env({}, "MISSING_KEY")
        self.assertIn("MISSING_KEY", str(context.exception))
        self.assertIn(".env.example", str(context.exception))


class SiliconFlowEmbedderTests(unittest.TestCase):
    def make(self):
        return SiliconFlowEmbedder(api_key=SECRET, base_url="https://example.test/v1",
                                   model="BAAI/bge-m3")

    def test_identifier_reports_provider_and_model(self):
        embedder = self.make()
        self.assertEqual(embedder.embedder_id, "siliconflow:BAAI/bge-m3")
        self.assertEqual(embedder.dimensions, 1024)

    def test_missing_key_is_refused_before_any_request(self):
        with self.assertRaises(ProviderError):
            SiliconFlowEmbedder(api_key="", base_url="https://example.test/v1", model="m")

    def test_batches_preserve_input_order(self):
        embedder = self.make()
        calls = []

        def fake_request(url, *, token, payload, timeout, max_retries):
            calls.append((url, token, payload))
            # The provider numbers embeddings within a batch, so index restarts
            # at 0 for each request; crossing batches is the caller's job.
            return {"data": [
                {"index": position,
                 "embedding": [float(position) + 100.0 * len(calls)] * 1024}
                for position in range(len(payload["input"]))
            ]}

        with mock.patch.object(providers, "_request", side_effect=fake_request):
            vectors = embedder.encode(["a", "b", "c", "d"], batch_size=3)

        # Batch one is a,b,c -> 100,101,102; batch two is d -> 200.
        self.assertEqual([vector[0] for vector in vectors], [100.0, 101.0, 102.0, 200.0])
        self.assertEqual(len(calls), 2, "four items at batch_size 3 means two requests")
        self.assertEqual(calls[0][0], "https://example.test/v1/embeddings")

    def test_credential_is_sent_as_a_header_and_not_in_the_url(self):
        embedder = self.make()
        seen = {}

        def fake_request(url, *, token, payload, timeout, max_retries):
            seen["url"] = url
            seen["token"] = token
            return {"data": [{"index": 0, "embedding": [0.0] * 1024}]}

        with mock.patch.object(providers, "_request", side_effect=fake_request):
            embedder.encode(["x"])
        self.assertEqual(seen["token"], SECRET)
        self.assertNotIn(SECRET, seen["url"])

    def test_dimension_mismatch_is_rejected(self):
        embedder = self.make()
        with mock.patch.object(providers, "_request", return_value={
            "data": [{"index": 0, "embedding": [0.0] * 768}]
        }):
            with self.assertRaises(ProviderError) as context:
                embedder.encode(["x"])
        self.assertIn("1024", str(context.exception))

    def test_short_response_is_rejected(self):
        embedder = self.make()
        with mock.patch.object(providers, "_request", return_value={"data": []}):
            with self.assertRaises(ProviderError):
                embedder.encode(["x"])


class TavilyClientTests(unittest.TestCase):
    def test_argument_validation(self):
        client = TavilyClient(api_key=SECRET)
        with self.assertRaises(ValueError):
            client.search("q", max_results=0)
        with self.assertRaises(ValueError):
            client.search("q", max_results=99)
        with self.assertRaises(ValueError):
            client.search("q", search_depth="deep")

    def test_results_are_truncated_and_typed(self):
        client = TavilyClient(api_key=SECRET)
        long_excerpt = "x" * 5000
        with mock.patch.object(providers, "_request", return_value={"results": [
            {"title": "t", "url": "https://example.test/a", "content": long_excerpt, "score": 0.9},
        ]}):
            results = client.search("q", max_results=5)
        self.assertEqual(len(results), 1)
        self.assertEqual(len(results[0].content), 1000)
        self.assertEqual(results[0].url, "https://example.test/a")

    def test_include_domains_is_forwarded(self):
        client = TavilyClient(api_key=SECRET)
        captured = {}

        def fake_request(url, *, token, payload, timeout, max_retries):
            captured.update(payload)
            return {"results": []}

        with mock.patch.object(providers, "_request", side_effect=fake_request):
            client.search("q", include_domains=["gov.cn"])
        self.assertEqual(captured["include_domains"], ["gov.cn"])


class DeepSeekClientTests(unittest.TestCase):
    def make(self, enabled=False):
        return DeepSeekClient(api_key=SECRET, base_url="https://example.test",
                              model="deepseek-test", teacher_enabled=enabled)

    def test_teacher_refuses_to_generate_while_disabled(self):
        with self.assertRaises(ProviderError) as context:
            self.make(enabled=False).complete("system", "user")
        self.assertIn("RAED_TEACHER_ENABLED", str(context.exception))

    def test_teacher_generates_when_enabled(self):
        with mock.patch.object(providers, "_request", return_value={
            "choices": [{"message": {"content": "answer"}}]
        }):
            self.assertEqual(self.make(enabled=True).complete("s", "u"), "answer")

    def test_list_models_returns_ids(self):
        with mock.patch.object(providers, "_request", return_value={
            "data": [{"id": "deepseek-flash"}, {"id": "deepseek-v4-pro"}]
        }):
            self.assertEqual(self.make().list_models(), ["deepseek-flash", "deepseek-v4-pro"])

    def test_empty_choices_is_an_error(self):
        with mock.patch.object(providers, "_request", return_value={"choices": []}):
            with self.assertRaises(ProviderError):
                self.make(enabled=True).complete("s", "u")


class CredentialLeakageTests(unittest.TestCase):
    """A credential must never appear in an exception message."""

    def test_http_error_does_not_echo_the_token(self):
        import urllib.error

        error = urllib.error.HTTPError(
            "https://example.test/v1/embeddings", 401, "Unauthorized", {}, None
        )
        with mock.patch.object(providers, "_request",
                               side_effect=ProviderError(f"HTTP 401: denied")):
            embedder = SiliconFlowEmbedder(api_key=SECRET, base_url="https://example.test/v1",
                                           model="m")
            with self.assertRaises(ProviderError) as context:
                embedder.encode(["x"])
        self.assertNotIn(SECRET, str(context.exception))


class ArkClientTests(unittest.TestCase):
    def make(self, enabled=False):
        from raed_agritrust.providers import ArkClient

        return ArkClient(api_key=SECRET, base_url="https://ark.example.test/api/v3",
                         model="ep-test-endpoint", teacher_enabled=enabled)

    def test_identifier_and_gate(self):
        self.assertEqual(self.make().provider_name, "ark")
        with self.assertRaises(ProviderError) as context:
            self.make(enabled=False).complete("s", "u")
        self.assertIn("RAED_TEACHER_ENABLED", str(context.exception))

    def test_missing_key_is_refused_before_any_request(self):
        from raed_agritrust.providers import ArkClient

        with self.assertRaises(ProviderError):
            ArkClient(api_key="", base_url="https://ark.example.test", model="m")

    def test_complete_posts_to_chat_completions_with_endpoint_id(self):
        captured = {}

        def fake_request(url, *, token, payload, timeout, max_retries):
            captured.update(url=url, token=token, payload=payload)
            return {"choices": [{"message": {"content": "ok"}}]}

        with mock.patch.object(providers, "_request", side_effect=fake_request):
            self.assertEqual(self.make(enabled=True).complete("sys", "usr"), "ok")
        self.assertEqual(captured["url"], "https://ark.example.test/api/v3/chat/completions")
        self.assertEqual(captured["payload"]["model"], "ep-test-endpoint")
        self.assertNotIn(SECRET, captured["url"])

    def test_list_models_returns_ids(self):
        with mock.patch.object(providers, "_request",
                               return_value={"data": [{"id": "ep-a"}, {"id": "ep-b"}]}):
            self.assertEqual(self.make().list_models(), ["ep-a", "ep-b"])


class TeacherFallbackTests(unittest.TestCase):
    def make_pair(self, primary_enabled=True, fallback_enabled=True):
        from raed_agritrust.providers import ArkClient, DeepSeekClient, TeacherWithFallback

        primary = ArkClient(api_key="k1", base_url="https://ark.example.test",
                            model="ep-1", teacher_enabled=primary_enabled)
        fallback = DeepSeekClient(api_key="k2", base_url="https://ds.example.test",
                                  model="m", teacher_enabled=fallback_enabled)
        return TeacherWithFallback(primary, fallback)

    def test_primary_answer_is_used_and_labelled(self):
        with mock.patch.object(providers, "_request", return_value={
            "choices": [{"message": {"content": "from-ark"}}]
        }):
            text, provider = self.make_pair().complete("s", "u")
        self.assertEqual((text, provider), ("from-ark", "ark"))

    def test_falls_back_to_deepseek_when_ark_fails(self):
        calls = []

        def fake_request(url, **kwargs):
            calls.append(url)
            if "ark.example" in url:
                raise ProviderError("HTTP 429: rate limited")
            return {"choices": [{"message": {"content": "from-deepseek"}}]}

        with mock.patch.object(providers, "_request", side_effect=fake_request):
            text, provider = self.make_pair().complete("s", "u")
        self.assertEqual((text, provider), ("from-deepseek", "deepseek"))
        self.assertEqual(len(calls), 2, "one ark attempt then one deepseek attempt")

    def test_both_failing_raises_a_combined_error(self):
        def fake_request(url, **kwargs):
            raise ProviderError(f"down: {url}")

        with mock.patch.object(providers, "_request", side_effect=fake_request):
            with self.assertRaises(ProviderError) as context:
                self.make_pair().complete("s", "u")
        message = str(context.exception)
        self.assertIn("primary (ark) failed", message)
        self.assertIn("fallback (deepseek) also failed", message)

    def test_closed_gate_is_not_bypassed_by_the_fallback(self):
        # The whole point of the gate: if generation is disabled, the second
        # provider must refuse too, or the gate would be meaningless.
        gate_message = "Teacher generation is disabled"
        with mock.patch.object(providers, "_request", return_value={
            "choices": [{"message": {"content": "should not happen"}}]
        }):
            with self.assertRaises(ProviderError) as context:
                self.make_pair(primary_enabled=False, fallback_enabled=False).complete("s", "u")
        self.assertIn("RAED_TEACHER_ENABLED", str(context.exception))
        self.assertNotIn("should not happen", str(context.exception))
        del gate_message

    def test_gate_flag_requires_both_providers_enabled(self):
        self.assertFalse(self.make_pair(primary_enabled=True, fallback_enabled=False).teacher_enabled)
        self.assertFalse(self.make_pair(primary_enabled=False, fallback_enabled=True).teacher_enabled)
        self.assertTrue(self.make_pair().teacher_enabled)


if __name__ == "__main__":
    unittest.main()
