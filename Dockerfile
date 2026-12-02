FROM python:3.11-slim 
WORKDIR /app 
COPY . /app 
RUN pip install --no-cache-dir pandas numpy psycopg2-binary beautifulsoup4 playwright && playwright install chromium && playwright install-deps chromium 
CMD ["python", "pipeline.py"]
