# panelproof — reproducible build. Python 3.12 + Pillow; no GPU, no API keys needed.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8

WORKDIR /app
COPY . .
# Editable install keeps the bundled font path (assets/fonts) valid.
RUN pip install --no-cache-dir -e ".[dev]"

# Default: run the test suite, regenerate the set and compare hashes, then the offline validator.
# Evidence from the validator goes to /tmp so the image's committed evidence is not overwritten.
CMD ["sh", "-c", "python -m pytest -q && python -m panelproof.cli repro && python -m panelproof.cli validate --tasks tasks/full --evidence /tmp/validation-evidence"]
