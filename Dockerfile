FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY linuxhealth ./linuxhealth
COPY examples ./examples
RUN python -m pip install --no-cache-dir .
USER 65534:65534
ENTRYPOINT ["linux-health"]
