# 3. Getting live updates to the right browser

**Problem.** Three notifiers shared one Kafka consumer group, so each event reached only one of them. A browser is
connected to one notifier, chosen without regard to partitions. In a test with three notifiers, a browser received 9 of
30 events. The page also showed "Live" and had stopped polling, so nothing corrected it.

**Options**
- Keep the group and route each browser to the notifier that owns its events. Partitions follow documents, not users, so
  one user's events are spread over all of them.
- Keep the group and pass events between notifiers, for example through Redis. This adds a second message system.
- Let every notifier read every event and drop what it has no browser for.
- Remove the notifier and only poll.

**Choice.** Every notifier reads every partition, without a group, starting at the newest event. Repeating the test, all
three notifiers received all 30 events and another user's browser received none. The browser also refreshes every 30
seconds while live, because an open connection doesn't prove that events are flowing.

The dead-letter topic and the consumer-lag chart are gone. An event only says "something changed", so a broken one has
nothing worth replaying, and it is counted instead. Events no longer carry emails, file names or error text, because they
outlive a deleted document.

**Trade-off.** Each copy does all the reading, so more copies add connections, not reading capacity. Events sent while a
notifier restarts are missed; the next refresh covers them. One server doesn't need any of this: polling alone would do,
which is why Kafka and the notifier are off in production.
