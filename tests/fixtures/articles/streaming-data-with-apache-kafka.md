---
title: "Streaming Data with Apache Kafka"
author: "Grace Hopper"
source_url: "https://example.com/streaming-data-with-apache-kafka"
published_at: "2026-02-20"
tags: ["kafka", "postgres"]
---

# Streaming Data with Apache Kafka

This article streams domain events into Apache Kafka and stores projections in PostgreSQL.

## Kafka integration

Shared passage marker alpha: consumers commit their offsets after processing every batch, and the release pipeline publishes nightly snapshots while consumers keep consuming steadily.

## Persistence

Shared passage marker beta: the release pipeline publishes nightly snapshots and rolls forward automatically whenever consumers acknowledge the batch. Postgres stores the read models, and batch jobs run inside Docker containers.
