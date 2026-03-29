from flask import Flask, request, jsonify
import os
import uuid
from deepgram import DeepgramClient, PrerecordedOptions
import threading

app = Flask(__name__)

DEEPGRAM_API_KEY = '2c8e8f6487dae8c0858b564d04019c6aa9e00e6c'

# Хранилище результатов в памяти
results = {}

def _transcribe_async(job_id: str, file_buffer: bytes, mimetype: str):
    """Транскрибация в отдельном потоке"""
    try:
        dg_client = DeepgramClient(api_key=DEEPGRAM_API_KEY)
        options = PrerecordedOptions(
            punctuate=True,
            language='ru',
            paragraphs=True,
            utterances=True
        )
        response = dg_client.listen.rest.v("1").transcribe_file(
            {"buffer": file_buffer, "mimetype": mimetype}, options
        )
        paragraphs_data = response.results.channels[0].alternatives[0].paragraphs
        if paragraphs_data and paragraphs_data.paragraphs:
            full_text = ""
            for paragraph in paragraphs_data.paragraphs:
                sentences = " ".join([s.text for s in paragraph.sentences])
                full_text += sentences + "\n\n"
            results[job_id] = {"status": "done", "text": full_text.strip()}
        else:
            text = response.results.channels[0].alternatives[0].transcript
            results[job_id] = {"status": "done", "text": text}
    except Exception as e:
        results[job_id] = {"status": "error", "text": str(e)}


@app.route('/')
def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>Транскрибация видео</title>
        <style>
            body { font-family: Arial, sans-serif; max-width: 800px; margin: 40px auto; padding: 0 20px; }
            button { padding: 10px 20px; background: #4CAF50; color: white; border: none; cursor: pointer; border-radius: 4px; }
            button:disabled { background: #aaa; cursor: not-allowed; }
            input[type=file] { margin: 10px 0; }
        </style>
    </head>
    <body>
        <h2>Транскрибация видео через Deepgram</h2>
        <form action="/upload" method="post" enctype="multipart/form-data">
            <input type="file" name="file" accept="video/*,audio/*">
            <br><br>
            <button type="submit">Загрузить и транскрибировать</button>
        </form>
    </body>
    </html>
    """


@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return "Файл не выбран", 400
    file = request.files['file']
    if file.filename == '':
        return "Файл не выбран", 400

    file_buffer = file.read()
    mimetype = file.mimetype

    # Создаём job и запускаем транскрибацию в фоне
    job_id = str(uuid.uuid4())
    results[job_id] = {"status": "processing"}
    thread = threading.Thread(target=_transcribe_async, args=(job_id, file_buffer, mimetype))
    thread.daemon = True
    thread.start()

    # Сразу возвращаем страницу ожидания
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>Обработка...</title>
        <style>
            body {{ font-family: Arial, sans-serif; max-width: 800px; margin: 40px auto; padding: 0 20px; }}
            .spinner {{ font-size: 2em; margin: 20px 0; }}
            .result {{ background: #f9f9f9; border-left: 4px solid #4CAF50; padding: 15px; line-height: 1.7; display: none; }}
            .error {{ color: red; }}
            a {{ color: #4CAF50; }}
        </style>
    </head>
    <body>
        <h2>Транскрибация видео через Deepgram</h2>
        <div id="status" class="spinner">⏳ Обрабатывается, подождите...</div>
        <div id="result" class="result"></div>
        <br>
        <a href="/">← Загрузить другой файл</a>

        <script>
            const jobId = "{job_id}";
            function poll() {{
                fetch("/status/" + jobId)
                    .then(r => r.json())
                    .then(data => {{
                        if (data.status === "processing") {{
                            setTimeout(poll, 3000);
                        }} else if (data.status === "done") {{
                            document.getElementById("status").style.display = "none";
                            const resultDiv = document.getElementById("result");
                            const paragraphs = data.text.split("\\n\\n")
                                .filter(p => p.trim())
                                .map(p => "<p>" + p + "</p>")
                                .join("");
                            resultDiv.innerHTML = paragraphs;
                            resultDiv.style.display = "block";
                        }} else {{
                            document.getElementById("status").innerHTML = 
                                "<span class='error'>❌ Ошибка: " + data.text + "</span>";
                        }}
                    }});
            }}
            poll();
        </script>
    </body>
    </html>
    """


@app.route('/status/<job_id>')
def check_status(job_id):
    result = results.get(job_id, {"status": "error", "text": "Job not found"})
    return jsonify(result)


if __name__ == "__main__":
    app.run(debug=True)