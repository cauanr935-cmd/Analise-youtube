FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 libgles2 libegl1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/backend
# torch só de CPU: evita baixar gigabytes de CUDA
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu
COPY pyproject.toml ./
RUN mkdir app && touch app/__init__.py && pip install --no-cache-dir '.[vision]'
COPY . .
RUN pip install --no-cache-dir --no-deps -e . && useradd -m app && mkdir -p /srv/models /srv/data \
    && chown app /srv/models /srv/data
ENV HF_HOME=/srv/models/vendor/hf PADDLE_PDX_CACHE_HOME=/srv/models/vendor/paddlex
USER app
EXPOSE 8000
CMD ["sh", "-c", "python -m app.cli migrate && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
