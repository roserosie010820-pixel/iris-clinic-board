FROM python:3.12-slim
WORKDIR /app
COPY server.py index.html ./
ENV PORT=8080
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python3 -c "import urllib.request,os;urllib.request.urlopen('http://localhost:'+os.environ.get('PORT','8080')+'/healthz')"
CMD ["python3", "server.py"]
