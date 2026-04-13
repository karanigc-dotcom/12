import { useState, useEffect } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Smartphone, Camera, CheckCircle, AlertCircle, Upload, MapPin } from 'lucide-react';
import { compressImage } from '@/utils/imageCompression';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const getVerificationStyle = (status, submitted) => {
  if (status === 'verified') return 'bg-green-50 border-green-200';
  if (status === 'failed') return 'bg-red-50 border-red-200';
  if (status === 'review_needed') return 'bg-yellow-50 border-yellow-200';
  if (submitted) return 'bg-blue-50 border-blue-200';
  return 'bg-secondary';
};

const VerificationStatusIcon = ({ status }) => {
  if (status === 'verified') return <CheckCircle className="w-5 h-5 text-green-600" />;
  if (status === 'failed') return <AlertCircle className="w-5 h-5 text-red-600" />;
  if (status === 'review_needed') return <AlertCircle className="w-5 h-5 text-yellow-600" />;
  return <CheckCircle className="w-5 h-5 text-blue-600" />;
};

const getStatusLabel = (status) => {
  if (status === 'verified') return { text: 'Verified', color: 'text-green-600' };
  if (status === 'failed') return { text: 'Not Found', color: 'text-red-600' };
  if (status === 'review_needed') return { text: 'Under Review', color: 'text-yellow-600' };
  return { text: 'Submitted', color: 'text-blue-600' };
};

