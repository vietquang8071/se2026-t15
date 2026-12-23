FROM node:24-bookworm-slim AS base
RUN apt-get update && apt-get install -y --no-install-recommends openssl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace

FROM base AS deps
RUN npm install -g pnpm@11.1.1
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/
COPY apps/api/package.json apps/api/
COPY apps/audio/package.json apps/audio/
COPY packages/database/package.json packages/database/
ENV CI=true NEXT_TELEMETRY_DISABLED=1

FROM deps AS web-build
RUN --mount=type=cache,id=pnpm,target=/pnpm-store pnpm --filter @meeting-minutes/web install --frozen-lockfile --store-dir=/pnpm-store
COPY apps/web apps/web
RUN NEXT_STANDALONE=1 API_ORIGIN=http://api:3001 pnpm --filter @meeting-minutes/web build

FROM base AS web
ENV NODE_ENV=production HOSTNAME=0.0.0.0 NEXT_TELEMETRY_DISABLED=1
COPY --from=web-build /workspace/apps/web/.next/standalone ./
WORKDIR /workspace/apps/web
COPY --from=web-build /workspace/apps/web/.next/static .next/static
COPY --from=web-build /workspace/apps/web/public public
RUN mkdir -p .next/cache && chown node:node .next/cache
USER node
CMD ["node", "server.js"]

FROM deps AS api-build
RUN --mount=type=cache,id=pnpm,target=/pnpm-store pnpm --filter @meeting-minutes/api... install --frozen-lockfile --store-dir=/pnpm-store
COPY packages/database packages/database
RUN pnpm --filter @meeting-minutes/database build
COPY apps/api apps/api
RUN pnpm --filter @meeting-minutes/api build

FROM deps AS audio-build
RUN --mount=type=cache,id=pnpm,target=/pnpm-store pnpm --filter @meeting-minutes/audio install --frozen-lockfile --store-dir=/pnpm-store
COPY apps/audio apps/audio
RUN pnpm --filter @meeting-minutes/audio build

FROM base AS api
ENV NODE_ENV=production
COPY --from=api-build /workspace/node_modules node_modules
COPY --from=api-build /workspace/packages/database packages/database
WORKDIR /workspace/apps/api
COPY --from=api-build /workspace/apps/api/node_modules node_modules
COPY --from=api-build /workspace/apps/api/dist dist
COPY apps/api/package.json ./
USER node
CMD ["node", "dist/main.js"]

FROM base AS audio
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* && install -d -o node -g node /data/audio
ENV NODE_ENV=production AUDIO_HOST=0.0.0.0 AUDIO_STORAGE_DIR=/data/audio
COPY --from=audio-build /workspace/node_modules node_modules
WORKDIR /workspace/apps/audio
COPY --from=audio-build /workspace/apps/audio/node_modules node_modules
COPY --from=audio-build /workspace/apps/audio/dist dist
COPY apps/audio/package.json apps/audio/prisma.config.ts ./
COPY apps/audio/prisma prisma
USER node
CMD ["node", "dist/main.js"]
