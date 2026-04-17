# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI + Recharts + TanStack Query (69 cached hooks, 30s staleTime, optimistic updates)
- **Backend**: FastAPI with Motor (async MongoDB), APScheduler, asyncio.gather for parallel queries
- **Database**: MongoDB Atlas with aggregation pipelines for heavy analytics
- **Auth**: JWT with embedded claims (role, email, storeId, assignedStores) — zero DB hits for auth
- **Integrations**: OpenAI GPT-4o + Whisper (Emergent LLM Key), SAP B1 HANA (Push API), Web Push (VAPID)

## Frontend Data Layer
| Hook | Purpose |
|------|---------|
| `useFetch(key, path, opts)` | Cached GET query with TanStack Query |
| `useFetchParams(key, path, params, opts)` | GET with auto-filtered query params |
| `useOptimisticReview(queryKey)` | Instant approve/reject with rollback |
| `useOptimisticAttendance(queryKey)` | Instant attendance mark with rollback |
| `useOptimisticPromoterStatus(queryKey)` | Instant status toggle with rollback |

**Migration Stats**: 69 queries using useQuery/useFetch across 22+ files. 76 mutations as direct axios. ~30 remaining event-driven fetches in leaf components (click→detail). Shared cache keys: `['admin','stores']`, `['admin','brands']`, `['admin','users']`, `['leads','filter-options']`.

## Pending / Backlog
### P1 - Upcoming
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter) for background location tracking

### P2
- Split `leads.py` (1653L) into CRM dashboard, voice notes, reporting files
- Advanced Analytics (trend analysis, predictive insights)
- Dedicated read replica connection for analytics queries
- Redis-backed rate limiter for multi-replica deployment
- Wire optimistic review hook into HeadDashboard QuickReview component

### P3 - Future
- Customer Communication (WhatsApp/SMS)
- Dealer Management & Order Tracking
- Display Matrix Monitoring
- Duplicate lead detection & fraud detection
- VoIP-based call recording