const MobileAuditTask = () => {
  const [auditData, setAuditData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedMobile, setSelectedMobile] = useState(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadedImage, setUploadedImage] = useState(null);

  useEffect(() => {
    fetchAuditTask();
  }, []);

  const fetchAuditTask = async () => {
    try {
      setLoading(true);
      const response = await axios.get(`${API}/manager/mobile-audit`);
      setAuditData(response.data);
    } catch (error) {
      console.error('Failed to fetch mobile audit task:', error.message);
    } finally {
      setLoading(false);
    }
  };

  const getCurrentLocation = () => {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error('Geolocation not supported'));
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
          reject(new Error('Location access denied. Please enable GPS.'));
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
      );
    });
  };

  const handleImageUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      toast.error('Please select an image file');
      return;
    }

    setUploading(true);
    try {
      // Compress image before upload (important for mobile box photos)
      toast.info('Compressing image...');
      const compressedImage = await compressImage(file, {
        maxWidth: 1600,  // Higher resolution for serial number reading
        maxHeight: 1600,
        quality: 0.8    // Better quality for OCR
      });

      setUploadedImage(compressedImage);
      toast.success('Image ready for submission');
    } catch (error) {
      toast.error('Failed to process image');
    } finally {
      setUploading(false);
    }
  };

  const handleSubmitAudit = async () => {
    if (!uploadedImage || !selectedMobile) {
      toast.error('Please upload an image first');
      return;
    }

    try {
      toast.info('Getting your location and verifying image...');
      const location = await getCurrentLocation();

      const response = await axios.post(`${API}/manager/submit-mobile-audit`, {
        mobileId: selectedMobile.id,
        imageUrl: uploadedImage,
        latitude: location.latitude,
        longitude: location.longitude
      });

      // Show verification result
      const verification = response.data.verification;
      if (verification?.status === 'verified') {
        toast.success(`Verified! Serial number confirmed (${Math.round(verification.confidence * 100)}% confidence)`);
      } else if (verification?.status === 'review_needed') {
        toast.warning('Photo submitted for review - serial number partially matched');
      } else if (verification?.status === 'failed') {
        toast.error('Warning: Serial number not found in photo - submitted for admin review');
      } else {
        toast.info(response.data.message);
      }

      setDialogOpen(false);
      setSelectedMobile(null);
      setUploadedImage(null);
      fetchAuditTask();
    } catch (error) {
      toast.error(error.response?.data?.detail || error.message || 'Failed to submit');
    }
  };

  const isSubmitted = (mobileId) => {
    if (!auditData?.auditTask?.submittedImages) return false;
    return auditData.auditTask.submittedImages.some(s => s.mobileId === mobileId);
  };

  const getSubmission = (mobileId) => {
    if (!auditData?.auditTask?.submittedImages) return null;
    return auditData.auditTask.submittedImages.find(s => s.mobileId === mobileId);
  };

  const getVerificationIcon = (submission) => {
    if (!submission?.verification) return null;
    switch (submission.verification.status) {
      case 'verified':
        return <span className="text-xs text-green-600 flex items-center gap-1"><CheckCircle className="w-3 h-3" /> {submission.verification.manuallyApproved ? 'Manual' : `${Math.round(submission.verification.confidence * 100)}%`}</span>;
      case 'review_needed':
        return <span className="text-xs text-yellow-600 flex items-center gap-1"><AlertCircle className="w-3 h-3" /> Review</span>;
      case 'failed':
        return <span className="text-xs text-red-600 flex items-center gap-1"><AlertCircle className="w-3 h-3" /> Not found</span>;
      default:
        return null;
    }
  };

  if (loading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-muted-foreground">
          Loading audit task...
        </CardContent>
      </Card>
    );
  }

  if (!auditData?.hasAuditTask) {
    return (
      <Card className="border-dashed">
        <CardHeader className="text-center">
          <Smartphone className="w-12 h-12 mx-auto text-muted-foreground mb-2" />
          <CardTitle className="text-lg">No Mobile Audit Today</CardTitle>
          <CardDescription>
            Mobile inventory audit has not been assigned yet. Check back later.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const task = auditData.auditTask;
  const submittedCount = task.submittedImages?.length || 0;
  const isComplete = task.status === 'completed';

  // Filter out fully verified (green) mobiles — only show items needing action
  const allVerified = task.assignedMobiles.every((mobile) => {
    const sub = getSubmission(mobile.id);
    return sub?.verification?.status === 'verified';
  });

  // If all mobiles are verified, show a compact completion card
  if (isComplete && allVerified) {
    return (
      <Card className="border-green-200 bg-green-50/50" data-testid="mobile-audit-complete-card">
        <CardContent className="py-4">
          <div className="flex items-center gap-3">
            <CheckCircle className="w-6 h-6 text-green-600 flex-shrink-0" />
            <div>
              <p className="font-medium text-green-800">Daily Mobile Audit Complete</p>
              <p className="text-xs text-green-600">{submittedCount} mobiles verified successfully</p>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  // Show only mobiles that still need action (not yet submitted, or submitted but not verified)
  const pendingMobiles = task.assignedMobiles.filter((mobile) => {
    const sub = getSubmission(mobile.id);
    return !sub || sub.verification?.status !== 'verified';
  });
  const verifiedCount = task.assignedMobiles.length - pendingMobiles.length;

  return (
    <>
      <Card data-testid="mobile-audit-card" className={isComplete ? 'border-green-200 bg-green-50' : ''}>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Smartphone className="w-5 h-5 text-primary" />
              <CardTitle className="text-lg">Daily Mobile Audit</CardTitle>
            </div>
            <span className="text-sm text-muted-foreground">
              {submittedCount}/{task.assignedMobiles.length} submitted
              {verifiedCount > 0 && <span className="text-green-600 ml-1">({verifiedCount} verified)</span>}
            </span>
          </div>
          <CardDescription>
            Take a photo of each mobile showing its serial number
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {pendingMobiles.map((mobile, idx) => {
              const submitted = isSubmitted(mobile.id);
              const submission = getSubmission(mobile.id);
              const verificationStatus = submission?.verification?.status;
              
              return (
                <div
                  key={mobile.id}
                  className={`flex items-center justify-between p-4 rounded-lg border ${getVerificationStyle(verificationStatus, submitted)}`}
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-semibold px-2 py-0.5 rounded bg-primary/10 text-primary">
                        #{idx + 1}
                      </span>
                      <span className="font-semibold">{mobile.modelName}</span>
                    </div>
                    <div className="mt-2 p-2 bg-white rounded border">
                      <div className="text-xs text-muted-foreground mb-1">Serial Number:</div>
                      <div className="font-mono text-sm font-bold tracking-wider break-all select-all">
                        {mobile.serialNumber}
                      </div>
                    </div>
                  </div>
                  {submitted ? (
                    <div className="flex flex-col items-end gap-1 flex-shrink-0">
                      <div className="flex items-center gap-2">
                        <VerificationStatusIcon status={verificationStatus} />
                        <span className={`text-sm font-medium ${getStatusLabel(verificationStatus).color}`}>
                          {getStatusLabel(verificationStatus).text}
                        </span>
                      </div>
                      {submission?.verification && (
                        <span className="text-xs text-muted-foreground">
                          {submission.verification.manuallyApproved ? 'Approved manually' : submission.verification.confidence > 0 ? `${Math.round(submission.verification.confidence * 100)}% confidence` : ''}
                        </span>
                      )}
                    </div>
                  ) : (
                    <Button
                      size="sm"
                      onClick={() => {
                        setSelectedMobile(mobile);
                        setUploadedImage(null);
                        setDialogOpen(true);
                      }}
                      data-testid={`audit-mobile-${idx}`}
                    >
                      <Camera className="w-4 h-4 mr-2" />
                      Submit Photo
                    </Button>
                  )}
                </div>
              );
            })}
          </div>
          
          {!isComplete && (
            <div className="mt-4 p-3 bg-yellow-50 rounded-lg flex items-start gap-2 text-sm text-yellow-700">
              <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
              <span>Make sure the serial number is clearly visible in each photo</span>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Photo Upload Dialog */}
      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Submit Audit Photo</DialogTitle>
            <DialogDescription>
              Take a photo of the mobile phone showing its serial number
            </DialogDescription>
          </DialogHeader>
          
          {selectedMobile && (
            <div className="space-y-4">
              <div className="p-4 bg-secondary rounded-lg">
                <div className="font-semibold text-lg">{selectedMobile.modelName}</div>
                <div className="mt-3 p-3 bg-white rounded border">
                  <div className="text-xs text-muted-foreground mb-1">Serial Number to Match:</div>
                  <div className="font-mono text-lg font-bold tracking-wider break-all select-all text-primary">
                    {selectedMobile.serialNumber}
                  </div>
                </div>
                <p className="text-xs text-muted-foreground mt-2">
                  Take a photo showing this serial number on the device
                </p>
              </div>

              <div className="border-2 border-dashed rounded-lg p-6 text-center">
                {uploadedImage ? (
                  <div className="space-y-3">
                    <img
                      src={uploadedImage}
                      alt="Uploaded"
                      className="max-h-48 mx-auto rounded-lg"
                    />
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setUploadedImage(null)}
                    >
                      Remove & Retake
                    </Button>
                  </div>
                ) : (
                  <div className="space-y-3">
                    <Camera className="w-12 h-12 mx-auto text-muted-foreground" />
                    <div>
                      <label className="cursor-pointer">
                        <input
                          type="file"
                          accept="image/*"
                          capture="environment"
                          onChange={handleImageUpload}
                          className="hidden"
                          disabled={uploading}
                        />
                        <Button asChild disabled={uploading}>
                          <span>
                            {uploading ? 'Uploading...' : 'Take Photo'}
                          </span>
                        </Button>
                      </label>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      Ensure serial number is clearly visible
                    </p>
                  </div>
                )}
              </div>

              <div className="flex items-center gap-2 p-3 bg-blue-50 rounded-lg text-sm text-blue-700">
                <MapPin className="w-4 h-4 flex-shrink-0" />
                <span>Your location will be verified when you submit</span>
              </div>

              <div className="flex space-x-3">
                <Button
                  variant="outline"
                  onClick={() => setDialogOpen(false)}
                  className="flex-1"
                >
                  Cancel
                </Button>
                <Button
                  onClick={handleSubmitAudit}
                  disabled={!uploadedImage}
                  className="flex-1 btn-primary"
                >
                  Submit Audit
                </Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
};

export default MobileAuditTask;
