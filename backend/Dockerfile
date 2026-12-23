FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV TWIGGY_EMBEDDING_CACHE=/opt/twiggy-models
RUN useradd --create-home twiggy \
    && install -d -o twiggy -g twiggy /opt/twiggy-models \
    && chown twiggy:twiggy /app
COPY app app
USER twiggy
RUN python -m app.food_memory --download-model \
    && HF_HUB_OFFLINE=1 python -c 'from app.food_memory import embed; assert len(embed("food memory smoke check")) == 384'
COPY data data
COPY web web
EXPOSE 8000
CMD ["sh", "-c", "export GENIE_MCP_URL=\"${GENIE_MCP_URL:-http://127.0.0.1:${PORT:-8000}/mcp}\"; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
