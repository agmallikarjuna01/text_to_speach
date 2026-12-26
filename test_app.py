import io
import unittest
from unittest.mock import patch

import app


def save_mock_audio(path):
    with open(path, "wb") as audio_file:
        audio_file.write(b"audio")


class AppTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
