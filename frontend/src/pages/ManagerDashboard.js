import { useState, useEffect, useCallback } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { LogOut, Calendar } from 'lucide-react';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import DeadlineReminder from '@/components/manager/DeadlineReminder';
import NotificationSettings from '@/components/manager/NotificationSettings';
import MobileAuditTask from '@/components/manager/MobileAuditTask';
import PendingResolutions from '@/components/manager/PendingResolutions';
import LocationTracker from '@/components/manager/LocationTracker';
import PromoterAttendance from '@/components/manager/PromoterAttendance';
import ManagerIncentives from '@/components/manager/ManagerIncentives';
import ManagerLeads from '@/components/manager/ManagerLeads';
import NewsflashBanner from '@/components/shared/NewsflashBanner';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';
import TaskCard from '@/components/manager/TaskCard';
import SubmitTaskDialog from '@/components/manager/SubmitTaskDialog';
import { ManagerProgressCard, SubmissionHistoryList } from '@/components/manager/ManagerDashboardParts';
import { compressImage } from '@/utils/imageCompression';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const ManagerDashboard = () => {
  const { user, logout } = useAuth();
  const [tasks, setTasks] = useState([]);
  const [todayStatus, setTodayStatus] = useState(null);
  const [submissions, setSubmissions] = useState([]);
  const [selectedTask, setSelectedTask] = useState(null);
  const [uploadedImages, setUploadedImages] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [textResponse, setTextResponse] = useState('');
  const [currentMinute, setCurrentMinute] = useState(Date.now());

  // Re-render every 60s so start-time checks stay fresh
  useEffect(() => {
    const timer = setInterval(() => setCurrentMinute(Date.now()), 60_000);
    return () => clearInterval(timer);
  }, []);

  const fetchTasks = useCallback(async () => {
    try {
      const response = await axios.get(`${API}/manager/tasks`);
      setTasks(response.data);
    } catch (err) {
      toast.error('Failed to load tasks');
    }
  }, []);

  const fetchTodayStatus = useCallback(async () => {
    try {
      const response = await axios.get(`${API}/manager/today-status`);
      setTodayStatus(response.data);
    } catch (err) {
      toast.error('Failed to load status');
    }
  }, []);

  const fetchSubmissions = useCallback(async () => {
    try {
      const response = await axios.get(`${API}/manager/submissions`);
      setSubmissions(response.data);
    } catch (err) {
      toast.error('Failed to load submissions');
    }
  }, []);

  useEffect(() => {
    fetchTasks();
    fetchTodayStatus();
    fetchSubmissions();
  }, [fetchTasks, fetchTodayStatus, fetchSubmissions]);

  const handleImageUpload = async (e) => {
    const files = Array.from(e.target.files);
    if (uploadedImages.length + files.length > 3) {
      toast.error('Maximum 3 images allowed per task');
      return;
    }

    setUploading(true);
    try {
      // Compress images before upload
      const compressPromises = files.map(async (file) => {
        toast.info(`Compressing ${file.name}...`);
        const compressedImage = await compressImage(file, {
          maxWidth: 1200,
          maxHeight: 1200,
          quality: 0.7
        });
        return compressedImage;
      });

      const compressedImages = await Promise.all(compressPromises);
      setUploadedImages([...uploadedImages, ...compressedImages]);
      toast.success('Images compressed and ready');
    } catch (error) {
      toast.error('Failed to process images');
    } finally {
      setUploading(false);
    }
  };

  const getCurrentLocation = () => {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error('Geolocation is not supported by your browser'));
        return;
      }
      
      navigator.geolocation.getCurrentPosition(
        (position) => {
          resolve({
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
          });
        },
        (error) => {
          switch (error.code) {
            case error.PERMISSION_DENIED:
              reject(new Error('Location permission denied. Please enable location access to submit tasks.'));
              break;
            case error.POSITION_UNAVAILABLE:
              reject(new Error('Location information unavailable. Please try again.'));
              break;
            case error.TIMEOUT:
              reject(new Error('Location request timed out. Please try again.'));
              break;
            default:
              reject(new Error('Unable to get your location. Please enable GPS and try again.'));
          }
        },
        {
          enableHighAccuracy: true,
          timeout: 10000,
          maximumAge: 0
        }
      );
    });
  };

  const handleSubmit = async () => {
    if (selectedTask.requiresImages && uploadedImages.length === 0) {
      toast.error('Please upload at least one image');
      return;
    }
    if (selectedTask.requiresText && !textResponse.trim()) {
      toast.error('Please enter your response');
      return;
    }

    setSubmitting(true);
    try {
      // Get current location first
      toast.info('Getting your location...');
      const location = await getCurrentLocation();
      
      await axios.post(`${API}/manager/submit`, {
        taskTemplateId: selectedTask.id,
        images: uploadedImages,
        textResponse: textResponse.trim() || null,
        latitude: location.latitude,
        longitude: location.longitude,
      });
      toast.success('Task submitted successfully!');
      setSelectedTask(null);
      setUploadedImages([]);
      setTextResponse('');
      fetchTodayStatus();
      fetchSubmissions();
    } catch (error) {
      toast.error(error.response?.data?.detail || error.message || 'Failed to submit task');
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = () => {
    logout();
    toast.success('Logged out successfully');
  };

  const completionPercentage = todayStatus
    ? Math.round((todayStatus.completedTasks / todayStatus.totalTasks) * 100)
    : 0;

  return (
    <div className="min-h-screen bg-surface">
      <nav className="bg-white border-b border-border">
        <div className="max-w-3xl mx-auto px-4 py-4">
          <div className="flex justify-between items-center">
            <div>
              <h1 className="text-xl font-bold text-primary">VALUE PLUS</h1>
              <p className="text-xs text-muted-foreground">{user?.storeName || user?.email}</p>
            </div>
            <div className="flex items-center gap-3">
              <LocationTracker />
              <PdfDownloadButton
                endpoint={`/manager/export-task-summary-pdf`}
                filename={`ValuePlus_MyTasks_${new Date().toISOString().split('T')[0]}.pdf`}
                label="PDF"
                testId="manager-pdf-btn"
              />
              <Button
                variant="outline"
                size="sm"
                onClick={handleLogout}
                data-testid="logout-button"
              >
                <LogOut className="w-4 h-4" />
              </Button>
            </div>
          </div>
        </div>
      </nav>

      <main className="max-w-3xl mx-auto px-4 py-6 space-y-6">
        {/* Pending Failed Audit Resolutions - Show first as critical */}
        <PendingResolutions />

        {/* Mobile Audit Task */}
        {/* Newsflash */}
        <NewsflashBanner />

        <MobileAuditTask />

        {/* Promoter Attendance */}
        <PromoterAttendance />

        {/* My Incentives */}
        <ManagerIncentives />

        {/* Deadline Reminders */}
        <DeadlineReminder tasks={tasks} todayStatus={todayStatus} />

        {/* Push Notification Settings */}
        <NotificationSettings />

        <ManagerProgressCard todayStatus={todayStatus} completionPercentage={completionPercentage} />

        <Tabs defaultValue="today" className="w-full">
          <TabsList className="grid w-full grid-cols-3">
            <TabsTrigger value="today" data-testid="tab-today">Tasks</TabsTrigger>
            <TabsTrigger value="leads" data-testid="tab-leads">Leads</TabsTrigger>
            <TabsTrigger value="history" data-testid="tab-history">History</TabsTrigger>
          </TabsList>

          <TabsContent value="today" className="space-y-4 mt-6">
            {(todayStatus?.tasks || tasks).map((task) => (
              <TaskCard
                key={task.id}
                task={task}
                currentMinute={currentMinute}
                onSelect={(t) => {
                  setSelectedTask(t);
                  setUploadedImages([]);
                  setTextResponse('');
                }}
              />
            ))}
          </TabsContent>

          <TabsContent value="leads" className="mt-6">
            <ManagerLeads />
          </TabsContent>

          <TabsContent value="history" className="space-y-4 mt-6">
            <SubmissionHistoryList submissions={submissions} />
          </TabsContent>
        </Tabs>
      </main>

      <SubmitTaskDialog
        task={selectedTask}
        onClose={() => setSelectedTask(null)}
        uploadedImages={uploadedImages}
        onImageUpload={handleImageUpload}
        uploading={uploading}
        textResponse={textResponse}
        onTextChange={setTextResponse}
        onSubmit={handleSubmit}
        submitting={submitting}
      />
    </div>
  );
};

export default ManagerDashboard;
