package main

// Prometheus metrics for the notifier. Scraped at GET /metrics by the
// Prometheus container (see infra/prometheus/prometheus.yml) and visualised
// in the provisioned Grafana dashboard.

import (
	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promauto"
)

var (
	eventsConsumed = promauto.NewCounterVec(prometheus.CounterOpts{
		Name: "lexa_notifier_events_consumed_total",
		Help: "Kafka events consumed from the document events topic, by event type.",
	}, []string{"event_type"})

	eventsDelivered = promauto.NewCounter(prometheus.CounterOpts{
		Name: "lexa_notifier_events_delivered_total",
		Help: "Events fanned out to connected SSE clients.",
	})

	invalidMessages = promauto.NewCounter(prometheus.CounterOpts{
		Name: "lexa_notifier_invalid_messages_total",
		Help: "Messages dropped because they were malformed or had no owner.",
	})

	sseClients = promauto.NewGauge(prometheus.GaugeOpts{
		Name: "lexa_notifier_sse_clients",
		Help: "Currently connected SSE clients.",
	})
)
