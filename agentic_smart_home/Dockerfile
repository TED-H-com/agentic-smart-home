ARG BUILD_FROM=docker.io/library/python:3.13-alpine
FROM ${BUILD_FROM}
WORKDIR /app
COPY server.py index.html /app/
USER 65532:65532
CMD ["python3", "-I", "/app/server.py"]
