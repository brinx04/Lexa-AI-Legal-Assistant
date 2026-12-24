package main

// SSE hub — fans Kafka events out to connected browsers.
//
// Each connected browser registers under its user's key, a hash of the email
// that the Next.js server sends as X-User-Key. Events carry their owner's key,
// so a broadcast only reaches that user's open tabs.

import "sync"

const clientBufferSize = 64

type client struct {
	userKey string
	ch      chan []byte
}

type Hub struct {
	mu      sync.RWMutex
	clients map[*client]struct{}
}

func newHub() *Hub {
	return &Hub{clients: make(map[*client]struct{})}
}

func (h *Hub) register(userKey string) *client {
	c := &client{userKey: userKey, ch: make(chan []byte, clientBufferSize)}
	h.mu.Lock()
	h.clients[c] = struct{}{}
	h.mu.Unlock()
	sseClients.Inc()
	return c
}

func (h *Hub) unregister(c *client) {
	h.mu.Lock()
	delete(h.clients, c)
	h.mu.Unlock()
	sseClients.Dec()
}

// broadcast delivers the payload to every client of one user without ever waiting
// for a slow one. If a client's buffer is full its oldest frame is dropped, so the
// latest event, often "finished", still arrives.
func (h *Hub) broadcast(userKey string, payload []byte) int {
	h.mu.RLock()
	defer h.mu.RUnlock()

	delivered := 0
	for c := range h.clients {
		if c.userKey != userKey {
			continue
		}
		c.push(payload)
		delivered++
	}
	return delivered
}

func (c *client) push(payload []byte) {
	for {
		select {
		case c.ch <- payload:
			return
		default:
		}
		select {
		case <-c.ch: // make room
		default:
		}
	}
}
