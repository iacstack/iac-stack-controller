# SPDX-License-Identifier: Apache-2.0
FROM node:24-bookworm AS build
WORKDIR /app
COPY SHA256SUMS ./
RUN mkdir packages && cd packages && \
    for archive in iacstack-backstage-plugin-iacstack-0.3.0.tgz iacstack-backstage-plugin-iacstack-backend-0.3.0.tgz; do \
      curl -fsSL --retry 3 "https://github.com/iacstack/backstage-plugin-iacstack/releases/download/v0.3.0/$archive" -o "$archive" || exit 1; \
    done && sha256sum --strict -c ../SHA256SUMS
RUN curl -fsSL --retry 3 https://raw.githubusercontent.com/iacstack/backstage-plugin-iacstack/v0.3.0/examples/golden.yaml -o golden.yaml && \
    echo "29280c62d36d0955c158699b28ea2f0b61800326b0d6d0f5d008581fa5498480  golden.yaml" | sha256sum -c -
COPY package.json package-lock.json ./
RUN npm ci --legacy-peer-deps --no-audit --no-fund --ignore-scripts && npm rebuild better-sqlite3 esbuild --nodedir=/usr/local
COPY app.jsx browser.js build.mjs ./
RUN node build.mjs

FROM node:24-bookworm-slim
WORKDIR /app
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/dist ./dist
COPY --from=build /app/golden.yaml ./
COPY user.yaml server.cjs package.json ./
USER node
CMD ["node", "server.cjs", "--config", "/config/app-config.yaml", "--config", "/config/registry.yaml"]
