FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/data FASTEMBED_CACHE_PATH=/models

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY agent agent
COPY apps apps
COPY data/personas data/personas
COPY evals/results evals/results
COPY gigsim gigsim
COPY mcp_servers mcp_servers
COPY rag rag

# Download the embedding model at build time, so containers start without the network.
RUN python -c "from rag.variants.semantic import embedding_model; embedding_model()"

RUN useradd --create-home app && mkdir /data && chown app /data
USER app
EXPOSE 8000
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
