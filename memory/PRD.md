# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI + Recharts + TanStack Query (69 cached hooks, optimistic mutations)
- **Backend**: FastAPI with Motor (async MongoDB), APScheduler, asyncio.gather
- **Database**: MongoDB Atlas with aggregation pipelines
- **Auth**: JWT with embedded claims — zero DB hits for auth
- **Integrations**: OpenAI GPT-4o + Whisper (Emergent LLM Key), SAP B1 HANA, Web Push (VAPID)

## Frontend Data Layer
| Hook | Purpose |
|------|---------|
| `useFetch` / `useFetchParams` | Cached GET queries (30s staleTime) |
| `useOptimisticReview` | Instant approve/reject with rollback (wired into QuickReview) |
| `useOptimisticAttendance` | Instant attendance mark with rollback (wired into PromoterAttendance) |
| `useOptimisticPromoterStatus` | Instant status toggle with rollback |

## Pending / Backlog
### P1
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter)

### P2
- Split `leads.py` (1653L)
- Advanced Analytics (trend analysis)
- Redis-backed rate limiter
- Prefetching on sidebar hover

### P3
- WhatsApp/SMS, Dealer Management, Display Matrix, VoIP
