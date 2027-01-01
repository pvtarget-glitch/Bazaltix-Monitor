FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir data && chown 10001 data
COPY assets/logo.svg assets/
COPY static static
COPY main.py checks.py notifications.py hub_login.py ./
USER 10001
CMD ["python","main.py"]
