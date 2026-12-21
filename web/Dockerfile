# Web-Image: React-Oberfläche (statisch) + nginx als Token-Vermittler (Backend-for-Frontend).
#
# Bauen (im Ordner web/):  docker build -t localhost:5111/rag-web:<tag> .
# Die Tokens kommen erst beim Start aus der Umgebung (Kubernetes-Secret), nie ins Image.

# 1. Oberfläche bauen (TypeScript-Prüfung + Vite-Build), Versionen fest aus package-lock.json
FROM node:22-alpine AS bau
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# 2. Ausliefern mit nginx – Variante ohne root-Rechte (Benutzer 101, Port 8080)
FROM nginxinc/nginx-unprivileged:stable-alpine
# nginx ersetzt beim Start ${TOKEN_...} und ${API_ADRESSE} in Vorlagen aus /etc/nginx/templates
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=bau /web/dist /usr/share/nginx/html
EXPOSE 8080
