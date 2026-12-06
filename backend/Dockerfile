FROM python:3.12.7-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/src
WORKDIR /app
COPY . /app
# Standard library only: nothing to drift, nothing to pin beyond the base image.
CMD ["python", "-m", "pms.cli", "demo"]
