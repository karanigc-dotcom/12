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
- **Geo-fencing**: Haversine formula for GPS distance calculation

## Core Features Implemented

### Authentication & Authorization
- JWT token-based authentication
- Role-based access control (Admin, Retail Head, Store Manager)
- Protected routes and API endpoints

### Admin Dashboard
- User management (CRUD + bulk upload via Excel)
- Store management (CRUD + bulk upload via Excel)
- **Store geo-tagging** - Add latitude/longitude for each store
- **Bulk Update Coordinates** - Export stores, add coordinates, upload back
- Task template management
- **Mobile Inventory Audit** - Upload daily stock sheet, track audit compliance
- System overview analytics
- Detailed analytics with charts
- Excel export functionality

### Store Manager Dashboard
- Daily task checklist with progress tracking
- Image upload (max 3 per task, mobile camera support)
- 30-minute deadline reminders (toast notifications)
- **Push Notification Settings** - Enable/disable browser notifications
- **Geo-fenced submissions** - Must be within 100m of store to submit
- **Daily Mobile Audit** - Photograph 3 randomly assigned phones
- Submission history with feedback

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
- **Mobile Audit Analytics** (Added Feb 13, 2026):
  - Weekly and Monthly correct audit percentage
  - Breakdown: Verified, Needs Review, Failed, Total Audits
  - Available for both Admin and Retail Head dashboards

### Mobile Inventory Audit
- **Admin uploads daily stock sheet** (StoreCode, ModelName, SerialNumber)
- **Random audit assignment** - 3 phones randomly selected per store
- **AI-powered image verification** - OpenAI GPT-4o Vision checks if photo contains the correct serial number
- **Verification statuses:**
  - **Verified** (green): Serial number found with 70%+ confidence
  - **Review Needed** (yellow): Partial match, needs admin review
  - **Failed** (red): Serial number not found in photo
- **Geo-fencing applies** - Manager must be at store to submit
- **Audit tracking dashboard** for Admin

### Push Notifications
- Browser push notifications for deadline reminders
- Service worker handles push events
- Background task checks every minute for upcoming deadlines
- Sends notification 30 minutes before task deadline

### Geo-Fencing (Latest Update - Feb 13, 2026)
- **Store Location Setup**: Admin enters latitude/longitude for each store
- **100-Meter Radius**: Managers must be within 100m of store to submit tasks
- **GPS Verification**: App gets manager's location before submission
- **Blocked if Too Far**: Shows error with exact distance if outside radius
- **Location Audit**: Submission location stored for verification
- **Haversine Formula**: Accurate GPS distance calculation

## Test Credentials
- **Admin**: admin@retailflow.com / admin123
- **Retail Head**: head@retailflow.com / head123
- **Store Manager**: manager@retailflow.com / manager123

## Key API Endpoints
- `/api/auth/login` - Authentication
- `/api/admin/stores` - Store CRUD with lat/long
- `/api/manager/submit` - Task submission with location verification
- `/api/admin/detailed-analytics` - Admin analytics
- `/api/push/subscribe` - Push notification subscription

## Files of Reference
- `/app/backend/server.py` - All backend API logic including geo-fencing
- `/app/frontend/src/components/admin/StoresManagement.js` - Store management with coordinates
- `/app/frontend/src/pages/ManagerDashboard.js` - Manager dashboard with location check
- `/app/frontend/public/sw.js` - Service worker for push notifications

## Completed (This Session)
- [x] Fixed analytics page 404 error
- [x] Added 30-day monthly trend chart
- [x] Implemented auto-delete photos older than 30 days
- [x] Implemented browser push notifications
- [x] **Implemented geo-fencing for store submissions**
- [x] Admin can add lat/long to stores
- [x] Bulk update coordinates feature
- [x] **Mobile Inventory Audit system**
- [x] **AI-powered serial number verification using OpenAI GPT-4o Vision**
- [x] **Mobile Audit Analytics** - Added to Admin and Retail Head analytics pages (Feb 13, 2026)
  - Weekly (Last 7 Days) correct audit percentage
  - Monthly (Last 30 Days) correct audit percentage
  - Breakdown: Verified, Needs Review, Failed, Total Audits

