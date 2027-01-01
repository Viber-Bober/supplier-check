# supplier-check container: the command-line check (supplier.py) and everything its tests need.

# Node is only needed for the test of the web page rules (vat.js).
FROM node:22-bookworm-slim AS node

FROM python:3.12-slim-bookworm
COPY --from=node /usr/local/bin/node /usr/local/bin/node
RUN useradd --create-home --uid 10001 app \
    && mkdir /app \
    && chown app:app /app
WORKDIR /app
COPY --chown=app:app . .
USER 10001
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python3", "supplier.py"]
CMD ["rules"]
