import unittest
from unittest.mock import patch

from slowapi.errors import RateLimitExceeded
from starlette.requests import Request

import main


PHONE = {"id": 1, "brand": "Samsung", "model_name": "Galaxy S25", "price_min_inr": 50000, "score": 90, "specs": {}, "scores": {}}
RANKING = {"picks": [{"id": 1, "rank": 1, "ai_score": 95, "reason": "Great choice."}], "summary": "Strong pick."}
PAYLOAD = {"intent": "everyday_value", "price_max": 60000}


class RecommendRateLimitTests(unittest.TestCase):
    def setUp(self):
        main.limiter._storage.reset()
        self.shortlist = patch.object(main, "shortlist", return_value=[PHONE])
        self.scoring = patch.object(main, "score_and_rank", return_value=[PHONE])
        self.ranking = patch.object(main, "rank", return_value=RANKING)
        self.database = patch.object(main.psycopg, "connect")
        self.shortlist.start()
        self.scoring.start()
        self.ranking.start()
        self.database.start()

    def tearDown(self):
        self.shortlist.stop()
        self.scoring.stop()
        self.ranking.stop()
        self.database.stop()

    def request(self):
        return Request({
            "type": "http",
            "method": "POST",
            "path": "/recommend",
            "headers": [],
            "client": ("198.51.100.10", 12345),
            "app": main.app,
        })

    def test_requests_below_limit_succeed(self):
        for _ in range(2):
            response = main.recommend(self.request(), main.RecommendRequest(**PAYLOAD))
            self.assertEqual(response["ai_status"], "available")

    def test_excess_request_returns_429_without_ranking_or_scoring(self):
        for _ in range(10):
            self.assertEqual(main.recommend(self.request(), main.RecommendRequest(**PAYLOAD))["ai_status"], "available")

        with self.assertRaises(RateLimitExceeded) as raised:
            main.recommend(self.request(), main.RecommendRequest(**PAYLOAD))
        response = main.recommendation_rate_limit_handler(self.request(), raised.exception)

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.body, b'{"detail":"Recommendation request limit exceeded. Please try again later."}')
        self.assertEqual(main.rank.call_count, 10)
        self.assertEqual(main.score_and_rank.call_count, 10)
        self.assertEqual(main.shortlist.call_count, 10)
