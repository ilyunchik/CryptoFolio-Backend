import unittest
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
import main


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        main.balances.clear()
        self.client = TestClient(main.app)
        self.addr = "0x" + "a" * 40

    def test_networks(self):
        self.assertEqual(main.networks(self.addr), ["ETH", "BNB"])
        self.assertEqual(main.networks("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"), ["BTC"])
        self.assertEqual(main.networks("11111111111111111111111111111111"), ["SOL"])
        self.assertEqual(self.client.post("/portfolio", json={"address": "bad"}).status_code, 422)

    @patch("main.market", new_callable=AsyncMock)
    @patch("main.amount", new_callable=AsyncMock)
    def test_total_and_cache(self, amount, market):
        market.return_value = {s: {"price": 2} for s in main.symbols}
        amount.return_value = Decimal("1.5")
        for _ in range(2):
            result = self.client.post("/portfolio", json={"address": self.addr}).json()
            self.assertEqual(float(result["total"]), 18)
        self.assertEqual(amount.await_count, 6)

    @patch("main.market", new_callable=AsyncMock)
    @patch("main.amount", new_callable=AsyncMock)
    def test_partial(self, amount, market):
        market.return_value = {}
        amount.side_effect = [TimeoutError()] + [Decimal(0)] * 5
        result = self.client.post("/portfolio", json={"address": self.addr}).json()
        self.assertIsNone(result["total"])
        self.assertEqual(result["errors"], ["ETH/ETH"])