## Deployment Optimizations (Feb 13, 2026)
- [x] Added explicit `load_dotenv(override=False)` for Kubernetes
- [x] JWT_SECRET now required with warning fallback
- [x] Added pagination to all list endpoints (DEFAULT_PAGE_SIZE=100, MAX_PAGE_SIZE=500)
- [x] Fixed duplicate function and unused variables
- [x] Added pywebpush to requirements.txt

## Backend Refactoring (Feb 13, 2026) ✅
Refactored monolithic `server.py` (2249 lines) into modular structure:

### New Architecture
```
/app/backend/
├── server.py          # Main app entry (82 lines)
├── core/              # Shared dependencies
│   ├── config.py      # Environment variables
│   ├── database.py    # MongoDB connection
│   └── security.py    # JWT, auth, password hashing
├── models/            # Pydantic models
│   ├── user.py
│   ├── task.py
│   ├── store.py
│   ├── submission.py
│   ├── audit.py
│   └── push.py
├── routes/            # API endpoints by domain
│   ├── auth.py        # /api/auth/*
│   ├── admin.py       # /api/admin/* (CRUD, analytics)
│   ├── admin_bulk.py  # /api/admin/* (bulk uploads)
│   ├── manager.py     # /api/manager/*
│   ├── head.py        # /api/head/*
│   ├── audit.py       # /api/*/mobile-audit*
│   └── push.py        # /api/push/*
└── services/          # Business logic
    ├── geo.py         # Geo-fencing calculations
    ├── notifications.py # Push notifications
    ├── ai_verification.py # Serial number OCR
    └── background.py  # Cleanup, scheduled tasks
```

### Benefits
- **Maintainability**: Each module has single responsibility
- **Testability**: Isolated components for unit testing
- **Scalability**: Easy to add new features without touching other code
- **Code review**: Smaller files, focused changes

## Bug Fixes (Feb 13, 2026)

### Manager Dashboard Mobile Audit Not Showing (P0 - FIXED)
- **Issue**: Store Managers reported "No Mobile Audit Today" even when audits were assigned
- **Root Cause**: Property name mismatch in `MobileAuditTask.js` - was checking `hasAudit` but API returns `hasAuditTask`
- **Fix**: Changed line 157 from `if (!auditData?.hasAudit)` to `if (!auditData?.hasAuditTask)`
- **File**: `/app/frontend/src/components/manager/MobileAuditTask.js`
- **Status**: FIXED and verified

## Updates (Feb 14, 2026)

### Optional Comments for Retail Head Reviews (P1 - FIXED)
- **Issue**: Comments were mandatory when Retail Head approved/rejected submissions
- **User Request**: Make comments optional for faster review workflow
- **Fix**: 
  - Frontend: Removed mandatory validation in `HeadDashboard.js` handleReview function
  - Frontend: Updated label to "Comments (Optional)"
  - Backend: Changed `ReviewSubmission` model to have `comments: Optional[str] = None`
- **Files Modified**:
  - `/app/frontend/src/pages/HeadDashboard.js`
  - `/app/backend/models/submission.py`
- **Status**: FIXED and tested (100% pass rate)

### Image Compression (P1 - IMPLEMENTED)
- Client-side image compression before upload
- Reduces bandwidth and improves upload speed on mobile networks
- Utility at `/app/frontend/src/utils/imageCompression.js`
- Integrated in `ManagerDashboard.js` and `MobileAuditTask.js`

### Pagination (P1 - IMPLEMENTED)
- Reusable pagination component at `/app/frontend/src/components/ui/pagination-custom.jsx`
- Integrated in `HeadDashboard.js` for submissions list
- Shows when items exceed page size (10 items/page)

