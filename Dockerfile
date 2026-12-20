FROM python:3.14-slim
WORKDIR /srv
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1 PORT=8080
RUN mkdir /data && chown 10001 /data
COPY app.py .
COPY assets ./assets
USER 10001
HEALTHCHECK --interval=15s --timeout=5s CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/state',timeout=3)"
CMD ["sh","-c","exec python -m uvicorn app:app --host 0.0.0.0 --port \"$PORT\" --workers 1"]

