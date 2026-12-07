FROM python:3.12-slim
WORKDIR /app
COPY PasarelaPrueba/pasarela.py .
RUN useradd -r -u 10001 pasarela
USER pasarela
EXPOSE 5100
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:5100/health',timeout=2)"
CMD ["python", "-I", "pasarela.py"]
