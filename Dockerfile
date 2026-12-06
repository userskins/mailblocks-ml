FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY scripts ./scripts
COPY data/demo ./data/demo
COPY examples ./examples
RUN python -m mailblocks.train
RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import json,urllib.request; assert json.load(urllib.request.urlopen('http://127.0.0.1:8000/health'))['model_loaded']"
CMD ["uvicorn", "mailblocks.app:app", "--host", "0.0.0.0", "--port", "8000"]
