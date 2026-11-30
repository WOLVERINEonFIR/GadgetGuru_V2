import unittest

from app.retailer_urls import retailer_search_urls


class RetailerSearchUrlTests(unittest.TestCase):
    def test_generates_urls_for_brand_and_model(self):
        self.assertEqual(
            retailer_search_urls("Samsung", "Galaxy S25"),
            {
                "amazon_india": "https://www.amazon.in/s?k=Samsung+Galaxy+S25",
                "flipkart": "https://www.flipkart.com/search?q=Samsung+Galaxy+S25",
            },
        )

    def test_encodes_special_characters_and_normalizes_whitespace(self):
        self.assertEqual(
            retailer_search_urls("  Xiaomi  ", "  14 Civi & Pro  "),
            {
                "amazon_india": "https://www.amazon.in/s?k=Xiaomi+14+Civi+%26+Pro",
                "flipkart": "https://www.flipkart.com/search?q=Xiaomi+14+Civi+%26+Pro",
            },
        )

    def test_returns_empty_urls_without_a_phone_name(self):
        self.assertEqual(
            retailer_search_urls(None, " "),
            {"amazon_india": None, "flipkart": None},
        )
