FROM python:3.12-slim
COPY wheels/*.whl /wheels/
RUN python -m pip install --no-index --find-links=/wheels numpy==2.2.6 scipy==1.15.3
WORKDIR /app
