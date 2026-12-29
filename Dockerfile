FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bridge.py savegame.py worldmap.py routing.py engines.py infrastructure.py ./

USER nobody

CMD ["python", "bridge.py"]
