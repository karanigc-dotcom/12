import { useState, useEffect, useCallback } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { toast } from 'sonner';
import { CheckCircle2, Clock, Upload, LogOut, Image as ImageIcon, Calendar, MapPin, TimerOff, MessageSquare } from 'lucide-react';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { format } from 'date-fns';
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
    } catch (error) {
      console.error('Failed to fetch tasks:', error);
    }
  }, []);

  const fetchTodayStatus = useCallback(async () => {
    try {
      const response = await axios.get(`${API}/manager/today-status`);
      setTodayStatus(response.data);
    } catch (error) {
      console.error('Failed to fetch status:', error);
    }
  }, []);

  const fetchSubmissions = useCallback(async () => {
    try {
      const response = await axios.get(`${API}/manager/submissions`);
      setSubmissions(response.data);
    } catch (error) {
      console.error('Failed to fetch submissions:', error);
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
      console.error('Image compression error:', error);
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

        {todayStatus && (
          <Card className="card-hover" data-testid="today-progress-card">
            <CardHeader>
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="text-lg">Today's Progress</CardTitle>
                  <CardDescription className="text-sm mt-1">
                    {format(new Date(), 'EEEE, MMMM d, yyyy')}
                  </CardDescription>
                </div>
                <div className="text-right">
                  <div className="text-3xl font-bold text-primary">{completionPercentage}%</div>
                  <div className="text-xs text-muted-foreground">
                    {todayStatus.completedTasks}/{todayStatus.totalTasks} completed
                  </div>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <Progress value={completionPercentage} className="h-3" />
            </CardContent>
          </Card>
        )}

        <Tabs defaultValue="today" className="w-full">
          <TabsList className="grid w-full grid-cols-3">
            <TabsTrigger value="today" data-testid="tab-today">Tasks</TabsTrigger>
            <TabsTrigger value="leads" data-testid="tab-leads">Leads</TabsTrigger>
            <TabsTrigger value="history" data-testid="tab-history">History</TabsTrigger>
          </TabsList>

          <TabsContent value="today" className="space-y-4 mt-6">
            {(todayStatus?.tasks || tasks).map((task) => {
              const isCompleted = task.isCompleted || false;
              // IST = UTC + 5:30 — start times are in IST
              const nowUtc = new Date(currentMinute);
              const istMs = nowUtc.getTime() + (5 * 60 + 30) * 60 * 1000;
              const istDate = new Date(istMs);
              let beforeStartTime = false;
              if (task.hasStartTime && task.startTime) {
                const [sh, sm] = task.startTime.split(':').map(Number);
                const istH = istDate.getUTCHours();
                const istM = istDate.getUTCMinutes();
                beforeStartTime = (istH < sh) || (istH === sh && istM < sm);
              }
              return (
                <Card
                  key={task.id}
                  className={`card-hover ${isCompleted ? 'border-green-200' : ''}`}
                  data-testid={`task-card-${task.id}`}
                >
                  <CardHeader>
                    <div className="flex items-start justify-between">
                      <div className="flex-1">
                        <CardTitle className="text-base flex items-center space-x-2">
                          <span>{task.title}</span>
                          {isCompleted && <CheckCircle2 className="w-5 h-5 text-green-600" />}
                        </CardTitle>
                        <CardDescription className="text-sm mt-1">
                          {task.description}
                        </CardDescription>
                      </div>
                    </div>
                    <div className="flex items-center space-x-4 mt-3 text-xs text-muted-foreground flex-wrap">
                      {task.requiresImages && (
                        <div className="flex items-center space-x-1">
                          <ImageIcon className="w-4 h-4" />
                          <span>Max {task.maxImages} photos</span>
                        </div>
                      )}
                      {task.requiresText && (
                        <div className="flex items-center space-x-1">
                          <MessageSquare className="w-4 h-4" />
                          <span>Text input</span>
                        </div>
                      )}
                      {task.hasStartTime && task.startTime && (
                        <div className={`flex items-center space-x-1 ${beforeStartTime ? 'text-orange-600 font-medium' : ''}`}>
                          <TimerOff className="w-4 h-4" />
                          <span>Opens: {task.startTime}</span>
                        </div>
                      )}
                      {task.hasDeadline && (
                        <div className="flex items-center space-x-1">
                          <Clock className="w-4 h-4" />
                          <span>Due: {task.deadlineTime}</span>
                        </div>
                      )}
                    </div>
                  </CardHeader>
                  <CardContent>
                    {isCompleted ? (
                      <Button
                        disabled
                        className="w-full bg-green-600 hover:bg-green-600 text-white cursor-not-allowed"
                        data-testid={`submit-task-button-${task.id}`}
                      >
                        <CheckCircle2 className="w-4 h-4 mr-2" />
                        SUBMITTED
                      </Button>
                    ) : beforeStartTime ? (
                      <Button
                        disabled
                        variant="outline"
                        className="w-full cursor-not-allowed"
                        data-testid={`submit-task-button-${task.id}`}
                      >
                        <TimerOff className="w-4 h-4 mr-2" />
                        Available at {task.startTime}
                      </Button>
                    ) : (
                      <Button
                        onClick={() => {
                          setSelectedTask(task);
                          setUploadedImages([]);
                          setTextResponse('');
                        }}
                        className="w-full btn-primary"
                        data-testid={`submit-task-button-${task.id}`}
                      >
                        Submit Task
                      </Button>
                    )}
                  </CardContent>
                </Card>
              );
            })}
          </TabsContent>

          <TabsContent value="leads" className="mt-6">
            <ManagerLeads />
          </TabsContent>

          <TabsContent value="history" className="space-y-4 mt-6">
            {submissions.map((submission) => (
              <Card key={submission.id} className="card-hover" data-testid={`submission-${submission.id}`}>
                <CardHeader>
                  <div className="flex items-start justify-between">
                    <div>
                      <CardTitle className="text-base">{submission.taskTitle}</CardTitle>
                      <CardDescription className="text-xs mt-1">
                        {format(new Date(submission.submittedAt), 'MMM d, yyyy - h:mm a')}
                      </CardDescription>
                    </div>
                    <span className={`status-badge status-${submission.status}`}>
                      {submission.status}
                    </span>
                  </div>
                </CardHeader>
                {(submission.rating || submission.comments) && (
                  <CardContent>
                    {submission.rating && (
                      <div className="mb-2">
                        <Label className="text-xs text-muted-foreground">Rating</Label>
                        <div className="flex items-center space-x-1 mt-1">
                          {[1, 2, 3, 4, 5].map((star) => (
                            <span
                              key={star}
                              className={`text-lg ${
                                star <= submission.rating ? 'text-yellow-500' : 'text-gray-300'
                              }`}
                            >
                              ★
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                    {submission.comments && (
                      <div>
                        <Label className="text-xs text-muted-foreground">Feedback</Label>
                        <p className="text-sm mt-1">{submission.comments}</p>
                      </div>
                    )}
                  </CardContent>
                )}
              </Card>
            ))}
          </TabsContent>
        </Tabs>
      </main>

      <Dialog open={!!selectedTask} onOpenChange={() => setSelectedTask(null)}>
        <DialogContent data-testid="submit-task-dialog">
          <DialogHeader>
            <DialogTitle>{selectedTask?.title}</DialogTitle>
            <DialogDescription>{selectedTask?.description}</DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            {selectedTask?.requiresImages && (
              <div className="space-y-3">
                <Label>Upload Images (Max {selectedTask.maxImages})</Label>
                <div className="grid grid-cols-3 gap-3">
                  {uploadedImages.map((img, idx) => (
                    <div key={idx} className="image-preview aspect-square">
                      <img src={img} alt={`Upload ${idx + 1}`} />
                    </div>
                  ))}
                  {uploadedImages.length < selectedTask.maxImages && (
                    <label className="aspect-square border-2 border-dashed border-border rounded-xl flex flex-col items-center justify-center cursor-pointer hover:bg-secondary transition-colors">
                      <Upload className="w-6 h-6 text-muted-foreground" />
                      <span className="text-xs text-muted-foreground mt-1">Capture</span>
                      <input
                        type="file"
                        accept="image/*"
                        capture="environment"
                        multiple
                        onChange={handleImageUpload}
                        className="hidden"
                        disabled={uploading}
                        data-testid="image-upload-input"
                      />
                    </label>
                  )}
                </div>
              </div>
            )}
            
            {selectedTask?.requiresText && (
              <div className="space-y-2">
                <Label className="font-medium">{selectedTask.textPrompt || 'Your Response'}</Label>
                <Textarea
                  value={textResponse}
                  onChange={(e) => setTextResponse(e.target.value)}
                  placeholder="Type your answer here..."
                  rows={3}
                  data-testid="text-response-input"
                />
              </div>
            )}
            
            {/* Location Notice */}
            <div className="flex items-center gap-2 p-3 bg-blue-50 rounded-lg text-sm text-blue-700">
              <MapPin className="w-4 h-4 flex-shrink-0" />
              <span>Your location will be verified when you submit. Make sure you're at the store.</span>
            </div>
            
            <div className="flex space-x-3">
              <Button
                variant="outline"
                onClick={() => setSelectedTask(null)}
                className="flex-1"
                data-testid="cancel-submit-button"
              >
                Cancel
              </Button>
              <Button
                onClick={handleSubmit}
                disabled={submitting || uploading}
                className="flex-1 btn-primary"
                data-testid="confirm-submit-button"
              >
                {submitting ? 'Submitting...' : 'Submit'}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default ManagerDashboard;
