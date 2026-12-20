# The web service in one package. Built and started by: docker compose up -d --build
# Keys, company documents and ratings are not inside; compose.yaml passes them in when it starts.
FROM python:3.10.19-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

# The packages first: they change rarely, so a change of our code does not install them again.
# The tools for tests, data preparation and plots are left out, and the installer is removed at the end: what is not
# inside cannot have a security hole.
COPY requirements.lock .
RUN grep -vE '^(pandas|pyarrow|matplotlib|contourpy|cycler|fonttools|kiwisolver|pillow|pyparsing|pytest|pluggy|iniconfig|ruff)==' requirements.lock > service.lock \
    && pip install --no-cache-dir --no-deps -r service.lock \
    && pip uninstall -y --root-user-action=ignore setuptools wheel pip

COPY pyproject.toml versions.yaml endpoints.yaml ./
COPY src src
COPY prompts prompts
COPY questions questions
COPY results results
COPY web web
ENV PYTHONPATH=/app/src

USER 1000:1000
EXPOSE 8000
CMD ["uvicorn", "mittelrag.service:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "warning"]
