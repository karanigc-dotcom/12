# RetailFlow - Store Manager Reporting System

A comprehensive full-stack application for retail chains to manage daily store operations, task assignments, and performance tracking.

## 🌟 Features

### Admin Dashboard
- **User Management**: Create and manage store managers and retail heads
- **Task Templates**: Define daily tasks with image requirements and deadlines
- **Store Management**: Create stores and assign them to retail heads
- **System Analytics**: Overview of users, stores, tasks, and submissions

### Store Manager Dashboard
- **Daily Task Checklist**: View all assigned tasks for the day
- **Progress Tracking**: Real-time completion percentage
- **Image Upload**: Submit tasks with up to 3 photos (base64 encoding)
- **Submission History**: View past submissions with ratings and feedback
- **Deadline Reminders**: See tasks with specific deadline times

### Retail Head Dashboard
- **Review Submissions**: Review tasks from assigned stores
- **Rating System**: Rate submissions on a 1-5 scale
- **Feedback**: Provide detailed comments on each submission
- **Analytics**: Daily and monthly performance metrics
- **Average Rating**: Track team performance

## 🚀 Tech Stack

- **Frontend**: React 19, Tailwind CSS, Shadcn/UI components
- **Backend**: FastAPI, Python 3.11
- **Database**: MongoDB
- **Authentication**: JWT-based auth with bcrypt password hashing
- **Image Storage**: Base64 encoding (backend storage)

## 🎨 Design

- **Design System**: Corporate Zen aesthetic
- **Typography**: Manrope (headings) + Inter (body)
- **Color Palette**: Light mode with Slate-900 primary color
- **Layout**: Responsive Bento grid for admin/retail heads, card stack for managers

## 📋 Test Accounts

### Admin
- **Email**: admin@retailflow.com
- **Password**: admin123
- **Access**: Full system administration

### Retail Head
- **Email**: head@retailflow.com
- **Password**: head123
- **Store**: Downtown Store (STR001)
- **Access**: Review submissions, view analytics

### Store Manager
- **Email**: manager@retailflow.com
- **Password**: manager123
- **Store**: Downtown Store (STR001)
- **Access**: Submit daily tasks, view feedback

## 🏗️ Architecture

### Backend Structure
- `/api/auth/*` - Authentication endpoints
- `/api/admin/*` - Admin management endpoints
- `/api/manager/*` - Store manager endpoints
- `/api/head/*` - Retail head endpoints

### Frontend Routes
- `/login` - Authentication page
- `/admin/*` - Admin dashboard and management
- `/manager/*` - Store manager dashboard
- `/head/*` - Retail head dashboard

### Database Collections
- `users` - User accounts with roles
- `stores` - Store information and assignments
- `task_templates` - Configurable task definitions
- `submissions` - Daily task submissions with images and reviews

## 🔒 Security

- JWT token-based authentication
- Bcrypt password hashing
- Role-based access control (RBAC)
- Protected API endpoints
- CORS configuration

## 📊 Key Workflows

### 1. Admin Setup
1. Admin creates retail head accounts
2. Admin creates stores and assigns to retail heads
3. Admin creates task templates with requirements
4. Admin creates store manager accounts and assigns to stores

### 2. Daily Operations
1. Store manager logs in and sees daily tasks
2. Manager completes tasks and uploads photos
3. Submission appears in retail head's pending queue
4. Retail head reviews, rates (1-5), and provides feedback
5. Manager sees feedback and rating in history

### 3. Performance Tracking
- Retail heads view daily/monthly analytics
- Average ratings calculated automatically
- Approval/rejection rates tracked
- Store performance monitoring

## 🎯 Completed Features

✅ JWT authentication with role-based access
✅ Admin user/task/store management
✅ Store manager task submission with images
✅ Image upload (base64 encoding, max 3 per task)
✅ Retail head review system with ratings
✅ Daily and monthly analytics
✅ Progress tracking and completion percentages
✅ Professional corporate design
✅ Responsive layouts for all devices
✅ Toast notifications for user feedback
✅ Role-based routing and navigation

## 💡 Potential Enhancements

- **Push Notifications**: 30-minute deadline reminders
- **Export Reports**: PDF/Excel export of analytics
- **Bulk Operations**: Import multiple users/stores via CSV
- **Advanced Analytics**: Trends, charts, performance comparisons
- **Image Gallery**: Enhanced image viewing with lightbox
- **Mobile App**: Native iOS/Android applications
- **Multi-language Support**: Internationalization
- **Audit Logs**: Track all system changes
- **Email Notifications**: Task assignments and review alerts
- **Cloud Storage**: S3/GCS integration for images

## 🔄 Development

### Seed Test Data
```bash
cd /app/backend
python seed_test_users.py
```

### Access Application
- **URL**: https://store-daily-reports.preview.emergentagent.com
- **Backend API**: https://store-daily-reports.preview.emergentagent.com/api

## 📝 Notes

- All backend API routes use `/api` prefix
- Images stored as base64 strings in MongoDB
- Hot reload enabled for frontend and backend
- Environment variables configured in `.env` files
- MongoDB connection via MONGO_URL environment variable

---

**Built with ❤️ using RetailFlow Design System**
