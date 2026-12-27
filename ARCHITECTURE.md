# Architecture — Tomato Live

```text
Customer
   |
   v
FastAPI Order API -----> PostgreSQL
   |                         ^
   | enqueue order id        | worker reads/writes orders and offers
   v                         |
Redis broker ---> Celery Dispatch Worker
                         |
                         v
                  Rider Offer / Assignment

Rider client ---> Location API ---> PostgreSQL
Customer client <--- SSE Tracking API <--- order + latest rider location
```

## Components
- FastAPI: authentication, order, rider, tracking endpoints, and OpenAPI docs.
- PostgreSQL: users, orders, delivery partners, and rider offers.
- Redis: Celery broker and result backend.
- Celery worker: dispatches orders outside the HTTP request lifecycle.
- SSE: streams server-to-client tracking updates.

## Data model
- `users`: identities, contact details, password hashes, roles.
- `orders`: customer/order details, status, optional rider assignment, idempotency key.
- `delivery_partners`: rider profile, availability, latest coordinates.
- `rider_offers`: offers connecting a rider to an order.

## Design decisions
1. Idempotency keys prevent duplicate order creation on client retries.
2. Dispatch work is queued so the HTTP request does not wait for rider selection.
3. Rider clients should send location updates every five seconds.
4. SSE is suitable for one-way live tracking; WebSockets are an option for bidirectional messaging.
5. Role checks protect rider/admin operations; public registration should default to customer.

## Trade-offs
Celery/Redis improves separation and retry capability but requires a broker and worker process. SSE is simpler than WebSockets for server-to-client updates, but clients need reconnect handling. Production needs persistent PostgreSQL, Redis, HTTPS, secret environment variables, and monitoring.\n