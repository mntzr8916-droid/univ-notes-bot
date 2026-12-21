FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Ensure SQLite can write bot_data.db even when running as non-root (e.g. Hugging Face Spaces)
RUN chmod -R 777 /app

ENV PORT=7860
EXPOSE 7860

CMD ["python", "main.py"]
