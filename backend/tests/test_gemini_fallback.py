import unittest
from unittest.mock import Mock, patch

from app import rank as rank_module


class ProviderError(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


class GeminiFallbackTests(unittest.TestCase):
    def setUp(self):
        self.circuit = rank_module.GeminiCircuitBreaker()
        self.rows = [{"id": 1, "specs": {"identity": {"brand": "Samsung", "model_name": "Galaxy S25"}}, "score": 90}]
        self.client = Mock()
        self.client.models.generate_content = Mock()
        self.client_patch = patch.object(rank_module, "client", self.client)
        self.circuit_patch = patch.object(rank_module, "_gemini_circuit", self.circuit)
        self.client_patch.start()
        self.circuit_patch.start()

    def tearDown(self):
        self.client_patch.stop()
        self.circuit_patch.stop()

    def test_success_returns_ai_result_and_closes_circuit(self):
        self.client.models.generate_content.return_value = Mock(text='{"picks": [{"id": 1, "rank": 1, "ai_score": 95, "reason": "Great choice."}], "summary": "Strong pick."}')

        result = rank_module.rank(self.rows, "everyday_value", "")

        self.assertEqual(result["summary"], "Strong pick.")
        self.assertIsNone(self.circuit.active_status())

    def test_quota_error_opens_circuit_and_skips_next_call(self):
        self.client.models.generate_content.side_effect = ProviderError(429, "Resource exhausted: quota exceeded")

        with self.assertRaises(rank_module.GeminiUnavailableError) as first_error:
            rank_module.rank(self.rows, "everyday_value", "")
        self.assertEqual(first_error.exception.ai_status, "quota_exhausted")

        with self.assertRaises(rank_module.GeminiUnavailableError) as second_error:
            rank_module.rank(self.rows, "everyday_value", "")
        self.assertEqual(second_error.exception.ai_status, "quota_exhausted")
        self.assertEqual(self.client.models.generate_content.call_count, 1)

    def test_transient_errors_use_unavailable_status(self):
        errors = [
            ProviderError(code, "Gemini server error") for code in (500, 502, 503, 504)
        ] + [
            ProviderError(None, "Temporary model unavailable"),
            TimeoutError("timed out"),
            ConnectionError("network failure"),
        ]
        for error in errors:
            self.circuit.reset()
            self.client.models.generate_content.side_effect = error
            with self.assertRaises(rank_module.GeminiUnavailableError) as caught:
                rank_module.rank(self.rows, "everyday_value", "")
            self.assertEqual(caught.exception.ai_status, "unavailable")

    def test_malformed_provider_response_uses_unavailable_status(self):
        self.client.models.generate_content.return_value = Mock(text="not valid json")

        with self.assertRaises(rank_module.GeminiUnavailableError) as caught:
            rank_module.rank(self.rows, "everyday_value", "")

        self.assertEqual(caught.exception.ai_status, "unavailable")

    def test_configuration_error_is_not_quota_exhaustion(self):
        self.client.models.generate_content.side_effect = ProviderError(401, "Invalid API key")

        with self.assertRaises(rank_module.GeminiUnavailableError) as caught:
            rank_module.rank(self.rows, "everyday_value", "")

        self.assertEqual(caught.exception.ai_status, "unavailable")

    def test_circuit_recovers_after_reset(self):
        self.client.models.generate_content.side_effect = ProviderError(503, "Service unavailable")
        with self.assertRaises(rank_module.GeminiUnavailableError):
            rank_module.rank(self.rows, "everyday_value", "")

        self.circuit.reset()
        self.client.models.generate_content.side_effect = None
        self.client.models.generate_content.return_value = Mock(text='{"picks": [], "summary": "Recovered."}')

        result = rank_module.rank(self.rows, "everyday_value", "")
        self.assertEqual(result["summary"], "Recovered.")

    def test_circuit_allows_a_new_gemini_attempt_after_cooldown(self):
        now = [100.0]
        circuit = rank_module.GeminiCircuitBreaker(clock=lambda: now[0])
        circuit.record_failure("unavailable", 300)

        self.assertEqual(circuit.active_status(), "unavailable")
        now[0] += 301

        self.assertIsNone(circuit.active_status())


class DeterministicFallbackTests(unittest.TestCase):
    def test_fallback_uses_deterministic_scores_without_ai_content(self):
        from main import _deterministic_picks

        phones = [
            {"id": 2, "brand": "B", "model_name": "Two", "price_min_inr": 20000, "score": 70, "specs": {}, "scores": {}},
            {"id": 1, "brand": "A", "model_name": "One", "price_min_inr": 10000, "score": 90, "specs": {}, "scores": {}},
        ]

        picks = _deterministic_picks(phones)

        self.assertEqual([pick["id"] for pick in picks], [1, 2])
        self.assertTrue(all(pick["ai_score"] is None and pick["reason"] is None for pick in picks))
