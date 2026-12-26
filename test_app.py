import io
import tempfile
import unittest
from unittest.mock import patch
import os

import app


def save_mock_audio(path):
    with open(path, "wb") as audio_file:
        audio_file.write(b"audio")


class AppTests(unittest.TestCase):
    def setUp(self):
        self.count_file = tempfile.NamedTemporaryFile(delete=False)
        self.count_file.close()
        app.VISITOR_COUNT_FILE = self.count_file.name
        with app.live_visitors_lock:
            app.live_visitors.clear()

    def tearDown(self):
        os.remove(self.count_file.name)

    def test_empty_text_returns_400(self):
        client = app.app.test_client()
        response = client.post("/api/convert", data={"name": "   "})
        self.assertEqual(response.status_code, 400)
        self.assertIn("readable text", response.get_json()["error"])

    def test_txt_upload_creates_audio(self):
        client = app.app.test_client()

        with patch("app.gTTS") as mock_gtts:
            mock_gtts.return_value.save.side_effect = save_mock_audio
            response = client.post(
                "/api/convert",
                data={"file": (io.BytesIO(b"Hello text"), "sample.txt")},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "audio/mpeg")
        self.assertEqual(response.data, b"audio")
        response.close()

    def test_visitor_stats_and_live_heartbeat(self):
        client = app.app.test_client()

        home_response = client.get("/")
        self.assertEqual(home_response.status_code, 200)

        stats_response = client.get("/api/stats")
        stats = stats_response.get_json()
        self.assertEqual(stats["total_visitors"], 1)
        self.assertEqual(stats["live_users"], 0)

        heartbeat_response = client.post("/api/heartbeat")
        heartbeat = heartbeat_response.get_json()
        self.assertEqual(heartbeat["total_visitors"], 1)
        self.assertEqual(heartbeat["live_users"], 1)


if __name__ == "__main__":
    unittest.main()
