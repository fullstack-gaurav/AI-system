#!/bin/sh
set -eu

host="${REDIS_HOST:-redis}"
stream="${REDIS_STREAM:-conversation_events}"
group="${REDIS_GROUP:-conversation_workers}"

until redis-cli -h "$host" ping | grep -q PONG; do
  sleep 1
done

if redis-cli -h "$host" XGROUP CREATE "$stream" "$group" '$' MKSTREAM; then
  echo "created stream ${stream} and group ${group}"
else
  if redis-cli -h "$host" XINFO GROUPS "$stream" | grep -q "$group"; then
    echo "stream ${stream} group ${group} already exists"
  else
    echo "failed to create stream ${stream}" >&2
    exit 1
  fi
fi
