FROM python:3.12-slim
WORKDIR /app
COPY AuthService/auth_service.py .
RUN useradd -r -u 10002 auth
USER auth
EXPOSE 8080
CMD ["python", "-u", "-I", "auth_service.py"]
