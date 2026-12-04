# Protocol stand-in

Use this page with [network faults](network-faults.md) when the far side is a vendor service that a test cannot use, and
the system under test reaches it through a client library you cannot change.
The stand-in is a small TCP server. It speaks the wire protocol well enough for
the system's real paths, keeps the record that the oracle reads, and fires
faults at exact protocol moments.

## 1. Speak the protocol with the library's own code

- Encode and decode with the client library's own message classes, encoder,
  and constants. A hand-written codec drifts from the library, and the campaign
  then tests the codec.
- Answer the handshake with the server version that the pinned library
  expects. A library upgrade that changes the framing or raises the minimum
  version breaks the stand-in at the handshake; pin the library version the
  stand-in was built for, and update both together.
- Read the library's connect path. A connect often waits for several answers,
  such as account lists, configuration, and the end of a subscription, before
  it returns.
- Implement only the requests that the system sends. Count every request the
  stand-in does not answer, by message type. An unanswered request shows up as
  a timeout that looks like a fault finding.

**Complete when:** a fault-free run of the real system completes against the
stand-in, and each request type left unanswered is known to be harmless.

## 2. Keep the truth

- Hold the far side's state in the stand-in: accounts, orders, fills, and
  balances, or whatever the service owns. That state is the oracle's truth.
- Check rules when each request arrives, and record a violation with the
  request, such as an order placed while another order still works, or a
  payment larger than the balance.
- Model the vendor's timing that the contract depends on: a balance that
  updates after the event that changed it, results in several parts, a
  cancellation that confirms later. Generate these timings with the case.

**Complete when:** every invariant in the contract reads its truth from the
stand-in's state or its recorded violations.

## 3. Fire faults at protocol moments

- Count the messages that the stand-in receives. Let the campaign schedule an
  action at the Nth message and an action after a delay, such as
  `at_message(n, action)` and `later(seconds, action)`.
- Offer a fault that drops every connection at once, as when the vendor
  process restarts.
- Run the stand-in's event loop in its own thread, so faults fire while the
  system under test blocks.

**Complete when:** a scheduled drop and a scheduled netem episode each fire at
their message in a trial run.

## 4. Reset per case

- Start a fresh stand-in for each case and each shrink attempt. Close its
  listener and its connections in teardown.
- Client libraries keep process-global state: module-level event handlers,
  connection registries, and request id counters. Close every client that the
  case opened, and reset the global state that the library exposes.

**Complete when:** a run of fault-free cases is green, and no client connection
survives a case.
