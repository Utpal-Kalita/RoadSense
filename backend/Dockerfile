FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir kafka-python
CMD ["python","main.py"]
