FROM node:20-bookworm-slim
ENV NODE_ENV=production
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends chromium ffmpeg fonts-liberation fonts-noto-color-emoji ca-certificates && rm -rf /var/lib/apt/lists/*
ENV PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
COPY package*.json ./
RUN npm install --omit=dev
COPY . .
# Build the Remotion Webpack bundle during image build, not in the 512 MB runtime.
RUN NODE_OPTIONS=--max-old-space-size=1024 node --input-type=module -e "import { bundle } from '@remotion/bundler'; await bundle({ entryPoint: '/app/src/index.jsx', outDir: '/app/build', publicPath: './', onProgress: (progress) => console.log('REMOTION_DOCKER_BUNDLE_PROGRESS', progress) }); console.log('REMOTION_DOCKER_BUNDLE_READY');"
EXPOSE 10000
CMD ["npm","start"]