### Quick Review Mode (P1 - IMPLEMENTED)
- Fast one-tap approve/reject for Retail Heads
- Component at `/app/frontend/src/components/head/QuickReview.js`
- Features:
  - Progress indicator showing X of Y submissions, Z reviewed
  - Rating picker before confirm (1-5 stars)
  - Auto-advance to next submission after review
  - Skip button to move without reviewing
  - Navigation arrows (prev/next)
  - Keyboard shortcuts: A=approve, R=reject, S=skip, Arrow keys=navigate
  - Completion toast and dashboard refresh

### Failed Audit Resolution System (P0 - IMPLEMENTED)
- **Purpose**: Track and resolve failed mobile audit verifications
- **Workflow**:
  1. When AI verification fails, a resolution request is auto-created
  2. Resolution persists until manually approved by Retail Head (survives new day audits)
  3. Store Manager can submit corrected photo
  4. Retail Head reviews and approves/rejects/requests resubmit
- **Backend Endpoints**:
  - `GET /api/head/failed-audits` - List all pending resolutions
  - `GET /api/head/failed-audits/stats` - Get resolution statistics
  - `POST /api/head/failed-audits/review` - Approve/reject/request resubmit
  - `GET /api/manager/pending-resolutions` - Manager's pending resolutions
  - `POST /api/manager/submit-resolution` - Submit corrected photo
- **Frontend Components**:
  - `/app/frontend/src/components/head/FailedAuditResolutions.js` - Retail Head view
  - `/app/frontend/src/components/manager/PendingResolutions.js` - Manager view
- **Database Collection**: `failed_audit_resolutions`

### Mobile-Optimized Retail Head Dashboard (P1 - IMPLEMENTED)
- On mobile (<768px): Shows Quick Review CTA card only, hides individual submission cards
- Faster performance on mobile due to reduced DOM elements
- Mobile navigation bar with tabs for Submissions, Mobile Audit, Failed Audits, Analytics

## Production Database Fix (Feb 14, 2026)
- **Issue**: Production database timeout errors (customer-apps-shard-00-01.argyg3.mongodb.net)
- **Resolution**: Emergent Support fixed MongoDB Atlas connectivity/whitelisting
- **Status**: RESOLVED by infrastructure team

## Updates (Feb 15, 2026)

### Image Deletion After Successful AI Verification (P0 - IMPLEMENTED)
- **User Request**: Delete uploaded photo from server after mobile audit is AI verified to save storage space
- **Implementation**:
  - Modified `/api/manager/submit-mobile-audit` endpoint in `audit.py`
  - When AI verification returns `status='verified'`, `imageUrl` is set to `null` while keeping all verification metadata
  - Added `imageDeletedAfterVerification` flag to track deletion status
  - API response includes `imageDeleted: true/false` to inform frontend
- **Files Modified**:
  - `/app/backend/routes/audit.py` (lines 353-367)
- **Status**: IMPLEMENTED and tested (100% pass rate)

### Automatic 40-Day Photo Retention Policy (P0 - IMPLEMENTED)
- **User Request**: Auto-delete all photos older than 40 days (updated from 30 days)
- **Implementation**:
  - Background job runs daily to clean up old images
  - Cleans three collections:
    1. `submissions` - Regular task submission images
    2. `mobile_audit_tasks.submittedImages` - Mobile audit photos
    3. `failed_audit_resolutions` - Original and resolution images
  - Sets `imageUrl` to `null` and adds `imagesCleanedAt` timestamp
- **Files Modified**:
  - `/app/backend/services/background.py` - `PHOTO_RETENTION_DAYS = 40`
- **Status**: IMPLEMENTED and verified via code review

### Admin View for Unresolved Failed Audits (P0 - IMPLEMENTED)
- **User Request**: Admins should see store, IMEI details, and date for all failed mobile audits not yet resolved
- **Implementation**:
  - New API endpoint: `GET /api/admin/failed-audits` - Returns all unresolved failed audits
  - New API endpoint: `GET /api/admin/failed-audits/export` - Excel export of failed audits
  - Updated `MobileInventoryManagement.js` with:
    - New "Unresolved Failed" stat card (red themed)
    - Tab navigation: "Today's Audits" and "Unresolved Failed Audits" with badge count
    - Detailed table showing: Date, Store (name/code), Expected IMEI, Found IMEIs, Retail Head, Status
    - Export to Excel button
