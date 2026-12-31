FROM python:3.12-slim
WORKDIR /app
COPY real_estate ./real_estate
COPY web ./web
ENV HOST=0.0.0.0 PORT=8766
EXPOSE 8766
HEALTHCHECK --interval=30s --timeout=3s CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8766/api/health')"
CMD ["python3", "-m", "real_estate.cli", "serve", "--host", "0.0.0.0", "--port", "8766"]
