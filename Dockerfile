FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py .

# No se ejecuta como root
RUN useradd -m mcp
USER mcp

CMD ["python", "server.py"]
