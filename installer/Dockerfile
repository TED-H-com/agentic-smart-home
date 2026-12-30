ARG BUILD_FROM=docker.io/library/python:3.13-alpine
FROM ${BUILD_FROM}
WORKDIR /app
COPY install.py payload.json ./
CMD ["python3", "-I", "-B", "/app/install.py"]
