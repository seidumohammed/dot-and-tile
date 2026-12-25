# One image holds the website and the API. The website is public. The API listens only
# inside the container.

FROM python:3.12-slim AS pictures
WORKDIR /shop/server
COPY server/requirements.txt server/requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY server ./
RUN python -m artwork.build

FROM node:22-slim AS web
WORKDIR /shop/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
COPY --from=pictures /shop/web/public/pictures ./public/pictures
RUN npm run build && npm prune --omit=dev

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NODE_ENV=production
COPY --from=web /usr/local/bin/node /usr/local/bin/node
WORKDIR /shop
COPY server/requirements.txt server/
RUN pip install --no-cache-dir -r server/requirements.txt
COPY server/app server/app
COPY server/seed server/seed
COPY server/migrations server/migrations
COPY server/alembic.ini server/
COPY scripts/start.sh scripts/
COPY --from=web /shop/web/node_modules web/node_modules
COPY --from=web /shop/web/build web/build
COPY --from=web /shop/web/package.json /shop/web/server.js web/
RUN useradd --system shop
USER shop
# Used when the host does not choose a port with PORT.
EXPOSE 10000
CMD ["bash", "scripts/start.sh"]
