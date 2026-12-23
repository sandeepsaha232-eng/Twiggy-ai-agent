FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV TWIGGY_EMBEDDING_CACHE=/opt/twiggy-models
COPY app app
RUN python -m app.food_memory --download-model
COPY data data
COPY web web
RUN useradd --create-home twiggy && chown -R twiggy:twiggy /app
USER twiggy
EXPOSE 8000
CMD ["sh", "-c", "export GENIE_MCP_URL=\"${GENIE_MCP_URL:-http://127.0.0.1:${PORT:-8000}/mcp}\"; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
