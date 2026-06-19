# Dockerfile de DESENVOLVIMENTO (hot-reload via next dev).
# Para produção, troque o CMD por "npm run build && npm start" ou use
# build multi-stage com output standalone.
FROM node:20-alpine

WORKDIR /app

# Instala deps primeiro (camada cacheável).
COPY package.json ./
RUN npm install

COPY . .

EXPOSE 3000
CMD ["npm", "run", "dev"]
