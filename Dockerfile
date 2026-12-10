FROM python:3.12-slim

# Tesseract OCR reads scanned invoices (PNG/JPG/scanned PDF)
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 user
WORKDIR /home/user/app
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user app ./app
COPY --chown=user samples ./samples
COPY --chown=user scripts ./scripts
COPY --chown=user tests ./tests
COPY --chown=user pytest.ini .
RUN mkdir -p data && chown -R user:user /home/user/app

USER user
# OMP_THREAD_LIMIT=1 makes Tesseract give the same result on every run
ENV DATA_DIR=/home/user/app/data DEMO_MODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1
EXPOSE 7860
# Hosts such as Render pass the port in $PORT; 7860 is the local / Hugging Face default
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
