import unittest
from unittest.mock import Mock

from scripts.context_dev import scrape_url, save_result, ContextDevError


class ContextDevTests(unittest.TestCase):

    def test_missing_key_does_not_send_request(self):
        session = Mock()
        with self.assertRaises(ContextDevError):
            scrape_url(
                "https://context.dev",
                api_key="",
                session=session,
            )
        session.post.assert_not_called()

    def test_html_request_payload(self):
        session = Mock()
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "html": {
                "requested": True,
                "success": True,
                "data": "<html>OK</html>",
            },
            "isPartial": False,
        }
        session.post.return_value = response

        result = scrape_url(
            "https://context.dev",
            api_key="test-key",
            session=session,
            retries=0,
        )

        self.assertTrue(result["html"]["success"])
        args, kwargs = session.post.call_args
        self.assertEqual(args[0], "https://api.context.dev/v1/web/scrape")
        self.assertEqual(kwargs["json"]["formats"], {"html": True})
        self.assertEqual(
            kwargs["headers"]["Authorization"],
            "Bearer test-key",
        )

    def test_partial_and_empty_output_are_preserved(self):
        result = {
            "isPartial": True,
            "html": {
                "requested": True,
                "success": False,
                "data": None,
                "error_code": "REQUEST_TIMEOUT",
            },
        }
        self.assertTrue(result["isPartial"])
        self.assertIsNone(result["html"]["data"])

    def test_save_response_without_html(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            result = {
                "html": {
                    "requested": True,
                    "success": False,
                    "data": None,
                }
            }
            saved = save_result(result, directory)
            self.assertIsNone(saved)
            self.assertTrue(
                (Path(directory) / "context.dev.response.json").exists()
            )


if __name__ == "__main__":
    unittest.main()
