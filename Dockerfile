FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml .
COPY src ./src
COPY data ./data

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir .

EXPOSE 8501

CMD ["streamlit", "run", "src/interface/web_app.py", "--server.address=0.0.0.0", "--server.port=8501"]