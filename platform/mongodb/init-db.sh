#!/bin/sh
set -eu

host="${MONGO_HOST:-mongodb}"
username="${MONGO_INITDB_ROOT_USERNAME:-ds}"
password="${MONGO_INITDB_ROOT_PASSWORD:-ds}"
database="${MONGO_DB:-ai_agent}"
collection="${MONGO_COLLECTION:-agent_conversation}"

until mongosh --host "$host" --username "$username" --password "$password" --authenticationDatabase admin --quiet --eval 'db.adminCommand("ping").ok' >/dev/null 2>&1; do
  sleep 1
done

mongosh --host "$host" --username "$username" --password "$password" --authenticationDatabase admin --quiet --eval "
const target = db.getSiblingDB('${database}');
if (!target.getCollectionNames().includes('${collection}')) {
  target.createCollection('${collection}');
  print('created ${database}.${collection}');
} else {
  print('${database}.${collection} already exists');
}
"
