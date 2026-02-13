# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Build a reporting app for store managers in a retail chain (~100 managers) with three user roles:
- **Store Manager**: Complete daily tasks, upload photos, receive deadline reminders
- **Retail Head**: Review submissions, approve/reject with ratings, view analytics
- **Admin**: Manage users/stores/tasks, view system analytics, generate reports

## Tech Stack
- **Frontend**: React 19, Tailwind CSS, Shadcn/UI, Recharts
- **Backend**: FastAPI, Python 3.11, pywebpush
- **Database**: MongoDB
- **Auth**: JWT-based with bcrypt
- **Push Notifications**: Web Push API with VAPID keys

## Core Features Implemented

### Authentication & Authorization
- JWT token-based authentication
- Role-based access control (Admin, Retail Head, Store Manager)
- Protected routes and API endpoints

### Admin Dashboard
- User management (CRUD + bulk upload via Excel)
- Store management (CRUD + bulk upload via Excel)
- Task template management
- System overview analytics
- Detailed analytics with charts
- Excel export functionality

### Store Manager Dashboard
- Daily task checklist with progress tracking
- Image upload (max 3 per task, mobile camera support)
- 30-minute deadline reminders (toast notifications)
- Submission history with feedback
- **Push Notification Settings** - Enable/disable browser notifications

### Retail Head Dashboard
- Review pending submissions from assigned stores
- Rate submissions (1-5 scale)
- Add comments/feedback
- Analytics with charts (daily & monthly)
- Excel export

### Analytics Features
- **7-Day Daily Trend Chart**: Line chart showing submissions over last 7 days
- **30-Day Monthly Trend Chart**: Bar chart showing submissions over last 30 days
- Advanced filters (date range, store)
- Store-wise performance summary table

### Photo Cleanup
- Background job auto-deletes photos older than 30 days (runs daily)
- Manual cleanup endpoint for admin (`/api/admin/cleanup-old-photos`)
- Photos are cleared from submissions but submission records remain

### Push Notifications (Latest Update - Feb 13, 2026)
- **Browser Push Notifications** for deadline reminders
- Service worker handles push events
- Background task checks every minute for upcoming deadlines
- Sends notification 30 minutes before task deadline
- NotificationSettings component for users to enable/disable
- VAPID key authentication for secure push delivery

## Test Credentials
- **Admin**: admin@retailflow.com / admin123
- **Retail Head**: head@retailflow.com / head123
- **Store Manager**: manager@retailflow.com / manager123

## Key API Endpoints
- `/api/auth/login` - Authentication
- `/api/admin/detailed-analytics` - Admin analytics
- `/api/head/detailed-analytics` - Retail Head analytics
- `/api/admin/cleanup-old-photos` - Manual photo cleanup
- `/api/push/vapid-public-key` - Get VAPID public key
- `/api/push/subscribe` - Subscribe to push notifications
- `/api/push/unsubscribe` - Unsubscribe from push notifications

## Files of Reference
- `/app/backend/server.py` - All backend API logic
- `/app/frontend/src/components/admin/AdminDetailedAnalytics.js` - Admin analytics
- `/app/frontend/src/components/head/DetailedAnalytics.js` - Retail Head analytics
- `/app/frontend/src/components/manager/NotificationSettings.js` - Push notification settings
- `/app/frontend/src/hooks/usePushNotifications.js` - Push notification hook
- `/app/frontend/public/sw.js` - Service worker for push
- `/app/README.md` - Full documentation

## Known Issues (Minor)
- React hydration warning about table rows in analytics pages (cosmetic)

## Completed (This Session)
- [x] Fixed analytics page 404 error
- [x] Added 30-day monthly trend chart to Admin analytics
- [x] Added 30-day monthly trend chart to Retail Head analytics
- [x] Implemented auto-delete photos older than 30 days
- [x] Added manual cleanup endpoint for admin
- [x] **Implemented browser push notifications for deadline reminders**
- [x] Created service worker for push handling
- [x] Added notification settings UI in Manager Dashboard

## Future Enhancements
- Native mobile app
- Multi-language support
- Advanced reporting with PDF export
- Audit logs
- Email notifications as backup channel
