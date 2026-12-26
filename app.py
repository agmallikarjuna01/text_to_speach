import os
import tempfile

from flask import Flask, request, jsonify, send_from_directory, send_file
from flask_cors import CORS
from gtts import gTTS
from pypdf import PdfReader
from pypdf.errors import PdfReadError

app=Flask(__name__)

CORS(app)

@app.route('/')
def home():
    return send_from_directory('front', 'index.html')

@app.route('/api/convert', methods=['POST'])
def process():
    uploaded_file = request.files.get('file')

    if uploaded_file and uploaded_file.filename:
        filename = uploaded_file.filename.lower()
        if filename.endswith('.txt'):
            try:
                result = uploaded_file.read().decode('utf-8-sig')
            except UnicodeDecodeError:
                return jsonify({'error': 'The uploaded text file must use UTF-8 encoding.'}), 400
        elif filename.endswith('.pdf'):
            try:
                reader = PdfReader(uploaded_file.stream)
                result = '\n'.join(page.extract_text() or '' for page in reader.pages)
            except PdfReadError:
                return jsonify({'error': 'The uploaded PDF could not be read.'}), 400
        else:
            return jsonify({'error': 'Only PDF and TXT files are supported.'}), 400
    else:
        data = request.get_json(silent=True) or {}
        result = str(request.form.get('name', data.get('name', ''))).strip()

    if not result.strip():
        return jsonify({'error': 'The uploaded file does not contain readable text.'}), 400

    output_path = None
    try:
        fd, output_path = tempfile.mkstemp(suffix='.mp3')
        os.close(fd)
        tts = gTTS(text=result, lang='en')
        tts.save(output_path)

        response = send_file(
            output_path,
            mimetype='audio/mpeg',
            as_attachment=False,
            download_name='speech.mp3',
        )

        def remove_output_file():
            if output_path and os.path.exists(output_path):
                os.remove(output_path)

        response.call_on_close(remove_output_file)
        return response
    except Exception as exc:
        if output_path and os.path.exists(output_path):
            os.remove(output_path)
        app.logger.exception('Text-to-speech conversion failed: %s', exc)
        return jsonify({'error': 'Unable to generate audio right now. Please try again.'}), 502

if __name__=="__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))