FROM python:3.12-slim
WORKDIR /srv
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-stack.txt && mkdir -p /data && chown 10001 /data
COPY ops ./ops
COPY samples ./samples
ENV HOME=/data OPS_DB=/data/ops.sqlite3
USER 10001
CMD ["python","-m","uvicorn","ops.main:app","--host","0.0.0.0","--port","8005"]
