package main

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

const aliceEvent = `{"event_type":"document.processing.completed","document_id":"d1","user_key":"alice"}`

func received(c *client) string {
	select {
	case frame := <-c.ch:
		return string(frame)
	default:
		return ""
	}
}

func TestEventReachesEveryTabOfItsOwnerOnly(t *testing.T) {
	hub := newHub()
	tab1, tab2, bob := hub.register("alice"), hub.register("alice"), hub.register("bob")
	if n := handleMessage(hub, []byte(aliceEvent)); n != 2 {
		t.Fatalf("delivered to %d clients, want 2", n)
	}
	want := "data: " + aliceEvent + "\n\n"
	if received(tab1) != want || received(tab2) != want {
		t.Error("the owner's tabs did not get the event")
	}
	if got := received(bob); got != "" {
		t.Errorf("another user received %q", got)
	}
}

func TestMessagesWithoutAnOwnerReachNobody(t *testing.T) {
	hub := newHub()
	hub.register("alice")
	for _, value := range []string{`not json`, `{}`, `{"event_type":"x"}`, `{"event_type":"x","user_email":"alice"}`} {
		if n := handleMessage(hub, []byte(value)); n != 0 {
			t.Errorf("%s was delivered to %d clients", value, n)
		}
	}
}

func TestASlowBrowserDoesNotBlockOthers(t *testing.T) {
	hub := newHub()
	slow := hub.register("alice") // doesn't read yet
	for range clientBufferSize + 5 {
		handleMessage(hub, []byte(aliceEvent))
	}
	last := `{"event_type":"last","user_key":"alice"}`
	handleMessage(hub, []byte(last))
	var newest string
	for frame := received(slow); frame != ""; frame = received(slow) {
		newest = frame
	}
	if !strings.Contains(newest, last) {
		t.Errorf("a full client lost the newest event, last got %q", newest)
	}
	fast := hub.register("alice")
	handleMessage(hub, []byte(aliceEvent))
	if received(fast) == "" {
		t.Error("a full client stopped delivery to another")
	}
}

func TestStreamNeedsAnIdentity(t *testing.T) {
	for _, target := range []string{"/events/stream", "/events/stream?user=alice"} {
		w := httptest.NewRecorder()
		sseHandler(newHub())(w, httptest.NewRequest(http.MethodGet, target, nil))
		if w.Code != http.StatusUnauthorized {
			t.Errorf("%s: status %d, want 401", target, w.Code)
		}
	}
}

func TestStreamDeliversAndCleansUp(t *testing.T) {
	hub := newHub()
	ctx, cancel := context.WithCancel(context.Background())
	req := httptest.NewRequest(http.MethodGet, "/events/stream", nil).WithContext(ctx)
	req.Header.Set("X-User-Key", "alice")
	w := httptest.NewRecorder()
	done := make(chan struct{})
	go func() { sseHandler(hub)(w, req); close(done) }()

	deadline := time.Now().Add(2 * time.Second)
	for handleMessage(hub, []byte(aliceEvent)) == 0 {
		if time.Now().After(deadline) {
			t.Fatal("the stream never registered")
		}
		time.Sleep(5 * time.Millisecond)
	}
	time.Sleep(50 * time.Millisecond)
	cancel()
	<-done
	if !strings.Contains(w.Body.String(), "data: "+aliceEvent) {
		t.Error("the event was not written to the stream")
	}
	if len(hub.clients) != 0 {
		t.Error("the client was not removed after disconnecting")
	}
}
