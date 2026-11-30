# The haddolib server as a Docker image (README section 5.5).
# Container Manager builds it on the NAS, from the files make deploy-server copies there.
FROM python:3.14-slim

WORKDIR /app
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt
COPY src/haddolib/ src/haddolib/

# haddolib is found through PYTHONPATH; the package itself is not installed.
ENV PYTHONPATH=/app/src

# --host 0.0.0.0: inside the container, listen on every network address, so the
# port mapping in compose.yaml reaches the server (127.0.0.1 would be unreachable).
CMD ["uvicorn", "--factory", "haddolib.server:app_from_environment", "--host", "0.0.0.0", "--port", "8000"]