- **Files Modified**:
  - `/app/backend/routes/admin.py` - Added `get_admin_failed_audits` and `export_failed_audits` endpoints
  - `/app/frontend/src/components/admin/MobileInventoryManagement.js` - Added failed audits UI
- **Status**: IMPLEMENTED and tested (100% pass rate)

### Admin Yesterday's Task Summary (P0 - IMPLEMENTED)
- **User Request**: Admin Overview page needs detailed summary of yesterday's tasks with store names in rows and tasks in columns
- **Implementation**:
  - New API endpoint: `GET /api/admin/yesterday-summary` - Returns detailed task completion by store
  - Table structure:
    - Rows: Store names (with store ID)
    - Columns: All task templates + Mobile Audit column
    - Clock icon on time-bound task headers
  - Green tick logic:
    - Time-bound tasks: Green tick if completed within deadline AND approved by retail head
    - Other tasks: Green tick if approved by retail head
    - Mobile Audit: Green tick if all 3 phones verified by AI OR manually approved by retail head
  - Status indicators:
    - Green checkmark: Completed & Approved
    - Red X: Submitted but not approved/on-time
    - Empty circle: Not submitted
  - Stats display: Tasks Completed, Audits Verified, Overall completion %
  - Legend explaining all status indicators
- **Files Modified**:
  - `/app/backend/routes/admin.py` - Added `get_yesterday_summary` endpoint
  - `/app/frontend/src/components/admin/AdminAnalytics.js` - Added Yesterday's Task Summary table
- **Status**: IMPLEMENTED and tested (100% pass rate - 13/13 backend tests passed)

### Direct RM Approval for Failed Audits (P0 - IMPLEMENTED)
- **User Request**: Retail heads should be able to approve failed audits directly by viewing the original photo, when AI misreads the serial number
- **Implementation**:
  - Updated `/api/head/failed-audits/review` endpoint to allow approval from 'pending' status
  - New database fields tracked:
    - `directApprovalByRM: true` - Flags direct approval without resubmission
    - `approvalType: 'direct_rm_verification'` - Tracks approval method
  - Updated `mobile_audit_tasks.submittedImages.verification` with `approvalType` field
  - Updated `FailedAuditResolutions.js` UI:
    - "AI Verification Failed" warning explaining the situation
    - "Manual Review Option" info box with expected serial number displayed
    - "Review Note (Optional)" textarea with placeholder
    - "Wait for Store Response" button (cancel/close)
    - "Approve (Verified by RM)" green button for direct approval
- **Files Modified**:
  - `/app/backend/routes/audit.py` - Enhanced `review_failed_audit` endpoint
  - `/app/frontend/src/components/head/FailedAuditResolutions.js` - Added direct approval UI
- **Status**: IMPLEMENTED and tested (100% pass rate - 9/9 backend tests passed)

### Bug Fix: Store Manager Resolution Photo Upload (P0 - FIXED)
- **Bug Report**: Store manager was unable to upload new photo when clicking "Fix" to recapture mobile photo for failed audits
- **Root Cause**: The `/api/manager/submit-resolution` endpoint was expecting the image as a URL query parameter, but base64 encoded images are too large for URL parameters (URL length limits)
- **Fix Applied**:
  - Created `ResolutionSubmission` Pydantic model for JSON body parsing
  - Changed endpoint from query params to JSON body
  - Updated frontend `PendingResolutions.js` to send JSON body instead of query params
- **Files Modified**:
  - `/app/backend/routes/audit.py` - Added Pydantic model, changed endpoint to accept JSON body
  - `/app/frontend/src/components/manager/PendingResolutions.js` - Updated axios call to send JSON body
- **Status**: FIXED and tested (100% pass rate - 14/14 backend tests passed)

