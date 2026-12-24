package main

// Kafka reader — turns document events into "something changed" signals.
//
// Every copy of this service reads every partition, without a consumer group.
// A group would split the partitions between copies, so an event would often
// reach a copy that isn't holding the user's browser connection.
//
// Reading starts at the end of the topic and stores no position. Events missed
// during a restart don't matter: the browser re-fetches everything when it
// reconnects, and also at a slow interval while connected.

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"sync"
	"time"

	"github.com/segmentio/kafka-go"
)

// DocumentEvent holds what this service needs. The rest is passed through unread.
type DocumentEvent struct {
	EventType  string `json:"event_type"`
	DocumentID string `json:"document_id"`
	UserKey    string `json:"user_key"`
}

const retryDelay = 3 * time.Second

func runConsumer(ctx context.Context, cfg Config, hub *Hub) {
	partitions := findPartitions(ctx, cfg)
	log.Printf("[consumer] reading %d partition(s) of %q", len(partitions), cfg.KafkaTopic)

	var wg sync.WaitGroup
	for _, p := range partitions {
		wg.Add(1)
		go func() {
			defer wg.Done()
			readPartition(ctx, cfg, hub, p.ID)
		}()
	}
	wg.Wait()
}

// findPartitions waits until the broker answers and the topic exists.
func findPartitions(ctx context.Context, cfg Config) []kafka.Partition {
	for ctx.Err() == nil {
		for _, broker := range cfg.KafkaBrokers {
			partitions, err := kafka.LookupPartitions(ctx, "tcp", broker, cfg.KafkaTopic)
			if err == nil && len(partitions) > 0 {
				return partitions
			}
			log.Printf("[consumer] waiting for %q on %s: %v", cfg.KafkaTopic, broker, err)
		}
		sleep(ctx, retryDelay)
	}
	return nil
}

func readPartition(ctx context.Context, cfg Config, hub *Hub, partition int) {
	reader := kafka.NewReader(kafka.ReaderConfig{
		Brokers:   cfg.KafkaBrokers,
		Topic:     cfg.KafkaTopic,
		Partition: partition,
		MinBytes:  1,
		MaxBytes:  1e6,
		MaxWait:   500 * time.Millisecond,
	})
	defer reader.Close()
	if err := reader.SetOffset(kafka.LastOffset); err != nil {
		log.Printf("[consumer] partition %d: %v", partition, err)
	}

	for {
		msg, err := reader.ReadMessage(ctx)
		if ctx.Err() != nil {
			return
		}
		if err != nil {
			log.Printf("[consumer] partition %d: %v — retrying", partition, err)
			sleep(ctx, retryDelay)
			continue
		}
		handleMessage(hub, msg.Value)
	}
}

var errNoOwner = errors.New("event_type or user_key is missing")

// handleMessage sends one event to its owner's browsers. A message it can't
// attribute to a user is counted and dropped, never shown to anyone.
func handleMessage(hub *Hub, value []byte) int {
	var evt DocumentEvent
	err := json.Unmarshal(value, &evt)
	if err == nil && (evt.EventType == "" || evt.UserKey == "") {
		err = errNoOwner
	}
	if err != nil {
		invalidMessages.Inc()
		log.Printf("[consumer] ignoring invalid message: %v", err)
		return 0
	}
	eventsConsumed.WithLabelValues(evt.EventType).Inc()
	delivered := hub.broadcast(evt.UserKey, fmt.Appendf(nil, "data: %s\n\n", value))
	eventsDelivered.Add(float64(delivered))
	return delivered
}

func sleep(ctx context.Context, d time.Duration) {
	select {
	case <-ctx.Done():
	case <-time.After(d):
	}
}
