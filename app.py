import os
import tempfile
import threading
import time
import uuid

from flask import Flask, request, jsonify, send_from_directory, send_file
from flask_cors import CORS
from gtts import gTTS
from pypdf import PdfReader
from pypdf.errors import PdfReadError

app=Flask(__name__)

CORS(app)

VISITOR_COOKIE = 'vocalis_visitor_id'
VISITOR_COUNT_FILE = os.path.join(app.root_path, 'visitor_count.txt')
LIVE_USER_TIMEOUT_SECONDS = 60
visitor_count_lock = threading.Lock()
live_visitors = {}
live_visitors_lock = threading.Lock()


def read_visitor_count():
    try:
        with open(VISITOR_COUNT_FILE, 'r', encoding='utf-8') as count_file:
            return max(0, int(count_file.read().strip()))
    except (FileNotFoundError, ValueError):
        return 0


def increment_visitor_count():
    with visitor_count_lock:
        total = read_visitor_count() + 1
        temporary_file = f'{VISITOR_COUNT_FILE}.tmp'
        with open(temporary_file, 'w', encoding='utf-8') as count_file:
            count_file.write(str(total))
        os.replace(temporary_file, VISITOR_COUNT_FILE)
        return total


def get_visitor_id():
    visitor_id = request.cookies.get(VISITOR_COOKIE)
    if visitor_id:
        return visitor_id, False
    return str(uuid.uuid4()), True


def set_visitor_cookie(response, visitor_id):
    response.set_cookie(
        VISITOR_COOKIE,
        visitor_id,
        max_age=60 * 60 * 24 * 365,
        httponly=True,
        samesite='Lax',
    )
    return response


def touch_live_visitor(visitor_id):
    now = time.monotonic()
    with live_visitors_lock:
        live_visitors[visitor_id] = now
        return sum(
            last_seen > now - LIVE_USER_TIMEOUT_SECONDS
            for last_seen in live_visitors.values()
        )


def get_live_user_count():
    now = time.monotonic()
    with live_visitors_lock:
        expired = [
            visitor_id
            for visitor_id, last_seen in live_visitors.items()
            if last_seen <= now - LIVE_USER_TIMEOUT_SECONDS
        ]
        for visitor_id in expired:
            live_visitors.pop(visitor_id, None)
        return len(live_visitors)


@app.route('/')
def home():
    visitor_id, is_new_visitor = get_visitor_id()
    if is_new_visitor:
        increment_visitor_count()
    response = send_from_directory('front', 'index.html')
    return set_visitor_cookie(response, visitor_id)


@app.route('/api/stats')
def stats():
    visitor_id, is_new_visitor = get_visitor_id()
    if is_new_visitor:
        total_visitors = increment_visitor_count()
    else:
        total_visitors = read_visitor_count()

    response = jsonify({
        'total_visitors': total_visitors,
        'live_users': get_live_user_count(),
    })
    return set_visitor_cookie(response, visitor_id)


@app.route('/api/heartbeat', methods=['POST'])
def heartbeat():
    visitor_id, is_new_visitor = get_visitor_id()
    if is_new_visitor:
        increment_visitor_count()
    live_users = touch_live_visitor(visitor_id)
    response = jsonify({
        'total_visitors': read_visitor_count(),
        'live_users': live_users,
    })
    return set_visitor_cookie(response, visitor_id)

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