### Hourly Location Attendance Tracking (P0 - IMPLEMENTED)
- **User Request**: Track if store managers are present at their store every hour from 10:30 AM to 9:30 PM IST, within 700m radius
- **Implementation**:
  - 12 hourly slots: 10:30, 11:30, 12:30, 13:30, 14:30, 15:30, 16:30, 17:30, 18:30, 19:30, 20:30, 21:30 IST
  - Manager's app auto-pings GPS every 60 seconds; server records presence within ±10 min of each slot
  - `location_pings` collection: one doc per manager per day with slot-level data
  - New "Attendance" tab for Admin and Power User showing daily grid:
    - Rows: Store managers with store name
    - Columns: 12 hourly time slots
    - Green checkmark = Present (within 700m), Red X with distance = Absent, Grey = No data
  - Date picker + Retail Head filter + Stats cards (Present/Absent/No Data counts)
  - **Note**: Background tracking when browser is closed is a web platform limitation. Pings work when app tab is open.
  - **Push Notification Reminders**: Background job runs every 60s; 5 min after each slot, sends push notification to managers who missed that slot's ping ("Location Check Required - Your HH:MM IST location check was missed. Please open the app now.")
- **Endpoints**:
  - `POST /api/manager/location-ping` - Manager sends GPS coordinates
  - `GET /api/manager/tracking-status` - Manager sees today's pings
  - `GET /api/admin/location-report?date=` - Admin attendance grid
  - `GET /api/power/location-report?date=` - Power user filtered grid
- **Files Created**:
  - `/app/backend/routes/location.py` - All location tracking endpoints
  - `/app/frontend/src/components/admin/AttendanceReport.js` - Attendance report grid
  - `/app/frontend/src/components/manager/LocationTracker.js` - Auto-ping component
- **Status**: IMPLEMENTED and tested (100% pass rate - 25/25 backend, all frontend verified)

### Power User Role (P0 - IMPLEMENTED)
- **User Request**: New role "Power User" with admin-like visibility but restricted access. No Users/Tasks/Stores tabs, no bulk audit upload. Admin assigns retail heads to power user; power user sees data from stores under those heads. One retail head can be assigned to multiple power users.
- **Implementation**:
  - New `power_user` role with `assignedRetailHeads` field on User model
  - New backend routes file `/api/power/*` with filtered endpoints: analytics, yesterday-summary, detailed-analytics, all-submissions, failed-audits (with review), mobile-audit-results, stores, users
  - Power user dashboard mirrors admin but only shows: Overview, Analytics, Submissions, Mobile Audit
  - Admin user creation dialog: "Power User" role + retail head multi-select checkboxes
  - All data automatically filtered by stores under assigned retail heads
