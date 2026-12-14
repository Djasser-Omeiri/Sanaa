# The React app behind Traefik (task M5.2). Build from the frontend folder:
#   docker build -t sanaa/frontend frontend
# Stage 1 builds the static files; stage 2 serves them with nginx on port 8080.
FROM node:24.12.0-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# "/api/v1": the API of the host that served the app, so the same image works on localhost
# and on the S1 address of the servers (Traefik sends /api/v1/... to the services).
ARG VITE_API_URL=/api/v1
ENV VITE_API_URL=$VITE_API_URL VITE_USE_MOCK_AUTH=false
RUN npm run build

FROM nginx:1.29.4-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