- **Files Created/Modified**:
  - `/app/backend/routes/power.py` - New power user API routes
  - `/app/backend/core/security.py` - Added assignedRetailHeads to User model
  - `/app/backend/models/user.py` - Added assignedRetailHeads to UserCreate
  - `/app/backend/server.py` - Registered power router
  - `/app/frontend/src/pages/PowerUserDashboard.js` - New power user dashboard
  - `/app/frontend/src/components/power/PowerMobileAudit.js` - Mobile audit without upload
  - `/app/frontend/src/components/admin/UsersManagement.js` - Power user role + retail head assignment
  - `/app/frontend/src/App.js` - Added /power/* route
  - `/app/frontend/src/components/admin/AdminAnalytics.js` - Added apiPrefix prop
  - `/app/frontend/src/components/admin/AdminDetailedAnalytics.js` - Added apiPrefix prop
  - `/app/frontend/src/components/admin/AdminSubmissions.js` - Added apiPrefix prop
- **Test Credentials**: power@retailflow.com / power123
- **Status**: IMPLEMENTED and tested (100% pass rate - 22/22 backend, all frontend verified)

## Updates (Feb 16, 2026)

### Task Start Time Option (P0 - IMPLEMENTED)
- **User Request**: Add a start time option for tasks so that certain tasks cannot be submitted before a specific time
- **Implementation**:
  - Added `hasStartTime` (bool) and `startTime` (string HH:MM) fields to TaskTemplate model
  - Backend enforcement: `POST /api/manager/submit` rejects submissions if current UTC time < task startTime
  - Admin UI: "Has Start Time" toggle with time picker in task create/edit dialog, task cards show "Starts at: HH:MM"
  - Manager UI: Tasks before start time show "Opens: HH:MM" in orange, disabled "Available at HH:MM" button
- **Files Modified**:
  - `/app/backend/models/task.py` - Added hasStartTime, startTime fields
  - `/app/backend/routes/manager.py` - Added start time enforcement in submit_task
  - `/app/frontend/src/components/admin/TasksManagement.js` - Added start time toggle and input
  - `/app/frontend/src/pages/ManagerDashboard.js` - Added start time display and button disabling
- **Status**: IMPLEMENTED and tested (100% pass rate - 8/8 backend, all frontend verified)

### Admin Review for Unresolved Failed Audits (P0 - IMPLEMENTED)
- **User Request**: Admin should be able to see the uploaded photo in the "Unresolved Failed Audits" tab and manually approve/reject if the serial number is visible
- **Implementation**:
  - New API endpoint: `POST /api/admin/failed-audits/review` (accepts resolution_id, action, note)
  - Actions: approve (updates mobile_audit_tasks verification), reject, request_resubmit
  - Updated `MobileInventoryManagement.js` with a review dialog showing:
    - Original submission photo, resolution photo (if resubmitted)
    - Serial number mismatch details (expected vs found, AI confidence)
    - Review Note textarea (optional)
    - Approve / Reject / Request Resubmit buttons
  - Each audit row now has a clickable "Review" button in the Action column
- **Files Modified**:
  - `/app/backend/routes/admin.py` - Added `admin_review_failed_audit` endpoint
  - `/app/frontend/src/components/admin/MobileInventoryManagement.js` - Added review dialog with images and actions
- **Status**: IMPLEMENTED and tested (100% pass rate - 6/6 backend, all frontend verified)

### Date Picker & Date Range Filter for Task Summary Report (P0 - IMPLEMENTED)
- **User Request**: Add a date picker to the Admin "Task Summary Report" so admins can view any date and also select a date range. Default remains yesterday.
- **Implementation**:
  - Modified `GET /api/admin/yesterday-summary` to accept optional `date`, `start_date`, `end_date` query params
  - Single-date mode: Same detailed grid as before for any selected date
  - Date-range mode: Aggregated view showing `X/Y` (green days / total days) per cell
  - Frontend: Shadcn Calendar + Popover date pickers with mode toggle (Single Date / Date Range)
  - Future dates disabled in calendar
  - Retail Head filter works across both modes
  - Legend dynamically updates for range-specific labels
- **Files Modified**:
  - `/app/backend/routes/admin.py` - Enhanced `get_yesterday_summary` endpoint
  - `/app/frontend/src/components/admin/AdminAnalytics.js` - Added date pickers and range cell renderers
- **Status**: IMPLEMENTED and tested (100% pass rate - 12/12 backend tests, all frontend features verified)

### P2 Fixes (Feb 16, 2026)

#### "Pending Review" Status for Store Managers (FIXED)
- **Issue**: When a store manager submitted a resolution photo, the item disappeared from their list (status changed to `resolution_submitted` which wasn't shown). This caused confusion about the "Fix" button disappearing.
- **Fix**: Backend now returns `resolution_submitted` resolutions to managers. Frontend shows:
  - Blue "Pending Review" badge + info text ("Your photo is waiting for Retail Head review") — no Fix button
  - Red "Action Required" badge + Fix button — for items needing action
- **Files**: `/app/backend/routes/audit.py`, `/app/frontend/src/components/manager/PendingResolutions.js`

#### Geo-fencing for Resolution Submissions (FIXED)
- **Issue**: Geo-fencing was enforced for regular task submissions and mobile audits, but NOT for resolution photo submissions.
- **Fix**: Added haversine distance check (700m radius) to `POST /api/manager/submit-resolution`
- **File**: `/app/backend/routes/audit.py`

## Future Enhancements
- Native mobile app
- Multi-language support
- PDF export for reports
- Map picker for easier coordinate entry
